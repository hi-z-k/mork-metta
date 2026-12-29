Use rust-best-practices. Work only in /home/hi-z-k/Projects/mork-metta-wam-integration on integration/wam-core-library. Apply the lead-reviewed immutable patch, which prescribes exact imports, signatures, logic and edge cases. Allowed paths and symbols: Cargo.toml scryer-prolog dependency, Cargo.lock w/ scryer-prolog package rename/position and incoming dependency, src/wam/mod.rs module/imports and Wam::new, src/wam/prelude.pl space helper section from Spaces and state through space_atoms_, new src/wam/mork_space.rs in full, tests/wam_metta.rs appended mork_match_keeps_vm_binding_order. Do not commit or publish.

From the integration worktree execute git apply /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T02c-mork-adapter.patch

Single verification command from that same worktree: CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --offline --features wam --test wam_metta mork_match_keeps_vm_binding_order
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
