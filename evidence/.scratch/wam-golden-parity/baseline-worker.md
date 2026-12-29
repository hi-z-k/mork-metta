Read-only baseline research for `/home/hi-z-k/Projects/mork-metta-wam-integration` branch `fix/wam-golden-parity`, revision 0d57d9f. Modify only files under `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/` and do not edit source or any STATUS files. Record the 11 cases and both backends using the already-built release executable `/home/hi-z-k/Projects/mork-metta/target/release/mork-metta`, with 10 second limit per case. For each combination capture stdout, stderr, exit status, elapsed time, maximum RSS and verdict against `tests/golden/<case>.expected` using the golden harness normalization. Cases: matespace_small python torch holbenchmark hyperpose_primes matespace matespace2 matespacefast peano permutations scale. Write a machine-readable baseline.tsv with one row per case/backend and per-case output files in the allowed scratch directory. Record system Python and torch availability read-only, without downloading or installing. Validate the binary is the release binary from the last cutover gate. Do not run parallel benchmark cases; no background jobs. Report case results and command exit codes.

Single verification command: `test "$(wc -l < /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/baseline.tsv)" -eq 23` (22 rows plus header).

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
