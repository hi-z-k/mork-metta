# 65 — Inventory and test each execution component

Status: superseded

Remaining work moved to [Design complete component probes and cost attribution](../../wam-component-profiling/issues/08-component-measurement-design.md). Existing artifacts remain evidence from the original comparison.
Type: task
Blocked by: 64

Inventory the pinned application's shared, VM and WAM paths and the WAM-Core paths actually used by MeTTa. Map each subsystem to its source, entry point, equivalent operation, correctness oracle, probe and measurement. Expand the inventory when inspection finds additional components. Mark each row measured, shared, backend-specific, unsupported, blocked or unobservable, with evidence and an explicit residual gap.

| Component | Controlled experiment |
|---|---|
| CLI, parsing, symbols, types and initialization | Empty program, parse/load-only and repeated evaluation. Vary source size and symbol reuse. Verify parsed or observable program behavior. |
| Compilation and installation | Vary rule count and arity. Measure VM bytecode compilation and WAM lowering and installation, then query already-loaded rules. |
| Dispatch, builtins and control flow | Vary direct, dynamic and higher-order calls, recursion, arithmetic, big integers, lists, type dispatch, branch success and failure. Verify exact values. |
| Matching, unification and search | Vary term depth, bindings, branching and selectivity. Check failures, duplicates and order. Measure first answer and all answers, choice points and backtracking. |
| MORK space and state | Vary fact count and hit rate for add, remove, exact match, variable match, iteration and folds. Test rule visibility and named spaces. Measure shared store time and each backend's conversion time separately. |
| Representation and memory | Vary nesting, term size, sharing and lifetime. Measure construction, copying, reclamation, allocation pressure, peak RSS and available GC counters. |
| Answer handling and output | Hold computation fixed and vary answer count and size. Verify contents while measuring enumeration, conversion, formatting and output. |
| Imports, bridges and optional paths | Exercise MeTTa imports, Python and Prolog calls, mutation, errors, and optional plugin/profile behavior. Compare a minimal call with one carrying data. Report feature availability and isolate external library costs where measurable. |

Use matched inputs and outputs in microbenchmarks, vary one factor at a time, and connect each apparent advantage to an end-to-end case. Include empty/no-op controls and plain versus instrumented measurements. Report units per call, fact or answer alongside total cost, conversion overhead and uncertainty. Document shared code and inclusive versus exclusive timings. Where equivalent operations cannot be exercised, explain why a component winner cannot be assigned.
