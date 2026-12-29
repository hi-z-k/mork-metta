# Rank WAM optimization candidates by measured impact

Type: task
Label: wayfinder:task
Status: superseded

Remaining work moved to [Report results and rank WAM optimizations](10-report-and-rank-optimizations.md).
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: 04, 05

## Question

How should a profile become a prioritized WAM optimization? Rank by phase share in equivalent workloads and attainable end-to-end reduction, weighted by the declared workload mix, with coverage, effort and correctness risk. Separate ownership in the WAM backend, WAM-Core, shared MORK and bridges. Use bounded scenarios for prospective gains and a single-change before/after experiment to validate each claimed gain. Decide how to present changed bottlenecks after each accepted optimization.

Start with startup loading as a cold-path candidate and dispatch as a long-query candidate. The existing Callgrind evidence shows one initialization for the program and different instruction shares as query work grows. Neither supplies the normal wall-time phase fractions required to rank the actual changes.

Prerequisites

- [Separate startup, compilation and query execution](04-separate-phases.md)
- [Define performance evidence and the winning criterion](05-define-comparison-protocol.md)
