# Install eligible ground facts directly in MORK space

Type: research
Status: ready-for-agent
Parent: [MORK-WAM performance guide](../PERFORMANCE-GUIDE.md)
Owner: MORK-WAM host
Recommendation: Strong

## Why investigate

Bulk facts become executable goals before the MORK hook converts them back into atoms. Let the loader send contiguous runs of safe ground facts to the same MORK space in batches.

In the [5,000-fact exact lookup](../callgrind-3way/REPORT-HISTORICAL-COMPATIBLE.md), load_from_dir took 570.03M inclusive instructions and eval 0.52M. The [20k smoke](../phase-instrumentation/long-probes/results/smoke-real-host-20261214T000633Z/report.md) aborted even on the plain build. The fact-only reproduction implicates loading. The precise overflowing frame is unknown.

## Where to work

App `src/wam/mod.rs:199–228,287–296,372`, `src/wam/mork_space.rs:17`, `src/wam/prelude.pl:279`, `src/space/core.rs:391`

Paths are relative to the pinned trees in the [guide](../PERFORMANCE-GUIDE.md). Keep the experiment isolated from existing evidence.

## Architecture and deletion test

The install module should own eligibility, ordering and fallback. The pinned MORK hook adapter already exists. Reuse its actual `&self` store. A second map would make successful writes invisible to queries. Deleting this policy would force each caller to understand representation and ordering.

The existing interface is the test surface. Aim for depth by keeping the decisions above behind that seam. The leverage is one behavior shared by callers. The locality check is whether a policy change and its tests can stay in the owning module.

## Implementation sequence after approval

1. First validate [11](11-mork-wam-bulk-fact-stack-overflow.md) on the pinned integration with the normal stack. Compare the direct path to that working control. Record the [14](14-wam-bulk-load-vm-parity-spacehooks.md) decision for this revision. Keep [12](12-wam-load-orchestration-split.md) as the loader split.
2. Initially admit only ground symbol and small-integer data with equivalent encoding. Keep definitions, specializations, dynamic rules, variables, deferred numeric goals and imports on the established path. Preserve the existing install sequence after rule installation.
3. Flush before each ineligible operation. Check partial writes on encoding failure. Never retry an already written prefix. Compare one-at-a-time and bulk writes through the same hook. Track goals compiled, bytes copied and peak RSS.

## Correctness checks

Test 0, 1, 511, 512, 513, 10k and 20k facts, including duplicates, mixed definitions, unsupported symbols and a failure in the middle. For 20k require successful facts-only load, empty join and exactly the 2,000 distinct multiples of ten on broad match. Test nested choices across batches.

## Decision and deliverables

Target lower load time and peak memory on eligible files. Keep a mixed-input control. Require unchanged error and mutation effects. Crashes and timeouts cannot count as speedups.

- [ ] Record a baseline, the dominant cost and a counterexample before proposing a change.
- [ ] Apply the [shared comparison rules](../PERFORMANCE-GUIDE.md#comparison-rules) to each isolated change.
- [ ] Attach raw evidence, reproduction commands, before/after results versus unchanged MORK-WAM and VM, and a keep, revise or stop decision. Document remaining uncertainty.

## Comments
## Progress update — 2026-12-16

The isolated pinned MORK-WAM prototype and audited three-role benchmark are in ../ground-fact-install-17/. Direct loading improved the tested fact-heavy workloads, but cross-chunk multiple-answer behavior and integration remain open.

## Plan

This ticket is the direct ground-fact loader. The stack-only chunking stays in ticket 11.

### Already done

- Isolated modules on the pinned tree: `space_bootstrap.rs` chooses eligible facts, writes them through the existing MORK hook, and falls back to 512-goal Prolog chunks.
- Tests cover eligibility, batch edges 0, 1, 511, 512, 513, 10k, 20k, mixed definitions, and a mid-batch write error.
- Audited run `results/bench-20261214T180053Z/` (12 measured blocks, raw stdout and stderr kept):

  | Case | Stack-fixed MORK-WAM | Direct MORK-WAM | VM |
  |---|---:|---:|---:|
  | Load 20,000 facts | 1.07 s | 0.45 s | 0.04 s |
  | Broad match, 2,000 answers | 1.18 s | 0.49 s | 0.08 s |
  | Join with no answer | 1.99 s | 1.36 s | 0.13 s |
  | 20,000 rule calls | 1.06 s | 1.07 s | 0.23 s |

- Direct loading is about 2.4×, 2.4×, and 1.5× faster than the stack-fixed loader on the first three cases. The rule-call case does not change. The VM is still faster. Governor was `powersave`.

### Remaining work

1. Do not rerun that matrix for curiosity. The open work is behavior, then integration.
2. Add a test where one fallback chunk succeeds more than once and the next chunk still runs. Assert the atom multiset. If backtracking repeats a later write, stop and record that as a blocker.
3. Add the oversized single-group test from ticket 11 to this variant too. A huge ineligible fact must not rebuild one unbounded conjunction.
4. Integrate `space_bootstrap.rs` and the chunked fallback onto the pinned MORK-WAM line only. Do not claim the current branch, which uses a different store.
5. After integration, rerun only if the binary hash changes. Use the same harness, load gate, and raw-output rules. Compare integrated direct versus integrated stack-fixed versus VM.
6. Leave match-copy work to ticket 19. The join-none gap versus the VM is still mostly startup plus search, not this loader.

### Done when

The multiple-answer chunk test passes or blocks the merge, the integrated binary matches the table's answer checks, and ticket 10 cites this run with the powersave caveat.
