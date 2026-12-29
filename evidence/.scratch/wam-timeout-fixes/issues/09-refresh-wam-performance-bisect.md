# Rebase the WAM performance bisect on the current implementation

Status: superseded

Remaining work moved to [Freeze the two WAM baselines and the VM reference](../../wam-component-profiling/issues/07-benchmark-baselines.md). The prior pause on bisecting remains in effect. See the [historical comparison notes](09-performance-bisect.md).

Carries forward [ticket 51](../../wam-core/issues/51-perf-wam-step-cost.md) and [T51g](../../../plans/wam-core/specs/T51g.md). The old experiment compared hand-written Prolog variants and found costs from arithmetic temporaries, guards, and heap growth on the historical fork. The arithmetic fusion and numeric recursion changes are ancestors of the current integration (`338ba47`, `f1207fc`). Treat the old timings and bytes per step as historical data.

1. Freeze one release container, fixture set, integration source checkpoint and published Core pin. Start with `tests/wam_perf_probe.rs` and the original fd variants. Compare plain Prolog, lowered MeTTa, and the full hyperpose workload. Record elapsed time, steps and reported heap growth or peak RSS where available. Use a separate set of fixtures for Peano and scale so MORK host work is visible.
2. For source history use `f1207fc` to `0d57d9f` as the pre/post MORK cutover comparison, followed by the captured integration checkpoint. Separate a mork-metta commit change from a WAM-Core pin change where compatible. Document build exclusions and storage differences. For the writer use paired builds with identical integration source.
3. Use `git bisect run` only if a named probe has proven fast and slow revisions with the same expected result and a stable threshold. The harness should capture the raw results and return 125 for a revision it cannot classify. If both endpoints were already slow, report the controlled comparison and avoid claiming a first bad commit.
4. Deliver a table with revisions, exact commands, repeat timings and separate explanations for lowered code, heap growth and MORK calls. Link the reduced and full workloads in the appropriate timeout tickets. Keep any memory-management design separate until the current measurements justify it.

The first pass records the exact historical and current pins, the verified parity checkpoint, the probe limitations, and the criteria for classifying a commit. It found no validated fast and slow pair. [Comparison matrix and runner contract](09-performance-bisect.md)

The historical Linux metadata retry passed offline after Cargo fetched locked dependencies into a scratch registry. The historical executable still needs to be verified. [Metadata output](../history-a/metadata-retry.json)
