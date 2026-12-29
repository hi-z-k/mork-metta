# 64 — Freeze the experiment protocol and correctness cases

Status: superseded

Remaining work moved to [Freeze the two WAM baselines and the VM reference](../../wam-component-profiling/issues/07-benchmark-baselines.md) and [Run and verify the three-configuration benchmark](../../wam-component-profiling/issues/09-collect-benchmark-evidence.md). Existing artifacts remain evidence from the original comparison.
Type: task
Blocked by: None

Pin application and WAM-Core revisions, release binary hash, feature flags, compiler, CPU affinity, frequency policy, RAM and background load. Use identical dependencies for both backends. If a host dependency fails, switch both to the same Docker image by digest, using the existing parity image where available. Smoke-test Python, Torch and Prolog imports. Record the Docker command, mounts and resource limits, and assess profiler permissions before collection.

Use all eight workloads in 63 and the component inventory in 65. Pilot small, medium and near-limit inputs, then freeze input bytes, generator seeds, independent expected values, size grid and commands in a manifest. Include empty, singleton, duplicate, no-match, many-answer and ordered-answer cases where relevant. Define expected failures and permitted output normalization. Use a deliberately wrong answer to test the checker.

Before collecting results, save PROTOCOL.md. Specify wall time as primary, CPU and peak RSS as secondary, plus throughput and first-answer latency where applicable. Set a practical difference threshold (default 5%). Predeclare fixed pair count from pilot variability, at least seven per cell, balanced VM-first/WAM-first order across independent blocks using a recorded seed, timeout rules, and criteria for a repeat after machine interference. Preserve every original sample. Keep pilot data out of final estimates.
