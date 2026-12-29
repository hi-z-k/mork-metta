# Phase instrumentation resume (2026-12-13T192504Z)

## Preflight
- No conflicting cargo/rustc/podman jobs observed (`ps` check). Existing build-lock blocker note present at `results/build-logs/BLOCKER.md` (stale container-build failure context).

## Build (host, herdr-heavy)
- Command (herdr-heavy): `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" CARGO_TARGET_DIR=.../target-instrumented-host cargo build --release --features wam,phase_profile` in `src-eec065f-instrumented/`.
- Log: `.scratch/wam-component-profiling/phase-instrumentation/results/build-logs/instrumented-host-rebuild.log` (exit 0).
- Plain host binary (unchanged control): `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`  `target-plain-host/release/mork-metta` (same as old manifest).
- Instrumented host binary (rebuilt): `f5e90a12749e9d389147aad8b21c771748d963d2ce074cf38997a9f7f6b8ce49`  `target-instrumented-host/release/mork-metta` (old was `b87c21b...`, changed as expected after corrected timer fixes).
- Flags/features: same as plain host build except instrumented adds `phase_profile` (`--features wam,phase_profile` vs `--features wam`); both release, RUSTC_BOOTSTRAP=1, RUSTFLAGS="-C target-cpu=native", host target.

## Versioned manifests (no old evidence overwritten)
- `manifests/instrumented-binary.host.20261213T192504Z.sha256`
- `manifests/plain-binary.host.20261213T192504Z.sha256`
- `patches/eec065f-app-phase.20261213T192504Z.patch` (sha `a683cff6...`, 1201 lines; old `018495dc...`)
- `manifests/patch.20261213T192504Z.sha256`
- `manifests/clean-src.20261213T192504Z.sha256`
- `manifests/instrumented-src.20261213T192504Z.sha256`
- `manifests/source-files.20261213T192504Z.tsv`

## Bounded smoke matrix (paired, repeated)
- Runner: `scripts/run_phase_matrix.py` (host), warmups=1 iterations=5 timeout=30s taskset_cpu=0.
- Results: `.scratch/wam-component-profiling/phase-instrumentation/results/smoke-host-20261213T192504Z-matrix/` (`samples.jsonl`, `phases.jsonl`, `provenance.json`, `report.md`).
- Samples: 96 (16 warmup + 80 measured). Phase records: 48. Invalid/nonzero/timeout/oracle-fail: 0. Missing phase: 0. sum>wall: 0.

Overhead (measured median wall ns, n=5):
- empty vm plain=9,034,932 inst=9,535,867 +5.54%; wam plain=389,104,484 inst=386,451,136 -0.68%
- def_only_10 vm +12.36%; wam +0.21%
- one_runnable_const vm +1.92%; wam -0.98%
- ten_distinct_runnables vm +2.46%; wam -0.59%
(WAM within noise; VM small-probe noise/overhead modest.)

Residuals (instrumented measured median, sum-wall; no sum>wall):
- WAM: ~2.33-2.48% of wall (resid ~9.0-9.6ms, max(sum-wall) negative). Unexplained residual is small absolute process overhead.
- VM: ~86.16-89.41% of wall (resid ~8.0-8.8ms absolute, max(sum-wall) negative). Explained: phase timers cover only wrapped backend-native segments inside worker thread (Startup=Runtime::with_space only, SourceRead/Parse/LoadCompileInstall/Execute/Format as instrumented). Uninstrumented process wall includes process init/dynamic-link/runtime startup, arg parsing, worker thread spawn/join, and process teardown; absolute residual (~8-9ms) matches WAM absolute residual, supporting this explanation. No sum>wall.

## Targeted smoke (exact outputs/exits/timer calls+segments)
Results: `.scratch/wam-component-profiling/phase-instrumentation/results/smoke-host-20261213T192504Z-targeted/` (raw/*.out/*.err/*.json, summary.json).

- WAM successful multi-answer (`multi_answer.metta`, `!(match &self (= (color) $x) $x)`): exit 0. stdout `[red, blue, green]\n` (plain==instrumented). Phases: Startup 1/1, Parse 2/2 (double parse preserved), LoadCompileInstall 3/3, QueryLowerCompile 1/1, Execute ns>0 calls=2 segments=5 (pause/resume across formatted answers), Format 4/4. partial=false. sum<wall.
- VM multi_answer same probe: exit 0. stdout `red\n` (plain==instrumented). On this pinned rev VM returns first result only for this query (not an instrumentation regression; plain matches). Phases: Startup 1/1, SourceRead 2/2, Parse 5/5, LoadCompileInstall 3/3, Execute 1/1, Format 1/1. partial=false.
- Parse error (`parse_error.metta`): VM exit 1, stderr `Error: unclosed '(' ... line 1` (plain==instrumented), partial=true, phases Startup 1/1 SourceRead 1/1 only (parse error during scan; no leaked active timer). WAM exit 1, stderr `Error: unexpected end of input inside S-expression` (plain==instrumented), partial=true, Parse 1/1 only (double-parse first parse failed; Startup not started). sum<wall.
- Load/import error (`load_error.metta`, missing import): VM exit 1, matching import-not-found stderr, partial=true, Startup/SourceRead/Parse/Execute recorded (Execute stopped on error path), no Format. WAM exit 1, matching os-error stderr, partial=true, Startup 1/1 Parse 2/2 LoadCompileInstall 1/1 (double parse preserved before load/install error), no Execute/Format. sum<wall.

## Confirmations
- WAM double parse preserved: Parse calls=2 segments=2 on WAM success/load-error cases (and run_source+load structure unchanged).
- VM worker emission confirmed: phase JSON emitted for all VM instrumented runs (worker thread emits via `emit_if_enabled`).
- No sum>wall in matrix or targeted cases.
- No invalid runs excluded (none found).

## Host-vs-container build limitation
- Container build script (`scripts/build_instrumented.sh` / podman mork-parity image) previously blocked (see `results/build-logs/BLOCKER.md`): pinned mork-kernel dep E0446 under container toolchain in that attempt; a later instrumented container attempt failed before compile with PathMap git fetch SSL/network error (`results/build-logs/instrumented-build.log`). Host build with same toolchain version (rustc/cargo 1.98.0) succeeded via herdr-heavy; host-built binaries used for smoke.
