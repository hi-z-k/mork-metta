# 44: MORK acceptance: goldens, cross-visibility, cost

**What to build:** Show that MORK on the WAM backend is complete. MORK is required, even if it gives no speed-up. Measure the cost, update the **Baseline**, and update the status file.

**Blocked by:** 43

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] The goldens matespace, matespace2 and matespacefast pass within 10 s, or each gets a measured time and a note on why not
  (This ticket owns the three matespace timeouts. The other timeouts are tickets 47, 48, 49 and 50.)
- [ ] No golden file regresses from the 89 baseline, and the **Baseline** goes up if more pass
- [ ] One test shows that atoms added on the WAM backend are visible to a MORK space query on the host, and the reverse
- [ ] Time per hook call is measured and written in the status file

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

Acceptance is partial: 94/103 with `matespace_small` FAIL and eight timeouts, including the matespace family. Cross-visibility and per-hook cost were not re-measured.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-golden-parity/02](../../wam-golden-parity/issues/02-matespace.md), [wam-timeout-fixes/03](../../wam-timeout-fixes/issues/03-matespace.md), and [wam-timeout-fixes](../../wam-timeout-fixes/issues/01-peano.md) tickets 01-07.
