# Define performance evidence and the winning criterion

Type: task
Label: wayfinder:task
Status: superseded

Remaining work moved to [Freeze the two WAM baselines and the VM reference](07-benchmark-baselines.md) and [Run and verify the three-configuration benchmark](09-collect-benchmark-evidence.md).
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: 03, 04

## Question

How will the uninstrumented experiment determine whether the WAM backend surpasses the VM? Specify a fixed suite and weights before collecting comparative results, including separate cold and warm workloads, representative workload sizes, completion budgets and public correctness criteria. Use paired randomized or balanced order over independent runs, comparable release configs and hardware, and report intervals and timeout/crash/unsupported rates. Specify the directional margin and a rule for regressions. Keep Callgrind instruction counts and phase timers attached to their own builds and runs.

Prerequisites

- [Define fair comparisons and answer checks](03-define-equivalence-and-oracles.md)
- [Separate startup, compilation and query execution](04-separate-phases.md)
