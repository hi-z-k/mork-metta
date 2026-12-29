# T17-tests — integration tests for control builtins
Files you may modify: `tests/wam_metta.rs` ONLY. Append tests at the end; do not change existing ones.
Copy the helper/style of the existing tests in that file (look at `fib_10`).
Add one `#[test]` per row; source is the metta text, expected is the printed lines vec:
1. and_or: `!(if (or (and true false) true) 1 2)` -> `["[1]"]`
2. not_true: `!(not True)` -> `["[False]"]`
3. let_basic: `!(let $x 5 (+ $x 1))` -> `["[6]"]`
4. let_star: `!(let* (($x 2) ($y 3)) (* $x $y))` -> `["[6]"]`
5. case_default: `(= (ct $x) (case $x ((4 42) ($o 44))))` + `!(ct 5)` -> `["[44]"]`
6. superpose_two: `!(superpose (1 2))` -> `["[1, 2]"]`
7. collapse_basic: `!(collapse (superpose (1 2)))` -> `["[(1 2)]"]`
8. once_first: `!(once (superpose (1 2)))` -> `["[1]"]`
9. quote_data: `!(quote (foo 1))` -> `["[(foo 1)]"]`
10. empty_fails: `!(Empty)` -> `["[]"]`  (if it prints differently, report actual, do not edit src)
Verify: `herdr-heavy env RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --features wam --test wam_metta 2>&1 | tail -n 30`
Guardrails: modify only tests/wam_metta.rs; never edit src; if a test fails because of src behavior, leave it, mark it `#[ignore = "reason"]` and report. Report command, exit code, first 15 stderr lines, git diff --stat, STATUS block.
