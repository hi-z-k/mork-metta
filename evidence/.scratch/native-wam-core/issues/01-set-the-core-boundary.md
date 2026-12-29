# Set the Core boundary

Type: grilling
Label: wayfinder:grilling
Status: proposed
Assignee: Hizkeal

## Proposed approach

Keep unification, trail, heap, choice points, indexing, clause installation, predicate calls, scoped queries and foreign predicate registration in Core. Default and no-default builds must work without a store, language prelude, parser frontend, bridge or network service. A generic term representation is fine. No reserved MeTTa symbols, MORK types, space opcodes or per-instruction extension checks.

Resolve registered name/arity to a machine-local slot at load time. Call the slot only at foreign predicate boundaries. Start with safe borrowed arguments and explicit owned copies for values that escape. Keep heap addresses private. Measure registration, one call and a million answers against direct calls before adding specialization.

Prove independence with a tiny second frontend emitting ancestor clauses, a store-free recursive query and the same relation backed by a vector store. Swap the store without recompiling Core, then run MeTTa with both vector and MORK adapters. Compare answers and count crossings and allocations.
