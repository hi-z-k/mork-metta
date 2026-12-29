# Profile scale, holbenchmark and hyperpose_primes

Status: complete
Blocked by: None

Refresh tickets 48, 49 and 51 against the published WAM-Core and new decimal-aware lowering. Measure independent input sizes, branch fairness, elapsed time and peak RSS; distinguish initialization, heap growth, per-step lowering and hyperpose overhead. Use the existing profiler tools if present; do not install dependencies without authorization.

Acceptance: the three cases pass within the unchanged 10-second limit or have reproducible measurements and a concrete remaining blocker; hyperpose fairness and all 92 passing goldens remain intact.


## Isolated measurements and remaining blockers (2026-12-04)

At 100,000 atoms, WAM load alone took 4.092 s and 119,900 KiB peak RSS; load plus collect took 5.390 s and 246,944 KiB. VM took 1.611 s / 22,068 KiB and 2.275 s / 150,252 KiB respectively. Each backend returned the same output hash. WAM query variants after the same load ranged 4.062–4.282 s. All scale sizes pass; this is a measured throughput and memory gap, not a 10-second correctness failure.

On `holbenchmark`, WAM's full map and polynomial checks passed in 7.801 s and 7.391 s; full fold passed in 5.963 s; apply passed in 0.977 s. Thus those checks pass in isolation, but running the combined original workload exceeds the harness's 10-second cap. The small map check has an observed false result on WAM and needs semantic isolation if it is in scope. For `hyperpose`, the reduced expensive control branch timed out on both VM and WAM; the cheap branch passed on both. WAM's reduced `once` query passed in 0.390 s while VM timed out, evidence that the measured expensive path is not a uniform WAM slowdown. Raw outputs are in `../diagnostics/probes/{compute,holbenchmark,hyperpose-confirm}/results.tsv`.

No change to query semantics or the time limit was made. An optimization needs a profiler breakdown of 100k insertion/conversion and of the combined benchmark sequence; the current end-to-end timings do not isolate a safe code target. The hyperpose expensive branch is also a shared complexity blocker rather than a WAM-only regression. Keep the ticket open until those costs are isolated or the performance objective is explicitly closed as measurement-only.

## Measurement-phase closure (2026-12-04)

The accepted reproducible-blocker criterion is met for all three workloads: 100k load/query and 1M direct-match timings establish the scale throughput gap and reproduce the unchanged 10s scale timeout; isolated holbenchmark components pass but their combined sequence exceeds the cap; and the reduced expensive hyperpose control times out on both VM and WAM while the cheap branch passes. The blocker is recorded as measurement-only because no isolated safe optimization target was established. Semantics and golden limits remain unchanged.

## Deep match result stack fix (2026-12-04)

The WAM `scale` crash was isolated to recursive destruction of the temporary `ast::Term` list produced from host match results. WAM-Core now drains deep ConsCell, Clause, and PartialString trees iteratively before returning from `sp_hmatch`, including the heap-write error path. Commit `82d2901fbfd72a4cdb905237edfa822bfff82127` is pushed to `origin/wam-core`; an independent review covered all AST variants and error paths. WAM-Core tests passed (128 tests across unit, embedding, host-call, CLI and space-hook suites), `cargo fmt --all -- --check` passed, and `cargo clippy --all-targets --all-features -- -D warnings` passed.

The integration now pins that commit. The Docker full golden reports 94/103 pass, 1 fail, 8 timeout, 0 crash. The 250,000-row `q-all` reproducer completes with `[done]` and `[true]` in 11.635 seconds including command startup, with no stack crash. This fixes the stack-overflow defect; it does not bring the 1,000,000-row `scale` workload under the unchanged 10-second golden cap. The scale performance gap, combined `holbenchmark`, and expensive hyperpose branch remain open and measured. Raw logs: `../diagnostics/golden-82d2901.log`, `../diagnostics/scale-stack/q-all-250000-82d2901.log`, and `../diagnostics/STATUS-wam-82d2901.md`.

Follow-up after the iterative-drop fix: the 1,000,000-row direct `q-all` reproducer now completes in 41.488s with `[done]` and `[true]` (exit 0), without the previous stack overflow. Peak RSS was not captured. The regular 10s golden still classifies `scale` as TIMEOUT, so the original acceptance limit remains unmet even though the reproduced crash at 1M is fixed. Log: `../diagnostics/scale-stack/q-all-1000000-82d2901.log`.
