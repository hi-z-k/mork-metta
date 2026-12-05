#![cfg(feature = "python-bridge")]

use mork_metta::Runtime;

/// Evaluate a MeTTa expression through the VM and return the result as a
/// S-expression string. Panics on evaluation error.
fn eval_ok(code: &str) -> String {
    let mut rt = Runtime::new();
    match rt.eval_str(code) {
        Ok(Some(atom)) => atom.to_sexpr_string(),
        Ok(None) => "()".to_string(),
        Err(e) => panic!("eval succeeded unexpectedly: {e}"),
    }
}

/// Evaluate a MeTTa expression and return the error string. Panics on success.
fn eval_err(code: &str) -> String {
    let mut rt = Runtime::new();
    match rt.eval_str(code) {
        Ok(_) => panic!("eval succeeded, expected error"),
        Err(e) => e,
    }
}

#[test]
fn method_upper_receiver() {
    let result = eval_ok("!(py-call (.upper \"hello\"))");
    assert_eq!(result, "\"HELLO\"");
}

#[test]
fn method_replace_with_args() {
    let result = eval_ok("!(py-call (.replace \"hello world\" \"world\" \"there\"))");
    assert_eq!(result, "\"hello there\"");
}

#[test]
fn method_missing_receiver_errors() {
    let err = eval_err("!(py-call (.upper))");
    assert!(err.contains("receiver"), "unexpected error: {err}");
}

#[test]
fn method_nonexistent_errors() {
    let err = eval_err("!(py-call (.nonexistent_method \"hello\"))");
    assert!(
        err.contains("cannot resolve method") || err.contains("no attribute"),
        "unexpected error: {err}"
    );
}

#[test]
fn normal_function_call_unchanged() {
    let result = eval_ok("!(py-call (\"len\" \"hello\"))");
    assert_eq!(result, "5");
}
