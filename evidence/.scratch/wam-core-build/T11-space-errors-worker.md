Use rust-best-practices. Work only in /home/hi-z-k/Projects/mork-metta-wam-integration. Modify only src/wam/mork_space.rs and src/wam/mod.rs; preserve all current changes, do not commit or publish. Other worker is editing lower.rs, prelude.pl, tests/wam_metta.rs concurrently; do not touch them.

1. Fix space_expr variable identity: recursively convert generic Term::Compound arguments through space_expr, preserving each distinct variable name, and preserve current special handling of DEC and STR via back(). Preserve generic compound representation as Expr::List including its head. Add focused unit coverage inside mork_space.rs for a compound with two distinct variables and repeated variable, and special string/decimal conversion.
2. In Wam::load, handle every run_query result: return WamError for Err, unwrap '$space_error'(Message) identically to Wam::eval, and preserve handling of other exceptions. Avoid silently ignoring errors. Use a small shared private conversion helper if appropriate. Add focused unit coverage for exception conversion if feasible without altering public signatures.

Single verification command: CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --offline --features wam --lib
Wait for actual exit code and report it.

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
