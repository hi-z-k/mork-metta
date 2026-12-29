# Reduce work per recursive numeric step

Type: research
Status: ready-for-agent
Parent: [MORK-WAM performance guide](../PERFORMANCE-GUIDE.md)
Owner: MeTTa compiler + WAM-Core
Recommendation: Worth exploring

## Why investigate

Startup improvements alone leave a large cost in recursive execution, even when one machine handles many queries. Find the repeated cost in the numeric loop and specialize only the proven safe path.

The [countdown profile](../../wam-core/benchmark-63/callgrind-02/REPORT.md) attributed 1,221.71M instructions to ten eval calls and 929.68M to one initialization. The source repeats the same query ten times. VM caching and runtime work must be checked before interpreting the gap.

## Where to work

App `src/wam/lower.rs:444–449,542–608` · Core `src/machine/dispatch.rs:1400`

Paths are relative to the pinned trees in the [guide](../PERFORMANCE-GUIDE.md). Keep the experiment isolated from existing evidence.

## Architecture and deletion test

The MeTTa compiler module owns proofs about numbers and tail position. The Core adapter must preserve generic arithmetic and choice points. Deleting the proof logic would scatter type assumptions through dispatch. Keep the specialization in one layer per experiment.

The existing interface is the test surface. Aim for depth by keeping the decisions above behind that seam. The leverage is one behavior shared by callers. The locality check is whether a policy change and its tests can stay in the owning module.

## Implementation sequence after approval

1. Inspect emitted code and [ticket 51](../../wam-core/issues/51-perf-wam-step-cost.md) first. Existing f$num lowering already removes some guards. Count numeric versus generic calls, allocations and choice points for a hot loop. Never use startup dispatch totals to rank loop operations.
2. Run equal-depth countdowns with distinct starting accumulators. Compare a hand-written equivalent in the same machine. If both paths cost the same, examine Core dispatch and heap traffic. If lowered code alone costs more, isolate the redundant sequence in the compiler.
3. Trial only the most frequent proven redundancy. Keep symbolic, nondeterministic and unproven paths generic. Require a separate decision for changes to garbage collection or instruction representation.

## Correctness checks

Compare depths 0, 1, 5k and 20k. For countdown(n,a) expect n+a with one answer. Include dynamic redefinition, overflow to bigint, decimals, negative values, symbolic calls, failing branches and multiple solutions. Check existing fast bigint cases for regressions.

## Decision and deliverables

Require lower warm time per verified step and confirm end-to-end benefit on a second recursive workload. Reject improvements from skipping work, caching the answer or increasing live heap without a bound.

- [ ] Record a baseline, the dominant cost and a counterexample before proposing a change.
- [ ] Apply the [shared comparison rules](../PERFORMANCE-GUIDE.md#comparison-rules) to each isolated change.
- [ ] Attach raw evidence, reproduction commands, before/after results versus unchanged MORK-WAM and VM, and a keep, revise or stop decision. Document remaining uncertainty.

## Comments

## Plan

This ticket reduces work inside a numeric recursion. Startup work is ticket 16.

### Already done

- Nothing new is implemented on this branch for this ticket.
- Callgrind on ten countdown evals attributed about 1,222M instructions to eval and about 930M to one initialization. That file repeats one query. It is a clue, not a per-step cost.
- Ticket 51 already removed some number guards in lowering. Read that before adding another guard removal.

### Remaining work

1. Read `src/wam/lower.rs` around the numeric fast path and ticket 51 notes. Write down which checks are already skipped.
2. Emit the WAM code for `countdown` and for a hand-written loop of the same depth in one machine. If both cost the same, the next change belongs in Core dispatch or heap traffic, not in the MeTTa compiler.
3. If lowered code alone is heavier, name the repeated instruction sequence and remove only that sequence on the proven-numeric tail path.
4. Leave symbolic calls, failure branches, decimals, and big integers on the generic path.
5. Tests: depth 0, 1, 5,000, and 20,000. `countdown(n, a)` returns one answer `n+a`. Include a negative, a bigint overflow, a failing branch, and a dynamic redefinition.
6. Time warm steps, not process start. Confirm the same change on a second recursive workload before calling it a win. Reject a result that caches the final answer or grows the heap without a bound.

### Done when

One measured redundancy is removed or the ticket says the cost is in the Core, with the instruction listing attached.
