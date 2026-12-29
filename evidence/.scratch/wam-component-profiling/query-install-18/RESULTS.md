# Ticket 18: Query Prepare, Invocation, and Reuse (`query-install-18`)

## Scope and Architecture Changes

1. **Core direct predicate invocation & cleanup (`vendor/scryer-prolog`, exported in [0008-feat-direct-predicate-invocation-and-query-reclaim.patch](file:///home/hi-z-k/Projects/mork-metta/patches/scryer/0008-feat-direct-predicate-invocation-and-query-reclaim.patch))**:
   - [lib_machine/mod.rs](file:///home/hi-z-k/Projects/mork-metta/vendor/scryer-prolog/src/machine/lib_machine/mod.rs): Added `Machine::run_predicate`, `Machine::run_predicate_for_var`, and `QueryCleanup` in `QueryState::drop` so early exits and Prolog exceptions unwind the trail, reset `attr_var_state` and `ball`, restore `b`/`b0`/`e`/`cp`/`tr`/`hb`/`block`, and truncate `stack`/`heap`. `write_lib_term_to_target` handles atoms, fixnum/bigint integers, rationals, floats, strings, shared named variables vs fresh `_`, lists, `[|]` cons cells, and compounds.
   - [metta_install.rs](file:///home/hi-z-k/Projects/mork-metta/vendor/scryer-prolog/src/machine/metta_install.rs) & [lib.rs](file:///home/hi-z-k/Projects/mork-metta/vendor/scryer-prolog/src/lib.rs): Added `CompiledQueryRegion`, `Machine::code_len`, `Machine::instruction_bytes`, `Machine::compile_query_region`, `Machine::unregister_query_region`, `Machine::compact_query_regions`, and `Machine::reclaim_query_region`.

2. **Read-only definition view & query lifetime owner (`src/wam/`)**:
   - [lower.rs](file:///home/hi-z-k/Projects/mork-metta/src/wam/lower.rs): Added `DefsView<'d>` combining static and dynamic arity tables without cloning `HashMap`s per query, plus `is_builtin`, `Lowerer::with_dynamic`, and `Lowerer::with_aux_prefix`.
   - [query.rs](file:///home/hi-z-k/Projects/mork-metta/src/wam/query.rs) & [mod.rs](file:///home/hi-z-k/Projects/mork-metta/src/wam/mod.rs): Added `QueryEngine` owning direct predicate calls (`try_direct_call`), transient code reclamation (`$qt`, `$qb`), `Wam::load()` epoch invalidation, 2-hit admission (`SEEN_RING_LEN = 256`), thrash cooldown (`THRASH_MISS_LIMIT = 64`, `THRASH_COOLDOWN_QUERIES = 256`), bounded shape LRU cache (`MAX_CACHED_SHAPES = 128`), and batch dead-range code compaction (`COMPACT_DEAD_INSNS = 2048`).

---

## Step 1 & Step 2 vs Step 3 Structural Counts

Measured by `wam::query::tests::diagnostic_counts_step2_vs_step3` (`1 Instruction = 64 bytes`, static loaded base = `2,441,216` bytes across 202 definitions):

| Mode | Workload Sequence (`200` id rule + `200` distinct rule + `200` distinct `+` + `200` unrelated rules + `400` across `200` shapes) | Direct Calls | Cache Hits | Compiles | Reclaimed Regions | Retained Insns (Bytes) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Step 2 (`cache_enabled = false`) | Direct predicate calls + transient query compile/reclaim | 600 | 0 | 600 | 600 | 0 (`0 B`) |
| Step 3 (`cache_enabled = true`) | Direct calls + 2-hit bounded reuse (`128` slots) + batch compaction | 600 | 198 | 402 | 261 (incl. 63 evictions) | 15,801 (`1,011,264 B`) |

- `DefsView` eliminates per-query `defs.clone()` (`0` clones per `Wam::eval`).
- Direct rule invocation avoids generating wrapper strings (`'{name}'(Res).`), parsing, and appending permanent `$qN` clauses for top-level defined-predicate calls.

---

## Matched Benchmark Comparisons (`herdr-heavy`, 10 balanced blocks + 1 warmup, `taskset -c 0`, SHA-256 stdout oracle `10/10` ok)

### Provenance
- **Harness**: [bench.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/query-install-18/bench.py)
- **Baseline binary (`baseline_wam`)**: `.scratch/wam-component-profiling/query-install-18/bin/baseline-mork-metta` (`sha256: 8a3efebe3a5eb1c7ff9d261d0a0ea57d8fc50c45c4f84168fb2420c24e5549d6`)
- **Step 2 binary (`step2_wam`, `cache_enabled=false`)**: `.scratch/wam-component-profiling/query-install-18/bin/step2-mork-metta` (`sha256: 016ba8c20a9143fe9f795c4706e0dafd424217d1c5c50ac91fc69cccdc2896ab`)
- **Step 3 binary (`step3_wam`, `cache_enabled=true`)**: `.scratch/wam-component-profiling/query-install-18/bin/step3-mork-metta` (`sha256: 187244fe2b1722b640ce7fcc3df39c937bead7263a9ea004611caadd732b0c89`)
- **Host condition**: `governor = powersave`, `load_flagged = true` on all samples (`load1_before` `3.56..7.03` in Step 2 run; `3.84..7.00` in Step 3b run).

### Step 2 (Direct Invocation Only) vs Baseline (`.scratch/.../runs/step2-direct-vs-baseline/summary.json`)

| Case | Baseline Median (s) | Step 2 Median (s) | VM Median (s) | Baseline / Step 2 Wall [95% CI] | Baseline RSS -> Step 2 RSS (KB) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `cold_const` (control) | 0.366 | 0.366 | 0.012 | `0.999x` `[0.971, 1.025]` | 28,524 -> 29,600 |
| `identical_inc_20000` (control) | 1.062 | 0.481 | 0.147 | `2.210x` `[2.128, 2.311]` | 46,732 -> 39,506 |
| `inc_rule_20000` | 1.067 | 0.496 | 0.262 | `2.152x` `[2.085, 2.201]` | 42,412 -> 34,710 |
| `arith_small_add_10000` | 0.591 | 0.519 | 0.079 | `1.139x` `[1.125, 1.170]` | 35,616 -> 31,700 |
| `match_kv_2000` | 0.858 | 0.835 | 0.031 | `1.027x` `[0.965, 1.053]` | 36,102 -> 31,396 |
| `unrelated_rules_1000` | 0.494 | 0.384 | 0.034 | `1.288x` `[1.268, 1.305]` | 37,616 -> 38,574 |
| `unrelated_shapes_1500` | 0.508 | 0.469 | 0.044 | `1.083x` `[1.019, 1.100]` | 53,142 -> 34,014 |

### Step 3b (Direct Invocation + Bounded Shape Cache) vs Step 2, Baseline, and VM (`.scratch/.../runs/step3b-vs-step2-and-baseline/summary.json`)

| Case | Baseline (s) | Step 2 (s) | Step 3 (s) | VM (s) | Baseline / Step 3 Wall [95% CI] | Step 2 / Step 3 Wall [95% CI] | Baseline -> Step 3 RSS (KB) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cold_const` | 0.385 | 0.375 | 0.381 | 0.011 | `1.010x` `[0.970, 1.097]` | `0.985x` `[0.954, 1.064]` | 20,398 -> 21,194 |
| `identical_inc_20000` | 1.104 | 0.480 | 0.544 | 0.145 | `2.027x` `[1.936, 2.157]` | `0.882x` `[0.825, 0.946]` | 35,346 -> 28,904 |
| `inc_rule_20000` | 1.158 | 0.488 | 0.517 | 0.276 | `2.242x` `[2.085, 2.452]` | `0.944x` `[0.915, 1.069]` | 34,884 -> 28,496 |
| `arith_small_add_10000` | 0.640 | 0.597 | 0.491 | 0.082 | `1.305x` `[1.231, 1.394]` | `1.216x` `[1.125, 1.305]` | 29,534 -> 25,406 |
| `match_kv_2000` | 1.108 | 1.064 | 1.008 | 0.037 | `1.100x` `[1.043, 1.303]` | `1.056x` `[0.974, 1.221]` | 31,126 -> 36,256 |
| `unrelated_rules_1000` | 0.587 | 0.468 | 0.451 | 0.041 | `1.302x` `[1.189, 1.333]` | `1.039x` `[0.970, 1.099]` | 35,450 -> 32,726 |
| `unrelated_shapes_1500` | 0.595 | 0.577 | 0.635 | 0.049 | `0.936x` `[0.826, 1.351]` | `0.908x` `[0.843, 1.037]` | 40,614 -> 24,152 |

---

## Verification Summary (Current Workspace)

- `vendor/scryer-prolog` clippy (`cargo clippy --manifest-path vendor/scryer-prolog/Cargo.toml --target-dir target --lib`): passed (`exit 0`).
- `vendor/scryer-prolog` lib machine tests (`cargo test --manifest-path vendor/scryer-prolog/Cargo.toml --target-dir target --jobs 2 --lib lib_machine::tests`): `30 passed; 0 failed; 44 filtered out`.
- `mork-metta` WAM unit tests (`cargo test --features wam --lib wam::`): `22 passed; 0 failed`.
- `mork-metta` WAM integration tests (`cargo test --features wam --test wam_smoke --test wam_install --test wam_metta --test wam_bulk_load`): `35 passed; 0 failed` (`wam_smoke` 2, `wam_install` 2, `wam_metta` 25, `wam_bulk_load` 6).
- `mork-metta` WAM golden suite (`MORK_BACKEND=wam cargo test --release --features wam --test golden_harness`): passed (`Total 103 | PASS 92 | FAIL 3 | TIMEOUT 8 | CRASH 0`, unchanged from baseline).
  - Note: Debug `golden_harness` (`MORK_BACKEND=wam cargo test --features wam --test golden_harness`) timed out on all 103 tests because unoptimized Scryer startup takes ~14.3s against the harness default 10s timeout (vs 0.447s in release).
- `cargo clippy --features wam --lib --tests`: failed on 6 pre-existing `clippy::never_loop` errors in `src/eval/machine/vm/run.rs`; zero errors in `src/wam/`.

---

## Decision & Remaining Uncertainty

- **Decision**: **Keep** Step 2 + Step 3 (`QueryEngine` with direct predicate invocation + bounded 128-shape cache + 2-hit admission/cooldown + batch compaction). Compared to unchanged baseline MORK-WAM, it improves `inc_rule_20000` by `2.24x` (`[2.085, 2.452]`), `arith_small_add_10000` by `1.30x` (`[1.231, 1.394]`), and `unrelated_rules_1000` by `1.30x` (`[1.189, 1.333]`), bounds retained code under thrashing shapes (`24.1 MB` vs `40.6 MB` RSS on `unrelated_shapes_1500`), and Step 3 improves `arith_small_add_10000` by `1.22x` (`[1.125, 1.305]`, lower bound `> 1.05`) over Step 2 alone.
- **Uncertainties / Future Follow-up**:
  - Benchmark host ran on `powersave` governor and `load1 >= 2.0` (`load_flagged = true`).
  - Step 3 shows slight wall overhead vs Step 2 on `identical_inc_20000` (`0.882x`), which could be eliminated by checking direct predicate dispatch before `QueryEngine` cache state/metrics bookkeeping.
  - MORK-WAM remains `~1.9x–37x` slower than VM across these short-query benchmarks (dominated by Prolog runtime startup on cold inputs and per-query FF/machine overhead on `match`/`arith`).

---

## Independent Review Follow-up & Default Reassessment

1. **`compact_query_regions` and Scryer instruction PC representation (`vendor/scryer-prolog`)**:
   - Verified directly against `build/instructions_template.rs`, `src/machine/dispatch.rs`, `src/machine/mod.rs`, `src/codegen.rs`, `src/indexing.rs`, and `src/machine/indexing_scan.rs`: Scryer `Instruction` variants do **not** store raw absolute `Machine::code` PCs. Intra-predicate control flow (`TryMeElse`, `RetryMeElse`, `DefaultRetryMeElse`, `JmpByCall`, `RevJmpBy`, `DynamicElse`, `DynamicInternalElse`, and `IndexingCode` external/choice/dead offsets) uses PC-relative offsets (`p + offset` / `p - offset`) or internal `IndexingCode.code` indices, while inter-predicate `CallNamed`/`ExecuteNamed`/`DefaultCallNamed`/`DefaultExecuteNamed` and `Literal::CodeIndexOffset` resolve indirectly via `CodeIndex` -> `code_index_tbl`.
   - Hardened `compact_query_regions` in [metta_install.rs](file:///home/hi-z-k/Projects/mork-metta/vendor/scryer-prolog/src/machine/metta_install.rs) (exported in [0009-fix-harden-query-region-compaction-guards-and-add-br.patch](file:///home/hi-z-k/Projects/mork-metta/patches/scryer/0009-fix-harden-query-region-compaction-guards-and-add-br.patch)) to verify survivor/dead-span disjointness and non-straddling bounds, and to update `code_index_tbl` only when the current `IndexPtr` matches `old_pc`. Added regression test `compact_query_regions_preserves_indexed_branching_and_aux_calls` in [tests.rs](file:///home/hi-z-k/Projects/mork-metta/vendor/scryer-prolog/src/machine/lib_machine/tests.rs).
2. **Transient region leak when `run_predicate*` returns `Err` ([query.rs](file:///home/hi-z-k/Projects/mork-metta/src/wam/query.rs))**:
   - Confirmed: early `?` on `run_predicate` / `run_predicate_for_var` in `run_bootstrap_chunk` and `eval_transient` bypassed `reclaim_transient`. Extracted `QueryEngine::compile_and_run_transient` so `reclaim_transient` always runs (and `sync_code_base_after_run` runs if `compile_query_region` errors). Covered by `transient_region_reclaims_when_run_predicate_errors`.
3. **Dynamic code sync skipped on error paths ([query.rs](file:///home/hi-z-k/Projects/mork-metta/src/wam/query.rs), [mod.rs](file:///home/hi-z-k/Projects/mork-metta/src/wam/mod.rs))**:
   - Confirmed: `?` on `run_predicate_for_var` skipped `sync_code_base_after_run` in direct, cache-hit, and cached-admit paths; partial `compile_query_region` errors skipped `sync_code_base_after_run`; and `Wam::load` skipped `query.invalidate` if `add_clauses` returned `Err`. Extracted `QueryEngine::run_for_var_and_sync` and guarded `compile_query_region` and `Wam::load` error paths. Covered by `dynamic_code_sync_runs_when_query_errors_after_assertz`.
4. **Reassessment of enabling shape cache by default ([mod.rs](file:///home/hi-z-k/Projects/mork-metta/src/wam/mod.rs))**:
   - Changed `Wam::new` to `QueryEngine::new(&machine, false)` (Step 2 direct invocation + `DefsView` + transient reclaim by default), while keeping the bounded shape cache and its tests intact (`set_query_cache_enabled(true)`).
   - Rationale from recorded artifacts: in `step3b-vs-step2-and-baseline`, `identical_inc_20000` regressed `0.882x` `[0.825, 0.946]` vs Step 2 (exceeding the `5%` control slowdown limit in [PERFORMANCE-GUIDE.md](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/PERFORMANCE-GUIDE.md)), `unrelated_shapes_1500` regressed to `0.908x` `[0.843, 1.037]` vs Step 2, and all samples in `step2-direct-vs-baseline` (210/210) and `step3b-vs-step2-and-baseline` (280/280) were `load_flagged = true` (`load1` `3.56..7.03`, `powersave`).
5. **Post-fix verification (`herdr-heavy`)**:
   - `cargo clippy --manifest-path vendor/scryer-prolog/Cargo.toml --target-dir target --lib`: passed (`exit 0`).
   - `cargo test --manifest-path vendor/scryer-prolog/Cargo.toml --target-dir target --jobs 2 --lib lib_machine::tests`: `31 passed; 0 failed; 44 filtered out`.
   - `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --features wam --lib wam::`: `25 passed; 0 failed`.
   - `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --features wam --test wam_smoke --test wam_install --test wam_metta --test wam_bulk_load`: `35 passed; 0 failed` (`wam_bulk_load` 6, `wam_install` 2, `wam_metta` 25, `wam_smoke` 2).
