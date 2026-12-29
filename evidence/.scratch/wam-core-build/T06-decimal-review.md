Read-only investigation in /home/hi-z-k/Projects/mork-metta-wam-integration. Inspect lower.rs, mod.rs, mork_space.rs and prelude.pl. Design a minimal exact-decimal representation for stored space values and patterns that preserves VM matching, variable unification, output formatting and numeric evaluation. Report exact affected functions, current pathways, potential collisions and precise proposed changes. Do not edit files or run builds. The confirmed reproducer is /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/decimal-parity.metta; VM returns 1.234567890123456789 while WAM returns 1.2345678901234567.

Single verification command: git -C /home/hi-z-k/Projects/mork-metta-wam-integration diff --check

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
