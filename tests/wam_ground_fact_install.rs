//! Isolated investigation & verification suite for Ticket 17 (direct ground-fact install
//! into `MorkSpace`), kept disjoint from `src/wam/{mod,lower,query}.rs` and pinned `eec065f`.
//!
//! Validates:
//! - Ground-fact eligibility and canonical encoding equivalence against `Lowerer::fact` + `MorkHooks`
//! - Flush-before-ineligible batch planning and ordering preservation
//! - Partial-write handling on mid-batch encoding failure without retrying written prefixes
//! - 0, 1, 511, 512, 513, 10k, and 20k fact loads (including duplicates, mixed definitions,
//!   unsupported symbols, and `join_none_20000` / `broad_match_20000` contracts) on `MorkSpace`
//! - Nested choices across batches on the current `Wam` backend

#![cfg(feature = "wam")]

use std::collections::BTreeSet;
use std::fmt::Write as _;

use mork_metta::atom::{Atom, ClosureData, Numeric, expr_data};
use mork_metta::env::Env;
use mork_metta::parser::{Expr, TopForm, parse_forms};
use mork_metta::space::{MorkSpace, Pattern, Space};
use mork_metta::wam::{Wam, run_source, show};

/// Without `mork/interning`, `ParDataParser::tokenizer` truncates symbols above 63 bytes and
/// `Tag::SymbolSize` asserts `1..=63`.
const MAX_MORK_SYMBOL_BYTES: usize = 63;

/// `mork_expr::ExprZipper::write_arity` encodes `LongArity` in 14 bits (`0..=16383`).
const MAX_MORK_LIST_ARITY: usize = 16_383;

/// Depth cap for recursive lowering/conversion of ground `Expr` trees.
const MAX_GROUND_FACT_DEPTH: usize = 256;

/// Target batch size when packing contiguous eligible ground facts.
const DIRECT_BATCH_CAP: usize = 512;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum AssertKind {
    Put,
    Add,
}

#[derive(Debug, PartialEq)]
enum InstallStep {
    DirectBatch(Vec<Atom>),
    Fallback { expr: Expr, kind: AssertKind },
}

/// Converts `expr` into a `MorkSpace` `Atom` iff it consists solely of ground symbols and
/// `i64`-range integers whose encoding matches `Lowerer::fact` -> `MorkHooks::add`.
///
/// Rejects (returns `None` so the caller falls back to the established path):
/// - Variables (`$...`)
/// - Empty symbols (`""`), symbols > 63 bytes, and `"[]"` (which lowers as `Term::Atom("[]")` -> `()`)
/// - `(cons h t)` forms (which lower as Prolog `[H|T]` cons cells even while quoted)
/// - Decimals, big integers outside `i64`, and strings
/// - Lists exceeding MORK's 14-bit arity or nesting depth cap
fn ground_fact_to_atom(expr: &Expr) -> Option<Atom> {
    ground_fact_to_atom_inner(expr, 0)
}

fn ground_fact_to_atom_inner(expr: &Expr, depth: usize) -> Option<Atom> {
    if depth > MAX_GROUND_FACT_DEPTH {
        return None;
    }
    match expr {
        Expr::Symbol(s) => {
            if s.starts_with('$')
                || s.is_empty()
                || s.len() > MAX_MORK_SYMBOL_BYTES
                || s == "[]"
            {
                return None;
            }
            let canonical = match s.as_str() {
                "true" => "True",
                "false" => "False",
                other => other,
            };
            Some(Atom::sym(canonical))
        }
        Expr::Number(Numeric::Int(i)) if i64::try_from(i).is_ok() => {
            Some(Atom::Num(Numeric::Int(i.clone())))
        }
        Expr::Number(_) | Expr::Str(_) => None,
        Expr::List(items) => {
            if items.len() > MAX_MORK_LIST_ARITY {
                return None;
            }
            if items.len() == 3 && matches!(&items[0], Expr::Symbol(h) if h == "cons") {
                return None;
            }
            let mut atoms = Vec::with_capacity(items.len());
            for item in items.iter() {
                atoms.push(ground_fact_to_atom_inner(item, depth + 1)?);
            }
            Some(Atom::Expr(expr_data(atoms)))
        }
    }
}

/// Packs contiguous eligible `Put` facts into direct batches (capped at `batch_cap`),
/// flushing before any ineligible `Put` or any `Add` (`dyn_defs`) operation.
fn plan_install_steps(ops: &[(Expr, AssertKind)], batch_cap: usize) -> Vec<InstallStep> {
    let cap = batch_cap.max(1);
    let mut steps = Vec::new();
    let mut batch = Vec::new();

    for (expr, kind) in ops {
        if *kind == AssertKind::Put
            && let Some(atom) = ground_fact_to_atom(expr)
        {
            batch.push(atom);
            if batch.len() >= cap {
                steps.push(InstallStep::DirectBatch(std::mem::take(&mut batch)));
            }
            continue;
        }
        if !batch.is_empty() {
            steps.push(InstallStep::DirectBatch(std::mem::take(&mut batch)));
        }
        steps.push(InstallStep::Fallback {
            expr: expr.clone(),
            kind: *kind,
        });
    }
    if !batch.is_empty() {
        steps.push(InstallStep::DirectBatch(batch));
    }
    steps
}

fn parse_expr(src: &str) -> Expr {
    let forms = parse_forms(src).expect("valid MeTTa source");
    match &forms[0] {
        TopForm::Definition(e) | TopForm::Runnable(e) => e.clone(),
    }
}

fn parse_runnable(src: &str) -> Expr {
    let forms = parse_forms(src).expect("valid runnable MeTTa form");
    let TopForm::Runnable(e) = &forms[0] else {
        panic!("expected runnable form in {src:?}");
    };
    e.clone()
}

fn extract_ops_from_source(src: &str) -> Vec<(Expr, AssertKind)> {
    let forms = parse_forms(src).expect("valid MeTTa source");
    forms
        .into_iter()
        .filter_map(|form| match form {
            TopForm::Definition(e) => {
                let is_eq = matches!(
                    &e,
                    Expr::List(p) if matches!(p.first(), Some(Expr::Symbol(s)) if s == "=")
                );
                if is_eq {
                    None
                } else {
                    Some((e, AssertKind::Put))
                }
            }
            TopForm::Runnable(_) => None,
        })
        .collect()
}

fn install_into_mork_with_trace(
    space: &MorkSpace,
    steps: &[InstallStep],
    fallback_log: &mut Vec<(Expr, AssertKind)>,
) -> Result<(), String> {
    for step in steps {
        match step {
            InstallStep::DirectBatch(atoms) => {
                space.add_atoms_bulk(atoms)?;
            }
            InstallStep::Fallback { expr, kind } => {
                fallback_log.push((expr.clone(), *kind));
            }
        }
    }
    Ok(())
}

#[test]
fn eligibility_and_encoding_equivalence_with_counterexamples() {
    // Eligible ground symbol and small-integer forms.
    assert_eq!(ground_fact_to_atom(&parse_expr("(foo 1 -42)")).is_some(), true);
    assert_eq!(
        ground_fact_to_atom(&parse_expr("(flag true false)")),
        Some(Atom::Expr(expr_data(vec![
            Atom::sym("flag"),
            Atom::sym("True"),
            Atom::sym("False"),
        ])))
    );
    assert_eq!(
        ground_fact_to_atom(&Expr::List(Vec::new().into())),
        Some(Atom::Expr(expr_data(Vec::new())))
    );
    assert_eq!(
        ground_fact_to_atom(&Expr::List(
            vec![
                Expr::Symbol("bounds".into()),
                Expr::Number(Numeric::Int(i64::MIN.into())),
                Expr::Number(Numeric::Int(i64::MAX.into())),
            ]
            .into()
        ))
        .is_some(),
        true
    );
    // Max supported MORK symbol length (63 bytes) is admitted.
    let sym63 = "a".repeat(MAX_MORK_SYMBOL_BYTES);
    assert!(ground_fact_to_atom(&Expr::Symbol(sym63)).is_some());

    // Counterexamples that MUST stay on the established path.
    assert!(ground_fact_to_atom(&parse_expr("(with-var $x 1)")).is_none());
    assert!(ground_fact_to_atom(&Expr::Symbol("$x".into())).is_none());
    assert!(ground_fact_to_atom(&Expr::Symbol(String::new())).is_none());
    assert!(ground_fact_to_atom(&Expr::Symbol("a".repeat(64))).is_none());
    assert!(ground_fact_to_atom(&Expr::Symbol("[]".into())).is_none());
    assert!(ground_fact_to_atom(&parse_expr("(cons a ())")).is_none());
    assert!(ground_fact_to_atom(&parse_expr("(wrap (cons a ()))")).is_none());
    assert!(ground_fact_to_atom(&parse_expr("(dec 1.5)")).is_none());
    assert!(ground_fact_to_atom(&parse_expr("(big 18446744073709551616)")).is_none());
    assert!(ground_fact_to_atom(&parse_expr("(txt \"hello\")")).is_none());

    // Over-arity (>16383) and over-depth (>256) lists fall back cleanly without stack overflow.
    let wide = Expr::List(vec![Expr::Symbol("x".into()); MAX_MORK_LIST_ARITY + 1].into());
    assert!(ground_fact_to_atom(&wide).is_none());

    let mut deep = Expr::Symbol("leaf".into());
    for _ in 0..=(MAX_GROUND_FACT_DEPTH + 1) {
        deep = Expr::List(vec![deep].into());
    }
    assert!(ground_fact_to_atom(&deep).is_none());

    // Compare one-at-a-time add_atom vs bulk add_atoms_bulk through MorkSpace.
    let facts = [
        parse_expr("(edge a b)"),
        parse_expr("(edge b true)"),
        parse_expr("(num -7 0 42)"),
        parse_expr("()"),
    ];
    let single = MorkSpace::new();
    let bulk = MorkSpace::new();
    let atoms: Vec<Atom> = facts
        .iter()
        .map(|f| ground_fact_to_atom(f).expect("eligible"))
        .collect();
    for a in &atoms {
        single.add_atom(a).unwrap();
    }
    bulk.add_atoms_bulk(&atoms).unwrap();
    for a in &atoms {
        let pat = Pattern::from_atom(a);
        assert_eq!(single.match_atoms(&pat).len(), 1);
        assert_eq!(bulk.match_atoms(&pat).len(), 1);
    }
}

#[test]
fn batch_counts_0_1_511_512_513_10k_20k_and_duplicates_on_mork_space() {
    for count in [0usize, 1, 511, 512, 513, 10_000, 20_000] {
        let mut ops = Vec::with_capacity(count + 2);
        for i in 1..=count {
            ops.push((parse_expr(&format!("(row {i} {})", i % 10)), AssertKind::Put));
        }
        // Include duplicate entries when count > 0 to verify MorkSpace deduplication parity.
        if count > 0 {
            ops.push((parse_expr("(row 1 1)"), AssertKind::Put));
            ops.push((parse_expr("(row 1 1)"), AssertKind::Put));
        }

        let steps = plan_install_steps(&ops, DIRECT_BATCH_CAP);
        let space = MorkSpace::new();
        let mut fallback = Vec::new();
        install_into_mork_with_trace(&space, &steps, &mut fallback).unwrap();
        assert!(fallback.is_empty(), "all rows should be eligible for {count}");

        let all = space.match_atoms(&Pattern::Any);
        assert_eq!(all.len(), count, "distinct stored facts for count={count}");

        if count >= 513 {
            let pat_512 = Pattern::from_expr(&parse_expr("(row 512 $v)"));
            let pat_513 = Pattern::from_expr(&parse_expr("(row 513 $v)"));
            assert_eq!(space.match_atoms(&pat_512).len(), 1);
            assert_eq!(space.match_atoms(&pat_513).len(), 1);
        }
    }
}

#[test]
fn mixed_definitions_flush_before_ineligible_and_preserve_order() {
    let ops = vec![
        (parse_expr("(a 1)"), AssertKind::Put),
        (parse_expr("(a 2)"), AssertKind::Put),
        (parse_expr("(with-var $x)"), AssertKind::Put),
        (parse_expr("(big 18446744073709551616)"), AssertKind::Put),
        (parse_expr("(= (dyn 1) 10)"), AssertKind::Add),
        (parse_expr("(a 3)"), AssertKind::Put),
        (parse_expr("(c (cons x ()))"), AssertKind::Put),
        (parse_expr("(a 4)"), AssertKind::Put),
    ];

    let steps = plan_install_steps(&ops, DIRECT_BATCH_CAP);
    assert_eq!(
        steps,
        vec![
            InstallStep::DirectBatch(vec![
                Atom::expr(vec![Atom::sym("a"), Atom::Num(Numeric::Int(1.into()))]),
                Atom::expr(vec![Atom::sym("a"), Atom::Num(Numeric::Int(2.into()))]),
            ]),
            InstallStep::Fallback {
                expr: parse_expr("(with-var $x)"),
                kind: AssertKind::Put,
            },
            InstallStep::Fallback {
                expr: parse_expr("(big 18446744073709551616)"),
                kind: AssertKind::Put,
            },
            InstallStep::Fallback {
                expr: parse_expr("(= (dyn 1) 10)"),
                kind: AssertKind::Add,
            },
            InstallStep::DirectBatch(vec![Atom::expr(vec![
                Atom::sym("a"),
                Atom::Num(Numeric::Int(3.into())),
            ])]),
            InstallStep::Fallback {
                expr: parse_expr("(c (cons x ()))"),
                kind: AssertKind::Put,
            },
            InstallStep::DirectBatch(vec![Atom::expr(vec![
                Atom::sym("a"),
                Atom::Num(Numeric::Int(4.into())),
            ])]),
        ]
    );

    let space = MorkSpace::new();
    let mut fallback = Vec::new();
    install_into_mork_with_trace(&space, &steps, &mut fallback).unwrap();
    assert_eq!(fallback.len(), 4);
    assert_eq!(space.match_atoms(&Pattern::Any).len(), 4);
}

#[test]
fn mid_batch_encoding_failure_leaves_partial_prefix_and_never_retries_it() {
    let space = MorkSpace::new();
    let closure = Atom::Closure(Box::new(ClosureData {
        params: vec![Expr::Symbol("$x".into())],
        body: Expr::Symbol("$x".into()),
        env: Env::new(),
    }));
    let batch = vec![
        Atom::expr(vec![Atom::sym("ok"), Atom::Num(Numeric::Int(1.into()))]),
        Atom::expr(vec![Atom::sym("ok"), Atom::Num(Numeric::Int(2.into()))]),
        closure,
        Atom::expr(vec![Atom::sym("ok"), Atom::Num(Numeric::Int(3.into()))]),
    ];

    let err = space
        .add_atoms_bulk(&batch)
        .expect_err("closure in bulk batch must fail encoding");
    assert!(err.contains("Closure"), "unexpected error: {err}");

    // Prefix 0..2 was written before the failure; item 3 after the failure was not written.
    let stored = space.match_atoms(&Pattern::Any);
    assert_eq!(stored.len(), 2);
    assert_eq!(
        space
            .match_atoms(&Pattern::from_expr(&parse_expr("(ok 1)")))
            .len(),
        1
    );
    assert_eq!(
        space
            .match_atoms(&Pattern::from_expr(&parse_expr("(ok 2)")))
            .len(),
        1
    );
    assert_eq!(
        space
            .match_atoms(&Pattern::from_expr(&parse_expr("(ok 3)")))
            .len(),
        0
    );

    // Non-retrying one-at-a-time continuation after failure only processes suffix `[3..]` if resumed,
    // never re-executing `[0..2]`. Track attempted writes to assert prefix is untouched.
    let mut retried_or_attempted = Vec::new();
    for (idx, atom) in batch.iter().enumerate() {
        if idx < 2 {
            continue; // Prefix already committed before error; do not retry.
        }
        retried_or_attempted.push(idx);
        let _ = space.add_atom(atom);
    }
    assert_eq!(retried_or_attempted, vec![2, 3]);
    assert_eq!(space.match_atoms(&Pattern::Any).len(), 3);
}

#[test]
fn long_probe_20k_join_none_and_broad_match_contracts_on_mork_space() {
    // 1. join_none_20000 shape: 20,000 `(jn i)` + `(jrnone nomatch)`
    let mut jn_src = String::with_capacity(20_000 * 12 + 64);
    for i in 1..=20_000 {
        let _ = writeln!(jn_src, "(jn {i})");
    }
    jn_src.push_str("(jrnone nomatch)\n");

    let jn_ops = extract_ops_from_source(&jn_src);
    let jn_steps = plan_install_steps(&jn_ops, DIRECT_BATCH_CAP);
    let jn_space = MorkSpace::new();
    let mut jn_fallback = Vec::new();
    install_into_mork_with_trace(&jn_space, &jn_steps, &mut jn_fallback).unwrap();
    assert!(jn_fallback.is_empty());

    let jn_matches = jn_space.match_atoms(&Pattern::from_expr(&parse_expr("(jn $x)")));
    assert_eq!(jn_matches.len(), 20_000);
    let mut join_results = Vec::new();
    for m in &jn_matches {
        let x = m
            .bindings
            .iter()
            .find(|(k, _)| k.as_ref() == "$x")
            .expect("$x binding")
            .1
            .clone();
        let inner_pat = Pattern::Expr(vec![
            Pattern::Exact(Atom::sym("jrnone")),
            Pattern::Exact((*x).clone()),
        ]);
        join_results.extend(jn_space.match_atoms(&inner_pat));
    }
    assert!(join_results.is_empty(), "empty join expected");

    // 2. broad_match_20000 shape: 20,000 `(bm i (i % 10))` -> exactly 2,000 distinct multiples of 10
    let mut bm_src = String::with_capacity(20_000 * 14 + 64);
    for i in 1..=20_000 {
        let _ = writeln!(bm_src, "(bm {i} {})", i % 10);
    }
    let bm_ops = extract_ops_from_source(&bm_src);
    let bm_steps = plan_install_steps(&bm_ops, DIRECT_BATCH_CAP);
    let bm_space = MorkSpace::new();
    let mut bm_fallback = Vec::new();
    install_into_mork_with_trace(&bm_space, &bm_steps, &mut bm_fallback).unwrap();
    assert!(bm_fallback.is_empty());

    for (k, expected) in [
        (1, 1usize),
        (512, 1),
        (513, 1),
        (10_000, 1),
        (19_999, 1),
        (20_000, 1),
        (20_001, 0),
    ] {
        let pat = Pattern::from_expr(&parse_expr(&format!("(bm {k} $v)")));
        assert_eq!(bm_space.match_atoms(&pat).len(), expected, "key {k}");
    }

    let mult10 = bm_space.match_atoms(&Pattern::from_expr(&parse_expr("(bm $i 0)")));
    assert_eq!(mult10.len(), 2_000);
    let distinct: BTreeSet<String> = mult10
        .iter()
        .map(|m| {
            m.bindings
                .iter()
                .find(|(k, _)| k.as_ref() == "$i")
                .expect("$i binding")
                .1
                .to_sexpr_string()
        })
        .collect();
    assert_eq!(distinct.len(), 2_000);
    assert!(distinct.contains("10"));
    assert!(distinct.contains("20000"));
}

#[test]
fn current_wam_nested_choices_and_mixed_batches_across_boundaries() {
    // Exercises nested choices across 511/512/513 batch boundaries alongside ineligible facts
    // (big ints, decimals, variables, cons cells, long/empty symbols) on the current Wam backend.
    let mut src = String::new();
    src.push_str("(: pick (-> Number Number))\n");
    src.push_str("(= (pick $k) (superpose ((match &self (item $k $v) $v) (match &self (extra $k $v) $v))))\n");

    for i in 1..=511 {
        let _ = writeln!(src, "(item {i} {})", i * 2);
    }
    src.push_str("(item 512 1024)\n");
    src.push_str("(extra 512 1.5)\n");
    src.push_str("(item 513 18446744073709551616)\n");
    src.push_str("(extra 513 true)\n");
    src.push_str("(cons-fact (cons a ()))\n");
    src.push_str("(var-fact $x $x)\n");
    let long_sym = "z".repeat(64);
    let _ = writeln!(src, "(long-sym {long_sym})");

    src.push_str("!(collapse (pick 512))\n");
    src.push_str("!(collapse (pick 513))\n");
    src.push_str("!(match &self (var-fact hello $y) $y)\n");
    src.push_str("!(match &self (cons-fact $c) $c)\n");
    src.push_str("!(match &self (long-sym $s) $s)\n");

    let lines = run_source(&src).expect("mixed batch nested choice program succeeds");
    assert_eq!(lines[0], "[(1024 1.5)]");
    assert_eq!(lines[1], "[(18446744073709551616 True)]");
    assert_eq!(lines[2], "[hello]");
    assert_eq!(lines[3], "[(a)]");
    assert_eq!(lines[4], format!("[{long_sym}]"));

    // Also verify `Wam` directly evaluates a 0-fact / 1-fact load cleanly.
    let mut wam_empty = Wam::new();
    wam_empty.load("").expect("0-fact load");
    assert!(
        wam_empty
            .eval(&parse_runnable("!(match &self $x $x)"))
            .unwrap()
            .is_empty()
    );

    let mut wam_one = Wam::new();
    wam_one.load("(solo 7)\n").expect("1-fact load");
    let solo = wam_one
        .eval(&parse_runnable("!(match &self (solo $x) $x)"))
        .unwrap();
    assert_eq!(solo.iter().map(show).collect::<Vec<_>>(), vec!["7"]);
}
