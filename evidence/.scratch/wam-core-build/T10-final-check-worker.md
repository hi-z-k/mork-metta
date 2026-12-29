Read-only verification of source in /home/hi-z-k/Projects/mork-metta-wam-integration, branch integration/wam-core-library. The golden harness may update tests/golden/STATUS-wam.md; leave and report its actual diff. The benchmark may write only /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T10-benchmark.tsv. Do not modify other source, commit, publish or install. The current WAM-Core dependency is pinned to 36974932a0918a55357917d7b70326918d509667. Run the following exact command, wait for all foreground/background work to finish, report actual exit code, all test summaries, golden pass/fail/timeout counts and benchmark output. Keep golden thresholds and tests unchanged.

Single verification command: herdr-heavy bash -c 'bash /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T05-check.sh && python /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/benchmark-release.py /home/hi-z-k/Projects/mork-metta/target/release/mork-metta /home/hi-z-k/Projects/mork-metta-wam-integration > /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T10-benchmark.tsv && cat /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T10-benchmark.tsv'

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
