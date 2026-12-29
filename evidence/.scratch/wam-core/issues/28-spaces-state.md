# 28: Named spaces and state

**What to build:** new-space and bind! make named spaces that match, add-atom and remove-atom can use. new-state, get-state and change-state! work.

**Blocked by:** 26 (add-atom and remove-atom on facts)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: spaces2, state
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

Both named goldens pass: spaces2, state.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none.
