Use rust-best-practices. Work in /home/hi-z-k/Projects/mork-metta-wam-integration on branch integration/wam-core-library. Modify only src/wam/lower.rs and tests/wam_metta.rs. Preserve existing changes; do not commit, publish, or weaken tests.

Fix the decimal fast-path bug in Lowerer::b_arith: a variable proven numeric by if_cond may still hold '$dec'(Text) when passed into a recursive f$num function, so do not bypass num_operand for non-integer terms solely because self.in_num_rule is true. Preserve the direct fast path for integer terms and do not change unrelated behavior. Add a regression comparing VM and WAM for: (= (countdown $n $x) (if (> $x 0) (if (<= $n 0) (+ $x 1) (countdown (- $n 1) $x)) 0)) with (val 2.5) and !(match &self (val $x) (countdown 1 $x)); include a recursive integer case as a regression for existing behavior.

Single verification command: CARGO_NET_GIT_FETCH_WITH_CLI=true GIT_TERMINAL_PROMPT=0 CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --features wam --test wam_metta
Wait for the actual exit code and report it.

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
