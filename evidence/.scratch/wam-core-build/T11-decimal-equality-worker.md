Use rust-best-practices. Work only in /home/hi-z-k/Projects/mork-metta-wam-integration. Modify only src/wam/lower.rs, src/wam/prelude.pl and tests/wam_metta.rs. Preserve all current changes, do not commit or publish. Other worker is editing mork_space.rs and mod.rs concurrently; do not touch them.

Fix VM parity for decimal values represented as '$dec'(Text) in quoted/stored data and Prolog floats produced by evaluation. Confirmed repro: with (canon 1.5), VM returns hit for !(let $x (+ 1 0.5) (match &self (canon $x) hit)) and true for !(let $x (quote 1.5) (== $x 1.5)); current WAM returns [] and False. Provide a consistent numeric-aware unification/equality strategy for space matches and ==, test, case, including nested data and repeated variables, preserving exact decimal-vs-decimal comparisons and ordinary Prolog variable binding. Avoid approximate equality between distinct high-precision decimal values, preserve integer-vs-decimal VM behavior, existing snapshot order, and ordinary nonnumeric matching. Add VM-vs-WAM regression tests for confirmed examples, nested matching, test and case, distinct high precision values and variable binding. If this requires broader changes or a design decision beyond these files, stop and report a precise blocker; do not weaken tests.

Single verification command: CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --offline --features wam --test wam_metta
Wait for actual exit code and report it.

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
