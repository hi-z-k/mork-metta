# Report results and rank WAM optimizations

Type: task
Label: wayfinder:task
Status: open
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: 08, 09

## Question

Define the evidence required to turn measurements into an optimization order. Deliver Markdown results, component attribution and reproduction instructions with pair or block counts, dispersion, uncertainty, correctness and coverage gaps. Show historical WAM versus current WAM, and each WAM versus the applicable VM reference. Label confounded whole-integration changes and separate them from one-factor evidence. Report cold startup and warm query behavior separately.

Rank each candidate by observed native wall-time share on the declared workload mix, plausible removable fraction, estimated end-to-end savings, engineering effort and correctness risk. Identify the owning layer, a representative case and a counterexample. Use Callgrind stacks to locate the work, never to infer wall-time shares directly. Require one-change before/after validation, the same oracle, and the agreed regression gates before reporting realized gains. Recompute the order after each validated improvement. Apply the predeclared winning criterion when comparing WAM with the VM. Keep the original Markdown-first review and defer the paper to the user's template.

## Tool evidence for each candidate

Link the native process timings or Criterion.rs samples that quantify the impact, the phase timing that places it in the workload, and the annotated Callgrind path that identifies the code. Use KCachegrind to inspect callers and callees. Include `perf stat` or DHAT evidence when the candidate targets hardware stalls or allocation behavior and the relevant measurements were collected. [Callgrind and KCachegrind](https://valgrind.org/docs/manual/cl-manual.html).

Prerequisites

- [Design complete component probes and cost attribution](08-component-measurement-design.md)
- [Run and verify the three-configuration benchmark](09-collect-benchmark-evidence.md)
## Progress update — 2026-12-16

Preliminary findings are in ../RESULTS.md and ../PERFORMANCE-GUIDE.md. Update the final ranking after remaining optimization and correctness work.

## Plan

This ticket writes the ranking after evidence exists. It does not invent a speedup.

### Already done

- `../RESULTS.md` and `../PERFORMANCE-GUIDE.md` hold exploratory notes.
- The 2026-12-14 fact-load table is the only three-role result with saved raw files.

### Remaining work

1. Add a ranking table with columns: ticket, workload, baseline MORK-WAM time, candidate time, VM time, ratio versus MORK-WAM, ratio versus VM, answer check, evidence path, decision (`keep`, `revise`, `stop`, `not measured`).
2. Fill the fact-load row from `bench-20261214T180053Z`. Decision for direct loading on fact-heavy files: `keep as exploratory` until cross-chunk multiple-answer behavior in ticket 17 is tested. Do not call it a VM win.
3. Leave startup, query reuse, match copy, and numeric loop as `not measured`.
4. Separate whole-process time from a claimed component. Say when startup still dominates, as it does on the facts-only case (about 0.45 s versus 0.04 s on the VM).
5. Recompute the table after each later ticket finishes its own run. Do not average runs from different stores.

### Done when

The table matches the saved files, and a reader can see which optimization changed which workload.
