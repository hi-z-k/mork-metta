# Choose Callgrind and timing tools

Type: research
Label: wayfinder:research
Status: superseded

Remaining work moved to [Design complete component probes and cost attribution](08-component-measurement-design.md).
Parent: [Map WAM costs against the VM](../map.md)

## Question

Which timing library, scoped phase clock and Callgrind settings should be used on the same workload harness? Verify setup exclusion, wall versus CPU clocks, collection boundaries, debug symbols, output formats and compatibility. Compare Criterion.rs with iai-callgrind and explain where an external process clock remains necessary.
