Use rust-best-practices. Work only in /home/hi-z-k/Projects/WAM-Core on branch wam-core. Apply the lead-reviewed patch verbatim, which gives exact source, imports, signatures, boundaries and edge behavior. The only permitted hunks are lib.rs SpaceHooks re-export, machine/space_hooks.rs error and trait, machine/metta_install.rs imports/to_ast/add_clauses/set_space_hooks, machine/system_calls.rs space_hook_input/sp_hadd/sp_hmatch, and tests/space_hooks.rs existing imports/Mem/hook test. Do not commit or publish.

Apply with git apply /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T02b-typed-hooks.patch from that worktree.

Single verification command, from that worktree: CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy cargo test --locked --offline --test space_hooks
Wait for the actual exit code and report it.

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
