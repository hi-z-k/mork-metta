# 16: Prefactor: builtin table and Prolog prelude

**What to build:** The MeTTa compiler finds each builtin operation in one table instead of one long match. The fork loads a small Prolog prelude (helper predicates and library(lists)) when the WAM backend starts. Later tickets add a table row and prelude predicates; they do not grow the match.

**Blocked by:** 15 (Golden ratchet for the WAM backend)

**Status:** done

- [ ] Every existing builtin (if, arithmetic, comparisons, test, and/or/not, let, let*, case, superpose, collapse, once, quote, Empty, is-var) dispatches through the table
- [ ] The prelude loads once per WAM instance
- [ ] All unit and integration tests pass
- [ ] The ratchet stays at 26 or more
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)
