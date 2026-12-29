
## First-stage provenance and controlled comparison plan (2026-12-05)

No named good/bad pair or timing threshold is established for a common current probe. Historical T51 variant comparisons alter Prolog code and cannot establish a source regression. Do not run `git bisect` until repeated, isolated endpoints produce the same verified answer and separated timing distributions.

| Matrix | Integration | Engine and storage | Purpose |
| --- | --- | --- | --- |
| A | `f1207fcd5150d234ca38ba09b9928198e29b96cd` | vendor Scryer + patches, pre-MORK | historical lowered/Prolog step comparison |
| B | `0d57d9f79fa3a27649780e55afa2f803d5b52891` | Core `36974932a0918a55357917d7b70326918d509667`, MORK | cutover comparison; engine and storage both change |
| C | captured dirty integration source on B | Core `82d2901fbfd72a4cdb905237edfa822bfff82127`, MORK | current checkpoint; integration and Core both differ from B |
| D/E | same frozen C source | published Core 82d2901 vs direct-writer prototype based on 82d2901 | isolate writer experiment; separate binary and target |

The dirty integration working diff SHA-256 is `6fcbe5f3b04ab374ab4885906c4b5d02d4e83c81db33e57338735aa3ef7b5a49`; untracked `src/wam/python.rs` is `654660762bcf63629634a9d4abf993a6965468339bce775a4d0fac13332fe5d1` and `tests/python_method_parity.rs` is `14780e62bdf74a66f1d5932f4f9ec9fdab22daf24f911a6bd8942ce11fd15fb3`. These hashes identify the observed state, not an immutable checkpoint: archive source including both untracked files before benchmarking and verify hashes. Exclude generated `target-docker/`. Parity image ID at inspection: `bd7e7bc9ead05606fc0b066684904e836f6b963ac2fce7ecb4bbb7a5b5e020b7`; freeze by immutable ID. Baseline executable `31d77d86a0787c76cd48c72624aea29cb168c43451dad787e21b70694ffb2808` has prior provenance at `../../wam-golden-parity/diagnostics/provenance.txt`, but is not a clean B build.

The lead has since captured the replayable checkpoint in `../pr-checkpoint/parity-working-tree.patch`, with base B and verified Git tree `2381b92b2a6a0dd186f10411d71f4cdd764fcd8c`; use that checkpoint for C. Historical A pins Scryer `47f2c4e7cf9232137e2d43c7190c5504eb1a0045` in `scripts/scryer-pin.txt` and requires its vendor setup and patches. Cheapest executable smoke after the concurrent Peano work stops: build A once in its own scratch checkout and target, then run the single ignored `probe_fd_num` with `cargo test --release --locked --offline --features wam --test wam_perf_probe probe_fd_num -- --ignored --exact --nocapture`. It is a smoke, not a bisect classification: check the probe's query and expected answer independently because the existing test drops answers; use an outer cap and report failures. Do not run concurrently with timing work.

`tests/wam_perf_probe.rs` has ignored `probe`, `probe_fd`, `probe_fd_load`, `probe_fd_alloc`, `probe_fd_num`, `probe_fd_wrap`, `probe_wam_dump`; `probe_fd` runs fd1–fd6 sequentially within one machine and reports elapsed, fixed declared steps and RSS delta. It drops query answers, so exit 0 alone cannot establish correctness; RSS delta is not peak RSS and reused machine state can bias later cases. Use isolated per-case processes and verify exact answer before timing classification. Source B imports `wam_core`; A imports `scryer_prolog`, so a shared harness needs a minimal version-specific API adapter; never silently change workloads. A needs its pinned vendor setup and patch series and cannot use B's Core pin without porting interfaces; record build failures as exclusions. Capture lockfiles, setup pin, Rust version and CPU flags for each build, use isolated targets and same container/caches. Run full hyperpose, a single cheap divisor and matched lowered MeTTa probes, then independent Peano K=100/150 and scale 100k insertion/query; no simultaneous heavy runs. Record stdout, stderr, exit, monotonic wall time and peak RSS when available, with two or more alternating repeats and raw files. Distinguish fixed divisor iteration count from actual VM instruction counts.

**Bisect runner contract:** frozen fixture, image, flags and expected exact answer; fresh isolated build and process per revision, machine-readable raw logs and hashes; exit 0 only for established fast distribution, 1 only for established slow distribution, and 125 for build incompatibility, timeout, wrong/ambiguous output, noisy or intermediate timing, unavailable dependencies or insufficient repetitions. Explicitly report infrastructure errors separately from 125. Set threshold only after repeated endpoint data show a gap. A/B includes engine and storage changes; it cannot isolate either effect. Hold C source fixed to compare D/E, and use compatible pin-only variants for any Core attribution.

## Historical A preparation (2026-12-05)

Prepared `../history-a/` without checkout manipulation or network. From the repository root:

```sh
mkdir -p .scratch/wam-timeout-fixes/history-a/vendor/scryer-prolog
git archive f1207fcd5150d234ca38ba09b9928198e29b96cd | tar -x -C .scratch/wam-timeout-fixes/history-a
git -C /home/hi-z-k/Projects/scryer-prolog archive 47f2c4e7cf9232137e2d43c7190c5504eb1a0045 | tar -x -C .scratch/wam-timeout-fixes/history-a/vendor/scryer-prolog
for patch in .scratch/wam-timeout-fixes/history-a/patches/scryer/*.patch; do
  git -C .scratch/wam-timeout-fixes/history-a/vendor/scryer-prolog apply --check "$PWD/$patch" || exit 1
  git -C .scratch/wam-timeout-fixes/history-a/vendor/scryer-prolog apply "$PWD/$patch" || exit 1
done
```

All seven patches passed pre-apply checks and applied in lexical order; reverse-check of patch 0007 passed. The extracted `scripts/scryer-pin.txt` agrees with the archived commit. This is source preparation only: no build or performance run has yet been made. Run it in a clean timing slot with a dedicated Cargo target.

### Historical A offline metadata preflight

Command (no compilation):

```sh
podman run --rm -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/history-a:/work -v /home/hi-z-k/.cargo/registry:/root/.cargo/registry:ro -v /home/hi-z-k/.cargo/git:/root/.cargo/git:ro -w /work -e RUSTC_BOOTSTRAP=1 -e RUSTFLAGS='-C target-cpu=native' localhost/mork-parity:local cargo metadata --locked --offline --features wam --format-version 1
```

Exit 101: Cargo cannot fetch `aliasable v0.1.3` because it is missing from the mounted registry cache and offline mode forbids HTTP. Full stderr: `../history-a/metadata-preflight.stderr`. This only establishes the first missing dependency; other missing packages may follow. No dependencies were installed and no compile or timed probe was attempted. Historical endpoint cannot yet be built offline with these caches.

### Current checkpoint divisor smoke

Using the saved `peano-results/baseline` executable (SHA-256 `613b16fafb86dc13bd82d53909b0b8b21973b72781caf1953876e256e01ec279`), previously built against published Core `82d2901`, the small checked fixture tests `find-divisor(10403, 2) = 101` (10403 = 101 × 103). It returned `[true]` twice with exit 0 at 0.417650 s and 0.392040 s wall, each with a 10 s cap. These are startup-dominated smoke timings, not a good/slow endpoint classification.

The scratch integration's checkpoint-listed source files match the integration worktree byte for byte, using the saved baseline manifest; its current lockfile differs because it was subsequently changed to the prototype path dependency. The reproduction record says the saved binary was built against the published pin before that change; the original baseline lockfile was not saved, so exact full dependency-lock identity cannot be verified retrospectively. No new binary was built.

Exact command:

```sh
podman run --rm -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes:/trial -w /trial/diagnostics/divisor-smoke localhost/mork-parity:local sh -c 'for n in 1 2; do start=$(date +%s%N); timeout 10 /trial/peano-results/baseline --wam divisor.metta > run-$n.stdout 2> run-$n.stderr; rc=$?; end=$(date +%s%N); printf "run=%s exit=%s wall_ns=%s output=" "$n" "$rc" "$((end-start))"; cat run-$n.stdout; done'
```

Fixture and per-run stdout/stderr: `../diagnostics/divisor-smoke/`. No peak RSS captured.

### Current C reduced hyperpose smoke

The saved baseline binary was also run twice per fixture in alternating order in the parity container, each with a 10-second cap. Cheap `(prime? 101)` returned `[true]` in 0.391862/0.375511 s; mixed expensive/cheap `once (hyperpose ...)` returned `[true]` in 0.373807/0.376840 s. All exited 0. These startup-dominated reduced observations do not supply a historical endpoint, retry counts or a bisect threshold. Exact command, fixtures and raw files are linked from [ticket 06](06-hyperpose.md). The baseline binary and its lockfile provenance limitation remain as described in the divisor smoke above.

## Historical executable now verified

The first build showed that `add_clauses` was absent. Applying patches from the scratch directory under the parent Git worktree had skipped their paths. Initializing the vendor directory as its own Git root fixed the path selection. All seven patches applied and the method was present before building. The offline release build on `f1207fc` then completed. The same divisor smoke used for current C returned `[true]` twice in 0.367 and 0.338 s. These runs include startup and do not give a clean fast/slow pair. [Build and output](../implementation-pass/logs/history-a-retry.log)

Two alternating K=150 Peano runs on each binary also returned `[true]`. The historical checkout took 5.224 and 5.252 s. Checkpoint C took 4.749 and 4.801 s. Both pass the 10-second gate, so this comparison gives no pass/timeout boundary for a Git bisect. Historical A versus current C also changes both the engine and space storage. [Raw timings](../implementation-pass/logs/peano-history.tsv)
