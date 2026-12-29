# 48: scale and holbenchmark finish in 10 s

**What to build:** The goldens `scale` and `holbenchmark` finish inside 10 s on the WAM backend.

**Measured (2026-11-26, release build, 30 s cap):**

| golden | VM | WAM | speed-up needed |
|---|---|---|---|
| scale | 21.0 s | 24.0 s, gives output | about 2.5x |
| holbenchmark | > 30 s | 20.3 s, gives output | about 2x |

The WAM already finishes both. The gap is a constant factor, not a missing feature. The WAM already beats the VM on `holbenchmark`.

**Changes needed:**
- No profiler is installed. Do not install one without the user's approval. Instead, time each `!` line on its own (split the file, as in ticket 50) and find the slowest line. Then shrink its input to get a growth curve.
- Check these known costs: (a) a type check at each call, (b) arithmetic through bigint when the numbers fit in i64, (c) `collapse` that copies big lists, (d) calls that go through the prelude evaluator (`eval_p`) instead of a compiled **Function predicate**.
- Fix the biggest cause. Write the before and after times here.
- If one example cannot reach 10 s, report the WAM, VM and Hyperon times. Do not raise the limit without the user's approval.

**Blocked by:** None. Run it after ticket 49 if both work on the same cost, because 49 has the cleanest test case for per-call cost.

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Per-line times are saved in this ticket
- [ ] `scale` and `holbenchmark` pass within 10 s, or each has measured times and the user's decision
- [ ] No golden file regresses

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/04-compute-performance.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

`scale` and `holbenchmark` still TIMEOUT at the checkpoint. Isolated components pass, but the combined workload does not; this remains performance work.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-timeout-fixes/04-scale.md](../../wam-timeout-fixes/issues/04-scale.md) and [05-holbenchmark.md](../../wam-timeout-fixes/issues/05-holbenchmark.md); measurement context in [wam-golden-parity/04](../../wam-golden-parity/issues/04-compute-performance.md).
