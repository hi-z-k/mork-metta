# T16-tests — append to tests/wam_metta.rs ONLY (copy existing helper style; don't touch existing tests)
Each test loads source in ONE `load`, evals, compares.
1. `tuple_data_returned`: src `(= (t) (1 2 3))`, eval `(t)` → `[(1 2 3)]` (Expr::List of three Int).
2. `tuple_with_call`: src `(= (t $x) ($x (+ $x 1)))`, eval `(t 5)` → `[(5 6)]`.
3. `string_roundtrip`: src `(= (s) "hi")`, eval `(s)` → `[Expr::Str("hi")]`.
4. `non_equation_forms_skipped`: src `(: f (-> Number Number))\n(foo 1)\n(= (f $x) $x)`, eval `(f 4)` → `[4]`.
Run ONLY after the lead says T16 is implemented. Verify: `cd /home/hi-z-k/Projects/mork-metta && RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy env cargo test --features wam --test wam_metta 2>&1 | tail -n 20` → 14 passed.
Guardrails: only tests/wam_metta.rs; never weaken tests; max 2 fixes; on failure STOP and report command, exit code, first 15 stderr lines, `git diff --stat`. End with STATUS block.
