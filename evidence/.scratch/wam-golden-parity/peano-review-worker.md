Read-only performance diagnosis for `/home/hi-z-k/Projects/mork-metta-wam-integration` at branch `fix/wam-golden-parity`, revision 0d57d9f. Do not edit source, tests, expected output or STATUS files. Only create files under `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/`. Use the existing release binary `/home/hi-z-k/Projects/mork-metta/target/release/mork-metta`, and `herdr-heavy` for measurements. Run measurements serially with a 10-second timeout. Compare VM and WAM using variants of `examples/peano.metta` with demo-peano K = 25, 50, 100, 200, 300 and expected output K+1, preserving the rest of the file exactly. Record input files, stdout, stderr, exit, elapsed time, peak RSS and expected-vs-observed status. Include at least two runs of each completed case. Read `src/wam/mork_space.rs`, `src/wam/prelude.pl`, `src/space/core.rs`, and `src/wam/lower.rs` as needed to investigate these ranked hypotheses: repeated match snapshots; duplicate checks; conversion/copy of growing terms; compiled-call overhead. Use measurements or narrowly scoped read-only observations to distinguish them; state evidence and concrete next experiment, not an unsupported diagnosis. No dependency installation.

Single verification command: `test -s /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/report.md`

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
