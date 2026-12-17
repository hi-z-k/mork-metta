#![cfg(feature = "wam")]

use std::fmt::Write as _;

use mork_metta::parser::{Expr, TopForm, parse_forms};
use mork_metta::wam::{Wam, run_source, show};

fn parse_runnable(src: &str) -> Expr {
    let forms = parse_forms(src).expect("valid runnable MeTTa form");
    let TopForm::Runnable(expr) = &forms[0] else {
        panic!("expected runnable form in {src:?}");
    };
    expr.clone()
}

#[test]
fn bulk_20k_facts_loads_and_matches_exact_entries() {
    let mut src = String::with_capacity(20_000 * 14 + 128);
    for i in 1..=20_000 {
        let _ = writeln!(src, "(bm {i} {})", i % 10);
    }
    src.push_str("(jrnone nomatch)\n");

    let mut wam = Wam::new();
    wam.load(&src)
        .expect("20k facts load without stack overflow");

    for (k, want) in [
        (1, vec!["1"]),
        (512, vec!["2"]),
        (513, vec!["3"]),
        (10_000, vec!["0"]),
        (19_999, vec!["9"]),
        (20_000, vec!["0"]),
        (20_001, Vec::<&str>::new()),
    ] {
        let q = parse_runnable(&format!("!(match &self (bm {k} $v) $v)"));
        let got: Vec<String> = wam
            .eval(&q)
            .expect("match succeeds")
            .iter()
            .map(show)
            .collect();
        assert_eq!(got, want, "exact match for key {k}");
    }

    let empty_join =
        parse_runnable("!(collapse (match &self (bm $x 0) (match &self (jrnone $x) $x)))");
    let empty_got: Vec<String> = wam
        .eval(&empty_join)
        .expect("join query succeeds")
        .iter()
        .map(show)
        .collect();
    assert_eq!(empty_got, vec!["()"]);

    let count_q = parse_runnable("!(size-atom (collapse (match &self (bm $i 0) $i)))");
    let count_got: Vec<String> = wam
        .eval(&count_q)
        .expect("count query succeeds")
        .iter()
        .map(show)
        .collect();
    assert_eq!(count_got, vec!["2000"]);
}

#[test]
fn chunk_boundary_with_deferred_goals_and_mixed_facts() {
    // 511 single-goal ground facts put the next 2-goal deferred fact right across the 512 boundary.
    let mut src = String::new();
    src.push_str("(: lookup (-> Number Number))\n");
    src.push_str("(= (lookup $k) (match &self (kv $k $v) $v))\n");
    src.push_str("(= (dyn 1) 10)\n");

    for i in 1..=511 {
        let _ = writeln!(src, "(pad {i})");
    }
    // Each float/oversized integer adds a deferred `number_codes` goal before `space_put_`.
    src.push_str("(kv 1 1.5)\n");
    src.push_str("(kv 2 2.25)\n");
    src.push_str("(kv 3 18446744073709551616)\n");
    // Variable scoping: `$x` stays unified within one fact, independent across facts.
    src.push_str("(same $x $x)\n");
    src.push_str("(other $x 99)\n");
    // Trailing ground facts in the second chunk, plus dynamic add-atom & equation matching.
    for i in 512..=1030 {
        let _ = writeln!(src, "(pad {i})");
    }
    src.push_str("!(lookup 1)\n");
    src.push_str("!(lookup 2)\n");
    src.push_str("!(lookup 3)\n");
    src.push_str("!(match &self (pad 511) ok)\n");
    src.push_str("!(match &self (pad 512) ok)\n");
    src.push_str("!(match &self (pad 1030) ok)\n");
    src.push_str("!(match &self (same a $y) $y)\n");
    src.push_str("!(match &self (other a $z) $z)\n");
    src.push_str("!(match &self (= (lookup $a) $b) (matched $a))\n");
    src.push_str("!(let $_ (add-atom &self (= (dyn 2) 20)) (dyn 1))\n");
    src.push_str("!(dyn 2)\n");

    let lines = run_source(&src).expect("chunked mixed source evaluates cleanly");
    assert_eq!(
        lines,
        vec![
            "[1.5]",
            "[2.25]",
            "[18446744073709551616]",
            "[ok]",
            "[ok]",
            "[ok]",
            "[a]",
            "[99]",
            "[(matched $_)]",
            "[10]",
            "[20]",
        ]
    );
}

#[test]
fn oversized_single_fact_group_and_empty_bootstrap() {
    let empty_lines = run_source("(= (id $x) $x)\n!(id 42)\n").expect("no-fact source works");
    assert_eq!(empty_lines, vec!["[42]"]);

    let mut big_fact = String::from("(big");
    for i in 0..600 {
        let _ = write!(big_fact, " {i}.5");
    }
    big_fact.push(')');

    let mut wam = Wam::new();
    let load_src = format!("(before 1)\n{big_fact}\n(after 2)\n");
    wam.load(&load_src)
        .expect("oversized fact loads without splitting");

    let before = wam
        .eval(&parse_runnable("!(match &self (before $x) $x)"))
        .expect("before match");
    assert_eq!(before.iter().map(show).collect::<Vec<_>>(), vec!["1"]);

    let after = wam
        .eval(&parse_runnable("!(match &self (after $x) $x)"))
        .expect("after match");
    assert_eq!(after.iter().map(show).collect::<Vec<_>>(), vec!["2"]);

    let big = wam
        .eval(&parse_runnable(
            "!(match &self $x (if (== (car-atom $x) big) (size-atom $x) (Empty)))",
        ))
        .expect("big match");
    assert_eq!(big.iter().map(show).collect::<Vec<_>>(), vec!["601"]);
}

#[test]
fn bootstrap_dynamic_definitions_span_chunks_and_stay_mutable() {
    let mut src = String::new();
    // 511 single-goal `space_add_` entries put the deferred float clause across the 512 boundary.
    for i in 1..=511 {
        let _ = writeln!(src, "(= (dyn-kv {i}) {})", i + 9);
    }
    src.push_str("(= (dyn-kv 512) 12.5)\n");
    src.push_str("(= (dyn-kv 513) 18446744073709551616)\n");
    src.push_str("(= (dyn-same $x) (pair $x $x))\n");
    src.push_str("(= (dyn-other $x) (tagged $x))\n");
    src.push_str("(= (dyn-multi k) first)\n");
    src.push_str("(= (dyn-multi k) second)\n");

    src.push_str("!(dyn-kv 1)\n");
    src.push_str("!(dyn-kv 511)\n");
    src.push_str("!(dyn-kv 512)\n");
    src.push_str("!(dyn-kv 513)\n");
    src.push_str("!(match &self (= (dyn-kv 512) $v) $v)\n");
    src.push_str("!(let $_ (add-atom &self (= (dyn-same z) (pair z z))) (dyn-same alpha))\n");
    src.push_str("!(let $_ (add-atom &self (= (dyn-other z) (tagged z))) (dyn-other beta))\n");
    src.push_str("!(dyn-multi k)\n");
    src.push_str("!(let $_ (remove-atom &self (= (dyn-multi k) first)) (dyn-multi k))\n");
    src.push_str("!(match &self (= (dyn-multi k) $v) $v)\n");
    src.push_str("!(let $_ (add-atom &self (= (dyn-kv 999) 99.5)) (dyn-kv 999))\n");

    let lines = run_source(&src).expect("bootstrap dynamic definitions load and run cleanly");
    assert_eq!(
        lines,
        vec![
            "[10]",
            "[520]",
            "[12.5]",
            "[18446744073709551616]",
            "[12.5]",
            "[(pair alpha alpha)]",
            "[(tagged beta)]",
            "[first, second]",
            "[second]",
            "[second]",
            "[99.5]",
        ]
    );
}

#[test]
fn failing_bootstrap_goal_at_boundary_stops_later_chunks() {
    // User rules are installed before bootstrap chunks run, so overriding `space_add_` lets
    // `(= (stop 1) 1)` fail cleanly (`LeafAnswer::False`) right at the 512-goal chunk boundary.
    let mut src = String::from(
        "(= (space_add_ $s $a) (if (== $a (quote (= (stop 1) 1))) (empty) (let $_ (assertzPredicate (boot_seen_fail $a)) ())))\n",
    );
    src.push_str("(= (before 1) 1)\n");
    for i in 1..=510 {
        let _ = writeln!(src, "(= (pad {i}) {i})");
    }
    src.push_str("(= (stop 1) 1)\n");
    src.push_str("(= (after 2) 2)\n");
    // Mark `before`, `pad`, `stop`, and `after` dynamic so they lower into `space_add_` chunks.
    src.push_str("!(add-atom &self (= (before 0) 0))\n");
    src.push_str("!(add-atom &self (= (pad 0) 0))\n");
    src.push_str("!(add-atom &self (= (stop 0) 0))\n");
    src.push_str("!(add-atom &self (= (after 0) 0))\n");

    let mut wam = Wam::new();
    wam.load(&src)
        .expect("bootstrap failure preserves Ok(()) return");

    let before = wam
        .eval(&parse_runnable(
            "!(succeedsPredicate (boot_seen_fail (quote (= (before 1) 1))))",
        ))
        .expect("before probe");
    assert_eq!(before.iter().map(show).collect::<Vec<_>>(), vec!["True"]);

    let after = wam
        .eval(&parse_runnable(
            "!(succeedsPredicate (boot_seen_fail (quote (= (after 2) 2))))",
        ))
        .expect("after probe");
    assert_eq!(
        after.iter().map(show).collect::<Vec<_>>(),
        vec!["False"],
        "later chunk must not run after chunk 1 fails"
    );
}

#[test]
fn choicepoint_exhaustion_after_success_continues_later_chunks() {
    // `(= (branch 1) 1)` succeeds once and then exhausts its `(empty)` choicepoint
    // (`LeafAnswer::False`); that trailing `False` must not be treated as chunk failure.
    let mut src = String::from(
        "(= (space_add_ $s $a) (let $_ (assertzPredicate (boot_seen_branch $a)) (if (== $a (quote (= (branch 1) 1))) (superpose (() (empty))) ())))\n",
    );
    src.push_str("(= (before 1) 1)\n");
    for i in 1..=510 {
        let _ = writeln!(src, "(= (pad {i}) {i})");
    }
    src.push_str("(= (branch 1) 1)\n");
    src.push_str("(= (after 2) 2)\n");
    src.push_str("!(add-atom &self (= (before 0) 0))\n");
    src.push_str("!(add-atom &self (= (pad 0) 0))\n");
    src.push_str("!(add-atom &self (= (branch 0) 0))\n");
    src.push_str("!(add-atom &self (= (after 0) 0))\n");

    let mut wam = Wam::new();
    wam.load(&src)
        .expect("choicepoint exhaustion after success loads cleanly");

    let before = wam
        .eval(&parse_runnable(
            "!(succeedsPredicate (boot_seen_branch (quote (= (before 1) 1))))",
        ))
        .expect("before probe");
    assert_eq!(before.iter().map(show).collect::<Vec<_>>(), vec!["True"]);

    let branch = wam
        .eval(&parse_runnable(
            "!(succeedsPredicate (boot_seen_branch (quote (= (branch 1) 1))))",
        ))
        .expect("branch probe");
    assert_eq!(branch.iter().map(show).collect::<Vec<_>>(), vec!["True"]);

    let after = wam
        .eval(&parse_runnable(
            "!(succeedsPredicate (boot_seen_branch (quote (= (after 2) 2))))",
        ))
        .expect("after probe");
    assert_eq!(after.iter().map(show).collect::<Vec<_>>(), vec!["True"]);
}
