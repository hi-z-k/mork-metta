# Ticket 18 Corrected Independent Verification Report

- **Target checkout**: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/active` (base `HEAD`: `cc8207d99963e7df27ca7601e67c9ee8a59efa97`, left completely unmodified)
- **Container image**: `localhost/mork-parity:local` (`RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, Python 3.13.18 with `torch`, `/usr/bin/swipl`)
- **Serialization**: All builds, focused tests, benchmark pairs, golden harness runs, and review repros were serialized via `herdr-heavy`.
- **Reused baseline**: Reused `baseline-src`, `bin/baseline-mork-metta`, `golden/baseline-STATUS-wam.md`, and `golden/baseline-passing-wam.txt` from `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket18-verification`.

## 1. Source Isolation & Hashes

- `work/candidate-src`: fresh copy of `active` (excluding `.git`, `target`, `target-docker`).
- `work/golden-src`: separate fresh copy of `active` used for running `golden_harness` (`tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` updated in copy only).
- `baseline-vs-corrected.diff`: `diff -ru` between `ticket18-verification/work/baseline-src` and `work/candidate-src`; touches `src/wam/lower.rs`, `src/wam/mod.rs`, and the preexisting uncommitted `tests/golden/STATUS-wam.md` snapshot in `active`.
- `prior-candidate-vs-corrected.diff`: `diff -ru` between `ticket18-verification/work/candidate-src` and `work/candidate-src`, capturing the four review corrections in `src/wam/lower.rs` and `src/wam/mod.rs` (`lower_callable_target` `apply_p` failure semantics, `MAX_CALLABLE_SPECS = 256` cap, `$call_{id}_{fn_name}` naming, and checking `quoted_pos` before the recursive self-call check in `is_safe_callable_var_usage`, plus new unit tests).

| Artifact | SHA-256 |
|---|---|
| `bin/baseline-mork-metta` (reused `--features wam`) | `a0738dadbf5eb77b00b9fa4a018367087b7f5711b39c13757d377959ce15d775` |
| `bin/candidate-mork-metta` (fresh `--features wam`) | `594d4c3121c83feeea7626a4f6043ada6f3d6f798c6918955606c494509d31b1` |
| `active/src/wam/lower.rs` | `2616a8d29824d9be726b2ce3b7a676fa0af373edb54c7bd3f9de0e895dba06f4` |
| `active/src/wam/mod.rs` | `648d4005b3e5b8cdfa118183b7ec2ddd62faeb40328a558aed0817cec7979d63` |
| `active/examples/holbenchmark.metta` | `3803dd9aa406189dc2cfcd36f7cdf2d23f14b914a49e8ff9b3788645032d0f23` |
| `bench/raw/holbenchmark-40s-p1-baseline.stdout` (`[true]\n`×4) | `296dc6d0f7b7ea2cc6e58096ab1c0ee71a6bba0411ecbd86284aba94b6a96409` |
| `bench/raw/holbenchmark-40s-p1-candidate.stdout` (`[true]\n`×4) | `296dc6d0f7b7ea2cc6e58096ab1c0ee71a6bba0411ecbd86284aba94b6a96409` |
| `baseline-vs-corrected.diff` | `1ce895bed3016189ece4428d8ac0616c8ca2fa574f2b59e902dc38981e361f9c` |
| `prior-candidate-vs-corrected.diff` | `2554b5952259f20e8c49151ccedd1bf4fa5e53aeaa079f669a0c06afb7af3c0b` |

## 2. Focused WAM Tests (`candidate-src`, `--release --locked --offline --features wam`)

- `cargo test --release --locked --offline --features wam --lib wam`: **43 passed, 0 failed** (`logs/focused-wam-tests.log`), including:
  - `wam::lower::tests::specializes_holbenchmark_callable_targets_and_preserves_results`
  - `wam::lower::tests::keeps_generic_dispatch_when_target_or_arity_uncertain`
  - `wam::lower::tests::callable_specialization_preserves_ordered_answers_effects_and_errors`
  - `wam::tests::generated_spec_names_do_not_collide_with_user_f_call_0`
  - `wam::tests::specialized_callable_matches_generic_apply_p_semantics`
  - `wam::tests::callable_specialization_cap_falls_back_to_generic_and_persists_across_invalidation`
- `cargo test --release --locked --offline --features wam --test wam_smoke --test wam_install --test wam_metta`:
  - `wam_install`: **2 passed, 0 failed**
  - `wam_metta`: **31 passed, 0 failed**
  - `wam_smoke`: **2 passed, 0 failed**

## 3. Unchanged `examples/holbenchmark.metta` Alternating Pairs (`bench/results.tsv`, `bench/results.json`)

Measured after warmup (`examples/math.metta`, 1 baseline + 1 candidate) using `timeout <cap_s> <bin> --wam examples/holbenchmark.metta` and `os.wait4`:

| Fixture | Pair | Role | Exit | Wall (s) | CPU (s) | Peak RSS (KiB) | Stdout SHA-256 | Verdict |
|---|---:|---|---:|---:|---:|---:|---|---|
| `holbenchmark-10s` | 1 | baseline | 124 | 10.036 | 9.996 | 312,216 | `e3b0c44298fc` (empty) | TIMEOUT |
| `holbenchmark-10s` | 1 | candidate | 0 | 7.809 | 7.776 | 369,064 | `296dc6d0f7b7` (`[true]`×4) | PASS |
| `holbenchmark-10s` | 2 | candidate | 0 | 7.407 | 7.372 | 369,040 | `296dc6d0f7b7` (`[true]`×4) | PASS |
| `holbenchmark-10s` | 2 | baseline | 124 | 10.032 | 9.987 | 312,240 | `e3b0c44298fc` (empty) | TIMEOUT |
| `holbenchmark-10s` | 3 | baseline | 124 | 10.035 | 9.991 | 312,168 | `e3b0c44298fc` (empty) | TIMEOUT |
| `holbenchmark-10s` | 3 | candidate | 0 | 7.716 | 7.683 | 368,924 | `296dc6d0f7b7` (`[true]`×4) | PASS |
| `holbenchmark-40s` | 1 | baseline | 0 | 19.312 | 19.236 | 447,636 | `296dc6d0f7b7` (`[true]`×4) | PASS |
| `holbenchmark-40s` | 1 | candidate | 0 | 9.649 | 9.488 | 368,724 | `296dc6d0f7b7` (`[true]`×4) | PASS |

- Candidate passed **3/3** runs under the 10 s cap (`7.809 s`, `7.407 s`, `7.716 s` wall; median `7.716 s`) and completed at 40 s in `9.649 s`, compared to **3/3** baseline `TIMEOUT` at 10 s and `19.312 s` baseline completion at 40 s.
- Candidate stdout matched baseline 40 s stdout byte-for-byte (`296dc6d0f7b7ea2cc6e58096ab1c0ee71a6bba0411ecbd86284aba94b6a96409`, four `[true]` lines) with empty stderr on every completed run.

## 4. Full Golden Harness (`MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10`, `--features wam,python-bridge,prolog-bridge`)

- **Candidate** (`logs/golden-candidate.log`, `golden/candidate-STATUS-wam.md`):
  - `golden[wam] total=103 PASS=95 FAIL=1 TIMEOUT=7 CRASH=0`, `golden_harness` test suite: **3 passed, 0 failed**.
- **Saved Baseline** (`golden/baseline-STATUS-wam.md`):
  - `golden[wam] total=103 PASS=94 FAIL=1 TIMEOUT=8 CRASH=0`.
- **Per-example Diff (`golden/status-diff.patch`, `golden/passing-diff.patch`)**:
  - `holbenchmark`: `TIMEOUT` -> `PASS`.
  - Zero regressions (`matespace_small` remains the single preexisting `FAIL exp [true] act [false]`, and the 7 remaining timeouts are `hyperpose_primes`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `scale`).

## 5. Review Repros (`repros/`, `logs/repros.log`)

All 9 standalone `.metta` repro fixtures matched byte-for-byte between `baseline-mork-metta --wam` and `candidate-mork-metta --wam` (`wam_parity=True`, matching exit codes, stdout, and stderr; raw captures in `repros/raw/`):

1. `01_non_numeric_and_unbound.metta`: `exit=0`, `[]` for all 8 non-numeric/unbound queries (`app1 (+ 1) foo`, `app1 (+ 1) $u`, `app2 + foo 1`, `app2 + 1 foo`, `app2 + $u 1`, `app2 + 1 $u`, `((+ 1) foo)`, `((+ 1) $u)`), plus matching `collapse`/`case`/decimal/side-effect outputs. (Note: `candidate` VM backend exits 1 with `Error: +: expected number, got foo` on line 3, differing from WAM's silent failure semantics shared by both WAM baseline and WAM candidate.)
2. `02_rec_quoted.metta`: `exit=0`, `[((+ 1) 1)] | [11] | [other]` on both baseline WAM and candidate WAM. (VM backend outputs `2 | 11 | other`.)
3. `03_name_collision_f_call_0.metta` & `04_name_collision_reverse.metta`: `exit=0`, `[6] | [999]` on both baseline WAM and candidate WAM.
4. `05_spec_cap_262.metta`: `exit=0`, `[5]` through `[266]` (1,472 bytes, identical across baseline WAM and candidate WAM).
5. `06_dynamic_and_ordered.metta`: `exit=0`, `[()] | [(6 999)] | [(11 21 31)] | [41] | [(1 2)]` on both baseline WAM and candidate WAM.
6. `07_error_throw.metta`: `exit=1`, identical `existence_error(procedure, unknown_arith_arg_goal/0)` on stderr.
7. `08_error_float_overflow.metta`: `exit=1`, identical `evaluation_error(float_overflow)` on stderr.
8. `09_extra_edge_cases.metta`: `exit=0`, `[] | [] | [] | [] | [10] | [3] | [] | [] | [] | [] | []` on both baseline WAM and candidate WAM (duplicate variable `$x $x`, strings, bools, compounds, `let`-bound non-numeric values).

Note: Intermediate `work/target-candidate` (3.8 GB) was deleted after building the binary and running all tests; all binaries, diffs, scripts, raw outputs, golden snapshots, repro captures, and logs are preserved under `ticket18-verification-corrected/`.
