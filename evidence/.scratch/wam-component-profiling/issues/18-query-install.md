# Avoid compiling a fresh wrapper for every query

Type: research
Status: ready-for-agent
Parent: [MORK-WAM performance guide](../PERFORMANCE-GUIDE.md)
Owner: MORK-WAM + WAM-Core
Recommendation: Strong

## Why investigate

Each eval clones definitions, installs a new $qN clause and asks Core to parse a generated call string. Separate query preparation from execution and reuse safe compiled work with fresh bindings.

[10,000 additions](../arithmetic-probes/RESULTS.md) took 0.5601 s of MORK-WAM CPU versus 0.0645 s for VM, including startup and printing. The [long smoke](../phase-instrumentation/long-probes/results/smoke-real-host-20261214T000633Z/report.md) proved 20k distinct rule calls work. Neither measurement isolates wrapper cost.

## Where to work

App `src/wam/mod.rs:306–350`, `src/wam/lower.rs` · Core `src/machine/metta_install.rs:148`, `src/machine/lib_machine/mod.rs:586`

Paths are relative to the pinned trees in the [guide](../PERFORMANCE-GUIDE.md). Keep the experiment isolated from existing evidence.

## Architecture and deletion test

The query module should own executable lifetime, argument binding and invalidation at the Core query seam. Keep the text adapter for genuine text queries. Deleting the module would put stub cleanup, variable naming and stale-code checks in each caller.

The existing interface is the test surface. Aim for depth by keeping the decisions above behind that seam. The leverage is one behavior shared by callers. The locality check is whether a policy change and its tests can stay in the owning module.

## Implementation sequence after approval

1. Count definition clones, new clauses, wrapper parses and retained code bytes per query. Compare identical, same-shape distinct and unrelated inputs. Review [prior term work](../../wam-core/issues/05-hooks-load-query-terms.md).
2. First measure invoking an installed predicate without parsing the generated call. Preserve choice points, exceptions and cleanup on early exit. Separately evaluate a read-only view of static definitions plus dynamic overrides.
3. Only then trial bounded reuse for proven stable query shapes. Bind literals and variables afresh. Keep effects live and skip reuse for uncertain imports, translator rules, changed signatures or dynamic definitions. Verify eviction reclaims associated code, or stop at direct invocation.

## Correctness checks

Run 1, 100 and 20k calls, including alternating constants and repeated variables. Verify 2…20001 in order for inc_rule_20000. Change a rule and mutate a space between identical calls. Compare zero, one and many answers, cut, thrown errors and the next query.

## Decision and deliverables

Show which step reduces warm elapsed time with unchanged results and bounded retained code. Reject an identical-query-only win as evidence for distinct calls. Keep cold startup as the control.

- [ ] Record a baseline, the dominant cost and a counterexample before proposing a change.
- [ ] Apply the [shared comparison rules](../PERFORMANCE-GUIDE.md#comparison-rules) to each isolated change.
- [ ] Attach raw evidence, reproduction commands, before/after results versus unchanged MORK-WAM and VM, and a keep, revise or stop decision. Document remaining uncertainty.

## Comments
## Progress update — 2026-12-16

Query preparation changes and Scryer patches are present in the working tree. Focused tests passed; the cache is disabled by default. A clean-load benchmark remains outstanding and this current-branch integration uses a different store from pinned MORK-WAM.

## Plan

This ticket cuts repeated query compilation. The cache stays off until a clean run says otherwise.

### Already done

- Working tree on `perf/mork-wam-architecture` has query-preparation changes and Scryer patches for direct invocation, failed-compile rollback, and forward-reference cleanup.
- Focused tests passed. The query cache is disabled by default because an early cache was slower on repeated identical calls.
- A hardened benchmark did not start: host load was 12.53. No qualifying timing exists.
- This branch is not the pinned MORK store. A pass here does not prove a MORK-WAM speedup.

### Remaining work

1. Finish the review of the rollback patch: failed compile leaves no partial clause; a later successful load still resolves forward references. Ticket 21's module-reload panic is a separate bug. Do not fold it into this fix.
2. Keep one implementation step: call an already installed predicate without parsing a generated query string. Do not turn the cache on in that same change.
3. Tests: 1, 100, and 20,000 `inc` calls in order; a rule change between two identical calls; zero, one, and many answers; a thrown error then a following query.
4. When load1 stays under 2.0, run the hardened harness on this branch for `inc_rule_20000` only, candidate versus the parent commit versus the VM. Save raw files. If the host is busy, stop and record the load. Do not publish a ratio.
5. Repeat the same query comparison later on the pinned MORK-WAM tree. Until then, label branch numbers as SpaceStore-WAM or current-branch, not MORK-WAM.
6. Only after step 4 shows a gain, consider a bounded cache for stable shapes. Identical-call-only speed is not enough.

### Done when

The rollback tests are in-tree, the cache remains off by default, and one quiet `inc_rule_20000` comparison exists with raw outputs.
