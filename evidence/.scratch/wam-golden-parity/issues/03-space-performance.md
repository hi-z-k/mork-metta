# Profile peano and permutations on MORK

Status: complete
Blocked by: None

Refresh old ticket 47 for the MORK-backed integration; ticket 42's former blocker is complete. Measure `peano` and `permutations` at increasing input sizes and isolate store, snapshot, and conjunction costs. Keep ordered snapshots and early-stop semantics. Record timings, RSS, and input generation before implementing targeted fixes.

Acceptance: both pass the existing golden and time limit, or remaining costs and blockers are measured; no ratchet or parity regressions.

## Peano measurements

See [two-run growth table and raw artifacts](../peano/report.md). WAM averaged 0.42 s at K=25, 0.67 s at K=50 and 1.80 s at K=100, then timed out twice at K=200 and K=300. VM completed K=200 in about 2.62 s and K=300 in about 9.24 s. These measurements establish growth and reproduce the timeout but do not isolate its cause.

Review correction: the report's suggestion that each ground duplicate lookup performs a full space scan is not established. `MorkSpace::match_atoms` in `src/space/core.rs` has a ground fast path using `get_val_at`; confirm whether the WAM passes a ground pattern at that call before attributing costs. Replacing duplicate checks with unconditional additions changes this program's state and is not a valid isolated comparison. Next instrument counts and elapsed time at snapshot/match, ground lookup and term-conversion boundaries; preserve the original behavior and remove instrumentation after measurement.


## Fresh instrumented peano run (2026-12-04)

Two release runs per size in the disposable container build: K=25 averaged 0.442 s (351 matches), K=50 0.607 s (1,326), K=100 1.779 s (5,151), K=150 4.732 s (11,476); both K=200 runs timed out at 10.0 s. The aggregate MORK hook counter at K=150 reported 0.451 s in `match_atoms`; candidate, decoded and returned counts were each 11,476. Thus measured MORK matching is about 9.5% of total elapsed time at K=150. Per-query snapshots/conversion and recursive MeTTa evaluation sit outside this aggregate; this run does not identify the dominant remainder. Raw data: `../diagnostics/peano-instrumented-next/out/diagnostics/results.tsv`; one counter line: `../diagnostics/peano-instrumented-next/out/diagnostics/K150_run1.stderr`.

The `expand-once` duplicate checks total 1+...+K (K(K+1)/2); the final result match adds K+1 rows, matching all measured counts (for example 11,325+151=11,476 at K=150). This is the repeated duplicate-check workload in `expand-once`. The K=200 timeout remains reproducible. No optimization was applied: skipping checks or changing snapshot/evaluation order would alter behavior. The later hook profile below measures per-query term conversion; recursive WAM/Scryer execution remains outside the instrumented boundary.

## Direct multi-match streaming update (2026-12-04)

The lowerer now uses `space_match_each_` only for direct `(match ...)` children of `collapse` or `once` when the result template is a simple data constructor. Defined functions, builtins, nested/effectful templates, and ordinary matches retain the `space_match_all_` snapshot path. Focused tests cover the streaming path and both fallback cases.

Verification: `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta-wam-integration/target herdr-heavy cargo test --release --locked --offline --features wam wam::lower::tests::multi_match --lib` passed (3/3). `rustfmt --edition 2024 --check src/wam/lower.rs` and `git diff --check` passed. The Docker full golden remains 94/103 pass, 1 fail, 8 timeout, 0 crash; `permutations` and `peano` remain 10-second timeouts. The change is semantics-guarded but has not yet improved the current golden verdict. The later measurements and remaining execution-profile boundary are recorded below.

Correction to the original `permutations` hypothesis: the direct `collapse (match ...)` now selects `space_match_each_` for its simple `(state1 $state)` template. The three lowerer tests verify streaming and snapshot fallbacks. The current golden still times out at 10s with the 362,880-result expectation. `collapse` must still collect all results, so the remaining candidate is result generation/collection; the earlier claim that this case still uses the intermediate `space_match_all_` snapshot is superseded.

## Current-binary reduced permutations measurements (2026-12-04)

Using the release executable from the current `mork-golden-target` volume, K=6 completed in 2.824555s with `[true]` (verifying 4,320 results), and an isolated K=7 run completed in 16.018132s with `[true]` (verifying 35,280 results). K=8, expecting 362,880 results, timed out at 12.007953s with a 12s cap and no stdout; the standard 10s golden timeout remains unchanged. A concurrent K=7 run timed out at 30.605505s while K=6 also ran, so use the isolated timings as the clean comparison and record CPU contention as a source of variance. Exact commands/results: [reduced permutations audit](../diagnostics/permutations-reduced-helper/README.md).

The current `collapse → body_for_aggregation → b_match_mode(stream_multi=true) → space_match_each_` route streams simple direct templates; this workload does not use the findall snapshot fallback. The 8.17× result-count growth from K=6 to K=7 costs 5.67× runtime; K=8 remains over the 10s gate. This isolates the remaining permutations cost to generating and collecting the full result set rather than upfront `findall` materialization. The later Peano host-hook profile is recorded below.

## Peano host-hook phase profile (2026-12-04)

A disposable instrumented checkout measured input Term→Pattern conversion, `MorkSpace::match_atoms`, and output Atom→Term conversion twice each at K=100 and K=150. Instrumentation was gated by `MORK_SPACE_STATS=1`; it did not change matching or evaluation order. Full command, raw output and TSV: [follow-up report](../diagnostics/peano-instrumented-next/out/diagnostics/followup/REPORT.md).

| K | Mean wall time | Match calls | Input conversion | MORK match | Output conversion | Outside these phases |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 2.141 s | 5,151 | 0.102 s | 0.162 s | 0.161 s | 1.716 s |
| 150 | 5.504 s | 11,476 | 0.346 s | 0.507 s | 0.523 s | 4.128 s |

K=150 completed twice under the unchanged 10-second cap; the K=200 golden timeout remains reproduced by the prior two runs. The MORK storage/matching hook phases account for about one quarter of total time at K=150. Most time is in the WAM/Scryer execution outside that host hook, including Prolog matching/enumeration and MeTTa evaluation; this profile does not split those components further. Peano uses unary `(num $t)` matches, which lower to `space_match_`; the conjunction-only `space_match_all_` is not on its path, so timing that predicate would be irrelevant.

This closes the requested measurement phase: reduced permutations results identify full result generation/collection as the blocker, and Peano now has phase timings plus a measured 4.13-second WAM/Scryer residual. No semantics, duplicate checks, golden expectations, or timeouts were changed. A separate optimization task would need finer WAM-Core execution profiling or a safe design for the measured residual.
