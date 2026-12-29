Use rust-best-practices. Work in /home/hi-z-k/Projects/mork-metta-wam-integration on integration/wam-core-library. The lead diagnosed the helper's parity failure: each conjunct was a WAM goal with a separate snapshot on backtrack. Apply the lead-reviewed immutable patch for full conjunction snapshots and VM-shaped invalid-reference errors. Exact scope is src/wam/lower.rs Lowerer::b_match, src/wam/prelude.pl space helpers between space_resolve_ and new_space_, and src/wam/mod.rs Wam::eval's exception arm. Imports are unchanged. The patch prescribes exact signatures and edge behavior. Do not edit tests, commit, or publish.

From that worktree: git apply /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T03-snapshot-error.patch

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
