# 26: add-atom and remove-atom on facts

**What to build:** add-atom and remove-atom change &self while the program runs and return (). Later match calls see the change.

**Blocked by:** 25 (&self facts and match)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: once, cut, matchnested, matchnested2, mettaset, metta4_prog
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All six named goldens pass: once, cut, matchnested, matchnested2, mettaset, metta4_prog.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none.
