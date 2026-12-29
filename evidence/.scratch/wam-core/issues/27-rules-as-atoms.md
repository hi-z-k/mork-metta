# 27: Rules as atoms

**What to build:** An = rule is also an atom in &self: add-atom of a rule defines a function, remove-atom of a rule removes it, and match can find rules.

**Blocked by:** 26 (add-atom and remove-atom on facts)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: functionremoval, functionremovalspec, selfprog, spacefunction
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All four named goldens pass: functionremoval, functionremovalspec, selfprog, spacefunction.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: Cross-copy rule consistency was not re-verified; see [wam-golden-parity/02](../../wam-golden-parity/issues/02-matespace.md).
