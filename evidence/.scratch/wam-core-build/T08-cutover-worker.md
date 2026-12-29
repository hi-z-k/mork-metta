Work in /home/hi-z-k/Projects/mork-metta-wam-integration on branch integration/wam-core-library. Apply the exact lead-reviewed patch /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T05-cutover.patch, generated against the current worktree. Only paths in that patch may change; preserve all existing changes including untracked src/wam/mork_space.rs. The patch pins WAM-Core commit 36974932a0918a55357917d7b70326918d509667, switches imports, and removes the legacy setup script and seven patch files (their backup branches have been pushed and verified). Do not commit or publish. Apply with git apply and stop if it does not apply cleanly.

Single verification command: CARGO_NET_GIT_FETCH_WITH_CLI=true GIT_TERMINAL_PROMPT=0 CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --features wam --test wam_metta
Wait for the actual exit code and report it. Do not weaken tests or install dependencies.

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
