# T11-tests — integration tests for if/arithmetic

Files you may modify: `tests/wam_metta.rs` ONLY (append; do not change existing tests).
First read the file to copy the exact helper style (how a test loads source and calls `eval`).

Append tests (use the same helper/pattern as the existing `second`/`wrap` tests). Each loads the source in ONE `load` call, evals the expr, and compares the result list:
1. `fib_10`: src `(= (fib $n) (if (< $n 2) $n (+ (fib (- $n 1)) (fib (- $n 2)))))`, eval `(fib 10)` → `[55]` (an Int 55 expr).
2. `factorial_5`: src `(= (fact $n) (if (== $n 0) 1 (* $n (fact (- $n 1)))))`, eval `(fact 5)` → `[120]`.
3. `if_false_branch`: src `(= (p $x) (if (> $x 5) big small))`, eval `(p 1)` → `[small]`; `(p 9)` → `[big]`.

## Verify (one command, run AFTER T11.md is implemented — lead will tell you)
`cd /home/hi-z-k/Projects/mork-metta && RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy env cargo test --features wam --test wam_metta 2>&1 | tail -n 20`
Expected: 10 passed.

## Guardrails
Modify only tests/wam_metta.rs. Do not weaken or delete tests. Max 2 local fixes. On logic failure STOP and report command, exit code, first 15 stderr lines, `git diff --stat`. End with STATUS block.
