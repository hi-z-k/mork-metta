#![cfg(feature = "wam")]

use mork_metta::atom::Numeric;
use mork_metta::parser::{Expr, TopForm, parse_forms};
use mork_metta::wam::Wam;

const DEFS: &str = "\
(= (id $x) $x)
(= (second (cons $a (cons $b $L))) $b)
(= (wrap $x) (box (id $x)))
(= (pick a) 1)
(= (pick b) 2)
";

fn show(e: &Expr) -> String {
    match e {
        Expr::Symbol(s) => s.clone(),
        Expr::Number(Numeric::Int(i)) => i.to_string(),
        Expr::List(items) => {
            let parts: Vec<String> = items.iter().map(show).collect();
            format!("({})", parts.join(" "))
        }
        other => panic!("unexpected expr in test: {other:?}"),
    }
}

fn run(src_defs: &str, query: &str) -> Vec<String> {
    let mut wam = Wam::new();
    wam.load(src_defs).unwrap();
    let forms = parse_forms(&format!("!{query}")).unwrap();
    let TopForm::Runnable(e) = &forms[0] else {
        panic!("expected runnable form, got {:?}", forms[0]);
    };
    wam.eval(e).unwrap().iter().map(show).collect()
}

#[test]
fn id_returns_argument() {
    assert_eq!(run(DEFS, "(id 5)"), vec!["5"]);
}

#[test]
fn second_extracts_second_element() {
    assert_eq!(run(DEFS, "(second (cons 1 (cons 2 ())))"), vec!["2"]);
}

#[test]
fn second_no_match_is_empty() {
    assert_eq!(run(DEFS, "(second (cons 1 ()))"), Vec::<String>::new());
}

#[test]
fn wrap_calls_nested_definition() {
    assert_eq!(run(DEFS, "(wrap 7)"), vec!["(box 7)"]);
}

#[test]
fn cons_builds_list_cell() {
    assert_eq!(run(DEFS, "(cons 1 ())"), vec!["(1)"]);
}

#[test]
fn pick_b_returns_two() {
    assert_eq!(run(DEFS, "(pick b)"), vec!["2"]);
}

#[test]
fn pick_a_returns_one() {
    assert_eq!(run(DEFS, "(pick a)"), vec!["1"]);
}

#[test]
fn fib_10() {
    let src = "(= (fib $n) (if (< $n 2) $n (+ (fib (- $n 1)) (fib (- $n 2)))))";
    assert_eq!(run(src, "(fib 10)"), vec!["55"]);
}

#[test]
fn factorial_5() {
    let src = "(= (fact $n) (if (== $n 0) 1 (* $n (fact (- $n 1)))))";
    assert_eq!(run(src, "(fact 5)"), vec!["120"]);
}

#[test]
fn if_false_branch() {
    let src = "(= (p $x) (if (> $x 5) big small))";
    assert_eq!(run(src, "(p 1)"), vec!["small"]);
    assert_eq!(run(src, "(p 9)"), vec!["big"]);
}

#[test]
fn tuple_data_returned() {
    let src = "(= (t) (1 2 3))";
    assert_eq!(run(src, "(t)"), vec!["(1 2 3)"]);
}

#[test]
fn tuple_with_call() {
    let src = "(= (t $x) ($x (+ $x 1)))";
    assert_eq!(run(src, "(t 5)"), vec!["(5 6)"]);
}

#[test]
fn string_roundtrip() {
    let src = "(= (s) \"hi\")";
    let mut wam = Wam::new();
    wam.load(src).unwrap();
    let forms = parse_forms("!(s)").unwrap();
    let TopForm::Runnable(e) = &forms[0] else {
        panic!("expected runnable form, got {:?}", forms[0]);
    };
    assert_eq!(wam.eval(e).unwrap(), vec![Expr::Str("hi".to_string())]);
}

#[test]
fn non_equation_forms_skipped() {
    let src = "(: f (-> Number Number))\n(foo 1)\n(= (f $x) $x)";
    assert_eq!(run(src, "(f 4)"), vec!["4"]);
}

#[test]
fn and_or() {
    let src = "!(if (or (and true false) true) 1 2)";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[1]"]);
}

#[test]
fn not_true() {
    let src = "!(not True)";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[False]"]);
}

#[test]
fn let_basic() {
    let src = "!(let $x 5 (+ $x 1))";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[6]"]);
}

#[test]
fn let_star() {
    let src = "!(let* (($x 2) ($y 3)) (* $x $y))";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[6]"]);
}

#[test]
fn case_default() {
    let src = "(= (ct $x) (case $x ((4 42) ($o 44))))\n!(ct 5)";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[44]"]);
}

#[test]
fn superpose_two() {
    let src = "!(superpose (1 2))";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[1, 2]"]);
}

#[test]
fn collapse_basic() {
    let src = "!(collapse (superpose (1 2)))";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[(1 2)]"]);
}

#[test]
fn once_first() {
    let src = "!(once (superpose (1 2)))";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[1]"]);
}

#[test]
fn quote_data() {
    let src = "!(quote (foo 1))";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[(foo 1)]"]);
}

#[test]
fn empty_fails() {
    let src = "!(Empty)";
    assert_eq!(mork_metta::wam::run_source(src).unwrap(), vec!["[]"]);
}

#[test]
fn modulo_operator_evaluates() {
    assert_eq!(run("", "(% 10 3)"), vec!["1"]);
    assert_eq!(
        run(
            "(= (fd $n $d) (if (> (* $d $d) $n) $n (if (== 0 (% $n $d)) $d (fd $n (+ $d 1)))))",
            "(fd 15 2)"
        ),
        vec!["3"]
    );
}
