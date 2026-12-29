# 20: Higher-order calls and lambdas

**What to build:** Expressions made at run time can be called: a variable in head position ($f $x), partial application, and |-> lambdas. A runtime eval predicate in the prelude does this.

**Blocked by:** 19 (Types: typed evaluation and dispatch)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: curry, lambda, chain, partialdef
- [ ] No instantiation_error from arithmetic on a lambda argument
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All four named goldens pass: curry, lambda, chain, partialdef.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none.
