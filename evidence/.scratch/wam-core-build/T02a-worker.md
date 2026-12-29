Use rust-best-practices. Work in /home/hi-z-k/Projects/WAM-Core on branch wam-core.

Target scope and exact specification: Materialize the approved immutable diff from 47f2c4e7 through mork-metta-patches. Exact symbols and line ranges are the hunks in that diff. The only allowed paths relative to the worktree are build/instructions_template.rs, src/instructions.rs, src/lib.rs, src/machine/dispatch.rs, src/machine/lib_machine/tests.rs, src/machine/machine_indices.rs, src/machine/metta_install.rs, src/machine/metta_space.rs, src/machine/mod.rs, src/machine/space_hooks.rs, src/machine/system_calls.rs, src/macros.rs, and tests/space_hooks.rs. Preserve the pending WAM-Core crate rename and embedding test.

From the stated worktree run exactly: git diff 47f2c4e7 mork-metta-patches | git apply
Then in tests/space_hooks.rs only, replace the crate import prefix scryer_prolog:: by wam_core::. Keep the patch's signatures, imports, edge behavior, and every other byte. Do not commit, rebase, push, or install anything.

Single verification command from that worktree: CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy cargo test --locked --offline --test space_hooks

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
