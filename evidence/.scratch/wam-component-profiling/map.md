# Map WAM costs against the VM

Label: wayfinder:map

## Destination

A reproducible benchmark that compares the historical vendored Scryer WAM with the current WAM-Core/MORK integration and keeps the VM as the speed reference. Check every component, explain costs with Callgrind and native timings, and rank WAM optimizations by verified end-to-end gains.

## Notes

Use the backend and Core terminology in the [glossary](../../GLOSSARY.md). The agent owns planning decisions. Start from the pinned revisions and features in the [benchmark protocol](../wam-core/benchmark-63/PROTOCOL.md). Carry forward the [component inventory](../wam-core/benchmark-63/COMPONENT-INVENTORY-DRAFT.md) and the [multiple-query profile](../wam-core/benchmark-63/callgrind-02/REPORT.md). Keep provenance when moving to a newer revision and re-establish the baseline there. The consolidated tickets cover baseline selection, component probes, collection and reporting. Benchmark execution and optimization implementation follow the decisions in this map.

## Decisions so far

See the [MORK-WAM performance guide](PERFORMANCE-GUIDE.md) for candidate tickets 16–20, their dependencies and proposed comparison rules. These are planning items pending selection.

## Prior evidence

The earlier VM/current-WAM experiment, WAM phase work and historical comparison are retained as evidence. Their superseded issue files point to the consolidated scope. The [historical comparison notes](../wam-timeout-fixes/issues/09-performance-bisect.md) preserve the pre-MORK pins and intermediate cutover checkpoints. The [qualified VM/current-WAM analysis](../wam-core/benchmark-63/analysis-primary-qualified/ANALYSIS.md) covers the completed matrix and its timing limitations.

## Not yet specified

Which phase warrants deeper counters or a targeted experiment depends on the first comparable results. The exact optimization sequence depends on the measured fractions, the behavior of the affected callers, and whether ownership lies in the WAM backend, WAM-Core, MORK or a bridge.

## Out of scope

Optimizing the VM, porting features solely to manufacture a matched pair, and claiming the WAM backend wins on workloads outside the measured suite.
