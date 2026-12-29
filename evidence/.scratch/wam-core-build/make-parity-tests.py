from difflib import unified_diff
from pathlib import Path

root = Path('/home/hi-z-k/Projects/mork-metta-wam-integration')
name = 'tests/wam_metta.rs'
old = (root / name).read_text()
new = old + '''
#[test]
fn mork_space_query_behavior_matches_vm() {
    let initializer = "(fact 2)\\n(fact 1)\\n(link 1)\\n(link 2)\\n(enabled 1)\\n(enabled 2)\\n\\
        (= (first-cut) (let* (($n (match &self (fact $x) $x)) ($_ (cut))) $n))";
    let cases = [
        ("(once (match &self (fact $x) $x))", "(1)"),
        ("(first-cut)", "(1)"),
        (
            "(match &self (fact $n) (let $_ (remove-atom &self (fact 2)) $n))",
            "(1 2)",
        ),
        ("(match &self (fact $n) $n)", "(1)"),
        (
            "(match &self (, (link $n) (enabled $n)) (let $_ (remove-atom &self (enabled 2)) $n))",
            "(1 2)",
        ),
        ("(match &self (, (link $n) (enabled $n)) $n)", "(1)"),
        ("(match &missing (fact $n) $n)", "()"),
        ("(match bogus (fact $n) $n)", "()"),
        (
            "(let $_ (add-atom &self (= (pick $x) (box $x))) (pick 7))",
            "((box 7))",
        ),
        (
            "(let $_ (remove-atom &self (= (pick $x) (box $x))) (pick 7))",
            "((pick 7))",
        ),
    ];
    let program = std::iter::once(initializer.to_owned())
        .chain(cases.iter().map(|(query, _)| format!("!(collapse {query})")))
        .collect::<Vec<_>>()
        .join("\\n");
    let mut vm = mork_metta::Runtime::with_space(Box::new(mork_metta::space::MorkSpace::new()));
    vm.eval_str(initializer).unwrap();
    let actual = mork_metta::wam::run_source(&program).unwrap();
    assert_eq!(actual.len(), cases.len());
    for ((query, expected), actual) in cases.into_iter().zip(actual) {
        let vm_result = vm
            .eval_str(&format!("!(collapse {query})"))
            .unwrap()
            .unwrap();
        assert_eq!(vm_result.to_sexpr_string(), expected, "{query}");
        assert_eq!(actual, format!("[{expected}]"), "{query}");
    }

    let invalid_add = "!(add-atom bogus (fact 1))";
    let vm_error = vm.eval_str(invalid_add).unwrap_err();
    let wam_error = mork_metta::wam::run_source(invalid_add).unwrap_err();
    assert_eq!(vm_error, "expected space reference, got bogus");
    assert_eq!(wam_error.to_string(), vm_error);
}
'''
Path(__file__).with_name('T03-parity.patch').write_text(''.join(unified_diff(
    old.splitlines(True), new.splitlines(True), f'a/{name}', f'b/{name}')))
