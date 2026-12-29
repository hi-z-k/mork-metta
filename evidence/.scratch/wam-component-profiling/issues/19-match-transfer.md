# Reduce copying when returning MORK matches

Type: research
Status: ready-for-agent
Parent: [MORK-WAM performance guide](../PERFORMANCE-GUIDE.md)
Owner: MORK hook + WAM-Core
Recommendation: Worth exploring

## Why investigate

All hits become terms, a list, a syntax tree and heap cells before member selects an answer. Move result transfer into the MORK hook and reduce intermediate copies before exploring incremental delivery.

The [10k broad case](../space-probes/RESULTS.md) used 0.7997 s MORK-WAM CPU versus 0.0465 s VM for the entire process. A single exact query can cost very little after loading. A large result transfer cost remains a hypothesis.

## Where to work

App `src/wam/mork_space.rs:34–48,96`, `src/space/core.rs:420`, `src/wam/prelude.pl:284–293` · Core `src/machine/system_calls.rs:7515`

Paths are relative to the pinned trees in the [guide](../PERFORMANCE-GUIDE.md). Keep the experiment isolated from existing evidence.

## Architecture and deletion test

The transfer module should own representation and fresh-variable rules. Keep MORK types in the host adapter and heap allocation in Core. Deleting the module would duplicate aliasing, cleanup and ownership rules in each match consumer.

The existing interface is the test surface. Aim for depth by keeping the decisions above behind that seam. The leverage is one behavior shared by callers. The locality check is whether a policy change and its tests can stay in the owning module.

## Implementation sequence after approval

1. Load once, then vary matches independently of fact count. Count hits, conversions, bytes and peak live cells with DHAT and a scoped Callgrind trace. Distinguish MORK scanning from conversion and final unification.
2. Try eliminating one intermediate representation for ground results while keeping result order and the existing snapshot. Check allocation failures and retain the general conversion path for unsupported terms.
3. Only if first-answer consumers still pay for unused results, evaluate incremental delivery separately. Specify mutation visibility, cancellation and cleanup first. Do not hold a space lock while invoking user code or leak bindings on backtracking.

## Correctness checks

Compare full collapse and explicitly matched first-answer consumers on 0, 1, 100 and 2,000 hits. Verify exact counts, duplicate policy, string/decimal identity, repeated versus independent variables, nested matches, cut, errors and mutation during enumeration. Bare CLI match differs by backend.

## Decision and deliverables

Require a measurable reduction in copies and warm elapsed time for broad queries. Reject a first-answer gain that loses answers or changes full enumeration. Report exact-lookup regressions and memory separately.

- [ ] Record a baseline, the dominant cost and a counterexample before proposing a change.
- [ ] Apply the [shared comparison rules](../PERFORMANCE-GUIDE.md#comparison-rules) to each isolated change.
- [ ] Attach raw evidence, reproduction commands, before/after results versus unchanged MORK-WAM and VM, and a keep, revise or stop decision. Document remaining uncertainty.

## Comments

## Plan

This ticket reduces copies after a MORK match. Do not start it until ticket 17's loader is the baseline, or load time will hide the copy cost.

### Already done

- Nothing is implemented.
- The 10,000-fact space probe was a whole process: about 0.80 s MORK-WAM CPU versus 0.05 s VM. That does not prove the copy path.
- `join_none_20000` on the direct loader is still about 1.36 s versus 0.13 s on the VM, so search or transfer still matters after load.

### Remaining work

1. On the pinned direct-load binary, load `broad_match_20000` once outside the timer. Then time only the match-and-collapse query. Do the same for an exact one-hit query and for the empty join.
2. Count conversions from MORK atom to term, list, syntax tree, and heap cell. Use one scoped Callgrind run and, if allocation dominates, one DHAT run. Separate scan time from copy time.
3. If copy time is a small share, stop and write that in ticket 10. Do not change the hook.
4. If one intermediate form dominates ground hits, remove that one form for ground results only. Keep order, the snapshot, and the general path for strings, decimals, and variables.
5. Do not add incremental match delivery in this ticket. That needs a separate decision about locks, cancellation, and backtracking.
6. Answer checks: 0, 1, 100, and 2,000 hits; duplicate policy; nested match; cut; error. Compare full collapse, not a first-answer-only VM print.

### Done when

You have a warm-query before/after table, or a written stop because copies are not the cost.
