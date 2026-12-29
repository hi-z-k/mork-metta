# Ticket 19 Independent Verification Report

- **Target checkout (read-only)**: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/active` (base `HEAD`: `cc8207d99963e7df27ca7601e67c9ee8a59efa97`, left completely unmodified; `active/src/wam/lower.rs` SHA-256 unchanged before and after verification)
- **Baseline reference**: Ticket 18 corrected candidate in `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket18-verification-corrected/work/candidate-src` and binary `ticket18-verification-corrected/bin/candidate-mork-metta` (copied as `bin/baseline-mork-metta`)
- **Container image**: `localhost/mork-parity:local` (`RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, Python 3.13.18, `/usr/bin/swipl`)
- **Serialization**: All builds, focused tests, review repros, golden harness runs, and benchmarks were serialized via `herdr-heavy` (`commands.txt`).

## 1. Source Isolation, Diffs & Hashes

- `work/candidate-src`: fresh copy of `active` (excluding `.git`, `target`, `target-docker`).
- `work/golden-src`: separate fresh copy of `active` used for running `golden_harness` (`tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` updated in copy only).
- `diff -rq` between `ticket18-verification-corrected/work/candidate-src` and `active` shows **only `src/wam/lower.rs` differs** (`ticket18-vs-ticket19.diff`):
  - `Lowerer::b_space_pat` (`src/wam/lower.rs:2664-2673`): fast-paths `(add-atom &self atom_e)` when `is_provably_ordinary_space_data(atom_e)` is true, lowering to `unify(out, [])` followed by `$sp_hadd('&self', a)` instead of `space_add_(sv, a, out)`.
  - `is_provably_ordinary_space_data` (`src/wam/lower.rs:3983-3995`): classifies symbols not starting with `$`, numbers, strings, 3-element `(cons h t)` where `h` is not `=` or `$...`, other 3-element lists whose head is not `=` or `$...`, and all non-3-element lists as provably non-rule data.
  - Unit tests (`src/wam/lower.rs:3856-3980`): `direct_data_write_lowers_only_proven_self_ordinary_data` and `direct_data_write_preserves_duplicates_invalid_spaces_rules_and_interleaving`.

| Artifact | SHA-256 |
|---|---|
| `bin/baseline-mork-metta` (Ticket 18 corrected `--features wam`) | `594d4c3121c83feeea7626a4f6043ada6f3d6f798c6918955606c494509d31b1` |
| `bin/candidate-mork-metta` (Ticket 19 fresh `--features wam`) | `3451f9188c74de05774cc66988759ea9dcb39f6041b1fc46ea93e2ac9de00efb` |
| `active/src/wam/lower.rs` (Ticket 19) | `84ef5b93e5e4c5efb761cdcca07ea6f255ae3890fb51e1f30948c8f9ae6ee02c` |
| `ticket18-verification-corrected/work/candidate-src/src/wam/lower.rs` | `2616a8d29824d9be726b2ce3b7a676fa0af373edb54c7bd3f9de0e895dba06f4` |
| `ticket18-vs-ticket19.diff` | `49a09dfd088e8095dc462cf5951a735b51e8d9199faa59639a813eab08ac1d59` |
| `baseline-vs-ticket19.diff` | `1554afab1bc54167a3b0f60ae2f1ed62ad86b8866962fdec07e1e35148bad127` |
| `golden/candidate-STATUS-wam.md` | `e8f145f8a5ee0328da7832b0ef5126c23c257d5d60fa963a3ad86858118330c1` |
| `golden/candidate-passing-wam.txt` | `3c98b7a870a2052118bf40e3c2430179fef6fa3f85935c6eccde662138c8fa07` |

## 2. Review Findings & Baseline vs. Candidate Reproductions (`repros/`, `logs/repros.log`)

### Verdict Summary
- **Source parity is NOT proven** — **1 failing check area (`&self` resolution under `bind!`)** with **5 failing baseline-vs-candidate WAM parity repros** (`01_bind_self_new_space`, `02_bind_self_alias_other`, `03_bind_self_invalid_space`, `04_bind_self_mixed_rule_and_data`, `06b_bind_self_invalid_output_constraint`).
- **All other 5 check areas passed parity** in our standalone review repros (`05`, `06`, `07a`, `07b`, `08`, `09`).

### Detailed Check Matrix

1. **`&self` resolution and `bind!` alias behavior — FAIL (Regression vs. Ticket 18 WAM and VM)**
   - **Root cause**: `src/wam/prelude.pl:273-280` defines `space_add_(S0, A, []) :- space_resolve_(S0, S), space_put_(S, A), rule_add_(S, A).` where `space_resolve_` checks `'$bind'(X, V0)` and `space_put_` checks `space_require_reference_(S)`. `space_match_`, `space_remove_`, and `space_atoms_` all go through `space_resolve_`. In `src/wam/lower.rs:2664-2673`, Ticket 19 bypasses `space_add_` and emits `$sp_hadd('&self', a)` directly whenever `space` is `Expr::Symbol("&self")` and `is_provably_ordinary_space_data(atom_e)` is true, ignoring any runtime `!(bind! &self ...)` binding. (Unit test `direct_data_write_preserves_duplicates_invalid_spaces_rules_and_interleaving` only tested `!(bind! &kbe (new-space))` and `!(bind! &bad 123)`, not `!(bind! &self ...)`.)
   - **Repro `01_bind_self_new_space`**: `!(bind! &self (new-space)) !(add-atom &self (fact 1)) !(collapse (match &self (fact $x) $x))`
     - `baseline_wam`: `exit=0`, `[()] | [()] | [(1)]` (and `candidate_vm`: `true | true | (1)`)
     - `candidate_wam`: `exit=0`, `[()] | [()] | [()]` (writes to original `&self`, while `match &self` queries `&space1`)
   - **Repro `02_bind_self_alias_other`**: `!(bind! &other (new-space)) !(bind! &self &other) !(add-atom &self (fact 42)) !(collapse (match &other (fact $x) $x)) !(collapse (match &self (fact $x) $x))`
     - `baseline_wam`: `exit=0`, `[()] | [()] | [()] | [()] | [(42)]` (and `candidate_vm`: `... | () | (42)`)
     - `candidate_wam`: `exit=0`, `[()] | [()] | [()] | [()] | [()]`
   - **Repro `03_bind_self_invalid_space`**: `!(bind! &self 123) !(add-atom &self (fact 1))`
     - `baseline_wam`: `exit=1`, `stderr='Error: expected space reference, got 123'`
     - `candidate_wam`: `exit=0`, `[()] | [()]` (silently bypasses `space_require_reference_`)
   - **Repro `04_bind_self_mixed_rule_and_data`**: `!(bind! &self (new-space)) !(add-atom &self (item 1)) !(add-atom &self (= (dyn $x) (+ $x 10))) !(collapse (match &self $a $a)) !(dyn 5)`
     - `baseline_wam`: `exit=0`, `[()] | [()] | [()] | [((item 1) (= (dyn $_) (+ $_ 10)))] | [(dyn 5)]`
     - `candidate_wam`: `exit=0`, `[()] | [()] | [()] | [((= (dyn $_) (+ $_ 10)))] | [(dyn 5)]` (ordinary data goes to `&self` while dynamic rule falls back to `space_add_` and goes to `&space1`)
   - **Repro `06b_bind_self_invalid_output_constraint`**: `(= (put-fact) (add-atom &self (side-effect 1))) !(bind! &self 123) !(succeedsPredicate (quote (put-fact 1))) !(succeedsPredicate (quote (put-fact ())))`
     - `baseline_wam`: `exit=1`, `stderr='Error: expected space reference, got 123'` (fails on `(put-fact 1)` before throwing on `(put-fact ())`)
     - `candidate_wam`: `exit=0`, `[()] | [False] | [True]`

2. **Quoted term classification incl. `cons` / improper lists — PASS (`05_quoted_cons_improper_lists`, `wam_parity=True`)**
   - `(cons a b)`, `(cons a $x)`, `(cons = ...)`, `(cons = (cons ...))`, `(cons (quote =) ...)`, `(= a)`, `(= a b c)`, and `(quoted (+ 1 2))` all matched byte-for-byte between `baseline_wam` and `candidate_wam` (`exit=0`, `[()] | ... | [((+ 1 2))] | [(eq2)] | [(eq4)] | [((. (a $_)) (. (a b)))] | [(110)] | [(210)] | [(not-rule 10)]`).

3. **Variable binding and error/effect order — PASS (`07a_var_binding_and_seq`, `07b_error_effect_order`, `wam_parity=True`)**
   - `self.drain_deferred(goals)` runs before `unify(out, [])` and `$sp_hadd`, matching `space_add_` for bound variables, sequential `let*` ordering, big integers (`99999999999999999999999999`), decimals (`1.5`), strings (`"ok"`), and error propagation (`expected space reference, got bogus` on `(progn (add-atom &self (before-err 1)) (add-atom bogus (bad 2)))`).

4. **Output constraints — PASS when `&self` is not rebound (`06_output_constraints_and_order`, `wam_parity=True`)**
   - Because `unify(out, [])` is emitted before `$sp_hadd`, constrained outputs (`(succeedsPredicate (quote (put-fact 1)))`, `(succeedsPredicate (quote (wrap-put (Pair 1 ok))))`) fail cleanly (`[False]`) without mutating `&self`, while `(succeedsPredicate (quote (put-fact ())))` succeeds (`[True]`) and inserts `(side-effect 1)`.

5. **Dynamic rules — PASS (`08_dynamic_rules_all_shapes`, `wam_parity=True`)**
   - Dynamic rules added via literal `(= ...)`, `$r` variable, `($eq ...)` variable head, `(cons = (...))`, and nested `(cons = (cons ...))` all bypass the fast path and execute identically (`[15] | [(dyn-lit 5)] | [12] | [7] | [10] | [29]`).

6. **Remove / duplicates — PASS (`09_remove_and_duplicates`, `wam_parity=True`)**
   - `remove-atom` still uses `space_remove_` and `$sp_hadd` uses `MorkSpace::add_atom` (`btm.insert`); duplicate inserts and interleaved `remove-atom` match baseline (`[()] | [()] | [((1 a))] | [()] | [()] | [((2 b))] | [()] | [((1 a) (2 b))]`).

## 3. Focused WAM Tests (`work/candidate-src`, `--release --locked --offline --features wam`)

From `logs/focused-wam-tests.log`:
- `cargo test --release --locked --offline --features wam --lib wam`: **45 passed, 0 failed** (43 from Ticket 18 + 2 new Ticket 19 tests in `wam::lower::tests`).
- `cargo test --release --locked --offline --features wam --test wam_smoke --test wam_install --test wam_metta`:
  - `wam_smoke`: **2 passed, 0 failed**
  - `wam_install`: **2 passed, 0 failed**
  - `wam_metta`: **31 passed, 0 failed**

## 4. Full Golden Harness (`MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10`, `--features wam,python-bridge,prolog-bridge`)

- **Ticket 19 Candidate** (`logs/golden-candidate.log`, `golden/candidate-STATUS-wam.md`):
  - `golden[wam] total=103 PASS=95 FAIL=1 TIMEOUT=7 CRASH=0`; `golden_harness` test suite: **3 passed, 0 failed**.
- **Comparison against Ticket 18 Corrected** (`golden/status-diff.patch`, `golden/passing-diff.patch`):
  - **Zero diff** in `STATUS-wam.md` or `passing-wam.txt`.
  - Preexisting failure remains `matespace_small: FAIL exp [true] act [false]`.
  - The 7 timeouts remain unchanged (`hyperpose_primes`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `scale`), even though `scale` and `matespacefast` use `(add-atom &self ...)`.

## 5. Performance Checks (`bench/`)

### Unchanged `examples/holbenchmark.metta` Alternating Pairs (`bench/results.tsv`, `logs/holbenchmark-pairs.log`)
Note: `examples/holbenchmark.metta` contains zero `add-atom`/`remove-atom`/`bind!` calls.

| Fixture | Pair | Role | Exit | Wall (s) | CPU (s) | Peak RSS (KiB) | Stdout SHA-256 | Verdict |
|---|---:|---|---:|---:|---:|---:|---|---|
| `holbenchmark-10s` | 1 | baseline | 0 | 7.507 | 7.469 | 368,448 | `296dc6d0f7b7` | PASS |
| `holbenchmark-10s` | 1 | candidate | 0 | 7.249 | 7.212 | 368,196 | `296dc6d0f7b7` | PASS |
| `holbenchmark-10s` | 2 | candidate | 0 | 7.370 | 7.337 | 368,252 | `296dc6d0f7b7` | PASS |
| `holbenchmark-10s` | 2 | baseline | 0 | 7.350 | 7.319 | 368,616 | `296dc6d0f7b7` | PASS |
| `holbenchmark-10s` | 3 | baseline | 0 | 7.334 | 7.305 | 368,436 | `296dc6d0f7b7` | PASS |
| `holbenchmark-10s` | 3 | candidate | 0 | 7.311 | 7.277 | 368,588 | `296dc6d0f7b7` | PASS |
| `holbenchmark-40s` | 1 | baseline | 0 | 7.511 | 7.478 | 368,444 | `296dc6d0f7b7` | PASS |
| `holbenchmark-40s` | 1 | candidate | 0 | 7.449 | 7.417 | 368,408 | `296dc6d0f7b7` | PASS |

- `holbenchmark` is unchanged (median 10s wall: `7.350 s` baseline vs `7.311 s` candidate, within noise; both pass 3/3 at 10s and 1/1 at 40s with identical stdout `296dc6d0f7b7ea2cc6e58096ab1c0ee71a6bba0411ecbd86284aba94b6a96409`).

### `add-atom &self` 20k Loop Microbenchmark (`bench/add_atom_bench.metta`, `logs/add-atom-pairs.log`)
- 20,000 iterations of `(add-atom &self (r $K $K10))` followed by `(length (collapse (match &self (r $x $y) (r $x $y))))`:
  - `baseline` (Ticket 18): `1.055 s`, `1.053 s`, `1.085 s` wall (median `1.055 s`, RSS ~68 MiB)
  - `candidate` (Ticket 19): `0.616 s`, `0.603 s`, `0.609 s` wall (median `0.609 s`, ~42% faster wall time, RSS ~55 MiB)

### Performance Verdict
- **Targeted `add-atom &self` throughput improvement is proven** (~42% faster wall time on 20k `add-atom &self` insertions), and `holbenchmark` does not regress.
- **Golden timeout improvement is NOT proven**: all 7 golden timeouts (`scale`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `hyperpose_primes`) and `matespace_small` (`FAIL`) remain unchanged from Ticket 18.
- **Source parity is NOT proven** due to the `&self` `bind!` resolution bypass (`01`–`04`, `06b`).

Note: Intermediate `work/candidate-src/target` (3.4 GB) and `work/golden-src/target` (2.6 GB) were removed after running all builds and tests; binaries, diffs, scripts, repros, raw outputs, golden snapshots, hashes, commands, and logs are preserved under `ticket19-verification/`.
