Read-only verification in /home/hi-z-k/Projects/WAM-Core on branch wam-core. Do not modify files, commit, publish or install. Verify the complete current working tree, including unstaged hook error fixes, with the single command below. Report actual exit code and concise pass/fail results. No background jobs.

Single verification command: CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy bash -c 'cargo fmt --all -- --check && git diff --check && git diff --cached --check && cargo clippy --locked --offline --all-targets --all-features -- -D warnings && cargo doc --locked --offline --no-deps && cargo test --locked --offline'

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
