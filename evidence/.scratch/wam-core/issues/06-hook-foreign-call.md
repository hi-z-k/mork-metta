# 06: MeTTa builtins through one foreign call (hook H2)

**What to build:** one generic '$mork_call'(Name, Args, Out) builtin in the fork dispatches to a handler that mork-metta registers. The remaining MeTTa builtins (strings, println, etc.) are implemented in mork-metta.

**Blocked by:** 05

**Status:** wontfix (2026-11-25: superseded by 32)

- [ ] adding a builtin needs no fork change
- [ ] wam golden pass count goes up
