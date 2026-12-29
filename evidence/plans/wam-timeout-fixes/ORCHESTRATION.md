# Ticket execution

Run time measurements in separate CPU slots. Keep the experimental changes in scratch until the measured effect and existing behavior are verified. The 10-second golden limit and expected answers are the acceptance checks.

| Work | Assigned scope | Next decision |
| --- | --- | --- |
| 01 and 07, Peano | Compare the ground-check workload with a loop control. Profile the residual at the Core input, callback and output stages and at Prolog unification. | Use per-stage counts to choose a prototype. The current heap writer alone leaves K=300 above the limit. |
| 02, permutations | Separate enumeration from storing ordered output. Check the current lowered goal and count the work in the conjunction. | A count-only path would save result storage and list traversal. Require proof that it still runs the same goals and preserves effects, exceptions and snapshot semantics. |
| 03, Matespace | Distinguish rewrite and collection costs for the three cases. At K=20, matespace2 rewrite alone took 1.671 s versus 1.750 s with collection in one probe per case. | Profile rewrite mutations and matches. Keep evaluation order and multiplicity checks separate from timing. |
| 04, scale | Split insert execution, host calls and final query into measured phases at 100k and 1M. | Use storage and Core counts to decide where batching or representation work can pay off. |
| 05, Holbenchmark | Run the corrected reduced cases and partition the combined full sequence by map, fold, apply and polynomial evaluation. | Optimize the measured dominant path after checking the combined workload and each expected result. |
| 06, Hyperpose | Compare cheap-only and mixed reduced inputs, then count scheduler rounds and repeated inferences on the original fixture. | Four reduced runs passed. Their wall times were close, so scheduler retries on the full input still need direct evidence. |
| Final validation | Run the full parity suite on an exact checkpoint after accepted changes. Inspect all 103 case outcomes and record the logs. | Keep open while fix tickets are open. Checkpoint validation is an interim result. |
| 08, PR layers | Validate local patches on `origin/unstable` ancestry. The final tree must match `2381b92b`. | Use the build results to review the stack before cutting branches. |
| 09, bisect | Freeze a common correctness-checked probe and build historical and current revisions. Linux dependency resolution now passes for the historical checkout. | Begin Git bisect after fast and slow revisions are reproducible with the same answer. |

## Checkpoint validation

The golden foundation passed its parser test after retrying with a writable copy of the registry cache. The WAM/MORK foundation passed all 35 focused tests. The bridge/import layer and golden evidence layer share the same application code. Their final checkpoint passed 194 tests, with seven ignored. Each of the 103 WAM golden classifications matched the saved baseline: 94 passes, one failure, eight timeouts, and no crashes. [Test results](../../.scratch/wam-timeout-fixes/layer-verify/logs/verified-results.tsv)

Historical Cargo dependency fetch and Linux offline metadata both passed after using a scratch registry. Historical executable timing remains pending. The original timeout cases and final validation task remain open.

## Implementation pass

- The local PR split is complete. Four branches reproduce the parity tree. The first layer's VM golden run passed its ratchet with 75 passes.
- Three scratch timeout changes passed all 194 release tests, seven ignored. The golden remained 94 passes with eight timeouts. Reduced timing pairs gave no consistent speedup. The application working tree retains its existing changes.
- The corrected Holbenchmark fixtures passed in isolation. The instrumented Hyperpose golden hit 10 seconds after all four branches were queued to retry in each of four completed rounds.
- The historical executable passed the divisor smoke and reduced Peano checks. Neither Peano revision crossed the 10-second boundary.

[Implementation and logs](../../.scratch/wam-timeout-fixes/implementation-pass/REPORT.md)
