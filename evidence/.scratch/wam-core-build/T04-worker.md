Independent release verification. Source edits are out of scope. The only repository artifacts the existing harness may update are /home/hi-z-k/Projects/mork-metta-wam-integration/tests/golden/STATUS-wam.md and passing-wam.txt. The exact script also writes T04-wam.stdout, T04-wam.stderr and T04-benchmark.tsv in /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/ and uses temporary benchmark files. Do not alter baselines, expected results, scripts, source, branches or commits. The script runs the existing WAM golden harness in release mode, stops if its 92-pass and per-case checks fail, and compares the VM and WAM-Core with the same release executable and inputs. On success report the exit code, golden counts and benchmark table.

Single verification command: herdr-heavy bash /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T04-check.sh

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
