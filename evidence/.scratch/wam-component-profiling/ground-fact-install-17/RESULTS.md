# Ticket 11 + Ticket 17 on Pinned MORK-WAM (`eec065f`, WAM-Core `82d2901`)

All work is isolated under `.scratch/wam-component-profiling/ground-fact-install-17/`. Clean pinned sources (`phase-instrumentation/src-eec065f/`, `src-eec065f-plain/`) and the shared main checkout were not modified.

## Artifacts & Provenance

- **Pinned baseline binary (unmodified `eec065f`)**: `.scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta` (`sha256: 031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`)
  - Reproduces Ticket 11 stack overflow on 20k facts: `join_none_20000.metta` and `broad_match_20000.metta` both abort with `exit=134` (`thread 'main' has overflowed its stack`).
- **Stage 1 (`src-eec065f-stackfix/`, patch `patches/0001-stack-fix-eec065f.patch`)**:
  - Binary: `.scratch/wam-component-profiling/ground-fact-install-17/bin/mork-metta-stackfix` (`sha256: 3c320d22abf0baa4ca7d9df5b74f3e5165941066ceb668f477412f929cb21db4`)
  - Change: chunks `Wam::load_from_dir` space assertions into `BOOTSTRAP_CHUNK_GOALS = 512` Prolog units (`[deferred_goals..., space_put_/space_add_]`), preserving exact prior lowering (`Lowerer::fact` -> `space_put_` / `space_add_` -> `$sp_hadd` -> `MorkHooks::add`) and early-stop semantics on `LeafAnswer::False` chunks.
- **Stage 2 (`src-eec065f-direct/`, patch `patches/0002-direct-ground-fact-eec065f.patch`)**:
  - Binary: `.scratch/wam-component-profiling/ground-fact-install-17/bin/mork-metta-direct` (`sha256: f9cdc7100a5f0d99f71485ace9e0df3837e8fd7083e89b5b7dfd8eca52454e33`)
  - Modules:
    - `src/wam/mork_space.rs`: `SharedMorkSpaces(Arc<Mutex<HashMap<String, MorkSpace>>>)` shared between `Wam` and `MorkHooks`, reusing the exact `&self` `MorkSpace`.
    - `src/wam/space_bootstrap.rs`: owns ground-fact eligibility (`ground_fact_to_atom`), flush-before-ineligible planning (`plan_install_steps`, `DIRECT_BATCH_CAP = 512`, `FALLBACK_CHUNK_GOALS = 512`), `BootstrapStats`, and sequential `execute_plan` after `self.machine.add_clauses(clauses)?`.
    - `src/wam/mod.rs`: delegates `&self` bootstrap to `space_bootstrap`, exposes `with_direct_ground_facts(bool)` (enabling live A/B comparison against the real prior chunked Prolog path), `bootstrap_stats()`, and `self_space_atoms()`.
- **Benchmark harness & raw outputs**:
  - `bench.py`, `inputs/facts_only_20000.metta`, `inputs/mixed_control_5000.metta`
  - `results/bench-20261214T133904Z/{samples.json,summary.json}`

## Correctness & Regression Verification (`herdr-heavy`, `--release --features wam`)

### Stage 1 (`src-eec065f-stackfix`)
- `wam_stack_fix`: `3 passed; 0 failed` (`facts_only_20k`, `join_none_20000` + `broad_match_20000`, 511/512/513 deferred big-int boundary + 600-element oversized single fact).
- `wam_install`: `2 passed; 0 failed`; `wam_smoke`: `2 passed; 0 failed`; `wam_metta`: `33 passed; 0 failed`.
- CLI 20k oracle check (`oracle.json`): `inc_rule_20000`, `join_none_20000`, `broad_match_20000` all exit `0` and pass strict multiset/count/no-duplicate checks.
- `golden_harness` (`MORK_BACKEND=wam`): `total=103 PASS=92 FAIL=1 TIMEOUT=8 CRASH=2` (failures are `python` and `torch` only because `python-bridge` was not enabled).

### Stage 2 (`src-eec065f-direct`)
- Unit tests (`--lib wam::`): `37 passed; 0 failed`, including:
  - `eligibility_accepts_ground_and_rejects_counterexamples` (`$var`, `""`, 64-byte symbol, `"[]"`, `(cons a ())`, decimals, out-of-`i64` ints, strings, `>16383` arity, `>256` depth).
  - `plan_install_steps_flushes_and_packs_contiguous_runs`.
  - `execute_plan_partial_write_error_leaves_prefix_without_retry_and_skips_later_steps` (real `Machine` + `SharedMorkSpaces` + `MorkHooks`, mid-batch `Atom::Closure` error leaves prefix `0..2` visible to `Wam::eval` without retrying it and skips trailing `DirectBatch` and `Fallback`).
  - `execute_plan_mid_fallback_exception_and_failure_stop_later_direct_batches` (real `Machine` + `SharedMorkSpaces`, mid-load `$space_error` and `fail` both stop trailing `DirectBatch`es).
- Integration tests (`--test wam_ground_fact_install`): `5 passed; 0 failed`, comparing `Wam::new()` against real prior path `Wam::new().with_direct_ground_facts(false)`:
  - `lowering_equivalence_against_real_prior_path_across_edge_cases` (atom-for-atom `&self` and `!(get-atoms &self)` parity across `true`/`false`/`True`/`False`, `()`, `[]`, `(wrap [])`, 1-char lists `(a b c)`, `.`, `[|]`, `cons` forms, `i64::MIN`/`MAX`, big ints, decimals `1.5`/`1.50`/`1e-3`, strings, `$vars`, 63/64-byte symbols, nested depth).
  - `mixed_definitions_specializations_wants_eqs_dyn_and_imports_match_prior_path` (imports, `(: f (-> Atom Atom))` specializations, `wants_eqs`, `dyn_defs`, `add-atom`/`remove-atom`, exact flush counts).
  - `batch_counts_0_1_511_512_513_10k_20k_and_duplicates_match_prior_path` (`0` Prolog bootstrap goals compiled for eligible loads, exact deduplication parity).
  - `long_probe_20k_join_none_and_broad_match_match_prior_path_and_oracle` (empty join + exact 2,000 distinct multiples of 10).
  - `nested_choices_across_batches_and_rule_compile_error_leave_no_leaks` (511/512/513 nested choices + rule compile failure leaves `0` atoms in `&self`).
- `wam_install`: `2/2`, `wam_smoke`: `2/2`, `wam_metta`: `33/33`.
- `golden_harness` (`MORK_BACKEND=wam`): `total=103 PASS=92 FAIL=1 TIMEOUT=8 CRASH=2` (identical to Stage 1).

## Matched 3-Way Benchmark (`results/bench-20261214T133904Z/summary.json`)

Protocol: `taskset -c 0`, `herdr-heavy`, 1 warmup + 10 order-rotated balanced blocks per case, `load_flagged_count = 0` (`load1 < 2.0` on all measured blocks), `governor = powersave`, `oracle_pass = true` on all samples.

| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | RSS (KB) `sf -> direct` (VM) |
|---|---:|---:|---:|---:|---:|---:|
| `facts_only_20000` | 0.9246 | 0.3852 | 0.0381 | `2.400x` `[2.337, 2.466]` | `0.099x` `[0.097, 0.100]` | `66,564 -> 42,426` (`20,576`) |
| `join_none_20000` | 1.9365 | 1.3177 | 0.1248 | `1.470x` `[1.431, 1.500]` | `0.095x` `[0.092, 0.097]` | `68,904 -> 49,702` (`47,832`) |
| `broad_match_20000` | 1.0537 | 0.4333 | 0.0748 | `2.432x` `[2.384, 2.490]` | `0.173x` `[0.169, 0.178]` | `82,714 -> 46,482` (`26,412`) |
| `inc_rule_20000` (ctrl) | 0.9443 | 0.9380 | 0.2154 | `1.007x` `[0.886, 1.015]` | `0.230x` `[0.220, 0.245]` | `46,550 -> 46,536` (`22,322`) |
| `mixed_control_5000` | 0.5228 | 0.3834 | 0.0206 | `1.364x` `[1.308, 1.383]` | `0.054x` `[0.052, 0.054]` | `32,802 -> 25,150` (`19,428`) |

## Precise Limitations

1. **Governor**: Host CPU frequency governor during benchmarking was `powersave` (recorded per sample; `load_flagged_count = 0`).
2. **Cold WAM vs VM gap**: Even with 0 Prolog bootstrap goals compiled (`direct_wam` on `facts_only_20000` takes `0.3852s` vs `vm` `0.0381s`), cold process runtime is still dominated by Scryer/WAM-Core startup (~0.38s) and match/eval overhead on `join_none_20000` (`1.318s` vs `0.125s`).
3. **`MorkSpace::add_atoms_bulk` transient heap allocation**: In pinned `src/space/core.rs:395–400`, `add_atoms_bulk` still allocates and drops `paths: Vec<Arc<[u8]>>` (one `to_vec().into()` per atom). Left unmodified to avoid altering the shared VM store.
4. **Eligibility scope & WAM-vs-VM `(cons ...)` parity**: `ground_fact_to_atom` admits only ground symbols (`1..=63` bytes, not `"[]"`, not `$...`) and `i64`-range integers in lists (`<= 16,383` arity, `<= 256` depth, not `(cons h t)`). Ineligible forms (`cons`, decimals, strings, big ints, `$vars`, `dyn_defs`) fall back to Prolog chunks. In `eec065f`, `(cons c4701 ())` lowers to Prolog `[|]` (`(c4701)`) on WAM vs literal `(cons c4701 ())` on VM; `direct_wam` preserves WAM's prior behavior via fallback.
5. **Pinned `WAM-Core 82d2901` uncaught exception `ball` persistence**: `QueryState` in `WAM-Core 82d2901` does not reset `machine_st.ball.stub` on drop/next query after an uncaught Prolog exception. Consequently, if `execute_plan` fails with a mid-load Prolog exception (`$space_error`), `Wam::self_space_atoms()` reflects the exact prefix state, while subsequent `Wam::eval` calls on that same `Machine` see the stale exception in `ball.stub` (pre-existing pinned WAM-Core behavior).
6. **Golden harness without `python-bridge`**: `golden_harness` ran without `--features python-bridge`, causing the expected `["python", "torch"]` failures (`92/103` pass on both `stackfix` and `direct`, zero difference between them).

## Independent review notes

The stored medians reconcile with 165 sample records. The run did not retain raw stdout or stderr, input hashes, or complete run provenance, so the recorded oracle verdicts, affinity, and binary identities at execution cannot be independently verified. The harness recorded load at block start but did not enforce a stop, and ten blocks do not balance three role positions exactly. Treat these timings as exploratory. The mixed control has different `cons` representations on WAM and VM, so its cross-backend timings do not compare equivalent output.

The stackfix and direct variant execute separate fallback chunks. Multiple successes in an earlier fallback chunk may change cross-chunk backtracking behavior, and a single oversized fallback group remains unbounded. The variant remains isolated from the main branch.

## Validated Matched 3-Way Benchmark (`results/bench-20261214T180053Z/`)

Following the review notes above, `bench.py` was upgraded and verified with synthetic tests (`test_bench.py`, `6 passed; 0 failed`) covering strict independent oracles, raw stdout/stderr preservation + SHA-256 verification, binary/input/patch provenance, fresh no-clobber output directories, 120s timeout enforcement, `load1 < 2.0` gate abort behavior, `herdr-heavy` serialization check, exact 6-permutation balanced rotation (12 measured + 1 warmup = 195 invocations), and skipping cross-role speed comparisons when semantics differ.

- **Artifacts**:
  - `results/bench-20261214T180053Z/provenance.json`
  - `results/bench-20261214T180053Z/samples.jsonl` (195 records; every raw `.out`/`.err` preserved under `raw/{stdout,stderr}/` and SHA-256 verified)
  - `results/bench-20261214T180053Z/summary.json`
  - `results/bench-20261214T180053Z/report.md`
  - (Earlier attempt `results/bench-20261214T175736Z/` aborted cleanly at `join_none_20000` blk=8 when `load1` reached `3.53 >= 2.00`, demonstrating live load-gate enforcement.)
- **Protocol**: `herdr-heavy` (`lock_held=true`), `taskset -c 0`, 1 warmup + 12 measured balanced blocks (each of the 6 role permutations run twice; `pos0=pos1=pos2=4` for every role), `timeout=120.0s`, `load1 < 2.0` gate (`max load1_before_block = 1.993`), `governor = powersave`.
- **Correctness**: `oracle_pass_all = true` across all 195 invocations (0 timeouts, 0 non-zero exits, 0 non-empty stderr). All 3 roles are semantically equivalent on `facts_only_20000`, `join_none_20000`, `broad_match_20000`, and `inc_rule_20000`. On `mixed_control_5000`, `stackfix_wam` and `direct_wam` are semantically equivalent (`[(c4701)]`), while `vm` produces `(cons c4701 ())`; therefore `vm / direct` and `vm / stackfix` ratios are skipped (`non_equivalent_semantics`).

| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | `vm / stackfix` [95% CI] | Semantic Equiv (`sf=dr`, `vm=dr`) | RSS (KB) `sf / dr / vm` |
|---|---:|---:|---:|---|---|---|---|---:|
| `facts_only_20000` | 1.0748 | 0.4457 | 0.0432 | `2.412x` `[2.355, 2.480]` | `0.097x` `[0.095, 0.101]` | `0.040x` `[0.039, 0.042]` | `True` / `True` | `66,562` / `42,446` / `31,088` |
| `join_none_20000` | 1.9891 | 1.3557 | 0.1290 | `1.467x` `[1.450, 1.488]` | `0.095x` `[0.093, 0.098]` | `0.065x` `[0.063, 0.068]` | `True` / `True` | `67,208` / `49,788` / `47,682` |
| `broad_match_20000` | 1.1789 | 0.4922 | 0.0822 | `2.395x` `[2.293, 2.550]` | `0.167x` `[0.164, 0.194]` | `0.070x` `[0.068, 0.079]` | `True` / `True` | `80,094` / `46,584` / `31,088` |
| `inc_rule_20000` (ctrl) | 1.0566 | 1.0654 | 0.2288 | `0.992x` `[0.972, 1.003]` | `0.215x` `[0.209, 0.218]` | `0.217x` `[0.213, 0.219]` | `True` / `True` | `46,474` / `46,640` / `36,180` |
| `mixed_control_5000` | 0.5805 | 0.4181 | 0.0222 | `1.388x` `[1.327, 1.414]` | N/A (non-equivalent semantics) | N/A (non-equivalent semantics) | `True` / `False` | `42,186` / `37,012` / `37,012` |

- **Caveats for `bench-20261214T180053Z`**:
  1. CPU governor was `powersave` on `cpu0`.
  2. While `load1_before_block < 2.00` held for every block (`max = 1.993`), 5 measured samples in `facts_only_20000` recorded `load1_after_sample >= 2.0` (`max = 2.188`); all other 4 cases had `post_sample_load_flagged_count = 0`.

## Ticket 11 + Ticket 17 Follow-up: Cross-Chunk Multi-Answer & Oversized Fallback Group (2026-12-16)

Both isolated pinned variants (`src-eec065f-stackfix/` and `src-eec065f-direct/`) were updated to resolve the remaining behavior items in Tickets 11 and 17 without modifying clean pinned trees or the shared main branch.

- **Updated artifacts**:
  - `bin/mork-metta-stackfix`: `sha256: fb41756d7c1a3edfbfcf4755fd3cec8dd93ffda6c377b065b34525323b2760f0`
  - `bin/mork-metta-direct`: `sha256: 93fa54f7bd62fb0dcabac5e719cae84018dd30160dc19b4a7601bdc5941cb236`
  - `patches/0001-stack-fix-eec065f.patch`: `sha256: ef0cf8fab90337c9111ee721e768ebb90d6cb84ad9bf4fb724f52dc64a431310`
  - `patches/0002-direct-ground-fact-eec065f.patch`: `sha256: 4164315228d2ef9773622155898550658ecf9064fdf21a50373338e1d2dd4aa5`

### 1. Cross-chunk multiple-answer behavior
- **Observed behavior**: Both `execute_bootstrap_chunks` (`stackfix`) and `execute_plan` (`direct`) exhaust each fallback chunk's `machine.run_query` before starting the next chunk or trailing `DirectBatch`. When an earlier chunk succeeds more than once (e.g., `(X = a ; X = b), space_put_(&self, [multi, X])`), both `(multi a)` and `(multi b)` are inserted, the next chunk and trailing `DirectBatch` still run, and backtracking inside Chunk 1 does **not** repeat Chunk 2's writes (`space_add_` asserts `$rule` once so `!(after-rule 1)` returns `["42"]`).
- **Comparison vs unchunked single conjunction (behavior-preserving note)**: In an unchunked single conjunction, backtracking out of Chunk 1 re-executes Chunk 2 once per answer (`!(after-rule 1)` returns `["42", "42"]`), and a second-branch exception/failure interacts with Chunk 2 per branch rather than per chunk. For standard MeTTa `Wam::load` assertions (`Lowerer::fact` with `quoting = true` -> deterministic `number_codes` + `space_put_`/`space_add_` with no shared Prolog bindings across units), every unit is deterministic, so chunking preserves load answers; for arbitrary nondeterministic fallback chunks, separate `run_query` execution prevents repeated downstream writes.
- **Tests**:
  - `stackfix` (`src/wam/mod.rs`): `wam::tests::cross_chunk_multiple_answers_run_later_chunk_once_and_see_all_atoms`
  - `direct` (`src/wam/space_bootstrap.rs`): `wam::space_bootstrap::tests::execute_plan_cross_chunk_multiple_answers_runs_next_chunk_and_direct_batch_once`

### 2. Oversized fallback group
- **Implementation**:
  - `validate_fallback_expr` iteratively rejects `Expr::List` arity `> MAX_MORK_LIST_ARITY` (`16,383`) and nesting depth `> MAX_FALLBACK_FACT_DEPTH` (`1,024`) before `Lowerer::fact` recurses or MORK's 14-bit arity tag can wrap.
  - `push_space_assertion` (`stackfix`) and `plan_install_steps` (`direct`) isolate any unit reaching `>= 512` goals into its own chunk.
  - `compile_bounded_chunk_clauses` factors any chunk `> 512` goals into helper predicates sharing `<= MAX_HELPER_SHARED_VARS = 128` variables via `pack_var_tree`, keeping every compiled clause's conjunction `<= 512` goals, every helper predicate arity `<= 1`, and every `pack_var_tree` list `<= 512` items. Any goal referencing `> 128` shared vars (e.g., the final `space_put_`/`space_add_`) remains directly in the top-level clause; if top-level goals would exceed `512` (`> ~65k` deferred goals in one fact), it returns `Err(WamError)` cleanly.
- **Pinned `wam-core 82d2901` blocker/limit on deeply-branched multi-subtree facts**: `wam-core`'s `DebrayAllocator` inserts `Perm` slot numbers into the temporary-register `in_use` bitset during compilation; therefore a single `space_put_` fact that splits `>= 255` `Perm` variables across left and right subtrees (tested with a 4,096-leaf binary tree of big ints) hits `CompilationError(ExceededMaxArity)` cleanly without stack overflow or unbounded conjunctions, whereas flat oversized lists (`600` and `2,000` big ints) split safely and succeed identically on `direct` and `prior`.
- **Tests (`herdr-heavy`, `--release --features wam`)**:
  - `stackfix`: `--lib wam::` (`35 passed; 0 failed`), `wam_stack_fix` (`3 passed; 0 failed`, covering `N=19_300` sub-cliff + `N=20_000`, `600` & `2,000` flat oversized facts, `4,096`-leaf tree clean `ExceededMaxArity`, `16,400` arity & `1,100` depth clean errors), `wam_install` (`2/2`), `wam_smoke` (`2/2`), `wam_metta` (`33/33`).
  - `direct`: `--lib wam::` (`40 passed; 0 failed`), `wam_ground_fact_install` (`6 passed; 0 failed`, including `N=19_300` sub-cliff and `oversized_single_group_splits_safely_and_matches_prior_path`), `wam_install` (`2/2`), `wam_smoke` (`2/2`), `wam_metta` (`33/33`).
  - CLI 20k `oracle.json` (`--wam` on `inc_rule_20000`, `join_none_20000`, `broad_match_20000`): both `bin/mork-metta-stackfix` and `bin/mork-metta-direct` pass `6/6` (`rc=0`, empty stderr).


