# Run and verify the three-configuration benchmark

Type: task
Label: wayfinder:task
Status: open
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: 07, 08

## Question

Specify the acceptance contract for collection and verification. Start with golden correctness and known oracle checks, then run balanced orders over independent blocks for comparable cases. Preserve partial output, failures, timeouts, crashes, unsupported cases and host-load telemetry. Keep different timeout caps in distinct summaries. Use a native release build for timing and separate runs for scoped instrumentation and Callgrind. Record exact commands, revisions, image, input and binary hashes, sample order, wall/user/system CPU, peak RSS and output hashes.

Reconcile the completed VM/current-WAM matrix and its replacement runs. Reuse only samples whose build, inputs and protocol qualify for the comparison in question. Historical WAM needs its own run. A complete three-way comparison requires fresh balanced blocks wherever the existing paired data cannot support that claim. Flag interference according to the applicable protocol, retain original data and track whole-block replacements. Independently reproduce representative cases and an attribution using the saved commands. When an unmatched cell cannot run, record the reason and retain its coverage row.

Inputs: [completed primary run](../../wam-core/benchmark-63/runs/ticket66-primary-20261208T155500Z/run_metadata.json), [qualified analysis](../../wam-core/benchmark-63/analysis-primary-qualified/ANALYSIS.md), [replacement policy](../../wam-core/benchmark-63/REPLACEMENTS.md).

## Tools and run artifacts

- Use the [process runner](../../wam-core/benchmark-63/runner.py) and [oracle checker](../../wam-core/benchmark-63/checker.py) as the basis for the formal three-configuration CLI matrix. Preserve the scheduled order, raw outputs and per-run resource metrics.
- Save Criterion.rs samples for the prepared library probes and `Instant` records for phase boundaries. Capture the raw scoped Callgrind files and annotated call trees from matched inputs. [Criterion](https://docs.rs/criterion/latest/criterion/struct.Bencher.html), [Instant](https://doc.rust-lang.org/std/time/struct.Instant.html), [Callgrind](https://valgrind.org/docs/manual/cl-manual.html).
- Save `perf stat` counter output when the host permits it. Collect DHAT on targeted allocation probes. Use Gungraun only if stable probes need repeatable instruction-count regression checks. [perf stat](https://man7.org/linux/man-pages/man1/perf-stat.1.html), [DHAT](https://valgrind.org/docs/manual/dh-manual.html), [Gungraun](https://github.com/gungraun/gungraun).

Prerequisites

- [Freeze the two WAM baselines and the VM reference](07-benchmark-baselines.md)
- [Design complete component probes and cost attribution](08-component-measurement-design.md)
## Progress update — 2026-12-16

Multiple three-role runs are available. The audited 20,000-fact direct-loading run is in ../ground-fact-install-17/results/bench-20261214T180053Z/. Complete the remaining workload coverage and acceptance checks.

## Plan

This ticket stores comparable runs. It does not rank optimizations.

### Already done

- Several three-role runs exist. The fact-load run with raw outputs is `../ground-fact-install-17/results/bench-20261214T180053Z/`.
- That run checked 195 outputs. Direct fact loading was faster than the stack-fixed MORK-WAM on fact-heavy cases. The VM stayed faster. The rule-call control did not speed up.
- Host governor was `powersave`. Five samples in the facts-only case had load1 above 2.0 after the sample.

### Remaining work

1. Do not rerun the 20,000-fact three-way comparison unless the binary, pin, or harness changes. Cite `bench-20261214T180053Z` as the fact-load evidence and keep its caveats.
2. After ticket 18 has a candidate binary, run one query-preparation comparison on a host whose one-minute load stays under 2.0. Save raw stdout, stderr, and provenance in a new directory. Stop before the first sample if load is already high.
3. After ticket 16 has a candidate, run one cold empty-process comparison the same way.
4. Do not start ticket 19 or 20 collection until each has a single-change binary and a passing answer check.
5. Record every failed or noisy run. Do not delete it to improve the median.

### Done when

Fact-load evidence is cited with its limits, and any new optimization has its own raw directory that a second person can recompute.
