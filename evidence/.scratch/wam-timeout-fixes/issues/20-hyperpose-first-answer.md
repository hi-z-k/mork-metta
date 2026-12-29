# 20 — Prototype earlier Hyperpose result delivery
Status: ready-for-human
Approval: pending

The mixed once probe took 84.354 s plain. The trace found a completed cheap branch while the round still had other work. Full search took 45.284 s. Replay estimates from capped instrumented trials are partial.

In src/wam/lower.rs recognize once directly consuming hyperpose. In src/wam/prelude.pl add a dedicated first-answer path, initially restricted to branch goals proven pure and unable to raise observable errors. Keep branch order and inference budgets identical. Within each round, return the first answer from the earliest eligible completed branch as soon as the existing scheduler would select it. Use existing scheduling for uncertain goals, nested budgets and exhaustive demand.

Check ties, branches with zero or multiple answers, starvation, writes and exceptions before and after a cheap answer. Compare raw answers, errors, first-answer latency, rounds and peak RSS on mixed-once, full-search and unchanged hyperpose_primes. Stop if the proof excludes the measured hot path or if output or error order changes. Resuming suspended branches would require a separate Core design. Early delivery alone has no demonstrated full-example timeout win.

Use the [profile report](../diagnostics/full-profile/REPORT.md) and [raw measurements](../diagnostics/full-profile/matrix-run-1/results.tsv). Build baseline and candidate from the same integration revision in the parity container. Serialize trials under herdr-heavy. After warmup, alternate three baseline/candidate pairs and record raw outputs, exit codes, binary hashes, wall time and peak RSS. Count a timeout as fixed only when the unchanged golden example passes all three candidate runs under 10 s with matching answers and no new golden regressions.
