# Reduce cold startup in the embedded Core

Type: research
Status: ready-for-agent
Parent: [MORK-WAM performance guide](../PERFORMANCE-GUIDE.md)
Owner: WAM-Core + MORK-WAM
Recommendation: Strong

## Why investigate

Each new process builds the default machine, loads the top level, imports lists and OS support, and installs the prelude. Give the machine builder responsibility for preparing only the libraries required by an embedded program.

The empty host run measured 390.84 ms inside Wam::new and 400.76 ms total, versus 9.91 ms total on the timed VM. A separate [Callgrind run](../../wam-core/benchmark-63/callgrind-01/REPORT.md) counted 401.98M instructions under load_top_level and 741.31M under build. The first count is included in the second. Neither is a savings forecast.

## Where to work

App `src/wam/mod.rs:57` · Core `src/machine/config.rs:266,357–358`, `src/machine/mod.rs:309,336`

Paths are relative to the pinned trees in the [guide](../PERFORMANCE-GUIDE.md). Keep the experiment isolated from existing evidence.

## Architecture and deletion test

Keep interactive and embedded startup policy in the builder module. The existing `with_toplevel` option is the first experiment. Keep the MeTTa prelude and hook registration in the host adapter. Deleting the proposed policy would scatter library prerequisites across callers.

The existing interface is the test surface. Aim for depth by keeping the decisions above behind that seam. The leverage is one behavior shared by callers. The locality check is whether a policy change and its tests can stay in the owning module.

## Implementation sequence after approval

1. Measure builder, lists, OS and prelude separately with fresh processes. Identify which predicates the default top level contributes to loading, errors, imports and query execution.
2. Compare the default path against the smallest valid embedded top level. Change one library at a time. Preserve default interactive behavior and explicit imports. Never silently swallow a missing predicate.
3. Only if boot compilation still dominates, assess an immutable prepared library representation separately. Rebuild mutable indices, streams, variables, RNG, hooks and spaces for each machine. Reject reuse if references cannot be safely rebound.

## Correctness checks

Empty source, constant, first and second query, collapse, OS/import, CLP and invalid source. Two independent machines must never see each other’s definitions or mutations. Measure time to first correct answer as well as exit time to detect shifted work.

## Decision and deliverables

Retain the experiment only if cold empty and first-answer times improve under the shared gate without hurting long countdown. Roll back a deferred library if first use absorbs the gain.

- [ ] Record a baseline, the dominant cost and a counterexample before proposing a change.
- [ ] Apply the [shared comparison rules](../PERFORMANCE-GUIDE.md#comparison-rules) to each isolated change.
- [ ] Attach raw evidence, reproduction commands, before/after results versus unchanged MORK-WAM and VM, and a keep, revise or stop decision. Document remaining uncertainty.

## Comments
## Progress update — 2026-12-16

An isolated startup probe was attempted but its build was killed. No validated optimization or benchmark is available yet.

## Plan

This ticket reduces cold start of the embedded Core. No startup change is measured yet.

### Already done

- An empty host run on the pinned tree spent about 391 ms in `Wam::new` and about 401 ms total. The VM finished in about 9.91 ms.
- An isolated probe build was killed. There is no candidate binary.

### Remaining work

1. On the pinned tree, time four fresh processes separately: machine build, lists import, OS import, prelude consult. Use `herdr-heavy`, one CPU, and stop if load1 is at least 2.0. Record commands and raw times under `../startup-16/`.
2. List which predicates the default top level actually contributes. Compare that with `MachineBuilder` `with_toplevel` disabled, then with one library omitted at a time.
3. Keep the MeTTa prelude and MORK hook registration in the host. Do not drop a library if the next query then fails or pays the same cost on first use.
4. Correctness before any timing claim: empty source, one constant query, a second query, collapse, an import, CLP, and a bad source. Two machines must not share definitions or space atoms.
5. Only if boot compilation still dominates after step 2, write a separate note on a prepared library image. Do not implement it in the same change.
6. Compare cold empty time and time to first correct answer against unchanged MORK-WAM and the VM. Keep `inc_rule_20000` as the control that must not get slower by more than the guide's 5 percent investigate line.

### Done when

You can point at one library decision, a before/after table, and a keep, revise, or stop line. A killed build is not a result.
