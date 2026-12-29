# 49: hyperpose_primes finishes in 10 s

**What to build:** The golden `hyperpose_primes` finishes inside 10 s on the WAM backend. It gives the right output now, but takes about 135 s.

**Measured (2026-11-26, WAM release build):**

| run | time |
|---|---|
| one `(prime? 5353725700019)` | 8.7 s |
| the 4 primes with `superpose` (no hyperpose) | 32.4 s |
| the full golden with `hyperpose` | about 135 s |
| VM, one `prime?` | crashes (core dump) after 38 s |

So there are **two** costs, and fixing only the hyperpose budgets cannot reach 10 s:
1. Base loop: each `prime?` runs `find-divisor` about 2.3 million times. 8.7 s / 2.3 M is about 3.8 µs per step. A compiled WAM loop with 3 arithmetic ops should take well under 0.5 µs. This cost must go down about 4x.
2. Hyperpose budgets (ticket 36): about 4x on top of the base loop.

**Changes needed:**
1. Find the per-step cost with a small file (`find-divisor` with a small n, timed for different n). Check: (a) the numbers are about 5e12, which fits in i64. Do they go through bigint (commit f0bddf1)? (b) is `find-divisor` compiled as a **Function predicate** with last-call optimization, or does the stack grow? (c) a type check or `eval_p` at each call?
2. Fix the base loop first. Measure again.
3. Then cut the budget overhead (larger budget steps, fewer rotations) without losing fair order.
4. If 10 s is not possible, report the times above after each fix, plus the Hyperon time. Do not raise the limit without the user's approval.

**Findings 2026-11-26 (T49a, see 49-measure.md):**
- Cost is linear in steps (no bigint path: lower.rs has no bigint handling in the arithmetic branch). Heap grows ~430 bytes/step (1 GB RSS for 2.3M steps): no heap reclaim.
- A trivial loop `(cnt (- $n 1))` also costs ~1.6 us/step, so the floor is the machine plus lowered control (`;`/`->`), not `find-divisor` itself. Reaching 10 s needs ~13x: unlikely without a machine-level change (GC or a cheaper lowering). Needs a user decision.
- Side fix: `%` was not lowered on the WAM (returned the unreduced list, so `find-divisor` never found a divisor). Fixed with `rem`; test `modulo_operator_evaluates`.

**Blocked by:** None

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] The per-step cost and its cause are written in this ticket
- [ ] `hyperpose_primes` passes within 10 s, or has measured times and the user's decision
- [ ] The hyperpose tests of ticket 36 still pass
- [ ] No golden file regresses

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/04-compute-performance.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

`hyperpose_primes` still TIMEOUTs at the checkpoint. This remains performance work; the expensive branch also times out on VM, so it is not a WAM-only regression.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-timeout-fixes/06-hyperpose.md](../../wam-timeout-fixes/issues/06-hyperpose.md); measurement context in [wam-golden-parity/04](../../wam-golden-parity/issues/04-compute-performance.md).
