Read-only final standalone verification. Use /home/hi-z-k/Projects/WAM-Core on branch wam-core. Allowed source paths, symbols and changes: none. Run only the exact verification command below from that worktree. It verifies both native standalone tests and host callbacks after the formatting-only test edit. Do not commit, publish, install, or retry outside the rules. Report the actual exit code and total passed/failed tests.

Single verification command: CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy cargo test --locked --offline

> **STRICT EXECUTION RULES:**
> - Modify ONLY the specified files and symbols. Do not refactor, rename, or touch unrelated code.
> - **Bounded Retry:** If you hit a trivial syntax error or missing import inside the target file, you may attempt at most **2 local fixes**.
> - **Hard Stop:** Immediately STOP and report back if:
>   1. The 2 local retries fail.
>   2. An error originates outside your target file or requires changing a type/function signature.
>   3. A unit/integration test fails on logic.
>   4. Any file state contradicts the orchestrator's instructions.
> - **Error Report Format:** Do not guess workarounds or dump full logs. Return ONLY:
>   - Command executed
>   - Exit code + first 15 lines of `stderr`
>   - `git diff --stat`
