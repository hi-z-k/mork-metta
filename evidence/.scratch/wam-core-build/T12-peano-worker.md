Use rust-best-practices and diagnosing-bugs. Work only in /home/hi-z-k/Projects/mork-metta-wam-integration. Golden regression: examples/invertpeanoplus.metta previously passed in the pinned build, but after decimal-aware unification changes it times out at the existing 10-second limit (tests/golden_harness.rs:174); expected output is the five [true] lines in tests/golden/invertpeanoplus.expected. Investigate and fix only src/wam/lower.rs and src/wam/prelude.pl, preserving decimal/float parity, inverse computation and all existing coverage. No commit or publish. First reproduce with the release executable and the case's 10-second limit, compare against expected output, and identify which changed unification path causes the regression; do not assume a cause. Preserve an appropriate fast path or goal ordering while keeping decimal-aware unification. Do not change tests, expected results, or timeouts. The golden STATUS file may be updated by the verification harness.

Single verification command: CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" MORK_BACKEND=wam herdr-heavy cargo test --release --locked --offline --features wam --test golden_harness --test wam_metta
Wait for actual exit code; report the exact culprit, changes, golden counts and test results.

> **STRICT EXECUTION RULES:**
> - Modify ONLY the specified files and symbols. Do not refactor, rename, or touch unrelated code.
> - **Verification:** Run the specified build or test command. Resolve routine compiler, lint, and test failures within the assigned files and behavior, then rerun the same command.
> - **Bounded Retry:** Attempt at most **2 local fixes** for a routine failure.
> - **Hard Stop:** Immediately STOP and report back if:
>   1. The 2 local retries fail.
>   2. An error originates outside your target file or requires changing a type/function signature.
>   3. A fix requires a design decision, a behavior change outside the spec, or weaker test coverage.
>   4. Any file state contradicts the orchestrator's instructions.
> - **Error Report Format:** Do not guess workarounds or dump full logs. Return ONLY:
>   - Command executed
>   - Exit code + first 15 lines of `stderr`
>   - `git diff --stat`
