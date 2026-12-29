# 18: Types: declarations and get-type

**What to build:** Type declarations (: name type) and arrow types (-> A B) are kept by the WAM backend, and get-type returns the declared or inferred type, the same as the oracle.

**Blocked by:** 17 (Hyperon reduction rules)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: functiontypes, parametric_types, recursive_types, recursive_types2
- [ ] Unknown atoms get the type the oracle gives
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All four named goldens pass: functiontypes, parametric_types, recursive_types, recursive_types2.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none; `get-type` inference beyond the goldens was not re-verified.
