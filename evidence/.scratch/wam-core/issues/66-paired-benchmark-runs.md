# 66 — Run and independently verify the benchmark matrix

Status: superseded

Remaining work moved to [Run and verify the three-configuration benchmark](../../wam-component-profiling/issues/09-collect-benchmark-evidence.md). Existing artifacts remain evidence from the original comparison.
Type: task
Blocked by: 64, 65

Execute the frozen matrix one case at a time using herdr-heavy. Run golden correctness first. Validate every timed invocation against its oracle, record hashes of full outputs and preserve unexpected outputs. Record order, input hash, backend, repetition, exit status, correctness, timeout cap, wall time, user/system CPU, peak RSS and available counters. Keep cold process startup and repeated queries in an initialized process as distinct experiments.

Use the same uninstrumented release binary for paired VM and WAM timings. Collect profiles separately and quantify instrumentation overhead. Preserve raw runs, phase counters and sampling profiles with commands and provenance. Keep 10-second and 120-second observations separate. Retain partial outputs; treat timeouts as censored and report completion rates. Have an independent tester reproduce at least one case per group and a component attribution using the saved manifest. Record disagreements.
