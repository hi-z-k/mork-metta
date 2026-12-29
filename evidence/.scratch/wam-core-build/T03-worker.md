Use rust-best-practices. Work only in /home/hi-z-k/Projects/mork-metta-wam-integration on integration/wam-core-library. Apply the lead-reviewed immutable patch. Target scope is tests/wam_metta.rs EOF only, adding fn mork_space_query_behavior_matches_vm() exactly as specified by the patch. The test covers order under once and cut, removal of a later result while a snapshot is active, the next lookup, a missing space, invalid space lookup and writes, conjunction snapshots, and runtime rule add/remove. Preserve the existing tests. Do not commit or publish.

From the integration worktree execute git apply /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T03-parity.patch

Single verification command from that worktree: CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --offline --features wam --test wam_metta
Wait for its actual exit code and report it.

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
