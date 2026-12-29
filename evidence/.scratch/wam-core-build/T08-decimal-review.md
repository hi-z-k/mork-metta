Read-only inspection of /home/hi-z-k/Projects/mork-metta-wam-integration. Do not modify files or run builds. Examine canonical_decimal in src/wam/lower.rs and numeric matching in src/wam/mork_space.rs, including dashu Decimal Display scientific notation and equivalent exponent representations, as well as impact of numeric coercion in lower.rs. Determine if distinct decimal spellings of equal numeric values match and if any exponent digits can be trimmed accidentally. Report concrete counterexamples, exact files and minimal fix if applicable. Ignore import name changes being made by another worker.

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
