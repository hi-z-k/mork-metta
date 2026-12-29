# 21: eval, call, reduce and quote variants

**What to build:** The MeTTa operations eval, call, reduce, quote and their -before/-within/-after variants give the same results as the oracle.

**Blocked by:** 20 (Higher-order calls and lambdas)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: callquoteevalreduce, callquoteevalreduce2, eval
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All three named goldens pass: callquoteevalreduce, callquoteevalreduce2, eval.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none.
