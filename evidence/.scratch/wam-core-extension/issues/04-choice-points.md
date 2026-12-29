# Builtins that yield one answer at a time

Type: grilling
Blocked by: 02, 03

## Question

Define how a builtin yields, resumes, and releases its state on backtracking, cut, or error. Use space match as the first case, including a query that stops after one answer.

## Prerequisites

- [Core and extension boundary](02-core-boundary.md)
- [Swappable space store contract](03-store-contract.md)

## Comments

Use VM behavior as the reference for observable results, errors, and early stop. Trace the VM paths before specifying error behavior. Release pending WAM matches when the query commits to an answer or ends, where the corresponding VM operation stops. Check zero matches, store errors, once, and cut in the parity cases.
