#![cfg(feature = "wam")]

use mork_metta::parser::{TopForm, parse_forms};
use mork_metta::wam::{Wam, run_source};

fn eval_one(wam: &mut Wam, src: &str) -> Vec<String> {
    let forms = parse_forms(src).unwrap();
    let TopForm::Runnable(expr) = &forms[0] else {
        panic!("expected runnable form in {src}");
    };
    wam.eval(expr)
        .unwrap()
        .iter()
        .map(mork_metta::wam::show)
        .collect()
}

#[test]
fn empty_source_and_constant_first_second_queries() {
    assert_eq!(run_source("").unwrap(), Vec::<String>::new());

    let mut wam = Wam::new();
    wam.load("").unwrap();
    assert_eq!(eval_one(&mut wam, "!(quote 42)"), vec!["42"]);
    assert_eq!(eval_one(&mut wam, "!(+ 1 2)"), vec!["3"]);

    assert_eq!(
        run_source("!(quote 42)\n!(+ 1 2)\n!(quote hello)").unwrap(),
        vec!["[42]", "[3]", "[hello]"]
    );
}

#[test]
fn collapse_and_hyperpose_work_without_default_toplevel() {
    let src = "\
        (item a)\n\
        (item b)\n\
        !(collapse (superpose (1 2 3)))\n\
        !(collapse (match &self (item $x) $x))\n\
        !(collapse (hyperpose ((+ 1 2) (+ 3 4))))";
    let lines = run_source(src).unwrap();
    assert_eq!(lines[0], "[(1 2 3)]");
    assert!(
        lines[1].contains('a') && lines[1].contains('b'),
        "{}",
        lines[1]
    );
    assert!(
        lines[2].contains('3') && lines[2].contains('7'),
        "{}",
        lines[2]
    );
}

#[test]
fn imports_and_lazy_os_work() {
    let zar_src = include_str!("../examples/prolog_lib_zar.metta");
    assert_eq!(
        run_source(zar_src).unwrap(),
        vec!["[True]", "[True, True]", "[true]"]
    );

    // Direct eval of callPredicate/succeedsPredicate with os:argv and imported argv works on a fresh Wam.
    let mut wam = Wam::new();
    assert_eq!(
        eval_one(&mut wam, "!(succeedsPredicate (: os (argv $_)))"),
        vec!["True"]
    );
    assert_eq!(
        eval_one(&mut wam, "!(succeedsPredicate (argv $_))"),
        vec!["True"]
    );

    // Explicit Prolog library imports still work on demand when requested.
    assert_eq!(
        eval_one(
            &mut wam,
            "!(progn (callPredicate (use_module (library between))) (succeedsPredicate (between 1 3 2)))"
        ),
        vec!["True"]
    );
}

#[test]
fn clp_works_with_embedded_toplevel() {
    let src = "\
        (= (add3 $x) (#+ $x 3))\n\
        !(add3 4)\n\
        !(let 5 (#+ $x 3) $x)";
    assert_eq!(run_source(src).unwrap(), vec!["[7]", "[2]"]);

    let mut wam = Wam::new();
    assert_eq!(eval_one(&mut wam, "!(#+ 10 20)"), vec!["30"]);
}

#[test]
fn bad_sources_fail_cleanly_without_panic() {
    assert!(run_source("!(+ 1").is_err());
    assert!(run_source("!(add-atom bogus (x 1))").is_err());
    assert!(run_source("!(import! &self \"lib/does_not_exist_xyz.metta\")").is_err());
    assert!(run_source("!(callPredicate 123)").is_err());

    let mut wam = Wam::new();
    assert!(wam.load("(= (ok) 7)").is_ok());
    assert!(wam.load("!(").is_err());
    assert_eq!(eval_one(&mut wam, "!(ok)"), vec!["7"]);
}

#[test]
fn two_machines_are_isolated() {
    let mut m1 = Wam::new();
    let mut m2 = Wam::new();

    m1.load("(only-a 1)\n(= (fn-a) 11)\n!(bind! &state_x (new-state 100))")
        .unwrap();
    let forms_bind = parse_forms("!(bind! &state_x (new-state 100))").unwrap();
    if let TopForm::Runnable(e) = &forms_bind[0] {
        m1.eval(e).unwrap();
    }

    assert_eq!(
        eval_one(&mut m1, "!(collapse (match &self (only-a $x) $x))"),
        vec!["(1)"]
    );
    assert_eq!(eval_one(&mut m1, "!(fn-a)"), vec!["11"]);

    // m2 must not see m1's space atoms, definitions, or bound state.
    assert_eq!(
        eval_one(&mut m2, "!(collapse (match &self (only-a $x) $x))"),
        vec!["()"]
    );
    assert_eq!(eval_one(&mut m2, "!(fn-a)"), vec!["(fn-a)"]);
    assert_eq!(
        eval_one(&mut m2, "!(collapse (get-state &state_x))"),
        vec!["()"]
    );

    // Mutating m2 must not leak back to m1.
    m2.load("(only-b 2)\n(= (fn-a) 22)").unwrap();
    assert_eq!(eval_one(&mut m1, "!(fn-a)"), vec!["11"]);
    assert_eq!(
        eval_one(&mut m1, "!(collapse (match &self (only-b $x) $x))"),
        vec!["()"]
    );
    assert_eq!(eval_one(&mut m2, "!(fn-a)"), vec!["22"]);
}

#[test]
fn dynamic_parse_eval_os_and_clp_work_across_load_eval_and_imports() {
    assert_eq!(
        run_source("!(eval (parse \"(succeedsPredicate (argv ()))\"))").unwrap(),
        vec!["[True]"]
    );
    assert_eq!(
        run_source("!(eval (parse \"(succeedsPredicate (: os (argv ())))\"))").unwrap(),
        vec!["[True]"]
    );
    assert_eq!(
        run_source("!(> (eval (parse \"(pid)\")) 0)").unwrap(),
        vec!["[True]"]
    );
    assert_eq!(
        run_source("!(let $f (parse \"pid\") (let $p (eval ($f)) (> $p 0)))").unwrap(),
        vec!["[True]"]
    );
    assert_eq!(
        run_source(
            "!(eval (cons-atom (car-atom (parse \"(succeedsPredicate)\")) ((parse \"(argv ())\"))))"
        )
        .unwrap(),
        vec!["[True]"]
    );
    assert_eq!(
        run_source(
            "!(eval (parse \"(import_prolog_function pid)\"))\n!(> (eval (parse \"(pid)\")) 0)"
        )
        .unwrap(),
        vec!["[True]", "[True]"]
    );

    // Pure load followed by dynamic OS call in direct `Wam::eval`.
    let mut wam = Wam::new();
    wam.load("(= (id-fn $x) $x)").unwrap();
    assert_eq!(
        eval_one(
            &mut wam,
            "!(id-fn (eval (parse \"(succeedsPredicate (argv ()))\")))"
        ),
        vec!["True"]
    );

    // Dynamic `#+` via `parse`/`eval` stays unevaluated just like baseline WAM.
    let mut clp_wam = Wam::new();
    assert_eq!(
        eval_one(&mut clp_wam, "!(eval (parse \"(#+ 10 20)\"))"),
        vec!["(#+ 10 20)"]
    );

    // Imported file containing dynamic `parse`/`eval` wrapper works on caller queries.
    let uniq = std::process::id();
    let dir = std::env::temp_dir().join(format!("mork_startup16_dyn_import_{uniq}"));
    std::fs::create_dir_all(&dir).unwrap();
    let helper = dir.join("dyn_helper.metta");
    std::fs::write(&helper, "(= (dyn $s) (eval (parse $s)))\n").unwrap();
    let src = format!(
        "!(import! &self \"{}\")\n!(dyn \"(succeedsPredicate (: os (argv ())))\")\n",
        helper.display()
    );
    let res = run_source(&src);
    let _ = std::fs::remove_dir_all(&dir);
    // A definitions-only file has no runnable answer. The caller still uses its rule.
    assert_eq!(res.unwrap(), vec!["[]", "[True]"]);
}

#[test]
fn dynamic_os_and_import_errors_preserve_semantics() {
    let err_argv = run_source("!(eval (parse \"(succeedsPredicate (argv $_))\"))").unwrap_err();
    assert!(
        err_argv.0.contains("type_error") && !err_argv.0.contains("existence_error"),
        "{err_argv}"
    );

    let err_colon =
        run_source("!(eval (parse \"(succeedsPredicate (: os (argv $_)))\"))").unwrap_err();
    assert!(
        err_colon.0.contains("type_error") && !err_colon.0.contains("existence_error"),
        "{err_colon}"
    );

    let err_call = run_source("!(eval (parse \"(callPredicate 123)\"))").unwrap_err();
    assert!(err_call.0.contains("type_error"), "{err_call}");

    let err_import = run_source(
        "!(import! &self \"lib/does_not_exist_xyz.metta\")\n!(eval (parse \"(succeedsPredicate (argv ()))\"))",
    )
    .unwrap_err();
    assert!(
        err_import.0.contains("import!: cannot find"),
        "{err_import}"
    );
}
