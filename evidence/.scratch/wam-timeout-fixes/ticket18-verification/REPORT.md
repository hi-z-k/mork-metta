# Ticket 18 Independent Verification Report

- **Target checkout**: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/active` (base `HEAD`: `cc8207d99963e7df27ca7601e67c9ee8a59efa97`, left completely unmodified)
- **Container image**: `localhost/mork-parity:local` (`rustc 1.98.0 (88d9e12ae 2026-08-18)`, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, Python 3.13.18 with `torch`, `/usr/bin/swipl`)
- **Serialization**: All builds, focused tests, benchmark pairs, and golden harness runs were serialized via `herdr-heavy`.

## 1. Source Isolation & Hashes

- `work/candidate-src`: temporary copy of `active` (excluding `.git`, `target`, `target-docker`).
- `work/baseline-src`: temporary copy derived from `active` preserving all preexisting edits (`src/space/core.rs`, `src/wam/mork_space.rs`, `src/wam/prelude.pl`, `tests/golden/*`, `tests/golden_harness.rs`, and `succeeds_predicate_surfaces_exceptions_after_a_solution` in `src/wam/lower.rs`) while reverting `src/wam/mod.rs` and all ticket 18 hunks in `src/wam/lower.rs` back to `HEAD` (`cc8207d`).
- Verified `diff -ru work/baseline-src work/candidate-src` (`ticket18-isolated.diff`) touches only `src/wam/lower.rs` and `src/wam/mod.rs`.

| Artifact | SHA-256 |
|---|---|
| `bin/baseline-mork-metta` (`--features wam`) | `a0738dadbf5eb77b00b9fa4a018367087b7f5711b39c13757d377959ce15d775` |
| `bin/candidate-mork-metta` (`--features wam`) | `8bb7a33cd524e89f22e49464b1c5ec9f7a0741b2a04c31a7f15ebd16873d5452` |
| `active/target/release/mork-metta` (preexisting) | `400004c43bdb109f8a27374654e70135b021b5e8a3238a41e981f6eedc903643` |
| `active/examples/holbenchmark.metta` | `3803dd9aa406189dc2cfcd36f7cdf2d23f14b914a49e8ff9b3788645032d0f23` |
| Completed `holbenchmark.metta` stdout (`[true]\n`×4) | `296dc6d0f7b7ea2cc6e58096ab1c0ee71a6bba0411ecbd86284aba94b6a96409` |

## 2. Focused WAM Tests (`candidate-src`, `--release --locked --offline --features wam`)

- `cargo test --release --locked --offline --features wam --lib wam`: **40 passed, 0 failed** (`logs/focused-wam-tests.log`), including `specializes_holbenchmark_callable_targets_and_preserves_results`, `keeps_generic_dispatch_when_target_or_arity_uncertain`, `callable_specialization_preserves_ordered_answers_effects_and_errors`, `repeated_eval_reuses_callable_specialization_and_install_invalidates_cleanly`, `stale_specialization_blocked_after_subsequent_definition`, and `dynamic_rules_and_eval_errors_prevent_stale_specialization`.
- `cargo test --release --locked --offline --features wam --test wam_smoke --test wam_install --test wam_metta`:
  - `wam_install`: **2 passed, 0 failed**
  - `wam_metta`: **31 passed, 0 failed**
  - `wam_smoke`: **2 passed, 0 failed**

## 3. Unchanged `examples/holbenchmark.metta` Alternating Pairs (`bench/results.tsv`, `bench/results.json`)

Measured after warmup (`examples/math.metta`, 1 baseline + 1 candidate) using `timeout <cap_s> <bin> --wam examples/holbenchmark.metta` and `os.wait4`:

| Fixture | Pair | Role | Exit | Wall (s) | CPU (s) | Peak RSS (KiB) | Stdout SHA-256 | Verdict |
|---|---:|---|---:|---:|---:|---:|---|---|
| `holbenchmark-10s` | 1 | baseline | 124 | 10.032 | 9.992 | 311,404 | `e3b0c44298fc` (empty) | TIMEOUT |
| `holbenchmark-10s` | 1 | candidate | 0 | 6.904 | 6.873 | 370,600 | `296dc6d0f7b7` (`[true]`×4) | PASS |
| `holbenchmark-10s` | 2 | candidate | 0 | 6.880 | 6.850 | 370,452 | `296dc6d0f7b7` (`[true]`×4) | PASS |
| `holbenchmark-10s` | 2 | baseline | 124 | 10.032 | 9.993 | 313,112 | `e3b0c44298fc` (empty) | TIMEOUT |
| `holbenchmark-10s` | 3 | baseline | 124 | 10.034 | 9.993 | 313,436 | `e3b0c44298fc` (empty) | TIMEOUT |
| `holbenchmark-10s` | 3 | candidate | 0 | 6.875 | 6.846 | 370,236 | `296dc6d0f7b7` (`[true]`×4) | PASS |
| `holbenchmark-40s` | 1 | baseline | 0 | 19.058 | 18.986 | 450,144 | `296dc6d0f7b7` (`[true]`×4) | PASS |
| `holbenchmark-40s` | 1 | candidate | 0 | 6.876 | 6.846 | 370,356 | `296dc6d0f7b7` (`[true]`×4) | PASS |

- Candidate passed **3/3** runs under the 10 s cap (`6.904 s`, `6.880 s`, `6.875 s` wall; median `6.880 s`), compared to **3/3** baseline `TIMEOUT` at 10 s and `19.058 s` baseline completion at 40 s (`2.77×` speedup).
- Candidate stdout matched baseline 40 s stdout byte-for-byte (`296dc6d0f7b7ea2cc6e58096ab1c0ee71a6bba0411ecbd86284aba94b6a96409`, four `[true]` lines) with empty stderr on every completed run.

## 4. Full Golden Harness (`MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10`, `--features wam,python-bridge,prolog-bridge`)

- **Candidate** (`logs/golden-candidate.log`, `golden/candidate-STATUS-wam.md`):
  - `golden[wam] total=103 PASS=95 FAIL=1 TIMEOUT=7 CRASH=0`, `golden_harness` test suite: **3 passed, 0 failed**.
- **Baseline** (`logs/golden-baseline.log`, `golden/baseline-STATUS-wam.md`):
  - `golden[wam] total=103 PASS=94 FAIL=1 TIMEOUT=8 CRASH=0`, `golden_harness` test suite: **3 passed, 0 failed**.
- **Diff (`golden/status-diff.patch`, `golden/passing-wam.txt`)**:
  - `holbenchmark`: `TIMEOUT` -> `PASS`.
  - Zero regressions (`matespace_small` remains the single preexisting `FAIL`, and the 7 remaining timeouts are `hyperpose_primes`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `scale`).

## 5. Limitations & Notes

1. `golden_harness` requires `--features wam,python-bridge,prolog-bridge` inside `localhost/mork-parity:local` (which provides Python `torch` and `swipl`) because `active/tests/golden/passing-wam.txt` includes `python` and `torch`. Without `python-bridge` (as seen in the preexisting `active/tests/golden/STATUS-wam.md` snapshot on disk), `python` and `torch` crash with `py-call: python-bridge feature not enabled` and fail the `passing-wam.txt` ratchet.
2. `active/target/release/mork-metta` (`400004c4...`) differs in SHA-256 from `bin/candidate-mork-metta` (`8bb7a33c...`) because `active` has `[profile.release] debug = true` and was previously built from a different path/environment, whereas verification binaries were built cleanly inside `localhost/mork-parity:local` at `/work`.
3. `work/target-baseline` and `work/target-candidate` intermediate Cargo build directories were removed after copying binaries and completing tests to reclaim ~7 GB of disk space; all binaries, diffs, scripts, raw stdout/stderr captures, golden snapshots, and logs are preserved under `ticket18-verification/`.
