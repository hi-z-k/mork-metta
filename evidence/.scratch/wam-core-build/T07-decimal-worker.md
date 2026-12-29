Use rust-best-practices. Work in /home/hi-z-k/Projects/mork-metta-wam-integration on branch integration/wam-core-library. Modify only src/wam/lower.rs, src/wam/mod.rs, src/wam/mork_space.rs, src/wam/prelude.pl and tests/wam_metta.rs. Preserve existing changes and do not commit or publish.

Fix exact decimal parity for stored space atoms. Represent quoted decimal data as the internal Prolog compound '$dec'(CanonicalTextAtom), preserving dashu Decimal precision; in Lowerer::pattern use it when self.quoting and Expr::Number(Numeric::Dec). Keep existing integer and evaluated-number paths. Convert '$dec'(Text) in back() to Expr::Number(Numeric::Dec) with errors propagated, and in space_term convert Atom::Num(Numeric::Dec) into that representation, never f64. Ensure space_expr handles it through back(), and repr_cs_ renders it as its decimal text. Strings and ordinary values must remain unchanged. Take care that decimal patterns compare by canonical numeric value and work with nested expressions, match variables and removal. Check use of a matched decimal in arithmetic; preserve existing numerical behavior by converting the internal form to a numeric value at arithmetic operation boundaries, or stop and report if that requires a broader design. Add VM-vs-WAM regression tests for high precision stored facts, exact and distinct literal patterns, nested strings, add/remove, and matching decimals used in arithmetic. Tests must check observable outputs and preserve all existing tests.

Single verification command: CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --offline --features wam --test wam_metta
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
