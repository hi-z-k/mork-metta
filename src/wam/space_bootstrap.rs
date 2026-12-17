//! Space bootstrap planner and executor for `&self` assertions during `Wam::load`.
//!
//! Owns ground-fact eligibility, contiguous direct-batch packing into `MorkSpace`,
//! flush-before-ineligible ordering, and chunked Prolog fallback execution.

use std::collections::{HashMap, HashSet};

use scryer_prolog::{LeafAnswer, Machine, Term};

use crate::atom::{Atom, Numeric, expr_data};
use crate::parser::Expr;

use super::WamError;
use super::lower::{Lowerer, conjunction};
use super::mork_space::SharedMorkSpaces;
use super::query::QueryEngine;

/// Without `mork/interning`, `ParDataParser::tokenizer` truncates symbols above 63 bytes and
/// `Tag::SymbolSize` debug-asserts `1..=63`.
pub(super) const MAX_MORK_SYMBOL_BYTES: usize = 63;

/// `mork_expr::ExprZipper::write_arity` encodes `LongArity` in 14 bits (`0..=16383`).
pub(super) const MAX_MORK_LIST_ARITY: usize = 16_383;

/// Depth cap for recursive lowering/conversion of ground `Expr` trees.
pub(super) const MAX_GROUND_FACT_DEPTH: usize = 256;

/// Target batch size when packing contiguous eligible ground facts.
pub(super) const DIRECT_BATCH_CAP: usize = 512;

/// Maximum Prolog goals combined into a single fallback query chunk.
pub(super) const FALLBACK_CHUNK_GOALS: usize = 512;

/// `wam-core`'s `DebrayAllocator` inserts `Perm` slot indices into the temporary-register
/// `in_use` bitset during head/first-occurrence compilation, so keeping each helper's shared
/// variables `<= 128` stays safely below `MAX_ARITY = 255`.
pub(super) const MAX_HELPER_SHARED_VARS: usize = 128;

/// Safe recursion bound for iterative validation before `Lowerer::fact` recurses.
pub(super) const MAX_FALLBACK_FACT_DEPTH: usize = 1024;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum SpaceAssertOp {
    Put,
    Add,
}

#[derive(Debug, PartialEq)]
pub(super) enum InstallStep {
    DirectBatch(Vec<Atom>),
    Fallback(Vec<Term>),
}

/// Cumulative diagnostics for space bootstrap execution on a `Wam` instance.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct BootstrapStats {
    pub direct_facts: usize,
    pub direct_batches: usize,
    pub fallback_units: usize,
    pub fallback_chunks: usize,
    pub prolog_goals_compiled: usize,
}

/// Converts `expr` into a `MorkSpace` `Atom` iff it consists solely of ground symbols and
/// `i64`-range integers whose encoding matches `Lowerer::fact` -> `MorkHooks::add`.
///
/// Rejects (returns `None` so the caller falls back to the established Prolog path):
/// - Variables (`$...`)
/// - Empty symbols (`""`), symbols > 63 bytes, and `"[]"` (which lowers as `Term::Atom("[]")` -> `()`)
/// - `(cons h t)` forms (which lower as Prolog `[H|T]` cons cells even while quoted)
/// - Decimals, integers outside `i64`, and strings
/// - Lists exceeding MORK's 14-bit arity or nesting depth cap
pub(super) fn ground_fact_to_atom(expr: &Expr) -> Option<Atom> {
    ground_fact_to_atom_inner(expr, 0)
}

fn ground_fact_to_atom_inner(expr: &Expr, depth: usize) -> Option<Atom> {
    if depth > MAX_GROUND_FACT_DEPTH {
        return None;
    }
    match expr {
        Expr::Symbol(s) => {
            if s.starts_with('$') || s.is_empty() || s.len() > MAX_MORK_SYMBOL_BYTES || s == "[]" {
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

/// Plans ordered `DirectBatch` and single-query bounded-helper `Fallback` steps, flushing before
/// every transition.
pub(super) fn plan_install_steps<'a>(
    ops: impl IntoIterator<Item = (&'a Expr, SpaceAssertOp)>,
    lowerer: &mut Lowerer<'_>,
    direct_enabled: bool,
) -> Result<(Vec<InstallStep>, BootstrapStats), WamError> {
    let mut steps = Vec::new();
    let mut stats = BootstrapStats::default();
    let mut direct_batch = Vec::new();
    let mut current_fallback = Vec::new();
    let mut fallback_unit_idx = 0usize;

    for (expr, op) in ops {
        if direct_enabled
            && op == SpaceAssertOp::Put
            && let Some(atom) = ground_fact_to_atom(expr)
        {
            flush_fallback(&mut current_fallback, &mut steps, &mut stats);
            direct_batch.push(atom);
            stats.direct_facts += 1;
            if direct_batch.len() >= DIRECT_BATCH_CAP {
                steps.push(InstallStep::DirectBatch(std::mem::take(&mut direct_batch)));
                stats.direct_batches += 1;
            }
            continue;
        }

        if !direct_batch.is_empty() {
            steps.push(InstallStep::DirectBatch(std::mem::take(&mut direct_batch)));
            stats.direct_batches += 1;
        }

        validate_fallback_expr(expr)?;
        let mut term = lowerer.fact(expr)?;
        let mut unit = lowerer.take_deferred();
        super::hoist_large_subterms(&mut term, &mut unit);
        let goal = match op {
            SpaceAssertOp::Put => {
                Term::Compound("space_put_".into(), vec![Term::Atom("&self".into()), term])
            }
            SpaceAssertOp::Add => Term::Compound(
                "space_add_".into(),
                vec![Term::Atom("&self".into()), term, Term::Var("_".into())],
            ),
        };
        unit.push(goal);
        super::scope_term_vars(&mut unit, fallback_unit_idx);
        fallback_unit_idx += 1;
        stats.fallback_units += 1;
        stats.prolog_goals_compiled += unit.len();
        current_fallback.append(&mut unit);
    }

    if !direct_batch.is_empty() {
        steps.push(InstallStep::DirectBatch(direct_batch));
        stats.direct_batches += 1;
    }
    flush_fallback(&mut current_fallback, &mut steps, &mut stats);

    Ok((steps, stats))
}

fn flush_fallback(
    current_fallback: &mut Vec<Term>,
    steps: &mut Vec<InstallStep>,
    stats: &mut BootstrapStats,
) {
    if !current_fallback.is_empty() {
        stats.fallback_chunks += 1;
        steps.push(InstallStep::Fallback(std::mem::take(current_fallback)));
    }
}

fn validate_fallback_expr(expr: &Expr) -> Result<(), WamError> {
    let mut stack = vec![(expr, 0usize)];
    while let Some((cur, depth)) = stack.pop() {
        if depth > MAX_FALLBACK_FACT_DEPTH {
            return Err(WamError(format!(
                "space assertion nesting depth {depth} exceeds limit {MAX_FALLBACK_FACT_DEPTH}"
            )));
        }
        if let Expr::List(items) = cur {
            if items.len() > MAX_MORK_LIST_ARITY {
                return Err(WamError(format!(
                    "space assertion list arity {} exceeds MORK limit {MAX_MORK_LIST_ARITY}",
                    items.len()
                )));
            }
            for item in items.iter() {
                stack.push((item, depth + 1));
            }
        }
    }
    Ok(())
}

fn collect_term_vars_iter(root: &Term, out: &mut Vec<String>, seen: &mut HashSet<String>) {
    let mut stack = vec![root];
    while let Some(term) = stack.pop() {
        match term {
            // Keep `"_"` as a named variable: `wam-core`'s `to_ast` maps `Term::Var("_")` to
            // `VarPtr::from("_")` rather than `AnonVar`, so unchunked conjunctions share `"_"`
            // across goals (e.g. `space_add_` output arg).
            Term::Var(v) => {
                if seen.insert(v.clone()) {
                    out.push(v.clone());
                }
            }
            Term::List(items) | Term::Compound(_, items) => {
                for item in items.iter().rev() {
                    stack.push(item);
                }
            }
            _ => {}
        }
    }
}

fn pack_var_tree(mut terms: Vec<Term>, max_len: usize) -> Term {
    while terms.len() > max_len {
        let mut next = Vec::with_capacity(terms.len().div_ceil(max_len));
        let mut iter = terms.into_iter();
        loop {
            let chunk: Vec<Term> = iter.by_ref().take(max_len).collect();
            if chunk.is_empty() {
                break;
            }
            next.push(Term::List(chunk));
        }
        terms = next;
    }
    Term::List(terms)
}

/// Allocates fresh arity-0/1 Prolog predicate names that never collide with user definitions,
/// dynamic rules, imported Prolog predicates, translator rules, or loaded `user` predicates.
pub(super) struct FreshPredContext<'a> {
    pub defs: &'a HashMap<String, Vec<usize>>,
    pub dynamic: &'a [(String, usize)],
    pub imported: &'a HashSet<String>,
    pub translator_rules: &'a HashSet<String>,
    pub machine: &'a mut Machine,
    pub query: &'a mut QueryEngine,
    pub next_name_id: usize,
    pub used: HashSet<String>,
}

impl FreshPredContext<'_> {
    pub(super) fn alloc_name(&mut self, prefix: &str) -> Result<String, WamError> {
        loop {
            self.next_name_id += 1;
            let cand = format!("{prefix}{}", self.next_name_id);
            if self.is_taken(&cand)? {
                continue;
            }
            self.used.insert(cand.clone());
            return Ok(cand);
        }
    }

    fn is_taken(&mut self, name: &str) -> Result<bool, WamError> {
        if self.used.contains(name)
            || self.defs.contains_key(name)
            || self.dynamic.iter().any(|(n, _)| n == name)
            || self.imported.contains(name)
            || self.translator_rules.contains(name)
        {
            return Ok(true);
        }
        let escaped = name.replace('\\', "\\\\").replace('\'', "''");
        let query = format!(
            "current_predicate(user:'{escaped}'/0) ; current_predicate(user:'{escaped}'/1)."
        );
        for item in self.machine.run_query(&query) {
            match item {
                Ok(LeafAnswer::True | LeafAnswer::LeafAnswer { .. }) => return Ok(true),
                Ok(LeafAnswer::False) => {}
                Ok(LeafAnswer::Exception(e)) => {
                    return Err(WamError(format!("predicate probe failed: {e:?}")));
                }
                Err(e) => return Err(WamError(format!("predicate probe failed: {e:?}"))),
            }
        }
        Ok(false)
    }
}

/// Compiles `goals` under `name` without ever building a conjunction longer than `max_goals`.
///
/// Oversized groups are factored recursively into helper predicates (allocated via `alloc_helper`)
/// that each share at most `MAX_HELPER_SHARED_VARS` variables with the rest of the group (keeping
/// `DebrayAllocator` well below `MAX_ARITY = 255`), while any single goal referencing more than
/// `MAX_HELPER_SHARED_VARS` shared variables stays in the enclosing goal list.
pub(super) fn compile_bounded_chunk_clauses(
    name: &str,
    mut goals: Vec<Term>,
    max_goals: usize,
    alloc_helper: &mut impl FnMut() -> Result<String, WamError>,
) -> Result<Vec<Term>, WamError> {
    let mut clauses = Vec::new();
    while goals.len() > max_goals {
        let prev_len = goals.len();
        let mut goal_vars: Vec<Vec<String>> = Vec::with_capacity(goals.len());
        let mut var_total_goals: HashMap<String, usize> = HashMap::new();
        for goal in &goals {
            let mut vars = Vec::new();
            let mut seen = HashSet::new();
            collect_term_vars_iter(goal, &mut vars, &mut seen);
            for v in &vars {
                *var_total_goals.entry(v.clone()).or_default() += 1;
            }
            goal_vars.push(vars);
        }

        let mut top_goals = Vec::new();
        let mut slice: Vec<Term> = Vec::new();
        let mut slice_var_counts: HashMap<String, usize> = HashMap::new();

        let flush_slice = |slice: &mut Vec<Term>,
                           slice_var_counts: &mut HashMap<String, usize>,
                           clauses: &mut Vec<Term>,
                           top_goals: &mut Vec<Term>,
                           alloc_helper: &mut dyn FnMut() -> Result<String, WamError>|
         -> Result<(), WamError> {
            if slice.is_empty() {
                return Ok(());
            }
            let mut shared: Vec<Term> = slice_var_counts
                .iter()
                .filter_map(|(v, &cnt)| {
                    if var_total_goals.get(v).copied().unwrap_or(0) > cnt {
                        Some(Term::Var(v.clone()))
                    } else {
                        None
                    }
                })
                .collect();
            shared.sort_by(|a, b| match (a, b) {
                (Term::Var(x), Term::Var(y)) => x.cmp(y),
                _ => std::cmp::Ordering::Equal,
            });

            let taken = std::mem::take(slice);
            slice_var_counts.clear();
            if taken.len() == 1 {
                top_goals.extend(taken);
                return Ok(());
            }

            let helper_name = alloc_helper()?;
            let head = if shared.is_empty() {
                Term::Atom(helper_name)
            } else {
                Term::Compound(helper_name, vec![pack_var_tree(shared, max_goals)])
            };
            clauses.push(Term::Compound(
                ":-".into(),
                vec![head.clone(), conjunction(taken)],
            ));
            top_goals.push(head);
            Ok(())
        };

        for (goal, vars) in goals.into_iter().zip(goal_vars) {
            let goal_shared_count = vars
                .iter()
                .filter(|v| var_total_goals.get(*v).copied().unwrap_or(0) > 1)
                .count();

            if goal_shared_count > MAX_HELPER_SHARED_VARS {
                flush_slice(
                    &mut slice,
                    &mut slice_var_counts,
                    &mut clauses,
                    &mut top_goals,
                    alloc_helper,
                )?;
                top_goals.push(goal);
                continue;
            }

            let mut projected_shared = slice_var_counts
                .iter()
                .filter(|(v, cnt)| var_total_goals.get(*v).copied().unwrap_or(0) > **cnt)
                .count();
            for v in &vars {
                let total = var_total_goals.get(v).copied().unwrap_or(0);
                if total > 1 && !slice_var_counts.contains_key(v) {
                    projected_shared += 1;
                }
            }

            if !slice.is_empty()
                && (slice.len() >= max_goals || projected_shared > MAX_HELPER_SHARED_VARS)
            {
                flush_slice(
                    &mut slice,
                    &mut slice_var_counts,
                    &mut clauses,
                    &mut top_goals,
                    alloc_helper,
                )?;
            }

            for v in vars {
                *slice_var_counts.entry(v).or_default() += 1;
            }
            slice.push(goal);
        }

        flush_slice(
            &mut slice,
            &mut slice_var_counts,
            &mut clauses,
            &mut top_goals,
            alloc_helper,
        )?;

        if top_goals.len() >= prev_len {
            return Err(WamError(format!(
                "oversized space assertion requires {} bounded helper goals (limit {max_goals})",
                top_goals.len()
            )));
        }
        goals = top_goals;
    }

    clauses.push(Term::Compound(
        ":-".into(),
        vec![Term::Atom(name.to_owned()), conjunction(goals)],
    ));
    Ok(clauses)
}

/// Executes planned bootstrap steps sequentially against the shared `&self` store and `Machine`.
///
/// Each contiguous `Fallback` step runs as a single `run_query` (factored via bounded helpers when
/// > `FALLBACK_CHUNK_GOALS`), preserving Prolog backtracking across all fallback units while
/// bounding conjunction depth. Must only be called after rule compilation (`add_clauses`) succeeds.
pub(super) fn execute_plan(
    steps: Vec<InstallStep>,
    spaces: &SharedMorkSpaces,
    pred_ctx: &mut FreshPredContext<'_>,
) -> Result<(), WamError> {
    for step in steps {
        match step {
            InstallStep::DirectBatch(atoms) => {
                // On encoding error, `add_atoms_bulk` leaves any already-inserted prefix in `&self`
                // and returns `Err`; propagate immediately without retrying the written prefix.
                spaces.add_atoms_bulk("&self", &atoms).map_err(WamError)?;
            }
            InstallStep::Fallback(goals) => {
                let name = pred_ctx.alloc_name("$wam_boot_q")?;
                let mut alloc_helper = || pred_ctx.alloc_name("$wam_boot_h");
                let clauses = compile_bounded_chunk_clauses(
                    &name,
                    goals,
                    FALLBACK_CHUNK_GOALS,
                    &mut alloc_helper,
                )?;
                if !pred_ctx
                    .query
                    .run_bootstrap_region(pred_ctx.machine, &name, clauses)?
                {
                    return Ok(());
                }
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use std::collections::HashMap;

    use super::*;
    use crate::atom::ClosureData;
    use crate::env::Env;
    use crate::parser::{TopForm, parse_forms};
    use crate::wam::Wam;

    fn parse_expr(src: &str) -> Expr {
        let forms = parse_forms(src).expect("valid MeTTa source");
        match &forms[0] {
            TopForm::Definition(e) | TopForm::Runnable(e) => e.clone(),
        }
    }

    #[test]
    fn eligibility_accepts_ground_and_rejects_counterexamples() {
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
        assert!(ground_fact_to_atom(&Expr::Symbol("a".repeat(63))).is_some());
        assert!(ground_fact_to_atom(&Expr::Symbol("a".repeat(64))).is_none());
        assert!(ground_fact_to_atom(&Expr::Symbol(String::new())).is_none());
        assert!(ground_fact_to_atom(&Expr::Symbol("[]".into())).is_none());
        assert!(ground_fact_to_atom(&parse_expr("(v $x)")).is_none());
        assert!(ground_fact_to_atom(&parse_expr("(cons a ())")).is_none());
        assert!(ground_fact_to_atom(&parse_expr("(wrap (cons a ()))")).is_none());
        assert!(ground_fact_to_atom(&parse_expr("(dec 1.5)")).is_none());
        assert!(ground_fact_to_atom(&parse_expr("(big 18446744073709551616)")).is_none());
        assert!(ground_fact_to_atom(&parse_expr("(s \"hi\")")).is_none());

        let wide = Expr::List(vec![Expr::Symbol("x".into()); MAX_MORK_LIST_ARITY + 1].into());
        assert!(ground_fact_to_atom(&wide).is_none());

        let mut deep = Expr::Symbol("leaf".into());
        for _ in 0..=(MAX_GROUND_FACT_DEPTH + 1) {
            deep = Expr::List(vec![deep].into());
        }
        assert!(ground_fact_to_atom(&deep).is_none());
    }

    #[test]
    fn plan_install_steps_flushes_and_packs_contiguous_runs() {
        let ops = vec![
            (parse_expr("(a 1)"), SpaceAssertOp::Put),
            (parse_expr("(a 2)"), SpaceAssertOp::Put),
            (parse_expr("(v $x)"), SpaceAssertOp::Put),
            (parse_expr("(= (dyn 1) 10)"), SpaceAssertOp::Add),
            (parse_expr("(a 3)"), SpaceAssertOp::Put),
        ];
        let defs = HashMap::new();
        let mut lowerer = Lowerer::new(&defs);
        let (steps, stats) =
            plan_install_steps(ops.iter().map(|(e, op)| (e, *op)), &mut lowerer, true).unwrap();

        assert_eq!(steps.len(), 3);
        assert!(matches!(&steps[0], InstallStep::DirectBatch(b) if b.len() == 2));
        assert!(matches!(&steps[1], InstallStep::Fallback(goals) if goals.len() == 2));
        assert!(matches!(&steps[2], InstallStep::DirectBatch(b) if b.len() == 1));
        assert_eq!(
            stats,
            BootstrapStats {
                direct_facts: 3,
                direct_batches: 2,
                fallback_units: 2,
                fallback_chunks: 1,
                prolog_goals_compiled: 2,
            }
        );
    }

    fn test_pred_ctx(wam: &mut Wam) -> FreshPredContext<'_> {
        FreshPredContext {
            defs: &wam.defs,
            dynamic: &wam.dynamic,
            imported: &wam.imported_prolog_funcs,
            translator_rules: &wam.translator_rules,
            machine: &mut wam.machine,
            query: &mut wam.query,
            next_name_id: 0,
            used: HashSet::new(),
        }
    }

    #[test]
    fn execute_plan_partial_write_error_leaves_prefix_without_retry_and_skips_later_steps() {
        let mut wam = Wam::new();
        let closure = Atom::Closure(Box::new(ClosureData {
            params: vec![Expr::Symbol("$x".into())],
            body: Expr::Symbol("$x".into()),
            env: Env::new(),
        }));
        let steps = vec![
            InstallStep::DirectBatch(vec![
                Atom::expr(vec![Atom::sym("ok"), Atom::Num(Numeric::Int(1.into()))]),
                Atom::expr(vec![Atom::sym("ok"), Atom::Num(Numeric::Int(2.into()))]),
                closure,
                Atom::expr(vec![Atom::sym("ok"), Atom::Num(Numeric::Int(3.into()))]),
            ]),
            InstallStep::DirectBatch(vec![Atom::expr(vec![
                Atom::sym("after"),
                Atom::Num(Numeric::Int(4.into())),
            ])]),
            InstallStep::Fallback(vec![Term::Compound(
                "space_put_".into(),
                vec![
                    Term::Atom("&self".into()),
                    Term::List(vec![Term::Atom("fallback".into()), Term::Integer(5.into())]),
                ],
            )]),
        ];

        let err = {
            let spaces = wam.spaces.clone();
            let mut ctx = FreshPredContext {
                defs: &wam.defs,
                dynamic: &wam.dynamic,
                imported: &wam.imported_prolog_funcs,
                translator_rules: &wam.translator_rules,
                machine: &mut wam.machine,
                query: &mut wam.query,
                next_name_id: 0,
                used: HashSet::new(),
            };
            execute_plan(steps, &spaces, &mut ctx)
        }
        .expect_err("mid-batch closure must fail");
        assert!(err.0.contains("Closure"), "unexpected error: {}", err.0);

        let stored = wam.spaces.get_atoms("&self");
        assert_eq!(stored.len(), 2, "only prefix 0..2 should be written");
        let matched = wam
            .eval(&parse_expr("(match &self (ok $x) $x)"))
            .expect("eval match succeeds");
        assert_eq!(matched.len(), 2);
        assert!(
            wam.eval(&parse_expr("(match &self (after $x) $x)"))
                .unwrap()
                .is_empty()
        );
        assert!(
            wam.eval(&parse_expr("(match &self (fallback $x) $x)"))
                .unwrap()
                .is_empty()
        );
    }

    #[test]
    fn execute_plan_mid_fallback_exception_and_failure_stop_later_direct_batches() {
        // 1. Mid-load Prolog $space_error exception
        let mut wam_err = Wam::new();
        let err_steps = vec![
            InstallStep::DirectBatch(vec![Atom::expr(vec![
                Atom::sym("before"),
                Atom::Num(Numeric::Int(1.into())),
            ])]),
            InstallStep::Fallback(vec![Term::Compound(
                "throw".into(),
                vec![Term::Compound(
                    "$space_error".into(),
                    vec![Term::Atom("mid-load boom".into())],
                )],
            )]),
            InstallStep::DirectBatch(vec![Atom::expr(vec![
                Atom::sym("after"),
                Atom::Num(Numeric::Int(2.into())),
            ])]),
        ];
        let err = {
            let spaces = wam_err.spaces.clone();
            let mut ctx = test_pred_ctx(&mut wam_err);
            execute_plan(err_steps, &spaces, &mut ctx)
        }
        .expect_err("fallback exception propagates");
        assert_eq!(err.0, "mid-load boom");
        // Verify `&self` directly: `before` was written, `after` was never installed.
        // Note: pinned WAM-Core 82d2901 leaves `machine_st.ball.stub` set after an uncaught Prolog
        // exception in `run_query`, so subsequent `eval()` calls on the same `Machine` see that
        // stale exception; inspecting `spaces` directly avoids conflating WAM-Core's `ball` bug.
        assert_eq!(
            wam_err.spaces.get_atoms("&self"),
            vec![Atom::expr(vec![
                Atom::sym("before"),
                Atom::Num(Numeric::Int(1.into())),
            ])]
        );

        // 2. Mid-load clean LeafAnswer::False stops later DirectBatch with Ok(())
        let mut wam_fail = Wam::new();
        let fail_steps = vec![
            InstallStep::DirectBatch(vec![Atom::expr(vec![
                Atom::sym("before"),
                Atom::Num(Numeric::Int(1.into())),
            ])]),
            InstallStep::Fallback(vec![Term::Atom("fail".into())]),
            InstallStep::DirectBatch(vec![Atom::expr(vec![
                Atom::sym("after"),
                Atom::Num(Numeric::Int(2.into())),
            ])]),
        ];
        {
            let spaces = wam_fail.spaces.clone();
            let mut ctx = test_pred_ctx(&mut wam_fail);
            execute_plan(fail_steps, &spaces, &mut ctx)
        }
        .expect("clean fail preserves Ok(()) like single conjunction");
        assert_eq!(wam_fail.spaces.get_atoms("&self").len(), 1);
        assert!(
            wam_fail
                .eval(&parse_expr("(match &self (after $x) $x)"))
                .unwrap()
                .is_empty()
        );
    }

    fn conjunction_len(mut t: &Term) -> usize {
        let mut count = 0;
        while let Term::Compound(op, args) = t
            && op == ","
            && args.len() == 2
        {
            count += 1;
            t = &args[1];
        }
        count + 1
    }

    #[test]
    fn compile_bounded_chunk_clauses_bounds_all_conjunctions_including_multilevel() {
        for total in [1usize, 512, 513, 2_000, 20_000] {
            let mut goals = Vec::with_capacity(total);
            let mut vars = Vec::with_capacity(total.saturating_sub(1));
            for i in 0..total.saturating_sub(1) {
                let v = format!("T{i}");
                goals.push(Term::Compound(
                    "number_codes".into(),
                    vec![
                        Term::Var(v.clone()),
                        Term::List(vec![Term::Integer(49.into())]),
                    ],
                ));
                vars.push(Term::Var(v));
            }
            goals.push(Term::Compound(
                "space_put_".into(),
                vec![Term::Atom("&self".into()), Term::List(vars)],
            ));

            let mut idx = 0usize;
            let mut alloc = || {
                let s = format!("$test_h_{idx}");
                idx += 1;
                Ok(s)
            };
            let clauses = compile_bounded_chunk_clauses(
                "$test_chunk",
                goals,
                FALLBACK_CHUNK_GOALS,
                &mut alloc,
            )
            .expect("bounded helper compilation succeeds");
            for clause in &clauses {
                let Term::Compound(op, args) = clause else {
                    panic!("expected rule clause");
                };
                assert_eq!(op, ":-");
                assert_eq!(args.len(), 2);
                if let Term::Compound(_, head_args) = &args[0] {
                    assert!(head_args.len() <= 1, "helper arity must stay <= 1");
                }
                let body_goals = conjunction_len(&args[1]);
                assert!(
                    body_goals <= FALLBACK_CHUNK_GOALS,
                    "conjunction length {body_goals} exceeded bound {FALLBACK_CHUNK_GOALS} for total={total}"
                );
            }
        }

        // Multi-level tree factoring (max_goals = 4 over 70 goals sharing X and "_").
        let mut deep_goals = Vec::with_capacity(70);
        for i in 0..70 {
            deep_goals.push(Term::Compound(
                "g".into(),
                vec![
                    Term::Integer(i.into()),
                    Term::Var("X".into()),
                    Term::Var("_".into()),
                ],
            ));
        }
        let mut idx = 0usize;
        let mut alloc = || {
            let s = format!("$tree_h_{idx}");
            idx += 1;
            Ok(s)
        };
        let tree_clauses = compile_bounded_chunk_clauses("$tree_root", deep_goals, 4, &mut alloc)
            .expect("multi-level tree factoring succeeds");
        assert!(tree_clauses.len() > 18, "expected multi-level helpers");
        for clause in &tree_clauses {
            let Term::Compound(_, args) = clause else {
                panic!("expected rule clause");
            };
            assert!(conjunction_len(&args[1]) <= 4);
        }

        // High-fanout unfactorable goals (> max_goals each referencing > MAX_HELPER_SHARED_VARS)
        // must fail cleanly rather than looping or overflowing.
        let mut shared_vars = Vec::with_capacity(MAX_HELPER_SHARED_VARS + 1);
        for i in 0..=MAX_HELPER_SHARED_VARS {
            shared_vars.push(Term::Var(format!("S{i}")));
        }
        let high_fanout_goals: Vec<Term> = (0..5)
            .map(|i| {
                let mut args = vec![Term::Integer(i.into())];
                args.extend(shared_vars.iter().cloned());
                Term::Compound("hf".into(), args)
            })
            .collect();
        let mut hf_idx = 0usize;
        let mut hf_alloc = || {
            let s = format!("$hf_h_{hf_idx}");
            hf_idx += 1;
            Ok(s)
        };
        let err = compile_bounded_chunk_clauses("$hf_root", high_fanout_goals, 4, &mut hf_alloc)
            .expect_err("unfactorable high-fanout goals must fail cleanly");
        assert!(err.0.contains("bounded helper goals"), "{err}");
    }

    #[test]
    fn plan_install_steps_packs_contiguous_fallback_units_into_single_query_step() {
        let mut big = String::from("(big");
        for i in 0..600 {
            big.push_str(&format!(" 18446744073709551{i:03}"));
        }
        big.push(')');

        let ops = vec![
            (parse_expr("(a $x)"), SpaceAssertOp::Put),
            (parse_expr(&big), SpaceAssertOp::Put),
            (parse_expr("(b $y)"), SpaceAssertOp::Put),
        ];
        let defs = HashMap::new();
        let mut lowerer = Lowerer::new(&defs);
        let (steps, stats) =
            plan_install_steps(ops.iter().map(|(e, op)| (e, *op)), &mut lowerer, true).unwrap();

        assert_eq!(steps.len(), 1);
        let InstallStep::Fallback(goals) = &steps[0] else {
            panic!("expected fallback step");
        };
        assert_eq!(goals.len(), 603);
        assert_eq!(stats.fallback_chunks, 1);
        assert_eq!(stats.fallback_units, 3);
    }

    #[test]
    fn execute_plan_backtracking_across_512_boundary_matches_unchunked_including_underscore() {
        // Build > 512 goals inside one Fallback step so compile_bounded_chunk_clauses factors
        // across helper boundaries, and verify:
        // 1) Multi-answer backtracking in helper 0 re-runs helper 1's rule write twice;
        // 2) Named `Term::Var("_")` sharing across helpers matches unchunked Prolog behavior.
        let mut wam = Wam::new();
        wam.load("(= (after-rule 0) 0)\n!(remove-atom &self (= (after-rule 99) 99))")
            .unwrap();

        let mut goals = Vec::with_capacity(515);
        goals.push(Term::Compound(
            ";".into(),
            vec![
                Term::Compound(
                    "=".into(),
                    vec![Term::Var("X".into()), Term::Atom("a".into())],
                ),
                Term::Compound(
                    "=".into(),
                    vec![Term::Var("X".into()), Term::Atom("b".into())],
                ),
            ],
        ));
        goals.push(Term::Compound(
            "space_put_".into(),
            vec![
                Term::Atom("&self".into()),
                Term::List(vec![Term::Atom("multi".into()), Term::Var("X".into())]),
            ],
        ));
        for i in 0..512 {
            goals.push(Term::Compound(
                "space_put_".into(),
                vec![
                    Term::Atom("&self".into()),
                    Term::List(vec![Term::Atom("pad".into()), Term::Integer(i.into())]),
                ],
            ));
        }
        goals.push(Term::Compound(
            "space_add_".into(),
            vec![
                Term::Atom("&self".into()),
                Term::List(vec![
                    Term::Atom("=".into()),
                    Term::List(vec![
                        Term::Atom("after-rule".into()),
                        Term::Integer(1.into()),
                    ]),
                    Term::Integer(42.into()),
                ]),
                Term::Var("_".into()),
            ],
        ));

        {
            let spaces = wam.spaces.clone();
            let mut ctx = test_pred_ctx(&mut wam);
            execute_plan(
                vec![
                    InstallStep::Fallback(goals),
                    InstallStep::DirectBatch(vec![Atom::expr(vec![
                        Atom::sym("direct-after"),
                        Atom::Num(Numeric::Int(2.into())),
                    ])]),
                ],
                &spaces,
                &mut ctx,
            )
        }
        .unwrap();

        let rule_ans: Vec<String> = wam
            .eval(&parse_expr("(after-rule 1)"))
            .unwrap()
            .iter()
            .map(super::super::show)
            .collect();
        assert_eq!(
            rule_ans,
            vec!["42", "42"],
            "backtracking across helper boundaries must repeat downstream write identically to unchunked"
        );
        assert_eq!(wam.spaces.get_atoms("&self").len(), 517);

        // Verify `Term::Var("_")` is shared across > 512 goals (binding `_ = v1` then `_ = v2` fails).
        let mut underscore_wam = Wam::new();
        let mut u_goals = Vec::with_capacity(514);
        u_goals.push(Term::Compound(
            "=".into(),
            vec![Term::Var("_".into()), Term::Atom("v1".into())],
        ));
        for i in 0..512 {
            u_goals.push(Term::Compound(
                "space_put_".into(),
                vec![
                    Term::Atom("&self".into()),
                    Term::List(vec![Term::Atom("u".into()), Term::Integer(i.into())]),
                ],
            ));
        }
        u_goals.push(Term::Compound(
            "=".into(),
            vec![Term::Var("_".into()), Term::Atom("v2".into())],
        ));
        u_goals.push(Term::Compound(
            "space_put_".into(),
            vec![
                Term::Atom("&self".into()),
                Term::List(vec![Term::Atom("should-not-run".into())]),
            ],
        ));
        {
            let spaces = underscore_wam.spaces.clone();
            let mut ctx = test_pred_ctx(&mut underscore_wam);
            execute_plan(vec![InstallStep::Fallback(u_goals)], &spaces, &mut ctx)
        }
        .unwrap();
        assert!(
            underscore_wam
                .eval(&parse_expr("(match &self (should-not-run) ok)"))
                .unwrap()
                .is_empty(),
            "shared `_` across helpers must fail `v1 = v2` just like unchunked"
        );
    }

    #[test]
    fn single_query_20k_space_put_bounded_helpers_succeeds() {
        let mut wam = Wam::new();
        let mut goals = Vec::with_capacity(20_000);
        for i in 1..=20_000i64 {
            goals.push(Term::Compound(
                "space_put_".into(),
                vec![
                    Term::Atom("&self".into()),
                    Term::List(vec![Term::Atom("jn".into()), Term::Integer(i.into())]),
                ],
            ));
        }
        {
            let spaces = wam.spaces.clone();
            let mut ctx = test_pred_ctx(&mut wam);
            execute_plan(vec![InstallStep::Fallback(goals)], &spaces, &mut ctx)
        }
        .expect("20k single-query bounded helpers must succeed");
        assert_eq!(wam.self_space_atoms().len(), 20_000);
    }
}
