# 17: Hyperon reduction rules

**What to build:** Results follow the Hyperon oracle for the basic evaluation rules: a call with no matching rule returns the call unchanged; case on an empty result takes the Empty arm; definitions can come in any order and a rule can call a function defined later; a unit result prints as ().

**Blocked by:** 16 (Prefactor: builtin table and Prolog prelude)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: caseempty, listhead, nestedcons, holfunctions_intrinsicop, functionhead, booleansolver, caseconstrain, ifcasenondet, letext
- [ ] An integration test covers each rule
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All nine named goldens pass: caseempty, listhead, nestedcons, holfunctions_intrinsicop, functionhead, booleansolver, caseconstrain, ifcasenondet, letext.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none; per-rule tests beyond the goldens were not re-verified.
