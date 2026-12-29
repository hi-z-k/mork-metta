Use rust-best-practices. Work only in /home/hi-z-k/Projects/WAM-Core on branch wam-core. Modify only src/machine/system_calls.rs (sp_hadd, sp_hmatch and a small private exception helper) and tests/space_hooks.rs. Preserve existing staged changes. Do not commit or publish.

When an installed SpaceHooks add, remove, or matches callback returns SpaceHookError, throw the Prolog exception '$space_error'(Message) with Message an atom containing the exact Display string; do not turn it into ordinary failure. Keep missing hooks and invalid input behavior unchanged. Use MachineState::throw_exception and a functor stub with an interned message atom. Also propagate errors converting a returned snapshot to heap as '$space_error'(Message), preserving the existing resource error mechanism where applicable. Ensure dispatch does not overwrite exception control flow. Add integration tests using a failing hooks implementation to verify each callback yields LeafAnswer::Exception(Term::compound("$space_error", [Term::atom(expected)])), including distinct add, remove and match messages; preserve existing tests.

Single verification command, from that worktree: CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy cargo test --locked --offline --test space_hooks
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
