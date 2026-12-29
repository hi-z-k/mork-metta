# Define complete backend component coverage

Type: task
Label: wayfinder:task
Status: superseded

Remaining work moved to [Design complete component probes and cost attribution](08-component-measurement-design.md).
Parent: [Map WAM costs against the VM](../map.md)

## Question

Audit the pinned source and reachable feature paths to turn the existing component inventory into a checked manifest. Give every component an owner, call site, supported modes, probe, oracle, phase and coverage status. Check the inventory against both top-level call paths and WAM-Core's executed extension and startup paths. What evidence closes each row, and which non-equivalent rows require separate characterization?

Use this starting matrix and split a row wherever it would hide distinct work.

| Component | Probe and control |
|---|---|
| Process startup and initialization | Empty CLI for both, library construction alone, then WAM-Core machine creation, built-in/library loading and MeTTa prelude installation separately |
| Source read, parsing, symbols and types | Input bytes and token count sweep, with parse-only and interned/miss/type-processing cases. Count actual parse passes |
| Compilation, lowering and installation | Fixed numbers of definitions at varying arity and recursion depth. Separate VM compilation and cache misses from WAM lowering, Core code generation and installation |
| Dispatch, calls, builtins and control | Direct and indirect calls, constant/no-op control, tight arithmetic loops, small and large numbers, higher-order dispatch, branch, failure and cut. Compare equal calls and results |
| Matching, unification, choice and search | Zero/one/many answers, nested terms, repeated variables, failing late bindings and backtracking. Sweep first, bounded and complete consumption |
| MORK space and state | Direct store baseline on identical data, then VM and MORK hook paths. Sweep insert/bulk insert/remove/exact/prefix/scan and selectivity. Attribute conversion, access, matching and state changes separately |
| Values and memory | Fixed shapes for atom/term conversion, clone and release, heap/stack/trail peaks, interning and backtracking reclamation. Count allocations/bytes and measure peak RSS separately |
| Answers and output | Empty, single and many answers. Compare eager collection, first and full consumption where supported, conversion, formatting and writes at equal answer counts |
| Imports, bridges and optional features | Cold and warm MeTTa import, Python and Prolog setup, calls with empty and large payloads, conversion and state sync. Validate optional or asymmetric paths individually |
| Caches, specialization and parallelism | Cache hit/miss/invalidation and WAM specialized versus generic paths. One-thread baseline and separate throughput with matched thread limits |
| Budgets, profiling and tracing | Success, cutoff and error paths, overhead enabled versus disabled, and graceful accounting. Cover missing facilities with source evidence |
