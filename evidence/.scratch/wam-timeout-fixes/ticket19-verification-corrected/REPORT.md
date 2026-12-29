# Ticket 19 Corrected Independent Verification Report

- **Target checkout (read-only)**: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/active` (`HEAD` `cc8207d99963e7df27ca7601e67c9ee8a59efa97`, left completely unmodified; `active/src/wam/lower.rs` SHA-256 identical before and after verification; `git status --short` unchanged).
- **Snapshot isolation**: Source copied (excluding `.git`, `target`, `target-docker`) into separate temporary directories `/tmp/t19-corr-snap-ce0CMB` (candidate build & focused tests) and `/tmp/t19-corr-golden-lMudPY` (full golden harness), both cleaned after artifact collection.
- **Baseline binary**: Prior `ticket19-verification/bin/baseline-mork-metta` (Ticket 18 corrected `--features wam`, SHA-256 `594d4c3121c83feeea7626a4f6043ada6f3d6f798c6918955606c494509d31b1`).
- **Container & toolchain**: `localhost/mork-parity:local`, `rustc 1.98.0 (88d9e12ae 2026-08-18)`, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, CPU `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`x86_64`). All builds, tests, repros, scale benchmarks, and golden runs serialized via `herdr-heavy`.

## 1. Verdict Summary

- **Correctness & WAM Parity vs. Ticket 18 Corrected — PASS (0 new mismatches)**:
  - All **11/11** repro fixtures (including all 5 previously failing `bind! &self` repros `01`, `02`, `03`, `04`, `06b` plus `05`, `06`, `07a`, `07b`, `08`, `09`) match baseline exit code, `stdout` SHA-256, and `stderr` SHA-256 byte-for-byte.
  - Focused WAM suites pass: `--lib wam` (**46 passed, 0 failed**), `wam_smoke` (**2/2**), `wam_install` (**2/2**), `wam_metta` (**31/31**).
  - Full WAM golden harness (`--features wam,python-bridge,prolog-bridge`, `MORK_BACKEND=wam`, `MORK_GOLDEN_TIMEOUT_S=10`) reports **`total=103 PASS=95 FAIL=1 TIMEOUT=7 CRASH=0`** with **zero diff** (`status-diff.patch` and `passing-diff.patch` empty) relative to Ticket 18 corrected.
  - All completed scale pairs (`scale-write-100k`, `scale-write-1m`, `scale-original-60s`) produce byte-for-byte identical `stdout` and `stderr` between baseline and candidate.
- **Performance Gates — MIXED (Write & 60s-Scale Speedups Proven; 10s Golden Gate Incomplete)**:
  - **Proven speedups**: `scale-write-100k` improves **3.09x** (`3.327 s` -> `1.077 s`), `scale-write-1m` improves **4.30x** (`33.784 s` -> `7.855 s`, peak RSS `1,364,208 KiB` -> `446,540 KiB`), and `scale-original-60s` (`examples/scale.metta` at 60 s cap) improves **2.70x** (`36.596 s` -> `13.578 s`, peak RSS `1,980,412 KiB` -> `1,368,452 KiB`).
  - **Incomplete performance gate**: Unchanged `examples/scale.metta` at the 10 s golden timeout (`scale-original-10s`) still **times out 3/3** (`exit=124`, median `10.197 s`), and `scale` remains one of the 7 `TIMEOUT` entries in `STATUS-wam.md`. Ticket 19 alone does not meet the 10 s golden acceptance gate because `scale-write-1m` takes `~7.9 s` and the five follow-up queries in `examples/scale.metta` add `~5.7 s` (`~13.6 s` total).

## 2. Source Diffs & Artifact Hashes

`diff -rq` between `ticket18-verification-corrected/work/candidate-src` and the snapshot confirms **only `src/wam/lower.rs` changed** (`diff-files-vs-t18.txt`, `ticket18-vs-ticket19-corrected.diff`). Relative to prior Ticket 19 (`prior-t19-vs-corrected.diff`), `Lowerer::b_space_pat` (`src/wam/lower.rs:2664-2682`) now emits `if_then_else('$bind'('&self', _), space_add_('&self', a, out), '$sp_hadd'('&self', a))` after `drain_deferred` and `unify(out, [])`, preserving `bind! &self` resolution and `space_require_reference_` checks while adding `direct_data_write_preserves_bind_self_and_output_constraints`.

| Artifact | SHA-256 |
|---|---|
| `active/src/wam/lower.rs` (before & after) | `d17acad28fe42d64e1517652914e6b6238b16a5cc31643d17d0aadf0c462f0ea` |
| `ticket18-verification-corrected/.../lower.rs` | `2616a8d29824d9be726b2ce3b7a676fa0af373edb54c7bd3f9de0e895dba06f4` |
| `bin/baseline-mork-metta` (Ticket 18 corrected) | `594d4c3121c83feeea7626a4f6043ada6f3d6f798c6918955606c494509d31b1` |
| `bin/candidate-mork-metta` (Ticket 19 corrected) | `55c879b6b29f438c5fb7d9d8bad77663a9743fc9c13c256f1e55a4ad0fe3a3a1` |
| `ticket18-vs-ticket19-corrected.diff` | `9bbed2ce68ff31b27938637b8e37e31309bf62540d607929d046a6b1b6989046` |
| `prior-t19-vs-corrected.diff` | `37fd6bd3909f8e5bfec9c1975b5f6befeb438c09f3a6ee910c3b072355ff335d` |
| `golden/candidate-STATUS-wam.md` | `e8f145f8a5ee0328da7832b0ef5126c23c257d5d60fa963a3ad86858118330c1` |
| `golden/candidate-passing-wam.txt` | `3c98b7a870a2052118bf40e3c2430179fef6fa3f85935c6eccde662138c8fa07` |

## 3. Focused WAM Tests (`logs/build-and-focused-tests.log`)

- `cargo test --release --locked --offline --features wam --lib wam`: **46 passed; 0 failed** (45 from prior Ticket 19 + `direct_data_write_preserves_bind_self_and_output_constraints`).
- `cargo test --release --locked --offline --features wam --test wam_smoke --test wam_install --test wam_metta`:
  - `wam_smoke`: **2 passed; 0 failed**
  - `wam_install`: **2 passed; 0 failed**
  - `wam_metta`: **31 passed; 0 failed**

## 4. `bind!` & Prior Repro Parity (`repros/repros_summary.json`, `logs/repros.log`)

All 11 repros achieved exact WAM parity (`baseline_wam` vs `candidate_wam`: identical `exit_code`, `stdout_sha256`, `stderr_sha256`):

| Repro | Baseline WAM | Candidate WAM | Candidate VM (ref) | WAM Parity |
|---|---|---|---|---|
| `01_bind_self_new_space` | `exit=0`, `[()] \| [()] \| [(1)]` | `exit=0`, `[()] \| [()] \| [(1)]` | `exit=0`, `true \| true \| (1)` | PASS |
| `02_bind_self_alias_other` | `exit=0`, `[()] \| [()] \| [()] \| [()] \| [(42)]` | `exit=0`, `[()] \| [()] \| [()] \| [()] \| [(42)]` | `exit=0`, `true \| true \| true \| () \| (42)` | PASS |
| `03_bind_self_invalid_space` | `exit=1`, `stderr='Error: expected space reference, got 123'` | `exit=1`, `stderr='Error: expected space reference, got 123'` | `exit=0`, `true \| true` | PASS |
| `04_bind_self_mixed_rule_and_data` | `exit=0`, `[()] \| [()] \| [()] \| [((item 1) (= (dyn $_) (+ $_ 10)))] \| [(dyn 5)]` | `exit=0`, `[()] \| [()] \| [()] \| [((item 1) (= (dyn $_) (+ $_ 10)))] \| [(dyn 5)]` | `exit=0` | PASS |
| `05_quoted_cons_improper_lists` | `exit=0`, `[()] \| ... \| [(not-rule 10)]` | `exit=0`, `[()] \| ... \| [(not-rule 10)]` | `exit=0` | PASS |
| `06_output_constraints_and_order` | `exit=0`, `[False] \| [False] \| [()] \| [True] \| [(1)]` | `exit=0`, `[False] \| [False] \| [()] \| [True] \| [(1)]` | `exit=0` | PASS |
| `06b_bind_self_invalid_output_constraint` | `exit=1`, `stderr='Error: expected space reference, got 123'` | `exit=1`, `stderr='Error: expected space reference, got 123'` | `exit=0` | PASS |
| `07a_var_binding_and_seq` | `exit=0`, `[77] \| [(77)] \| [(() () (1 2))] \| [()] \| [((99999999999999999999999999 1.5 "ok"))]` | `exit=0`, identical | `exit=0` | PASS |
| `07b_error_effect_order` | `exit=1`, `stderr='Error: expected space reference, got bogus'` | `exit=1`, `stderr='Error: expected space reference, got bogus'` | `exit=1` | PASS |
| `08_dynamic_rules_all_shapes` | `exit=0`, `[15] \| [(dyn-lit 5)] \| [12] \| [7] \| [10] \| [29]` | `exit=0`, `[15] \| [(dyn-lit 5)] \| [12] \| [7] \| [10] \| [29]` | `exit=1` | PASS |
| `09_remove_and_duplicates` | `exit=0`, `[()] \| [()] \| [((1 a))] \| [()] \| [()] \| [((2 b))] \| [()] \| [((1 a) (2 b))]` | `exit=0`, identical | `exit=0` | PASS |

## 5. Scale Alternating Pairs (`bench/results.tsv`, `bench/results.json`)

| Fixture | Cap | Role | Pair 1 Wall (s) | Pair 2 Wall (s) | Pair 3 Wall (s) | Med Wall (s) | Med CPU (s) | Med RSS (KiB) | Verdicts | Stdout SHA-256 (12) |
|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|
| `scale-write-100k` | 120s | baseline | 3.336 | 3.291 | 3.327 | 3.327 | 3.310 | 114,904 | 3/3 PASS | `1b81a92d0525` (`[done]\|[true]`) |
| `scale-write-100k` | 120s | candidate | 1.067 | 1.077 | 1.077 | **1.077** | 1.071 | 76,188 | 3/3 PASS | `1b81a92d0525` (`[done]\|[true]`) |
| `scale-write-1m` | 120s | baseline | 30.403 | 33.784 | 34.108 | 33.784 | 33.518 | 1,364,208 | 3/3 PASS | `1b81a92d0525` (`[done]\|[true]`) |
| `scale-write-1m` | 120s | candidate | 7.654 | 7.855 | 8.777 | **7.855** | 7.816 | 446,540 | 3/3 PASS | `1b81a92d0525` (`[done]\|[true]`) |
| `scale-original-10s` | 10s | baseline | 10.036 | 10.035 | 10.033 | 10.035 | 9.944 | 309,552 | 3/3 TIMEOUT | `e3b0c44298fc` (empty) |
| `scale-original-10s` | 10s | candidate | 10.197 | 10.211 | 10.182 | 10.197 | 12.800 | 1,283,436 | 3/3 TIMEOUT | `e3b0c44298fc` (empty) |
| `scale-original-60s` | 60s | baseline | 38.147 | 36.596 | 36.133 | 36.596 | 42.031 | 1,980,412 | 3/3 PASS | `3f0d1cd20974` (`[true]`) |
| `scale-original-60s` | 60s | candidate | 13.578 | 13.606 | 13.563 | **13.578** | 18.967 | 1,368,452 | 3/3 PASS | `3f0d1cd20974` (`[true]`) |

*(All stderr outputs across the 24 measured scale runs were empty, SHA-256 `e3b0c44298fc...`; warmup pair `warmup-math` passed 1/1 per role with identical stdout `3dd4560000d0...`.)*

## 6. Full WAM Golden Harness & Per-Example Comparison (`golden/`, `logs/golden-candidate.log`)

- Command: `MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10 cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge --test golden_harness -- --nocapture`
- Result: `golden[wam] total=103 PASS=95 FAIL=1 TIMEOUT=7 CRASH=0`, test suite `3 passed; 0 failed` (`34.09s`).
- Per-example comparison vs. `ticket18-verification-corrected` (`golden/status-diff.patch`, `golden/passing-diff.patch`): **0 differences across all 103 examples** (`STATUS-wam.md` SHA-256 `e8f145f8a5ee0328da7832b0ef5126c23c257d5d60fa963a3ad86858118330c1`, `passing-wam.txt` SHA-256 `3c98b7a870a2052118bf40e3c2430179fef6fa3f85935c6eccde662138c8fa07`).
- Non-PASS examples (unchanged from Ticket 18 corrected):
  - **FAIL (1)**: `matespace_small` (`exp [true] act [false]`)
  - **TIMEOUT (7)**: `hyperpose_primes`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `scale`
