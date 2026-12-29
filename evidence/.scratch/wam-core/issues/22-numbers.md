# 22: Numbers: floats, big integers and math

**What to build:** Decimal numbers and integers of any size go through the fork and come back unchanged. Division, %, mod, every *-math function, min-atom and max-atom work.

**Blocked by:** 16 (Prefactor: builtin table and Prolog prelude)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] The fork accepts Float and big Integer terms in install, with a fork unit test
- [ ] Golden files pass: fibsmart, math, he_math
- [ ] Printed decimals match the oracle format
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

fibsmart, math and he_math pass, including printed decimals. Arbitrary-size integer patterns are not fully verified: the deferred big-integer collision is [56](56-deferred-big-integer-variable-collision.md).

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [56](56-deferred-big-integer-variable-collision.md).
