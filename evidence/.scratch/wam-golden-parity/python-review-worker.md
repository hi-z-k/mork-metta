Read-only research in `/home/hi-z-k/Projects/mork-metta-wam-integration` at branch `fix/wam-golden-parity`, revision 0d57d9f. Inspect only `src/eval/python.rs`, `src/wam/lower.rs`, `src/wam/mod.rs`, `src/wam/prelude.pl`, `Cargo.toml`, `examples/python.metta`, `examples/torch.metta`, and `tests/golden_harness.rs`. Do not edit source, run heavy commands, install dependencies, or send messages. Write your findings only to `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/python-review.md`. Document the exact current VM `py-call` entry point, data/identity and exception representation, whether WAM has any callable host boundary, feature gates, and a concrete minimal implementation seam with signatures and observable behavior. Distinguish checked facts from hypotheses and identify Python and torch environment blockers. This is research; do not change prior accepted behavior or propose weakening goldens.

Single verification command: `test -s /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/python-review.md`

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
