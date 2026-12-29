# 24: Meta operations

**What to build:** repr, println!, =alpha, alpha-unique-atom, is-expr and get-metatype give the same results as the oracle.

**Blocked by:** 20 (Higher-order calls and lambdas)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: repr, test_alpha_unique_atom, meta_types
- [ ] println! output order matches the oracle
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All three named goldens pass: repr, test_alpha_unique_atom, meta_types.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none.
