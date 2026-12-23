#![cfg(feature = "wam")]

use std::collections::BTreeSet;
use std::fmt::Write as _;

use mork_metta::atom::Atom;
use mork_metta::parser::{Expr, TopForm, parse_forms};
use mork_metta::wam::{Wam, run_source, show};

fn parse_runnable(src: &str) -> Expr {
    let forms = parse_forms(src).expect("valid runnable MeTTa form");
    let TopForm::Runnable(expr) = &forms[0] else {
        panic!("expected runnable form in {src:?}");
    };
    expr.clone()
}

fn sorted_sexprs(atoms: &[Atom]) -> Vec<String> {
    let mut s: Vec<String> = atoms.iter().map(Atom::to_sexpr_string).collect();
    s.sort();
    s
}

#[test]
fn lowering_equivalence_against_real_prior_path_across_edge_cases() {
    // Every form here goes through real `Wam::load` on BOTH:
    // - `prior`: `Wam::new().with_direct_ground_facts(false)` (Lowerer::fact -> space_put_ -> MorkHooks::add)
    // - `direct`: `Wam::new()` (direct ground-fact batch install + fallback)
    let long63 = "a".repeat(63);
    let long64 = "b".repeat(64);
    let mut deep_ok = String::from("leaf");
    for _ in 0..8 {
        deep_ok = format!("({deep_ok})");
    }

    let src = format!(
        "\
        (plain foo bar 1 -42 0)\n\
        (bools true false True False)\n\
        (empty-list ())\n\
        (bracket-sym [])\n\
        (nested-bracket (wrap []))\n\
        (one-char-list (a b c))\n\
        (one-char-mixed (a true b 1))\n\
        (single-char (x))\n\
        (dot-and-cons-sym . [|])\n\
        (cons-top (cons a ()))\n\
        (cons-nested (wrap (cons a ())))\n\
        (cons-improper (cons a b))\n\
        (bounds {} {})\n\
        (big-pos 18446744073709551616)\n\
        (big-neg -18446744073709551616)\n\
        (dec-1 1.5)\n\
        (dec-trailing 1.50)\n\
        (dec-sci 1e-3)\n\
        (str-lit \"hello world\")\n\
        (str-esc \"a\\\"b\\\\c\")\n\
        (var-open $x $y)\n\
        (var-dup $x $x)\n\
        (sym63 {long63})\n\
        (sym64 {long64})\n\
        (num-like 2025_12_12)\n\
        (deep {deep_ok})\n",
        i64::MIN,
        i64::MAX
    );

    let mut prior = Wam::new().with_direct_ground_facts(false);
    prior.load(&src).expect("prior path loads edge cases");

    let mut direct = Wam::new();
    direct.load(&src).expect("direct path loads edge cases");

    let prior_atoms = sorted_sexprs(&prior.self_space_atoms());
    let direct_atoms = sorted_sexprs(&direct.self_space_atoms());
    assert_eq!(
        direct_atoms, prior_atoms,
        "direct MORK install must match real prior path atom-for-atom"
    );

    // Also verify `!(get-atoms &self)` and targeted `!(match &self ...)` queries match identically.
    let mut prior_get = prior
        .eval(&parse_runnable("!(get-atoms &self)"))
        .unwrap()
        .iter()
        .map(show)
        .collect::<Vec<_>>();
    let mut direct_get = direct
        .eval(&parse_runnable("!(get-atoms &self)"))
        .unwrap()
        .iter()
        .map(show)
        .collect::<Vec<_>>();
    prior_get.sort();
    direct_get.sort();
    assert_eq!(direct_get, prior_get);

    let stats = direct.bootstrap_stats();
    assert!(stats.direct_facts > 0, "expected direct facts");
    assert!(stats.fallback_units > 0, "expected fallback facts");
    assert_eq!(
        prior.bootstrap_stats().direct_facts,
        0,
        "prior control must use 0 direct facts"
    );
}

#[test]
fn mixed_definitions_specializations_wants_eqs_dyn_and_imports_match_prior_path() {
    let uniq = std::process::id();
    let dir = std::env::temp_dir().join(format!("mork_t17_import_{uniq}"));
    std::fs::create_dir_all(&dir).unwrap();
    let imported_path = dir.join("facts_part.metta");
    std::fs::write(&imported_path, "(imp-fact 1)\n(imp-fact 2)\n(imp-var $x)\n").unwrap();

    let src = format!(
        "\
        !(import! &self \"{}\")\n\
        (: lookup (-> Atom Atom))\n\
        (= (lookup $k) (match &self (kv $k $v) $v))\n\
        (= (dyn 1) 10)\n\
        (kv alpha 100)\n\
        (kv beta 200)\n\
        (kv gamma 1.5)\n\
        (kv delta (cons x ()))\n\
        (kv epsilon $v)\n\
        (kv zeta 300)\n\
        !(match &self (= (lookup $a) $b) (matched $a))\n\
        !(let $_ (add-atom &self (= (dyn 2) 20)) (dyn 1))\n",
        imported_path.display()
    );

    let queries = [
        "!(lookup alpha)",
        "!(lookup beta)",
        "!(lookup gamma)",
        "!(lookup delta)",
        "!(lookup zeta)",
        "!(match &self (imp-fact $x) $x)",
        "!(match &self (: lookup_Spec_[alpha] (-> Atom Atom)) ok)",
        "!(match &self (= (lookup $a) $b) (matched $a))",
        "!(let $_ (add-atom &self (= (dyn 2) 20)) (dyn 1))",
        "!(dyn 2)",
        "!(let $_ (remove-atom &self (= (dyn 1) 10)) (collapse (dyn $x)))",
    ];

    let mut prior = Wam::new().with_direct_ground_facts(false);
    prior.load(&src).unwrap();

    let mut direct = Wam::new();
    direct.load(&src).unwrap();

    let imported_query = parse_runnable("!(match &self (imp-fact $x) $x)");
    assert!(prior.eval(&imported_query).unwrap().is_empty());
    assert!(direct.eval(&imported_query).unwrap().is_empty());

    let import = parse_runnable(&format!("!(import! &self \"{}\")", imported_path.display()));
    assert!(prior.eval(&import).unwrap().is_empty());
    assert!(direct.eval(&import).unwrap().is_empty());
    let _ = std::fs::remove_dir_all(&dir);

    assert_eq!(
        sorted_sexprs(&direct.self_space_atoms()),
        sorted_sexprs(&prior.self_space_atoms())
    );

    for q in queries {
        let expr = parse_runnable(q);
        let mut p_res: Vec<String> = prior.eval(&expr).unwrap().iter().map(show).collect();
        let mut d_res: Vec<String> = direct.eval(&expr).unwrap().iter().map(show).collect();
        p_res.sort();
        d_res.sort();
        assert_eq!(d_res, p_res, "query mismatch for {q}");
    }

    // Verify direct batches flushed before ineligible items:
    // - main: (: lookup ..), (kv alpha 100), (kv beta 200) -> direct batch;
    //   gamma/delta/epsilon -> fallback; (kv zeta 300) -> another batch;
    // - imported: (imp-fact 1), (imp-fact 2) -> direct batch; (imp-var $x) -> fallback.
    //   spec (: lookup_Spec_[..]) -> direct batch 4 (if before wants_eqs) or combined;
    //   (= (lookup $k) ..) (wants_eqs) + (= (dyn 1) 10) (dyn_defs) -> fallback
    let stats = direct.bootstrap_stats();
    assert!(
        stats.direct_batches >= 3,
        "expected flushed batches: {stats:?}"
    );
    assert_eq!(
        stats.fallback_units, 6,
        "expected 6 fallback units: {stats:?}"
    );
}

#[test]
fn batch_counts_0_1_511_512_513_10k_20k_and_duplicates_match_prior_path() {
    for count in [0usize, 1, 511, 512, 513, 10_000, 20_000] {
        let mut src = String::with_capacity(count * 14 + 64);
        for i in 1..=count {
            let _ = writeln!(src, "(row {i} {})", i % 10);
        }
        if count > 0 {
            src.push_str("(row 1 1)\n");
            src.push_str("(row 1 1)\n");
        }

        let mut direct = Wam::new();
        direct
            .load(&src)
            .unwrap_or_else(|e| panic!("direct load failed for {count}: {e}"));

        let stats = direct.bootstrap_stats();
        let expected_total = if count > 0 { count + 2 } else { 0 };
        assert_eq!(stats.direct_facts, expected_total, "count={count}");
        assert_eq!(stats.prolog_goals_compiled, 0, "count={count}");
        assert_eq!(stats.fallback_chunks, 0, "count={count}");
        assert_eq!(
            direct.self_space_atoms().len(),
            count,
            "dedup count={count}"
        );

        // Compare against real prior path on boundary sizes and 20k.
        if count <= 513 || count == 20_000 {
            let mut prior = Wam::new().with_direct_ground_facts(false);
            prior
                .load(&src)
                .unwrap_or_else(|e| panic!("prior load failed for {count}: {e}"));
            assert_eq!(
                prior.self_space_atoms().len(),
                count,
                "prior dedup count={count}"
            );
            if count > 0 {
                let q1 = parse_runnable("!(match &self (row 1 $v) $v)");
                assert_eq!(
                    direct
                        .eval(&q1)
                        .unwrap()
                        .iter()
                        .map(show)
                        .collect::<Vec<_>>(),
                    prior
                        .eval(&q1)
                        .unwrap()
                        .iter()
                        .map(show)
                        .collect::<Vec<_>>()
                );
            }
            if count >= 513 {
                for k in [511, 512, 513] {
                    let qk = parse_runnable(&format!("!(match &self (row {k} $v) $v)"));
                    assert_eq!(
                        direct
                            .eval(&qk)
                            .unwrap()
                            .iter()
                            .map(show)
                            .collect::<Vec<_>>(),
                        prior
                            .eval(&qk)
                            .unwrap()
                            .iter()
                            .map(show)
                            .collect::<Vec<_>>()
                    );
                }
            }
        }
    }
}

#[test]
fn long_probe_20k_join_none_and_broad_match_match_prior_path_and_oracle() {
    // 1. join_none_20000
    let mut jn_src = String::with_capacity(20_000 * 12 + 64);
    for i in 1..=20_000 {
        let _ = writeln!(jn_src, "(jn {i})");
    }
    jn_src.push_str("(jrnone nomatch)\n");

    let mut jn_direct = Wam::new();
    jn_direct.load(&jn_src).unwrap();
    assert_eq!(jn_direct.bootstrap_stats().prolog_goals_compiled, 0);
    let jn_q = parse_runnable("!(collapse (match &self (jn $x) (match &self (jrnone $x) $x)))");
    assert_eq!(
        jn_direct
            .eval(&jn_q)
            .unwrap()
            .iter()
            .map(show)
            .collect::<Vec<_>>(),
        vec!["()"]
    );

    // 2. broad_match_20000
    let mut bm_src = String::with_capacity(20_000 * 14 + 64);
    for i in 1..=20_000 {
        let _ = writeln!(bm_src, "(bm {i} {})", i % 10);
    }
    let mut bm_direct = Wam::new();
    bm_direct.load(&bm_src).unwrap();
    assert_eq!(bm_direct.bootstrap_stats().prolog_goals_compiled, 0);

    let mut bm_prior = Wam::new().with_direct_ground_facts(false);
    bm_prior.load(&bm_src).unwrap();

    let mult10_q = parse_runnable("!(match &self (bm $i 0) $i)");
    let direct_set: BTreeSet<String> = bm_direct
        .eval(&mult10_q)
        .unwrap()
        .iter()
        .map(show)
        .collect();
    let prior_set: BTreeSet<String> = bm_prior.eval(&mult10_q).unwrap().iter().map(show).collect();
    assert_eq!(direct_set.len(), 2_000);
    assert_eq!(direct_set, prior_set);
    assert!(direct_set.contains("10"));
    assert!(direct_set.contains("20000"));

    // 3. Just below the old ~19,380 cliff (N = 19,300) matches prior path and oracle.
    let mut sub_jn_src = String::with_capacity(19_300 * 12 + 64);
    let mut sub_bm_src = String::with_capacity(19_300 * 14 + 64);
    for i in 1..=19_300 {
        let _ = writeln!(sub_jn_src, "(jn {i})");
        let _ = writeln!(sub_bm_src, "(bm {i} {})", i % 10);
    }
    sub_jn_src.push_str("(jrnone nomatch)\n");

    let mut sub_jn_direct = Wam::new();
    sub_jn_direct.load(&sub_jn_src).unwrap();
    assert_eq!(sub_jn_direct.bootstrap_stats().prolog_goals_compiled, 0);
    assert_eq!(
        sub_jn_direct
            .eval(&jn_q)
            .unwrap()
            .iter()
            .map(show)
            .collect::<Vec<_>>(),
        vec!["()"]
    );

    let mut sub_bm_direct = Wam::new();
    sub_bm_direct.load(&sub_bm_src).unwrap();
    let mut sub_bm_prior = Wam::new().with_direct_ground_facts(false);
    sub_bm_prior.load(&sub_bm_src).unwrap();
    let sub_direct_set: BTreeSet<String> = sub_bm_direct
        .eval(&mult10_q)
        .unwrap()
        .iter()
        .map(show)
        .collect();
    let sub_prior_set: BTreeSet<String> = sub_bm_prior
        .eval(&mult10_q)
        .unwrap()
        .iter()
        .map(show)
        .collect();
    assert_eq!(sub_direct_set.len(), 1_930);
    assert_eq!(sub_direct_set, sub_prior_set);
}

#[test]
fn nested_choices_across_batches_and_rule_compile_error_leave_no_leaks() {
    let mut src = String::new();
    src.push_str("(: pick (-> Number Number))\n");
    src.push_str(
        "(= (pick $k) (superpose ((match &self (item $k $v) $v) (match &self (extra $k $v) $v))))\n",
    );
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

    let mut prior = Wam::new().with_direct_ground_facts(false);
    prior.load(&src).expect("prior nested choice load succeeds");
    let mut direct = Wam::new();
    direct
        .load(&src)
        .expect("direct nested choice load succeeds");

    for q in [
        "!(collapse (pick 512))",
        "!(collapse (pick 513))",
        "!(match &self (var-fact hello $y) $y)",
        "!(match &self (cons-fact $c) $c)",
        "!(match &self (long-sym $s) $s)",
    ] {
        let expr = parse_runnable(q);
        let p_res: Vec<String> = prior.eval(&expr).unwrap().iter().map(show).collect();
        let d_res: Vec<String> = direct.eval(&expr).unwrap().iter().map(show).collect();
        assert_eq!(d_res, p_res, "prior vs direct mismatch for {q}");
    }

    let lines = run_source(&src).expect("nested choice across batches succeeds");
    assert_eq!(lines[0], "[(1024 1.5)]");
    assert_eq!(lines[1], "[(18446744073709551616 true)]");
    assert_eq!(lines[2], "[hello]");
    assert_eq!(lines[3], "[(cons a ())]");
    // MORK symbol tokenizer truncates >63-byte symbols (Tag::SymbolSize 1..=63). The direct
    // install and established Prolog/MORK-hook fallback both store the same truncated symbol,
    // so we assert semantic parity with the fallback (not with SpaceStore-style full bytes).
    assert_eq!(lines[4], format!("[{}]", "z".repeat(63)));

    // Rule compile failure alongside eligible ground facts must leave `&self` empty, matching prior path.
    let bad_src = "(ok 1)\n(ok 2)\n(= (bad $x) (let* ((1)) $x))\n";
    let mut prior_bad = Wam::new().with_direct_ground_facts(false);
    let prior_err = prior_bad.load(bad_src).unwrap_err();
    assert!(
        prior_err.0.contains("let* binding must be a pair"),
        "{}",
        prior_err.0
    );
    assert!(prior_bad.self_space_atoms().is_empty());

    let mut direct_bad = Wam::new();
    let direct_err = direct_bad.load(bad_src).unwrap_err();
    assert!(
        direct_err.0.contains("let* binding must be a pair"),
        "{}",
        direct_err.0
    );
    assert!(
        direct_bad.self_space_atoms().is_empty(),
        "rule compile error must not leak direct ground facts into &self"
    );
}

#[test]
fn oversized_single_group_splits_safely_and_matches_prior_path() {
    for count in [600usize, 2_000] {
        let mut big = String::from("(huge");
        for i in 0..count {
            let _ = write!(big, " 1844674407370955{:04}", i);
        }
        big.push(')');
        let src = format!("(before 1)\n{big}\n(after 2)\n");

        let mut prior = Wam::new().with_direct_ground_facts(false);
        prior
            .load(&src)
            .unwrap_or_else(|e| panic!("prior load failed for {count}: {e}"));

        let mut direct = Wam::new();
        direct
            .load(&src)
            .unwrap_or_else(|e| panic!("direct load failed for {count}: {e}"));

        assert_eq!(
            sorted_sexprs(&direct.self_space_atoms()),
            sorted_sexprs(&prior.self_space_atoms()),
            "atom mismatch for count={count}"
        );
        let len_q =
            parse_runnable("!(match &self $x (if (== (car-atom $x) huge) (size-atom $x) (Empty)))");
        assert_eq!(
            direct
                .eval(&len_q)
                .unwrap()
                .iter()
                .map(show)
                .collect::<Vec<_>>(),
            vec![(count + 1).to_string()]
        );
        let stats = direct.bootstrap_stats();
        assert_eq!(stats.direct_facts, 2);
        assert_eq!(stats.fallback_units, 1);
    }

    // Binary-tree big-int fact (4,096 leaves): no unbounded conjunction; hits wam-core's
    // per-clause register/arity limit cleanly on both direct and prior paths.
    fn build_big_tree(depth: usize, next_id: &mut usize, out: &mut String) {
        if depth == 0 {
            let id = *next_id;
            *next_id += 1;
            let _ = write!(out, "1844674407370955{:04}", id);
        } else {
            out.push('(');
            build_big_tree(depth - 1, next_id, out);
            out.push(' ');
            build_big_tree(depth - 1, next_id, out);
            out.push(')');
        }
    }
    let mut tree_fact = String::from("(tree ");
    let mut next_id = 0usize;
    build_big_tree(12, &mut next_id, &mut tree_fact);
    tree_fact.push(')');
    let tree_src = format!("(before 1)\n{tree_fact}\n(after 2)\n");

    let mut prior_tree = Wam::new().with_direct_ground_facts(false);
    let prior_err = prior_tree.load(&tree_src).unwrap_err();
    assert!(prior_err.0.contains("ExceededMaxArity"), "{prior_err}");

    let mut direct_tree = Wam::new();
    let direct_err = direct_tree.load(&tree_src).unwrap_err();
    assert!(direct_err.0.contains("ExceededMaxArity"), "{direct_err}");

    // Oversized arity (> 16,383) and oversized nesting depth (> 1,024) fail cleanly on both paths.
    let mut over_arity = String::from("(wide");
    for i in 0..16_400 {
        let _ = write!(over_arity, " {i}");
    }
    over_arity.push(')');
    assert!(
        Wam::new()
            .with_direct_ground_facts(false)
            .load(&over_arity)
            .unwrap_err()
            .0
            .contains("exceeds MORK limit")
    );
    assert!(
        Wam::new()
            .load(&over_arity)
            .unwrap_err()
            .0
            .contains("exceeds MORK limit")
    );

    let deep_src = format!("{}leaf{}", "(".repeat(1_100), ")".repeat(1_100));
    assert!(
        Wam::new()
            .with_direct_ground_facts(false)
            .load(&deep_src)
            .unwrap_err()
            .0
            .contains("exceeds limit")
    );
    assert!(
        Wam::new()
            .load(&deep_src)
            .unwrap_err()
            .0
            .contains("exceeds limit")
    );
}

fn assert_matches_unmodified_baseline_cli(label: &str, src: &str) {
    let baseline_bin = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../phase-instrumentation/target-plain-host/release/mork-metta");
    if !baseline_bin.exists() {
        return;
    }
    let uniq = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let path = std::env::temp_dir().join(format!("mork_baseline_{label}_{uniq}.metta"));
    std::fs::write(&path, src).unwrap();
    let output = std::process::Command::new(&baseline_bin)
        .arg("--wam")
        .arg(&path)
        .output()
        .expect("run unmodified eec065f baseline binary");
    let _ = std::fs::remove_file(&path);

    let direct_res = run_source(src);
    match direct_res {
        Ok(lines) => {
            assert!(
                output.status.success(),
                "{label}: direct succeeded ({lines:?}) while baseline failed: {}",
                String::from_utf8_lossy(&output.stderr)
            );
            let stdout_str = String::from_utf8_lossy(&output.stdout);
            let base_lines: Vec<String> = stdout_str
                .lines()
                .filter(|line| !line.starts_with("% Warning:"))
                .map(str::to_owned)
                .collect();
            assert_eq!(lines, base_lines, "{label}: stdout mismatch vs unmodified baseline");
        }
        Err(err) => {
            assert!(
                !output.status.success(),
                "{label}: direct failed ({err}) while baseline succeeded: {}",
                String::from_utf8_lossy(&output.stdout)
            );
        }
    }
}

#[test]
fn bootstrap_predicate_overrides_match_prior_and_unmodified_baseline() {
    // 1. User rule shadowing `space_put_/2` disables direct bypass and preserves failure/atoms.
    let src_put_fail = "\
        (= (space_put_ $s) (nope))\n\
        (fact 1)\n\
        (var-fact $x)\n\
        !(get-atoms &self)\n";
    let mut prior_put = Wam::new().with_direct_ground_facts(false);
    prior_put.load(src_put_fail).unwrap();
    let mut direct_put = Wam::new();
    direct_put.load(src_put_fail).unwrap();
    assert_eq!(direct_put.bootstrap_stats().direct_facts, 0);
    assert_eq!(
        sorted_sexprs(&direct_put.self_space_atoms()),
        sorted_sexprs(&prior_put.self_space_atoms())
    );
    assert!(direct_put.self_space_atoms().is_empty());
    assert_matches_unmodified_baseline_cli("space_put_fail", src_put_fail);

    // 1b. Boundary: 20k ground facts with `space_put_/2` overridden must not stack-overflow.
    let mut src_put_20k = String::from("(= (space_put_ $s) (nope))\n");
    for i in 1..=20_000 {
        let _ = writeln!(src_put_20k, "(f {i})");
    }
    let mut direct_put_20k = Wam::new();
    direct_put_20k.load(&src_put_20k).unwrap();
    assert_eq!(direct_put_20k.bootstrap_stats().direct_facts, 0);
    assert!(direct_put_20k.self_space_atoms().is_empty());

    // 1c. Exception in `space_put_/2` override propagates identically.
    let src_put_err = "\
        (= (space_put_ $s) (let $_ (callPredicate (throw (put_boom 1))) $s))\n\
        (fact 1)\n";
    let err_prior = Wam::new()
        .with_direct_ground_facts(false)
        .load(src_put_err)
        .unwrap_err();
    let err_direct = Wam::new().load(src_put_err).unwrap_err();
    assert!(err_direct.0.contains("put_boom"), "{}", err_direct.0);
    assert_eq!(err_direct.0, err_prior.0);
    assert_matches_unmodified_baseline_cli("space_put_err", src_put_err);

    // 1d. Dynamic `space_put_/2` via `remove-atom` (with no static `=` rule) and cross-load override.
    let src_put_dyn = "\
        !(remove-atom &self (= (space_put_ 99) 99))\n\
        (fact 1)\n";
    let mut prior_dyn = Wam::new().with_direct_ground_facts(false);
    prior_dyn.load(src_put_dyn).unwrap();
    let mut direct_dyn = Wam::new();
    direct_dyn.load(src_put_dyn).unwrap();
    assert_eq!(direct_dyn.bootstrap_stats().direct_facts, 0);
    assert_eq!(
        sorted_sexprs(&direct_dyn.self_space_atoms()),
        sorted_sexprs(&prior_dyn.self_space_atoms())
    );
    assert_matches_unmodified_baseline_cli("space_put_dyn", src_put_dyn);

    let mut prior_seq = Wam::new().with_direct_ground_facts(false);
    prior_seq.load("(= (space_put_ $s) (nope))").unwrap();
    prior_seq.load("(fact 1)").unwrap();
    let mut direct_seq = Wam::new();
    direct_seq.load("(= (space_put_ $s) (nope))").unwrap();
    direct_seq.load("(fact 1)").unwrap();
    assert_eq!(direct_seq.bootstrap_stats().direct_facts, 0);
    assert_eq!(
        sorted_sexprs(&direct_seq.self_space_atoms()),
        sorted_sexprs(&prior_seq.self_space_atoms())
    );

    // 1e. Imported `.metta` file overriding `space_put_/2`.
    let uniq = std::process::id();
    let dir = std::env::temp_dir().join(format!("mork_t17_override_imp_{uniq}"));
    std::fs::create_dir_all(&dir).unwrap();
    let imp_path = dir.join("put_override.metta");
    std::fs::write(&imp_path, "(= (space_put_ $s) (nope))\n").unwrap();
    let src_imp = format!("!(import! &self \"{}\")\n(fact 1)\n", imp_path.display());
    let mut prior_imp = Wam::new().with_direct_ground_facts(false);
    prior_imp.load(&src_imp).unwrap();
    let mut direct_imp = Wam::new();
    direct_imp.load(&src_imp).unwrap();
    let _ = std::fs::remove_dir_all(&dir);
    assert_eq!(direct_imp.bootstrap_stats().direct_facts, 0);
    assert!(direct_imp.self_space_atoms().is_empty());
    assert_eq!(
        sorted_sexprs(&direct_imp.self_space_atoms()),
        sorted_sexprs(&prior_imp.self_space_atoms())
    );

    // 2. User rule shadowing `number_codes/2`: failing override + 513-boundary backtracking + trailing ground fact.
    let src_num_fail = "\
        (= (number_codes $x) 42)\n\
        (big 18446744073709551616)\n\
        (after 1)\n\
        !(get-atoms &self)\n";
    let mut prior_num = Wam::new().with_direct_ground_facts(false);
    prior_num.load(src_num_fail).unwrap();
    let mut direct_num = Wam::new();
    direct_num.load(src_num_fail).unwrap();
    assert_eq!(direct_num.bootstrap_stats().direct_facts, 0);
    assert!(direct_num.self_space_atoms().is_empty());
    assert_eq!(
        sorted_sexprs(&direct_num.self_space_atoms()),
        sorted_sexprs(&prior_num.self_space_atoms())
    );
    assert_matches_unmodified_baseline_cli("number_codes_fail", src_num_fail);

    let mut src_num_513 = String::from(
        "(= (number_codes $x) (let $_ (superpose (1 2)) (49 56 52 52 54 55 52 52 48 55 51 55 48 57 53 53 49 54 49 54)))\n\
         (= (number_codes $x) (let $_ (assertzPredicate (nc_hit 1)) (45 49 56 52 52 54 55 52 52 48 55 51 55 48 57 53 53 49 54 49 54)))\n\
         (big 18446744073709551616)\n",
    );
    for i in 1..=512 {
        let _ = writeln!(src_num_513, "(pad {i})");
    }
    src_num_513.push_str("(big -18446744073709551616)\n");
    src_num_513.push_str("!(collapse (callPredicate (nc_hit $v)))\n");
    assert_eq!(
        run_source(&src_num_513).unwrap(),
        vec!["[(True True True)]"]
    );
    assert_matches_unmodified_baseline_cli("number_codes_513", &src_num_513);

    // 3. User rule shadowing `space_add_/3` across 513 dyn_defs preserves backtracking across helper boundaries.
    let mut src_add_513 = String::from(
        "(= (space_add_ $s ($eq $head $v))\n\
            (if (== $v 1)\n\
                (let $_ (superpose (x y)) $unbound)\n\
                (if (== $v 2)\n\
                    (let $_ (assertzPredicate (obs 1)) $unbound)\n\
                    $unbound)))\n\
         (= (d-first) 1)\n",
    );
    for i in 1..=511 {
        let _ = writeln!(src_add_513, "(= (d-mid {i}) 3)");
    }
    src_add_513.push_str("(= (d-last) 2)\n");
    src_add_513.push_str("!(remove-atom &self (= (d-first) 99))\n");
    src_add_513.push_str("!(remove-atom &self (= (d-mid 99) 99))\n");
    src_add_513.push_str("!(remove-atom &self (= (d-last) 99))\n");
    src_add_513.push_str("!(collapse (let $_ (callPredicate (obs $x)) $x))\n");
    let add_lines = run_source(&src_add_513).unwrap();
    assert_eq!(add_lines.last().unwrap(), "[(1 1)]");
    assert_matches_unmodified_baseline_cli("space_add_513", &src_add_513);

    // 3b. A space_put_/2 override runs for every fact across the 512-goal boundary.
    let mut src_shared_var = String::from(
        "(= (space_put_ $s) (let $_ (assertzPredicate (hit_a 1)) (first a)))\n\
         (first $x)\n",
    );
    for i in 1..=512 {
        let _ = writeln!(src_shared_var, "(pad {i})");
    }
    src_shared_var.push_str("(last $x)\n");
    src_shared_var.push_str("!(collapse (callPredicate (hit_a $v)))\n");
    let mut prior_shared = Wam::new().with_direct_ground_facts(false);
    prior_shared.load(&src_shared_var).unwrap();
    let mut direct_shared = Wam::new();
    direct_shared.load(&src_shared_var).unwrap();
    let shared_q = parse_runnable("!(collapse (callPredicate (hit_a $v)))");
    assert_eq!(
        direct_shared
            .eval(&shared_q)
            .unwrap()
            .iter()
            .map(show)
            .collect::<Vec<_>>(),
        prior_shared
            .eval(&shared_q)
            .unwrap()
            .iter()
            .map(show)
            .collect::<Vec<_>>()
    );
    assert_matches_unmodified_baseline_cli("shared_var_513", &src_shared_var);
}

#[test]
fn helper_and_query_name_collisions_preserve_user_rules_and_match_baseline() {
    let mut big = String::from("(big");
    for i in 0..600 {
        let _ = write!(big, " 18446744073709551{i:03}");
    }
    big.push(')');

    let src = format!(
        "\
        (= ($q1) hijacked_q1)\n\
        (= ($q1_h_0) hijacked_q1_h0)\n\
        (= ($wam_boot_q1) hijacked_bq1)\n\
        (= ($wam_boot_h2) hijacked_bh2)\n\
        {big}\n\
        !(let $fn (parse \"$q1\") (let $_ (callPredicate ($fn $out)) $out))\n\
        !(let $fn (parse \"$q1_h_0\") (let $_ (callPredicate ($fn $out)) $out))\n\
        !(let $fn (parse \"$wam_boot_q1\") (let $_ (callPredicate ($fn $out)) $out))\n\
        !(let $fn (parse \"$wam_boot_h2\") (let $_ (callPredicate ($fn $out)) $out))\n"
    );

    let mut prior = Wam::new().with_direct_ground_facts(false);
    prior.load(&src).unwrap();
    let mut direct = Wam::new();
    direct.load(&src).unwrap();

    assert_eq!(
        sorted_sexprs(&direct.self_space_atoms()),
        sorted_sexprs(&prior.self_space_atoms())
    );
    assert_eq!(direct.self_space_atoms().len(), 1);

    let lines = run_source(&src).unwrap();
    assert_eq!(
        lines,
        vec![
            "[hijacked_q1]",
            "[hijacked_q1_h0]",
            "[hijacked_bq1]",
            "[hijacked_bh2]",
        ]
    );
    assert_matches_unmodified_baseline_cli("helper_collisions", &src);
}
