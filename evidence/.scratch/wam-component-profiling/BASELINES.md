# WAM baseline freeze (tickets 07/08 support)

Status: **documentation freeze note**. No new timing campaign. No source changes.

This file freezes which binaries/revisions are the named controls for later tickets.
It does **not** claim the controls are comparable on every workload or that any
speedup exists.

## Frozen rows

| Row | Role | mork-metta rev | Scryer / engine pin | Patch set (repo `patches/scryer/`) | Binary / image reference | sha256 | Feature flags | CPU target / build flags |
|---|---|---|---|---|---|---|---|---|
| H | Historical SpaceStore-WAM baseline (pre-MORK storage path) | `f1207fcd5150d234ca38ba09b9928198e29b96cd` | Scryer `47f2c4e7cf9232137e2d43c7190c5504eb1a0045` (per `f1207fc:scripts/scryer-pin.txt`) | `f1207fc` tree: 0001–0007 only (`0001-feat-metta-install-hand-built-unit-fact-code.patch` … `0007-feat-SpaceHooks-host-callbacks-and-sp_hadd-sp_hmatch.patch`) | Container binary used by baseline-run: `/historical` in `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f` (image ID `bd7e7bc9ead05606fc0b066684904e836f6b963ac2fce7ecb4bbb7a5b5e020b7`); host callgrind artifact: `.scratch/wam-component-profiling/callgrind-3way/historical-compatible/mork-metta-historical-compatible` | container `/historical`: `4f05d0d7eb260c08445ace3401fd2b0ee99fdcd18a8c2d3d99f704ee98906b5f` (baseline-run REPORT); host historical-compatible: `c2afad70ec4c1fb6db0819c2b346196587fdafa595580374b09e5dd1084b76f2` | Not fully recorded for the original historical build (baseline-run limitation: "Historical build provenance: the historical binary's original build flags are not fully recorded in the earlier build log"). | Not fully recorded for original historical build; host-compatible artifact exists but its build flags are not recorded in this note. |
| W | Pinned MORK-WAM baseline (MORK hooks, starting baseline) | `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` | WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127` (per `eec065f:Cargo.toml`: `wam-core = { git = "https://github.com/hi-z-k/WAM-Core.git", rev = "82d2901..." }`); MORK `47694d1` recorded in baseline-run provenance. | No `patches/scryer/` dir in `eec065f` git tree (`git ls-tree eec065f -- patches/scryer` empty); uses published WAM-Core dep, not vendored patched Scryer. | Container binary used by baseline-run: `/bench/bin/mork-metta` in same parity image; host plain pinned build: `.scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta` (built by `phase-instrumentation/scripts/build_plain.sh`) | container `/bench/bin/mork-metta`: `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177` (baseline-run REPORT); host plain: `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8` (ground-fact-install-17 RESULTS) | container build: `wam` feature recorded by manifest/provenance context (benchmark-63 manifest hash `2ad492fb27b0f4b8c04298802e37b5abe08b316198b4ee57572ea8ba950b2df0`); host plain build script: `cargo build --release --features wam` | host plain build script sets `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, release profile; container CPU recorded as Intel i5-1145G7 (8 logical CPUs), affinity logical CPU 0 in baseline-run. Original container compiler flags not fully recorded beyond image/manifest. |
| V | VM reference (same app revision as pinned WAM where feasible) | `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` (same as W) | Same binary/revision as W; VM backend selected at runtime (`MORK_BACKEND=vm`). | Same as W (no WAM-only source difference; same binary). | Same as W: container `/bench/bin/mork-metta`; host `.scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta`. | Same as W. | Same binary; backend selected by `MORK_BACKEND=vm` (smoke used this env). | Same as W. |
| B (non-baseline) | Working branch candidate (`perf/mork-wam-architecture`) — **NOT the MORK-WAM baseline** | `4714d6d2122cd71db9c4d567776128e0e43a4e32` (branch `perf/mork-wam-architecture`, HEAD at inspection time) | Vendored Scryer path dep `vendor/scryer-prolog` (Cargo.toml: `scryer-prolog = { path = "vendor/scryer-prolog", optional = true }`, feature `wam = ["dep:scryer-prolog"]`); scryer pin file `scripts/scryer-pin.txt` = `47f2c4e7cf9232137e2d43c7190c5504eb1a0045`. | Current repo has 0001–0010 in `patches/scryer/` (0008–0010 added after f1207fc; eec065f had no patches/scryer tree). | No frozen baseline binary recorded for this row in this note; working-tree builds are candidates only. | Not frozen. | Working tree feature set differs from pinned eec065f (local vendored scryer-prolog path dep; MORK deps from `chore/cleanup` branch in Cargo.toml). | Not frozen. |

**Row B rule:** the working branch (`perf/mork-wam-architecture`) is **not** the MORK-WAM baseline. Its space/store integration is not the pinned MORK hook store used by row W (eec065f + WAM-Core 82d2901 + MORK hooks). Any result from row B needs its own verified build and baseline and must not be reported as "MORK-WAM baseline".

## Comparison rules (copied/anchored from `PERFORMANCE-GUIDE.md`)

- Stop starting blocks when one-minute load >= 2.0 (`load1 stop at 2.0`).
- Use at least ten balanced samples (PERFORMANCE-GUIDE default; baseline-run used 6 balanced blocks and is exploratory — do not treat it as meeting the >=10 confirmatory default).
- Keep raw stdout and stderr.
- Record governor.
- `powersave` is a known limit of the 2026-12-14 runs (ground-fact-install-17 validated benchmark recorded `governor = powersave`; baseline-run also recorded `powersave`).
- Compare unchanged VM, unchanged MORK-WAM and one candidate change from matched release builds. A shared-store change requires a rebuilt VM control too.
- Use `herdr-heavy`, same CPU and governor. Preserve failed and noisy records.
- Report cold process, first answer, and warm full consumption separately. Never remove failed cases from the score silently.
- Use uninstrumented wall time for end-to-end decisions. Use Callgrind for attribution only.

## Workload contract (named for later tickets; no new sizes added here)

Fixed cases for later comparable work (names as specified by ticket 07):

- `facts_only_20000` — existing input: `.scratch/wam-component-profiling/ground-fact-install-17/inputs/facts_only_20000.metta` (20,000 ground facts; oracle/count context recorded in ground-fact-install-17 RESULTS).
- `join_none_20000` — existing long-probe input referenced by phase-instrumentation manifests (`inputs/join_none_20000.metta` in long-probes/phase probes context; used in ground-fact-install-17 benchmark/oracles).
- `broad_match_20000` — existing long-probe input (same family; used in ground-fact-install-17 benchmark/oracles).
- `inc_rule_20000` — control case (rule/increment workload) used in ground-fact-install-17 benchmark.
- One cold empty process — existing tiny input: `.scratch/wam-component-profiling/phase-instrumentation/inputs/empty.metta` (0 bytes). Cold process/startup boundary only; do not time in this ticket.
- One countdown — named by contract; no countdown input file was found under `phase-instrumentation/inputs`, `ground-fact-install-17/inputs`, or `arithmetic-probes/` during this freeze. Input path/size must be selected and recorded before measurement (do not add new sizes in this ticket).

## Smoke evidence (not timed)

Small deterministic input: `.scratch/wam-component-profiling/phase-instrumentation/inputs/one_runnable_const.metta` (content: `!(+ 1 2)`), run 2026-12-16.

| Row/binary | Command/context | Exit code | Stdout (exact) |
|---|---|---:|---|
| H (container `/historical`, sha `4f05d0d7...`) | `podman run --rm ... localhost/mork-parity@sha256:794a6fce... /historical /inputs/one_runnable_const.metta` | 0 | `3` |
| W (container `/bench/bin/mork-metta`, sha `4d67e7a8...`) | same container, `MORK_BACKEND=wam /bench/bin/mork-metta /inputs/one_runnable_const.metta` | 0 | `3` |
| V (same container binary as W) | same container, `MORK_BACKEND=vm /bench/bin/mork-metta /inputs/one_runnable_const.metta` | 0 | `3` |
| W/V host plain (sha `031ecfa3...`) | `MORK_BACKEND=wam .scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta <input>` | 0 | `3` |
| W/V host plain (sha `031ecfa3...`) | `MORK_BACKEND=vm ...` | 0 | `3` |
| H host-compatible (sha `c2afad70...`) | direct host exec on this machine | could not execute (exit not produced) | missing shared lib: `libpython3.13.so.1.0` (host); container smoke above covers the frozen historical binary |

## Evidence sources inspected

- `.scratch/wam-component-profiling/issues/07-benchmark-baselines.md`
- `.scratch/wam-component-profiling/PERFORMANCE-GUIDE.md`
- `.scratch/wam-component-profiling/baseline-run/REPORT.md`
- `.scratch/wam-component-profiling/ground-fact-install-17/RESULTS.md`
- `.scratch/wam-component-profiling/phase-instrumentation/README.md`
- `.scratch/wam-component-profiling/phase-instrumentation/scripts/build_plain.sh`
- `git` revisions/patch trees (`f1207fc`, `eec065f`, `HEAD perf/mork-wam-architecture`)
- `scripts/scryer-pin.txt`, `patches/scryer/*` hashes
- `sha256sum` of local binaries named above

## Unresolved / limits

- Historical original build flags/CPU target not fully recorded (known limitation from baseline-run REPORT).
- Container baseline binaries (`/historical`, `/bench/bin/mork-metta`) are identified by sha256 + image digest but are not stored as standalone host files in this workspace.
- The host historical-compatible binary (`c2afad70...`) is a different artifact than the container historical binary (`4f05d0d7...`); do not treat them as identical without a provenance match.
- No countdown input file was located; contract names it but path/size remains to be frozen before measurement.
- No timing was performed for this smoke.
