# 21 — Prototype exact existence and cheaper ordered snapshots for Peano
Status: ready-for-human
Approval: pending

Implementation authorized. The Core hook should expose `contains_exact(&mut self, space: &str, pattern: &Term) -> Result<Option<bool>, SpaceHookError>` with a default `Ok(None)`. `None` selects the existing ordered snapshot path, `Some(false)` fails, and `Some(true)` succeeds with the original pattern. Restrict the MORK implementation to ground terms whose conversion and round trip preserve unification exactly. Fall back for variables, floats, decimals, compound or string representations until parity is demonstrated. Resolve and validate spaces with the existing Prolog predicates before dispatch. Retain the original match path for every other form.

Stage B is being checked against the existing isolated `peano-core` writer. Both stages require separate and combined measurements against the same app and Core baseline before integration.

The isolated four-way benchmark is recorded in [benchmark/REPORT.md](../ticket21/benchmark/REPORT.md). At K=300, median times were 32.996 s baseline versus 26.241 s for A, 32.930 s versus 24.517 s for B, and 33.119 s versus 20.866 s combined. All configurations timed out in three runs at the 10 s cap. The combined golden run had no verdict changes against its clean pinned baseline. Review and integration against the active checkout remain open.

The reviewed Core changes are now applied, uncommitted, in `/home/hi-z-k/Projects/WAM-Core`. The app-side hook and lowering have been applied, uncommitted, in `active`. The app temporarily uses a relative path to that sibling Core checkout. A durable published Core revision and app pin are still required. The empty-symbol fallback correction was added after the recorded four-way benchmark and must be included in final verification.

Integrated verification exposed a panic in `Term::from_heapcell` for `!(once (hyperpose (1 (% 1 0))))`. The API exception path appended a saved exception without relocating its heap references. Core now uses `Ball::copy_and_align_to` for that path. The active checkout's focused WAM suite passed 57 tests, the WAM integration suites passed 2, 31 and 2 tests, and the nested-exception Core regression passed.

The integrated golden suite reported 94 passes, one failure and eight timeouts in two runs. Holbenchmark timed out in both, while a fresh same-harness ticket 19 baseline passed it and reported 95 passes, one failure and seven timeouts. Standalone Holbenchmark candidate runs passed in 8.766, 8.645 and 8.048 s, with matching output. This golden regression remains under investigation. Logs and status snapshots are in [integration](../ticket21/integration/).

Peano K300 took 36.152 s plain. The instrumented run had 44,850 ground hits and 301 variable snapshots returning 45,451 rows. The estimated 10–14 s ground-path saving alone falls short of the 26.152 s gap.

Stage A: add an optional exact-membership operation to WAM-Core SpaceHooks and implement it in src/wam/mork_space.rs via src/space/core.rs. In src/wam/lower.rs and src/wam/prelude.pl select it only for once(match SPACE A A) when the evaluated pattern is ground and exact encoding agrees with MeTTa unification. Return the original term on success. Preserve ordinary match for ambiguous numeric representations and unsupported hooks.

Stage B: in the ordered variable-match return path, retain a snapshot at match entry and write its rows directly to the WAM heap, avoiding intermediate list/AST conversion. Preserve row order, duplicates, variable identity and visibility of mutations across backtracking. Keep the existing writer as fallback for unsupported terms. Do not cache across mutations.

Measure baseline, A alone, B alone and both on K150/K300 and isolated ground hit, miss and variable probes. Compare ordered answers, mutation during enumeration, heap cells, returned rows and plain wall time. Stop either stage on semantic divergence or lack of repeatable improvement. Judge the timeout on unchanged K300.

Use the [profile report](../diagnostics/full-profile/REPORT.md) and [raw measurements](../diagnostics/full-profile/matrix-run-1/results.tsv). Build baseline and candidate from the same integration revision in the parity container. Serialize trials under herdr-heavy. After warmup, alternate three baseline/candidate pairs and record raw outputs, exit codes, binary hashes, wall time and peak RSS. Count a timeout as fixed only when the unchanged golden example passes all three candidate runs under 10 s with matching answers and no new golden regressions.

The subsequent worker diagnosis attributing the golden regression to commit `f1207fc` and numeric fast-copy lowering is rejected: the active integration checkout is `cc8207d`, and the baseline-to-candidate diff also includes Hyperpose and ticket 21 changes. No experiment established that proposed cause. The regression remains unresolved.

The golden harness previously ran four examples concurrently. In a controlled contention probe (three other WAM examples running), the ticket 19 baseline took 9.908, 10.460 and 9.701 s and the integrated candidate took 9.886, 9.511 and 10.597 s, with matching successful output. Thus both builds can exceed the 10 s limit under contention; this demonstrates a measurement problem but does not prove it caused both earlier candidate timeouts. Probe and hashes: [contention results](../ticket21/integration/hol-contention-results.txt).

The harness now runs one example at a time while retaining the same per-example timeout and output checks. With the integrated app and Core, the full WAM golden harness passed (3 tests; 95 PASS, 1 FAIL, 7 TIMEOUT, 0 CRASH); Holbenchmark passed and Peano still timed out. The run took 126.63 s. See [serial golden log](../ticket21/integration/t21-serial-golden.log) and [status](../ticket21/integration/serial-STATUS-wam.md). The Core path dependency remains local and ticket 21's Peano speed gate remains open.
