# Full WAM profile for tickets 10–14

Use a clean detached checkout of app cc8207d with Core 82d2901. Profile the existing candidate only as a separate build. Keep instrumentation in isolated checkouts and save the patch with each run. Use release settings from the parity container. Record the image ID, toolchain, CPU, binary and input hashes, git revisions and source diff, exact commands, stdout/stderr, exit status and raw samples. Serialize runs through herdr-heavy.

For each probe, alternate plain and instrumented runs for three pairs after a warmup. Record wall/user/system time and peak RSS. Compare outputs and report instrumentation overhead. Keep the unchanged golden inputs under the 10 s gate. Use explicitly labeled diagnostic runs with a 120 s cap, and reduced inputs for completed profiles when full runs exceed that cap. Flush counters periodically for capped runs and label partial totals. Separate cold startup from work using a minimal startup probe. Use sampled stacks if a profiler is available. This host currently has no perf executable, so instrumented phase timers and counters are the required path.

| Ticket | Inputs | Profile and decision |
|---|---|---|
| 10 | Peano K150 and unchanged K300, isolated ground hit/miss and variable probes | Count calls and rows by shape. Time input conversion, trie lookup or snapshot traversal, return conversion, heap write and unification. Estimate the removable cost of an existence path before changing Core or lowering. |
| 11 | Permutations K6/K7 first answer and exhaustion, Scale load-only and load plus each of the five original query shapes | Count trie candidates visited, rows returned, conjunction attempts and copied cells. Measure first answer at evaluator yield and completion separately. For Scale, time load and each query within the process and record RSS. Compare answer order and multiplicity against the plain build. |
| 12 | Hyperpose full search and mixed once separately, plus unchanged fixture | Trace per branch and round budgets, consumed steps, restarts, completions and result delivery. Measure first answer and exhaustion separately. Distinguish actual replay from nominal budget overlap. Check order, errors and visible writes before proposing scheduler changes. |
| 13 | Scale 100k and 1M writes with no-write controls, Matespacefast K13/K19 with and without writes | Count add and rule dispatch separately. Time Core input, hook conversion, insertion and remaining evaluation. Use capped samples as lower bounds. Estimate how much wall time ordinary atom conversion could remove. |
| 14 | Unchanged Holbenchmark plus paired map, fold, repeated apply and polynomial probes | Count generic dispatch by target/arity, arithmetic guards, heap cells and allocations. Time dispatch, evaluation and result construction. Compare generic/direct probe outputs and RSS. Then measure the compiler prototype on the unchanged fixture. |

Timers should cover disjoint phases where possible. Document inclusive timers and keep their totals separate. Report counts per fixture, wall time ranges and median, outputs, and the time each proposed change could plausibly save against the 10 s target. Record which measurements failed and why. Historical runs are supporting evidence because their binary and instrumentation differ.

## Execution order

1. Implement the capture harness in ticket 15.
2. Start ticket 16 independently. Use the ticket 17 evaluator capture path if ticket 15 is still under repair.
3. Ticket 17 met the timing gate in isolation. Review and verify the measured patch on the integration checkout.
4. Keep runtime changes for tickets 10–13 gated on the measured contribution and semantic checks.
