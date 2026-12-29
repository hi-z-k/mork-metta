# 47: peano and permutations finish in 10 s (space-heavy)

**What to build:** The goldens `peano` and `permutations` finish inside 10 s on the WAM backend. `invertpeanoplus` has moved to ticket 50, because it is not slow: it does not stop.

**Measured (2026-11-26, release build, 30 s cap):**

| golden | VM | WAM |
|---|---|---|
| peano | 9.4 s, pass | > 30 s |
| permutations | 8.6 s, pass | > 30 s |

**Why this ticket waits for MORK:** both examples are space-heavy, not arithmetic-heavy.
- `peano` does `add-atom` plus `match &self (num $t)` 300 times, and `add-atom-no-duplicate` scans the space each time. That is O(n²) or worse on a store with no index.
- `permutations` is one large `match` with a `,` conjunction over 56 `(a != b)` facts.
Ticket 42 replaces the native store with MORK. Profiling the native store now would measure code that 42 deletes.

**Changes needed:**
- No profiler is installed (`perf` and `samply` are missing). Do not install one without the user's approval. Measure the growth curve instead: run `demo-peano` with K = 50, 100, 200 and 300, and `permutations` with 4, 6 and 8 elements. Write the times in this ticket and name the curve (n², n³ ...).
- Fix the biggest cause in the MORK hook path (for example, a ground-key lookup for `add-atom-no-duplicate`, or join order in a conjunctive `match`).
- If one example cannot reach 10 s, report the WAM, VM and Hyperon times. Do not raise the limit without the user's approval.

**Blocked by:** 42 (MORK is the only store)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] The growth table is saved in this ticket
- [ ] `peano` and `permutations` pass within 10 s, or each has measured times and the user's decision
- [ ] No golden file regresses

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/03-space-performance.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

`peano` and `permutations` still TIMEOUT at the checkpoint; `invertpeanoplus` PASSes. This remains performance work, not a verified feature.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-timeout-fixes/01-peano.md](../../wam-timeout-fixes/issues/01-peano.md), [02-permutations.md](../../wam-timeout-fixes/issues/02-permutations.md) and [07-peano-residual.md](../../wam-timeout-fixes/issues/07-peano-residual.md); measurement context in [wam-golden-parity/03](../../wam-golden-parity/issues/03-space-performance.md).
