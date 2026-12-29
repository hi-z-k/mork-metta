# 63 — Compare VM and WAM correctness, performance, and execution costs

Status: superseded

Remaining work moved to [Freeze the two WAM baselines and the VM reference](../../wam-component-profiling/issues/07-benchmark-baselines.md) and [Report results and rank WAM optimizations](../../wam-component-profiling/issues/10-report-and-rank-optimizations.md). Existing artifacts remain evidence from the original comparison.
Type: task
Blocked by: None

Use one application revision and one pinned WAM-Core revision. Start from the
latest verified integration candidate (`eec065f` at ticket creation). Record the
actual revisions, binary hashes, build flags, features, container image ID, CPU,
affinity, and commands. Use the existing parity container and `herdr-heavy`.

| Group | Workloads | Input sizes |
| --- | --- | --- |
| Compute | `fib`, `fibsmart`, `factorial` | At least three fixed sizes per program, including a case where startup is a small fraction of the run when feasible. |
| Space queries | `foldallmatch`, `foldallspacecount` | At least three fact counts. Include zero matches, selective matches, and a broad scan. Record expected match counts and fold results. |
| Scaling | `peano`, `permutations`, `scale` | At least three fixed sizes plus the original golden inputs. Begin with inputs both backends can finish. Measure where each reaches the 10-second cap. |

1. **Verify correctness.** Run the full golden harness on each backend with
   its existing ratchet and 10-second cap. For each benchmark size, check each
   backend against the golden file, an independent calculation, or an exact
   count and result invariant. Include small cases with fully known outputs.
   Normalize only backend output wrappers. Preserve answer order when it is
   part of the contract, and preserve duplicates in all cases. Record output,
   stderr and exit status. Report wrong results, crashes and timeouts by case.
2. **Measure end-to-end performance.** Use the same uninstrumented release
   binary in both modes. Run one case at a time with one warm-up per backend
   and at least seven measured pairs per size that completes correctly.
   Alternate VM-first and WAM-first order. Fix the inputs after a pilot run
   and retain all measured samples. Record wall time, user/system CPU time and
   peak RSS from the same invocation. Report medians, spread and paired
   runtime ratios for correct, complete pairs only. Use the 10-second cap
   for the main matrix and a separate 120-second diagnostic cap on cases that
   time out. Retain partial results and report both caps explicitly.
3. **Explain where time goes.** Profile both backends in separate runs at
   representative small, medium and near-limit sizes. Measure startup/load,
   execution and output when available. On the VM, inspect bytecode dispatch,
   calls and backtracking. On WAM, inspect lowering, code installation,
   query execution, choice points and answer conversion. On both, measure
   MORK operations, result counts and time spent converting terms at the
   storage boundary where applicable. Sample CPU hotspots and capture
   allocation or GC statistics where exposed. Quantify instrumentation
   overhead, keep nested times distinct from totals, and identify missing
   metrics. Adapt the process capture from
   [timeout ticket 15](../../wam-timeout-fixes/issues/15-profile-capture-harness.md)
   and reuse the WAM phase design from
   [timeout ticket 16](../../wam-timeout-fixes/issues/16-profile-wam-phases.md).
4. **Verify and report.** Prove capture, result checking and profiling on a
   small case before running the matrix. Keep raw samples and profiles, a
   fixed input manifest, generation commands, and a reproducible run command.
   Report the full golden verdicts, time and memory by workload and size,
   correctness exclusions, and the measured phases that explain major gaps.
   Independently rerun one representative case per group. Report a winner
   per workload only where correctness and measurements support it.

## Experiment tickets

The following tickets specify the protocol, component coverage, collection and Markdown deliverables. Ticket 63 closes after the Markdown reports and reproducibility checks are delivered for review.

- [64 — Freeze the experiment protocol and correctness cases](64-experiment-protocol.md)
- [65 — Inventory and test each execution component](65-component-coverage.md)
- [66 — Run and independently verify the benchmark matrix](66-paired-benchmark-runs.md)
- [67 — Report correctness, performance and component strengths in Markdown](67-markdown-results.md)
