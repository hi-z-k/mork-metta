# Ticket 04 Audit: Compute & Hyperpose Performance Evidence

Evidence reviewed strictly from:
- `.scratch/wam-golden-parity/baseline.tsv`
- `.scratch/wam-golden-parity/diagnostics/probes/compute/results.tsv`
- `.scratch/wam-golden-parity/diagnostics/probes/holbenchmark/results.tsv`
- `.scratch/wam-golden-parity/diagnostics/probes/hyperpose-confirm/results.tsv`
- `examples/scale.metta`, `examples/holbenchmark.metta`, `examples/hyperpose_primes.metta`

All three probe TSVs ran against commit/build `sha256` `31d77d86a0787c76cd48c72624aea29cb168c43451dad787e21b70694ffb2808` with a ~10s timeout (`exit 124`, `TIMEOUT`). `baseline.tsv` has no `sha256` column.

---

## Executive Summary

| Benchmark (`examples/*.metta`) | Baseline Verdict (VM / WAM) | WAM-Specific Timeout? | Confirmed Root Cause |
| --- | --- | --- | --- |
| `scale.metta` (`K = 1,000,000`) | TIMEOUT (10.02s) / TIMEOUT (10.04s) | **No** (both VM & WAM exceed 10s) | Linear `~10x` scaling from `100,000` (`vm 1.61s` load / `2.28s` all; `wam 4.09s` load / `5.39s` all) exceeds 10s at `1,000,000`. |
| `holbenchmark.metta` (4 sub-tests) | TIMEOUT (10.31s) / TIMEOUT (10.04s) | **No** (VM times out on 3/4 `-full` + `map-small`; WAM passes all 4 `-full` individually) | Each `-full` sub-benchmark passes on WAM (`7.80s + 5.96s + 0.98s + 7.39s`), summing to `22.13s` > 10s harness cap. |
| `hyperpose_primes.metta` (3 tests) | TIMEOUT (10.05s) / TIMEOUT (10.01s) | **No** (both VM & WAM time out at 10s on baseline and `hyperpose-expensive-control`) | Full expensive-branch workload (`~5.4e17` primes) exhausts 10s on both backends; reduced `once` passes on WAM (`0.39-0.58s`) while VM still times out (`10.05-10.06s`). |

---

## 1. `examples/scale.metta` & `probes/compute/results.tsv`

**At the original 10s cap:** both VM (`10.0231s`, `115,112 KiB`) and WAM (`10.0373s`, `326,696 KiB`) are classified `TIMEOUT` (exit `124`). With a 70s cap, VM passes in 23.65s, while WAM has a WAM-specific native stack-overflow abort at 62.51s.

### Confirmed Causes
- **Both backends scale linearly past 10s before reaching `K = 1,000,000`** (`probes/compute/results.tsv`):
  - `K = 1,000`: `-load` is `0.032s` (`20,524 KiB`) on VM vs `0.466s` (`22,652 KiB`) on WAM; `-all` is `0.037s` (`20,592 KiB`) on VM vs `0.479s` (`25,640 KiB`) on WAM.
  - `K = 10,000`: `-load` is `0.163s` (`20,592 KiB`) on VM vs `0.787s` (`37,808 KiB`) on WAM; `-all` is `0.225s` (`31,344 KiB`) on VM vs `0.894s` (`48,600 KiB`) on WAM. (Anomaly: WAM `scale-10000-first` took `1.270s` vs `0.894s` for `-all`, though at `100,000` `-first` is `4.247s` vs `5.390s` for `-all`.)
  - `K = 100,000`: `-load` alone takes `1.611s` (`22,068 KiB`) on VM vs `4.092s` (`119,900 KiB`) on WAM; `-all` takes `2.275s` (`150,252 KiB`) on VM vs `5.390s` (`246,944 KiB`) on WAM. Other single/indexed queries (`-first`, `-second`, `-rel`, `-both`) add `<= 0.19s` over `-load` on both backends (`vm 1.581-1.797s`, `wam 4.062-4.282s`).
- **Load + `q-all` dominate time and RSS**: Moving from `10k` to `100k` increases `-load` by `~9.9x` on VM and `~5.2x` on WAM (total time minus ~0.45s fixed WAM startup scales `~10.9x` per `10x` rows). At `K = 100,000`, WAM is `~2.54x` slower than VM on `-load` (`4.092s` vs `1.611s`) and uses `~5.43x` the RSS (`119,900 KiB` vs `22,068 KiB`); `q-all` adds `~128 MiB` RSS on both backends (`128,184 KiB` on VM, `127,044 KiB` on WAM).

### Hypotheses (superseded by 70s run below)
- The original 10s probes could not distinguish a slow pass from a failure. The observed 1M stack overflow below supersedes the linear-time extrapolation.

### Missing Measurements
- Uncapped (no-10s-timeout) timing and peak RSS for `scale.metta` at `K = 1,000,000` (load-only and full `indexing-demo`) on both VM and WAM.
- Ticket acceptance clarity: whether parity accepts VM+WAM both exceeding a 10s cap at `1M` or requires `<= 10s` (which neither VM nor WAM meets today).

---

## 2. `examples/holbenchmark.metta` & `probes/{compute,holbenchmark}/results.tsv`

**Is the timeout WAM-specific?** No. In `baseline.tsv`, VM (`10.3142s`, `1,671,736 KiB`) and WAM (`10.0443s`, `328,772 KiB`) both time out on `examples/holbenchmark.metta`. In `probes/holbenchmark/results.tsv`, **WAM passes all 4 `-full` and all 4 `-small` cases individually**, while VM times out on 3/4 `-full` cases plus `map-small` (up to `4,842,336 KiB` RSS).

### Confirmed Causes
- **Cumulative multi-benchmark time exceeds 10s on WAM** (`probes/holbenchmark/results.tsv`):
  - `holbenchmark-map-full` (`range 1000000` + `map-flat`): VM `TIMEOUT 10.320s` (`2,414,892 KiB`), WAM **`PASS 7.801s`** (`327,172 KiB`)
  - `holbenchmark-map-small`: VM `TIMEOUT 10.621s` (`4,842,336 KiB`), WAM **`PASS 0.813s`** (`30,772 KiB`)
  - `holbenchmark-fold-full` (`deep-nest 20000` x `range 50`): VM `TIMEOUT 10.006s` (`79,792 KiB`), WAM **`PASS 5.963s`** (`106,648 KiB`)
  - `holbenchmark-apply-full` (`apply-many (+ 1) 100000 0`): VM `PASS 0.992s` (`90,220 KiB`), WAM **`PASS 0.977s`** (`44,964 KiB`)
  - `holbenchmark-poly-full` (`poly (+ 1) 1000000`): VM `TIMEOUT 10.286s` (`1,785,348 KiB`), WAM **`PASS 7.391s`** (`422,976 KiB`)
  - All 4 `-small` cases pass on WAM in `0.395-0.813s` (VM passes 3/4 in `0.147-0.174s`, fails `map-small` by timeout).
  - Because `examples/holbenchmark.metta` runs all four `-full` tests sequentially in one process, WAM's confirmed individual runtimes alone sum to `7.801 + 5.963 + 0.977 + 7.391 = 22.132s` (> 10s cap). Thus WAM's `baseline.tsv` timeout is a wall-clock budget/cumulative cost issue across 4 large workloads, not a correctness failure or hang.
- **Confirmed probe artifact in `probes/compute/results.tsv`**: Although `probes/compute/results.tsv` and `probes/holbenchmark/results.tsv` record the exact same `sha256` (`31d77d86...`), `compute/results.tsv` produced `FAIL (false)` on WAM for 7/8 `holbenchmark-*` cases (passing only `map-full` in `8.593s`) and `0.010-0.014s` `PASS` on VM for `fold`/`apply`/`poly` (`-full` and `-small`), whereas `holbenchmark/results.tsv` produced `PASS (true)` for all 8 WAM cases and realistic timings (`0.147-10.621s`) for VM. The earlier `compute/results.tsv` `holbenchmark-*` rows reflect malformed probe case definitions superseded by `probes/holbenchmark/results.tsv`.

### Hypotheses
- WAM's `~6-8s` per-million-element cost (`map-full`, `fold-full`, `poly-full`) is likely driven by recursive list construction/traversal and higher-order partial-application (`(+ 1)`, `+`) overhead; VM's `1.7-4.8 GiB` RSS blowups on `map`/`poly` are likely VM frame/heap allocation behavior (source not inspected).

### Missing Measurements
- Uncapped runtime and peak RSS of the unmodified combined `examples/holbenchmark.metta` on WAM (to verify total matches the `~22.1s` sum) and on VM.
- Exact parameter values (`N`) used in the `holbenchmark-*-small` cases of `probes/holbenchmark/results.tsv` (not stored in the `.tsv`).

---

## 3. `examples/hyperpose_primes.metta` & `probes/hyperpose-confirm/results.tsv`

**Is the timeout WAM-specific?** No. Both VM (`10.0493s`, `368,872 KiB`) and WAM (`10.0125s`, `30,352 KiB`) time out on `examples/hyperpose_primes.metta` in `baseline.tsv`, and both time out at `~10.03-10.05s` on `hyperpose-expensive-control` across both `compute/results.tsv` and `hyperpose-confirm/results.tsv`.

### Confirmed Causes
- **Consistent behavior across both independent probe runs** (`compute/results.tsv` and `hyperpose-confirm/results.tsv`, identical `sha256`):
  - `hyperpose-variable`: VM `PASS` (`0.013s` / `0.014s`, `stdout=true`), WAM `PASS` (`0.458s` / `0.356s`, `stdout=true`).
  - `hyperpose-reduced-all`: VM `PASS` (`0.012s` / `0.011s`), WAM `PASS` (`0.401s` / `0.346s`).
  - `hyperpose-cheap-control`: VM `PASS` (`0.017s` / `0.012s`), WAM `PASS` (`0.386s` / `0.343s`).
  - `hyperpose-reduced-once`: **VM `TIMEOUT`** (`10.046s` / `10.060s`, `303,656` / `370,988 KiB`), **WAM `PASS`** (`0.581s` / `0.390s`, `30,804` / `30,964 KiB`).
  - `hyperpose-expensive-control`: **VM `TIMEOUT`** (`10.052s` / `10.044s`, `324,468` / `340,260 KiB`), **WAM `TIMEOUT`** (`10.035s` / `10.025s`, `184,544` / `203,168 KiB`).
- **Two confirmed takeaways**:
  1. WAM's `once (hyperpose ...)` implementation **does** terminate early cleanly in `hyperpose-reduced-once` (`0.390-0.581s`) even where VM hangs (`10.05-10.06s`).
  2. When full-scale expensive branches are present (`hyperpose-expensive-control`), **both** WAM and VM fail to finish within 10s, and WAM RSS grows from `~31 MiB` (`reduced-once`) to `184-203 MiB` (`expensive-control`).
- **Unreconciled `baseline.tsv` vs probe difference**: In `baseline.tsv`, VM emitted `is ((hyperpose (3 1 2))), should (1 2 3). ❌ ` on stderr before timing out, whereas both probe TSVs show VM passing `hyperpose-variable` in `0.013-0.014s`. (Likely a binary/version difference between `baseline.tsv` and `31d77d86...`, unconfirmed because `baseline.tsv` lacks `sha256`.)

### Hypotheses
- Why `hyperpose-expensive-control` times out at 10s on WAM even though `once (hyperpose ...)` has one ~`5.4e12` ("cheap") branch (`examples/hyperpose_primes.metta` line 26): either
  1. evaluating all four lines (`17-20` or `24-27`) in `hyperpose-expensive-control` starves/spends >10s iterating across the ~`5.4e17` branches (`sqrt ≈ 7.3e8`) before the ~`5.4e12` branch (`sqrt ≈ 2.3e6`) completes under WAM's scheduler/budget rotation, **or**
  2. on WAM, even the single ~`5.4e12` branch (`~2.33M` recursive `find-divisor` steps) already takes a large fraction of / exceeds 10s (`hyperpose-cheap-control` ran in `0.34-0.39s` on WAM and `0.012-0.017s` on VM, suggesting `hyperpose-cheap-control` used smaller test numbers than `5.4e12`).
- Neither can be distinguished from the `.tsv` files alone because exact probe case inputs are not recorded.

### Missing Measurements
- The exact probe expressions are present in the cited `.metta` files. Still missing: isolated per-branch timings for the four original large primes (separating arithmetic recursion from `hyperpose` scheduling).
- Isolated single-branch baseline timing on WAM and VM for `(prime? 5421844300001)` alone (`~2.33M` `find-divisor` iterations, line 26) and for the 4-branch cheap test (lines 17-20), vs `(once (hyperpose ...))` with lines 24-27 — needed to determine whether WAM's bottleneck on `examples/hyperpose_primes.metta` is single-branch arithmetic recursion throughput (`find-divisor`) or `hyperpose` scheduling/slice starvation across the `5.4e17` branches.
- Uncapped runtime of `examples/hyperpose_primes.metta` (at least WAM) and `sha256` provenance if comparing against `baseline.tsv`.

---

## 4. Observed `scale.metta` (`K = 1,000,000`) Measurement (`baseline-bin`, `RAYON_NUM_THREADS=4`, 70s Cap)

Measured serially from `/home/hi-z-k/Projects/mork-metta-wam-integration` with `RAYON_NUM_THREADS=4` and artifacts saved under `.scratch/wam-golden-parity/diagnostics/scale-1m/`:

| Backend | Command | Exit | Elapsed | Peak RSS | Verdict | Output SHA-256 |
| --- | --- | --- | --- | --- | --- | --- |
| `vm` | `timeout --kill-after=1s 70s .../baseline-bin examples/scale.metta` | `0` | `23.6466s` | `1,313,688 KiB` | `PASS` (`true`) | `a17fcf0a2f50e2d495e4f90ce263410edc183add6c62699a2facbccf60410f74` |
| `wam` | `timeout --kill-after=1s 70s .../baseline-bin --wam examples/scale.metta` | `-6` (`SIGABRT`) | `62.5077s` | `1,847,368 KiB` | `ERROR` (empty stdout) | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

- **VM (`vm`)**: Passes correctness (`is (all: 1000000 first: 1 second: 100000 rel: 1 both: 1), should (all: 1000000 first: 1 second: 100000 rel: 1 both: 1). ✅`), taking `23.6466s` (`1,313,688 KiB` RSS). Confirms the `10s` `baseline.tsv` timeout on VM is purely wall-clock runtime (`~2.36x` the 10s cap).
- **WAM (`wam`)**: Does not hit the 70s cap; aborts at `62.5077s` (`1,847,368 KiB` RSS) with `thread 'main' has overflowed its stack` / `fatal runtime error: stack overflow, aborting`. Replaces the `~41-54s` timeout extrapolation with an observed native stack-overflow crash in addition to exceeding the 10s cap. (The call site was later isolated to recursive destruction of the temporary match-result AST; see the post-fix section below.)


## Lead review: scale failure isolated to match-list destruction

The 1M insert-only program passes on WAM, ruling out `addK` recursion as the stack-overflow point. A minimized `addK N; length(q-all)` probe passes at N=100,000 (4.429 s), but aborts with stack overflow at N=250,000 (16.968 s, 566,136 KiB) and N=500,000 (29.818 s, 1,058,456 KiB). Raising the process stack to 64 MiB makes the N=250,000 query pass. GDB at the abort shows repeated `drop_glue<wam_core::parser::ast::Term>` / `Box<Term>` frames.

Source tracing identifies the path: `sp_hmatch` wraps the host's `Vec<Term>` in `crate::Term::List`; `space_term_to_ast` builds that list as a deeply nested `ast::Term::ConsCell` chain; after `write_term_to_heap`, ordinary Rust destruction recursively drops the chain. The safe fix is iterative destruction of this temporary AST after heap writing, including the error path. Artifacts are under `../diagnostics/scale-stack/`; this was a WAM-Core bridge defect. It was fixed and verified in WAM-Core `82d2901f`; see the post-fix results below.

Review correction: the WAM-specific behavior is a stack-overflow abort beyond 60 seconds, not merely its shared 10-second timeout classification. The exact hyperpose source expressions are recorded under `../diagnostics/probes/hyperpose-confirm/`; the earlier missing-input claim was incorrect.

## Stack-overflow fix verification (2026-12-04)

WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127` adds iterative AST destruction in `src/machine/metta_install.rs` and uses it in `src/machine/system_calls.rs::sp_hmatch` immediately after heap writing. The independent review confirmed handling of all nine `ast::Term` variants and the write-error path. Core verification passed: full `cargo test --locked --offline` (128 tests), `cargo fmt --all -- --check`, and `cargo clippy --all-targets --all-features -- -D warnings`.

The integration pin was updated to `82d2901f`. Docker full golden: 94/103 PASS, 1 FAIL (`matespace_small`), 8 TIMEOUT, 0 CRASH; `scale` remains a timeout under the unchanged 10s harness. Direct `q-all` at K=250,000 returned `[done]` and `[true]`, exit 0, 11.635s elapsed including command startup. This confirms removal of the reproduced stack crash at this scale, not 1,000,000-row performance parity. The residual scale throughput and memory gap, combined holbenchmark limit, and expensive hyperpose branch remain open.

Commands/logs: Docker harness `cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge --test golden_harness` with `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS=-C target-cpu=native`, `PYO3_PYTHON=/opt/venv/bin/python`, and `PYTHONPATH=/opt/venv/lib/python3.13/site-packages` (see `golden-82d2901.log`); direct 250k probe `cargo run --release --locked --offline --features wam,python-bridge --bin mork-metta -- --wam /diag/q-all-250000.metta` (see `scale-stack/q-all-250000-82d2901.log`).

Additional 1M stack verification: the direct `q-all` reproducer (`addK 1,000,000; length(q-all)`) returned `[done]` / `[true]`, exit 0, in 41.488s after WAM-Core `82d2901f`; the previous 62.5s stack abort is gone at this scale. Peak RSS was not captured. The original `scale.metta` golden remains a 10-second timeout; no cap or expectation changed. Raw log: `scale-stack/q-all-1000000-82d2901.log`.
