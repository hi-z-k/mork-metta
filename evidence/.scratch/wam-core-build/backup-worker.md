Read-only verification. Allowed file changes and symbols: none. Independently confirm the rollback references and release gate. Run just the verification command below. It prints, in order, the two WAM-Core backup refs mork-hooks and mork-metta-patches, the two mork-metta refs feat/wam-core and integration/wam-core-library, then the historical WAM golden threshold and per-file ratchet count. Report the exit code and six values in that order. Do not run cargo or git network operations.

Single verification command: bash /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/backup-check.sh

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
