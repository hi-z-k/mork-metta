# Scryer module reload stack panic after a failed load

Status: needs-triage

A module reload after a failed module load panics with `Shrink cannot grow: new_size = 208 > allocated = 192`. The same three-load probe reproduces on revision f943781f, before rollback patch 0010, and on the current revision. The backtrace reaches `MachineState::deallocate` through `run_module_predicate`.

## Investigation and acceptance

- Preserve and reduce the reproducer in `/tmp/mork-scryer-module-baseline/src/machine/lib_machine/tests.rs`; the temporary path may disappear.
- Investigate loader failure cleanup and machine execution state around `run_module_predicate`, including environment and stack restoration.
- Add a regression covering a successful module load, failed reload and successful subsequent reload, and verify previous forward references remain valid.
- Run focused Scryer library tests through `herdr-heavy` and document any behavior changes.

Probe logs were recorded in `/tmp/mork-module-probe.log` and `/tmp/mork-module-baseline.log`.
## Progress update — 2026-12-16

The forward-reference rollback bug was fixed in the ticket 18 patch. The distinct module reload stack panic also reproduces before that patch. A preserved probe and logs are in ../module-reload-repro/; permanent regression coverage and a fix remain.

## Plan

This ticket fixes a Core panic on module reload. It is not part of the query-preparation speedup.

### Already done

- Probe: load a module, fail a reload, reload again. Panic: `Shrink cannot grow: new_size = 208 > allocated = 192` in `MachineState::deallocate` via `run_module_predicate`.
- The panic reproduces on revision `f943781f`, before rollback patch 0010, and on the current revision.
- The forward-reference bug from ticket 18 is already fixed and is not this panic.
- A copy of the probe and logs is in `../module-reload-repro/`. The `/tmp` copies can disappear.

### Remaining work

1. Turn the preserved probe into a Scryer library test under the vendor tree or a patch in `patches/scryer/`. The test must fail before the fix and pass after it.
2. Trace `deallocate` after the failed load. Check that the environment stack, choice stack, and `ball` are restored to the sizes from before the failed attempt.
3. Fix the cleanup in the Core. Do not mask it by growing the stack or skipping the shrink.
4. After the fix, run: successful load, failed reload, successful reload. Previous forward references must still resolve.
5. Run the focused Scryer tests through `herdr-heavy`. Record any behavior change.
6. Keep ticket 18's rollback patch and this fix in separate commits or separate patch files.

### Done when

The permanent test passes, the three-load sequence does not panic, and ticket 18's forward-reference test still passes.

## Implementation update

Patch `patches/scryer/0011-fix-restore-run_module_predicate-registers-after-stub.patch` restores the environment, continuation and exception-block registers during stub cleanup. The three-load regression and 35 Scryer library tests passed. Independent review found no confirmed defect, with coverage limited to the `b == stub_b` cleanup path. Integrate the patch with the outstanding Scryer patch series and verify the complete series before closing.
