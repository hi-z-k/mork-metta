# 25: &self facts and match

**What to build:** Top-level facts are stored in &self, and match finds them with any pattern, giving one result per match.

**Blocked by:** 17 (Hyperon reduction rules)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: spaces, matchsingle, foldallspacecount
- [ ] match with nested patterns and repeated variables matches the oracle
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All three named goldens pass: spaces, matchsingle, foldallspacecount.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: Space order/multiplicity caveats remain under [wam-golden-parity/02](../../wam-golden-parity/issues/02-matespace.md).
