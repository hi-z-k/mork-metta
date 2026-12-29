# Separate startup, compilation and query execution

Type: task
Label: wayfinder:task
Status: superseded

Remaining work moved to [Design complete component probes and cost attribution](08-component-measurement-design.md).
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: 01, 03

## Question

Specify paired probes for cold process, initialized machine, loaded program, first query, repeated query and teardown. Decide fixture setup and reset boundaries for stateful queries. Record phase wall time, optional CPU time, instruction counts and operation counts.

Use fresh process trials for startup and one machine per process for repeated queries. Add outer phase boundaries for file read/parse, process versus backend initialization, load/lower/compile/install, execution and output. Use separate counters or narrowly scoped follow-up profiles for dispatch, unification, PathMap, conversions, allocation and bridge work. Include nested and parallel accounting rules, and a probe to quantify instrumentation overhead against the same uninstrumented build.

Prerequisites

- [Choose Callgrind and timing tools](01-choose-profiling-tools.md)
- [Define fair comparisons and answer checks](03-define-equivalence-and-oracles.md)
