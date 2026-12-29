# WAM component profiling — consolidated results (restored)

This file consolidates component-profiling evidence from the source reports listed below. It was restored after an accidental overwrite that left only the arithmetic slice. **Scope:** exploratory whole-process / instruction-count probes across frozen historical WAM, current WAM, and VM roles; not confirmatory, not a WAM-Core-only causal attribution, and not complete component coverage.

## Source reports / artifacts (verified paths)
- Baseline 3-way run: [`baseline-run/REPORT.md`](baseline-run/REPORT.md) (primary run `artifacts/20261213T130806Z/`, contaminated exploratory run `artifacts/20261213T125800Z/`)
- Multiquery v2 (duplicate/order semantics): [`multiquery/RESULTS_v2.md`](multiquery/RESULTS_v2.md), audit [`multiquery/AUDIT_v2.md`](multiquery/AUDIT_v2.md), artifacts under [`multiquery/artifacts-v2/`](multiquery/artifacts-v2/)
- Callgrind 3-way (historical compatible): [`callgrind-3way/REPORT-HISTORICAL-COMPATIBLE.md`](callgrind-3way/REPORT-HISTORICAL-COMPATIBLE.md), artifacts under [`callgrind-3way/historical-compatible/`](callgrind-3way/historical-compatible/)
- Space probes (unique facts): [`space-probes/RESULTS.md`](space-probes/RESULTS.md), measured run [`space-probes/artifacts/run-20261213T144233Z/`](space-probes/artifacts/run-20261213T144233Z/)
- Phase probes (init vs repeated query): [`phase-probes/RESULTS.md`](phase-probes/RESULTS.md), primary [`phase-probes/artifacts/run-20261213T140536Z/`](phase-probes/artifacts/run-20261213T140536Z/), corroborating [`phase-probes/artifacts/run-20261213T140114Z/`](phase-probes/artifacts/run-20261213T140114Z/)
- Phase collector validation (host, audited run): [`phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/report.md`](phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/report.md) (also [`provenance.json`](phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/provenance.json), [`samples.jsonl`](phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/samples.jsonl), [`phases.jsonl`](phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/phases.jsonl))
- Arithmetic probes (preserved section source): [`arithmetic-probes/RESULTS.md`](arithmetic-probes/RESULTS.md), measured run [`arithmetic-probes/artifacts/run-20261213T160000Z/`](arithmetic-probes/artifacts/run-20261213T160000Z/)
- Prior broader benchmark-63 analysis (context only): [`../wam-core/benchmark-63/analysis-primary-qualified/ANALYSIS.md`](../wam-core/benchmark-63/analysis-primary-qualified/ANALYSIS.md)

## Common caveats (apply unless a section states otherwise)
- **Whole-process** unless noted (Callgrind is whole-process instruction counts). Measurements include startup/load/parse/eval/output/teardown as applicable.
- **Not WAM-Core attribution.** Historical/current WAM differ in app revision, Scryer/runtime, storage integration, lowering, and features.
- **Small samples / exploratory.** Mostly 5–6 measured blocks/samples per point, rotation but no randomized interleaving, no host-load threshold gate, no bootstrap CIs (except baseline's 6-block percentile bootstrap over paired ratios). Single environment/image context.
- **Affinity recorded, not independently verified** where `taskset -c 0` / `--affinity 0` was used.
- **VM vs WAM** confounded by startup/IO/formatting and, for some runs, VM wall inflation (CPU stable).

## 1. Baseline 3-way run (whole-process, balanced blocks)

Source: [`baseline-run/REPORT.md`](baseline-run/REPORT.md). Primary clean run `20261213T130806Z` (`artifacts/20261213T130806Z/`); contaminated first run `20261213T125800Z` retained but not used.

- **Design:** 12 candidate cases screened (all 12 comparable, all-role PASS). 1 warmup/case/role + 6 balanced role-permutation blocks/case = 216 measured + 36 warmup processes per run. Exact stdout/stderr preserved, `wait4` CPU/RSS, strict UTF-8, timeouts/statuses. `taskset` pinned to logical CPU 0.
- **Provenance (primary):** image `localhost/mork-parity@sha256:794a6fce...487f` (ID `bd7e7bc9...`); historical `/historical` sha256 `4f05d0d7...6b5f`; current/VM `/bench/bin/mork-metta` sha256 `4d67e7a8...2177`; manifest sha256 `2ad492fb...2df0`. Pins: historical app `f1207fc`, Scryer `47f2c4e`; current app `eec065f`, WAM-Core `82d2901`, MORK `47694d1`. i5-1145G7, powersave, 8 GiB cgroup limit, kernel `7.2.15-1-omarchy`. Load rule `< 2.0`.
- **Quality:** 0/216 measured samples load-flagged in primary (pre-run load1 1.26–1.40). First run was fully load-flagged (load1 3.87–9.74) but showed the same pattern. No non-UTF8, no stderr bytes, no timeouts, no wrong answers; every measured block reproduced one stdout hash per case/role.
- **Selected medians (seconds, 6 blocks; ratio = median paired block ratio, 95% bootstrap over 6 blocks):**

| Case | Hist WAM | Cur WAM | VM | hist/VM | cur/VM | cur/hist | Hist RSS MiB | Cur RSS MiB | VM RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fib_15` | 0.338 | 0.366 | 0.012 | 27.86 [26.94,31.95] | 30.21 [29.54,33.87] | 1.08 [1.04,1.13] | 27.7 | 34.7 | 16.3 |
| `fib_25` | 0.464 | 0.606 | 0.012 | 38.60 [37.96,40.73] | 50.69 [48.61,51.46] | 1.29 [1.22,1.35] | 27.9 | 34.7 | 16.3 |
| `comp_c5_space_mutate_1000` | 0.727 | 0.428 | 0.027 | 27.09 [25.43,27.85] | 15.72 [14.63,18.41] | 0.59 [0.57,0.66] | 290.9 | 34.7 | 16.4 |
| `comp_c3_direct_loop_5000` | 0.336 | 0.373 | 0.052 | 6.33 [5.60,6.56] | 7.02 [6.36,7.31] | 1.11 [1.09,1.16] | 27.9 | 34.8 | 16.9 |

- **Aggregates (12 case-level ratios):** current/historical min 0.59, median 1.10, max 1.29, geometric mean 1.05; historical/VM min 6.33, median 26.24, max 38.60; current/VM min 7.02, median 27.07, max 50.69.
- **Observations (scoped):** times appear startup-dominated (inference; no phase decomposition here). Current WAM median ratio > 1 on 11/12 cases (5–29%, two intervals include parity); exception `comp_c5_space_mutate_1000` (current 41% faster, historical high RSS 291 MiB) — co-occurs with historical store difference, not WAM-Core-isolated. VM 6–51× faster whole-process; gap smallest where loop runs longer. Historical peak RSS elevated on space-heavy cases (279–291 MiB) vs current ~35–39 MiB / VM ~16–18 MiB (process peak RSS, not allocation volume).
- **Incomplete:** no `comp_c1_startup_empty` in this protocol; single-answer cases only; no phase isolation; no randomized/larger confirmatory run.

## 2. Multiquery v2 (duplicate/order semantics, whole-process)

Source: [`multiquery/RESULTS_v2.md`](multiquery/RESULTS_v2.md), [`multiquery/AUDIT_v2.md`](multiquery/AUDIT_v2.md). Exploratory, small-sample.

- **Runs:** `20261210T045146Z` (first complete sequence; table numbers below) and `20261210T045527Z` (latest, regenerated with current harness; `LATEST`/`LATEST_PROBES`). Same parity image sha256 `794a6fce...487f`, `taskset -c 0`, 30s cap, 7 iterations (iter 0 warmup, 6 measured), one `herdr-heavy` lock per sequence.
- **Verification:** bounded synthetic selftest 7/7; timing 36/36 measured blocks correct, 231/231 samples `ok`; matched probes 18/18 correct, 105/105 `ok`. Every sample has wait4 CPU + peak RSS, exact argv/30s cap, strict UTF-8 + strict oracle match. No timeouts/non-UTF8/nonzero exits/signals/launch failures in matched runs.
- **Timing suite (10 collapse-over-superpose cases, with duplicates; first sequence medians, 6 measured):**

| Role | condition | wall (s) | CPU (s) | peak RSS (KB) |
|---|---|---:|---:|---:|
| historical_wam | batch (1 proc, 10 queries) | 0.3522 | 0.3455 | 21,612 |
| historical_wam | cold (10 fresh procs) | 3.5682 | 3.5103 | 21,612 |
| current_wam | batch | 0.3862 | 0.3810 | 22,934 |
| current_wam | cold | 4.0552 | 3.9887 | 24,340 |
| vm | batch | 0.0094 | 0.0085 | 21,612 |
| vm | cold | 0.0963 | 0.0832 | 21,612 |

- **Observations:** startup dominates (cold/batch ~10x). Rough linear-model startup residual ~0.357s (hist) / 0.408s (cur); marginal per-query indistinguishable from zero within noise (not a precise eval-only cost). Current WAM ~9.7% slower than historical on batch / ~13.7% on cold in this first sequence; audit notes latest sequence shows ~10.5% / ~9.1% (sequence-specific). VM ~37–41x faster whole-process on these tiny probes.
- **Matched probes (5 equivalent cases; strict duplicate/order oracle passed, 18/18 blocks):** `01_superpose_dup`, `04_superpose_order`, `05_empty`, `06_nested`, `07_two_queries`. Per-role block medians: historical 1.7961s/22,220 KB, current 1.9661s/25,140 KB, VM 0.0478s/22,220 KB.
- **Excluded (not scored, not normalized away):** `02_collapse_match` (current WAM drops duplicate; VM drops+reorders), `03_match_multi` (current drops duplicate; VM bare match returns first answer), `02b_collapse_match_nodup` (VM order differs), `03b_match_multi_nodup` (VM returns first answer only).
- **Audit note:** independent audit re-derived strict oracle and checked all 4 run dirs (23,490 checks, 0 failures). Both sequences usable; latest is reproducible with current harness hashes (`8c645602…`/`effe07b6…`), first retained as replication.
- **Incomplete:** exploratory only (6 measured blocks, tiny inputs, no randomized design/load threshold/bootstrap CIs); whole-process only; peak RSS is `ru_maxrss` per-process max.

## 3. Callgrind 3-way (historical compatible, instruction counts)

Source: [`callgrind-3way/REPORT-HISTORICAL-COMPATIBLE.md`](callgrind-3way/REPORT-HISTORICAL-COMPATIBLE.md). **Scoped measurement, one process per case/backend; instruction counts are not wall-time.**

- **Pins/build:** historical compatible executable `mork-metta-historical-compatible` sha256 `c2afad70...76f2` built from app `f1207fc` + vendored Scryer `47f2c4e` with 7 patches (`history-a/patches/scryer/`), features `wam,python-bridge,prolog-bridge`, `RUSTFLAGS=-C target-feature=+aes,+sse2`. Current WAM/VM binary sha256 `46c0ef2d...4244` (existing profiles reused, not regenerated). Valgrind/Callgrind 3.19.0 in `localhost/mork-parity-valgrind:local` (image ID `7fbab6c0...`). No CPU affinity; host load not recorded; serialized with `herdr-heavy`.
- **Validation:** source/patch integrity reverified (manifest hashes recorded in report). Correctness: compatible binary produced exact pilot oracle outputs (empty, `[5000]`, `[(0)]`, exit 0) uninstrumented and under Callgrind. Old `callgrind-3way/historical.callgrind` (181 KB, exit 132, SIGILL) preserved and invalid.
- **Ir totals (Callgrind, instruction-count ratios only):**

| Case | VM | Current WAM | Historical WAM | Cur/VM | Hist/VM | Hist/Cur |
|---|---:|---:|---:|---:|---:|---:|
| Empty startup | 6,687,948 | 936,096,265 | 851,388,986 | 139.97 | 127.30 | 0.910 |
| Direct loop 5000 | 115,398,864 | 967,194,684 | 870,514,674 | 8.381 | 7.544 | 0.900 |
| Exact space 5000 | 50,036,048 | 1,521,254,627 | 1,042,449,816 | 30.403 | 20.834 | 0.685 |

- **Phase boundaries (inclusive, same WAM process; not additive across nested calls):** startup dominates both WAMs (`Wam::new` ~99% empty/direct-loop; 81.19% hist vs 61.11% cur on space case). Space case: current spends 570.0M (37.5%) in `load_from_dir` and 0.52M in eval; historical 140.2M (13.4%) in `Wam::load` and 26.5M (2.5%) in eval (different storage/representation semantics).
- **Findings (scoped):** historical executes fewer instructions than current in all 3 (≈9% startup/loop, ≈31.5% space case) — complete-integration difference, not WAM-Core-isolated. VM far below both WAMs in instructions (127x startup, 7.5–8.4x loop, 21–30x space) — directionally consistent with native pilot, not elapsed time.
- **Incomplete/limits:** 1 process/case/backend, no dispersion/interleaving/paired analysis; no native wall-time pairing; compatible build uses `+aes,+sse2` (not native CPU flags) and derived image; VM/current profiles reused with recorded provenance but not same-session recollection; no VM phase split.

## 4. Space probes (unique facts, whole-process)

Source: [`space-probes/RESULTS.md`](space-probes/RESULTS.md). Measured run `run-20261213T144233Z`.

- **Design:** unique facts only (no duplicates). Sizes N=100/1,000/10,000. Shapes: `load_exact_nN` (1 answer), `load_selective_nN` (N/100 answers, g==0 mod100), `load_broad_nN` (N/10 answers, g==0 mod10) as file facts + one collapse match query; plus `add_exact_n100` / `add_broad_n100` (`add-atom` path, confounded). Oracle independently derived (deterministic generator), exact count + order-normalized multiset + no-duplicates. 7 iterations (iter 0 warmup, 6 measured), balanced role rotation, one fresh process/sample, `taskset -c 0`, 30s cap, `herdr-heavy`.
- **Roles/provenance:** historical `/project/.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary --wam` sha256 `4f05d0d7...6b5f`; current/VM `/project/.scratch/wam-core/benchmark-63/bin/mork-metta` sha256 `4d67e7a8...2177`. Pinned revisions historical app `f1207fc`/Scryer `47f2c4e7`; current app `eec065f`, WAM-Core `82d2901`, MORK `47694d1`. Parity image sha256 `794a6fce...487f`.
- **Quality:** 231 samples total, 198 measured, 0 failures; 18/18 measured blocks correct. All oracles passed (no wrong answers/timeouts/nonzero exits/UTF-8 errors).
- **Measured medians (6 samples; CPU=wait4 user+sys; VM wall can be scheduling-inflated):**

| Case | shape/size | hist wall/CPU s | hist RSS KB | cur wall/CPU s | cur RSS KB | VM wall/CPU s | VM RSS KB | oracle |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| load_exact_n100 | exact/100 | 0.4073/0.3416 | 24,420 | 0.4519/0.3870 | 24,912 | 0.0688/0.0084 | 24,380 | 1 |
| load_broad_n1000 | broad 10%/1000 | 0.4113/0.3469 | 30,556 | 0.4876/0.4225 | 28,380 | 0.0746/0.0132 | 24,380 | 100 |
| load_exact_n10000 | exact/10000 | 0.6430/0.5754 | 131,856 | 0.8357/0.7679 | 86,832 | 0.0978/0.0369 | 24,380 | 1 |
| load_selective_n10000 | selective 1%/10000 | 0.6296/0.5616 | 131,674 | 0.8206/0.7567 | 86,756 | 0.0474*/0.0456 | 24,380 | 100 |
| load_broad_n10000 | broad 10%/10000 | 0.6243/0.5561 | 131,502 | 0.8677/0.7997 | 86,796 | 0.1082*/0.0465 | 24,380 | 1000 |

\* VM wall inflated relative to CPU on some samples.

- **Observations:** startup dominates N<=1000 for WAMs; clear size effect at N=10000 (hist ~0.56-0.58s CPU, cur ~0.76-0.80s, VM ~0.037-0.047s). Shape/selectivity small vs size at these sizes (broad n=10000 includes larger output formatting). Ordering differs across roles but semantics preserved (order-normalized oracle). Add-atom n=100 comparable/confounded. RSS scales for WAMs at 10k (hist ~132 MB, cur ~87 MB) but VM stays ~24 MB (process peak RSS).
- **Incomplete:** whole-process only; no duplicate-fact semantics; add-atom only n=100; small bounded sample.

## 5. Phase probes (init vs repeated query, whole-process)

Source: [`phase-probes/RESULTS.md`](phase-probes/RESULTS.md). Primary `run-20261213T140536Z` (rusage-fixed); corroborating `run-20261213T140114Z` (valid wall, rusage missing). Intermediate `run-20261213T140039Z` preserved (rusage missing).

- **Design:** same 3 pinned roles/binaries and parity image as other probes. 10 distinct queries `!(+ i 0)` i=1..10 with distinct expected answers (guards simple memoization keyed by exact expr/answer; does not rule out all semantic caching). Conditions: `cold_single` = 10 fresh processes × 1 query; `batch_n` = 1 fresh process × 10 queries. 7 iterations (iter 0 warmup, 6 measured), role rotation, `taskset -c 0`, 30s cap, `herdr-heavy`. Capture: wait4 rusage + monotonic wall; raw stdout/stderr; oracle checks.
- **Primary quality:** 231 samples (33 warmup + 198 measured), 198/198 measured `ok`, 36/36 measured blocks all-ok, 0 failures. Load avg end 1m 0.96.

| Role | Condition | Block median wall s | Block median CPU s | Per-proc median wall s | Per-proc median CPU s | Max RSS median KB | ok/blocks |
|---|---|---:|---:|---:|---:|---:|---:|
| historical_wam | cold_single (10 proc) | 3.9654 | 3.3213 | 0.3913 | 0.3267 | 24,184 | 6/6 |
| historical_wam | batch_n (1 proc,10 q) | 0.3845 | 0.3205 | 0.3845 | 0.3205 | 23,990 | 6/6 |
| current_wam | cold_single | 4.2555 | 3.6033 | 0.4200 | 0.3557 | 27,866 | 6/6 |
| current_wam | batch_n | 0.4304 | 0.3597 | 0.4304 | 0.3597 | 27,014 | 6/6 |
| vm | cold_single | 0.7024 | 0.0903 | 0.0702 | 0.0089 | 20,440 | 6/6 |
| vm | batch_n | 0.0701 | 0.0088 | 0.0701 | 0.0088 | 20,440 | 6/6 |

- **VM wall inflation:** 5/6 VM batch samples wall ~0.070s but CPU ~0.0088s (1/6 0.0102s/0.0092s); also affects 58/60 VM cold samples. Use VM CPU from primary; corroborating run confirms VM wall ~0.0886s cold-sum / 0.0088s batch (≈0.0089s/proc).
- **Descriptive linear residual (NOT a measured phase):** `overhead=(cold_sum-batch)/(N-1)`, `marginal=(batch-overhead)/N`; algebraic over whole-process totals. Primary medians: historical overhead 0.3978s marginal -0.001516s; current 0.4248s/0.000370s; VM 0.0703s/-0.000024s (VM wall inflated). Corroborating (valid VM wall): historical 0.3224s/-0.000733s; current 0.3558s/0.000989s; VM 0.0088s/0.000005s. Marginal near zero/negative => cannot isolate per-query eval cost.
- **Findings (bounded):** startup/init/teardown dominates for these tiny queries; 1-proc/10-query batch ≈ 1-proc/1-query. No observable memoization elision (distinct answers produced). Cross-role whole-process scale descriptive only.
- **Incomplete:** no in-process phase instrumentation; small sample; tiny workload only.

## 6. Arithmetic / dispatch scaling probes (independently audited; preserved)

Source: [`arithmetic-probes/RESULTS.md`](arithmetic-probes/RESULTS.md). This section preserves the previously recorded arithmetic summary (audited slice only; not full component coverage).

- Source artifacts checked: [`arithmetic-probes/RESULTS.md`](arithmetic-probes/RESULTS.md), harness [`arithmetic-probes/run_arithmetic_probes.py`](arithmetic-probes/run_arithmetic_probes.py) (current SHA-256 `1dc27f7dbdc2c4be04f9058c2379b25ec5fb8e0ec577f681af52a2b466737d05`), measured run [`arithmetic-probes/artifacts/run-20261213T160000Z/`](arithmetic-probes/artifacts/run-20261213T160000Z/) (`provenance.json`, `oracle.json`, `summary.json`, `blocks.jsonl`, `samples.jsonl`, `inputs/`, `raw/`), smoke [`arithmetic-probes/artifacts/smoke-20261213/`](arithmetic-probes/artifacts/smoke-20261213/). Self-test: `python3 .scratch/wam-component-profiling/arithmetic-probes/run_arithmetic_probes.py --self-test`.
- **Sample counts:** 234 total (39 warmup + 195 measured) = 3 roles × 13 cases × (1 warmup + 5 measured). 195/195 measured oracle-matched (0 wrong answers/timeouts/nonzero exits/UTF-8 errors); warmups 39/39 OK.
- **Harness version note:** measured run `run-20261213T160000Z` used prior harness SHA-256 `a3dfd3b267b11ecfd8d05dc41685883e33d890d6715b76de58d38adf8ca50f3a`; later fix (retain original stdout/stderr bytes, strict UTF-8 from bytes, invalid UTF-8 classified as failed without crashing, self-tests) is in current harness SHA `1dc27f7d…737d05`. Existing artifacts preserved, not regenerated.
- **Affinity:** recorded as `taskset -c 0` / `--affinity 0` (externally applied; harness did not independently verify pinning).
- **Design caveats:** 5 measured samples per role/case, rotation only, no randomized interleaving, no host-load threshold gate, no bootstrap CIs; descriptive only. Whole-process; no component causal attribution.
- **Selected verified CPU medians (5 measured samples, wait4 user+sys; one fresh process per sample, N distinct queries):**

| Case (workload) | historical_wam | current_wam | vm |
|---|---:|---:|---:|
| `arith_small_add_n10000` (N=10000, `!(+ i 1000)`) | 0.5071s CPU (0.5281s wall, 30,364 KB RSS) | 0.5601s (0.5791s, 32,752 KB) | 0.0645s (0.0818s, 24,120 KB) |
| `arith_big_add_n1000` (N=1000, 35-digit add) | 0.5146s (0.5382s, 41,324 KB) | 0.5813s (0.5985s, 43,872 KB) | 0.0153s (0.0314s, 24,120 KB) |
| `dispatch_inc_n1000` (N=1000, `(inc i)` rule) | 0.3397s (0.3555s, 24,120 KB) | 0.3824s (0.3982s, 25,448 KB) | 0.0190s (0.0314s, 24,120 KB) |

- **Unsupported/mismatched:** `!(< 1 2)` representation mismatch (`historical/current WAM [True]`, `VM true`) — excluded from timed/speed claims. No other unsupported arithmetic cases among tested integer add/mul/dispatch shapes reported.

## 7. Prior benchmark-63 analysis (broader context, not this ticket's new measurement)

Source: [`../wam-core/benchmark-63/analysis-primary-qualified/ANALYSIS.md`](../wam-core/benchmark-63/analysis-primary-qualified/ANALYSIS.md). Intermediate, machine-generated (ticket 63/64/67), protocol `64-v2`.

- **Scope:** primary 10s matrix (79 cases) + separate 120s diagnostic cap (5 cases). 1778 total records (1610 measured, 168 per-case warmup excluded); 1371 interference-flagged. Binary sha256 `4d67e7a8...2177` (current/VM). App/WAM-Core/MORK `eec065f`/`82d2901`/`47694d1`.
- **Caveats carried by that report:** per PROTOCOL 3.4, interference_suspected cells without valid replacement blocks cannot receive confirmatory advantage/equivalence labels (estimates retained as provisional/descriptive). Replacement blocks unsupported. 10s matrix has 10 pairs/5 blocks; 120s diagnostic has 3 pairs/2 blocks (exploratory). Runner lacks per-sample timestamps/sequence IDs; order inferred. Short invocations (<100ms) include startup/linking/init overhead.
- **Measured startup floor (from that report):** VM median `0.0109s`, WAM median `0.4023s` (`comp_c1_startup_empty`).
- **High-level result (descriptive):** most comparable 10s cells show VM faster by whole-process ratio, but 78 affected 10s cells are interference-suppressed (provisional/descriptive) and several WAM timeouts/crashes occur on larger/space-heavy cases (e.g. `fib_33`, `foldallmatch_30000_broad`, `foldallspacecount_30000_broad`, `peano_200/300`, `permutations_7/8`, `scale_1000000_golden`). WAM faster on `edge_expected_parse_error` (small). Use the linked ANALYSIS.md for per-cell details; do not treat suppressed cells as confirmatory.

## 9. Phase collector validation (host, audited; not decision-grade)

Source: [`phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/report.md`](phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/report.md). This is a host smoke/validation run for the phase collector artifact (not a component-comparison campaign).

- **Pinned source revision (evidence):** `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` (from run report/provenance). **Do not treat parent git HEAD as the source revision.** Execution mode `host` (image execution not claimed; image ref recorded as provenance only).
- **Provenance/manifests:** plain source tree `src-eec065f-plain` has 357 source files and matches pinned `eec065f` (provenance `plain_source_tree_sha256=cd00a12a...`); instrumented source tree `src-eec065f-instrumented` equals the declared patch (`patch_sha256=cba11409...`, `instrumented_source_tree_sha256=9ae02b1c...`). Timestamped manifests for this run are valid (`...20261213T200344Z` plain/instrumented binary + patch match provenance). Generic manifests are stale/mismatched for this run (instrumented binary and patch generic hashes differ from the 200344Z/provenance hashes; generic source-file manifest is a different 357-line format vs the 64-line timestamped TSV). Run used a Python sys injection wrapper (per run record).
- **Samples (verified):** 176 process samples total = 16 warmup + 160 measured (4 probes × 2 backends × 2 modes × 10 measured + 1 warmup). 88 phase records total = 8 warmup + 80 measured (instrumented only). Measured output/parity/oracle checks all pass: 160/160 measured oracle pass, 160/160 exit 0, 0 timeouts; 80/80 instrumented measured stdout parity pass and stderr-nonphase parity pass (plain baseline has no parity field).
- **Paired overhead (10 paired observations per probe/backend):** acceptance gate passed (median overhead <= 10%, no invalid phase records, no parity/oracle failures, valid pairs present). But outliers are large and host-noisy: max overhead +448.5% (`ten_distinct_runnables`/vm), other maxes up to +25.17% (WAM empty) / +22.72% (WAM one_runnable_const); medians range -4.51% to +8.40%.
- **Phase residuals (unmeasured = process wall - phase sum, no cause inferred):** VM median residual 87–91% of wall (86.84–90.71% across probes); WAM median residual ~2.4–2.6% (2.44–2.60%). This means VM wall is mostly unmeasured by current phase spans; WAM phase sum is near wall but still not a component-cost decision basis.
- **Interpretation limit:** **no decision-grade component comparison**. Small host smoke, high variance/outliers, large VM unmeasured residual, and no randomized/interleaved controlled campaign. Use only as phase-collector validity/sanity evidence.

## Incomplete coverage / remaining work
- No isolated per-component phase timers across frozen binaries; startup dominates many WAM micro-cases. Phase-collector validation exists for pinned `eec065f` (host smoke, section 9) but is not decision-grade and leaves VM wall mostly unmeasured.
- Duplicate-fact semantics intentionally not exercised in space probes (multiquery covers some duplicate/order cases and excludes non-comparable ones).
- Callgrind gives instruction counts only (single process/case/backend), not native wall-time; no current-session VM/current recollection.
- Baseline lacks in-protocol startup-empty case; multiquery/phase/arithmetic are small bounded samples.
- No confirmatory randomized/interleaved high-N run set; host interference controls limited.
- Any historical-vs-current difference remains a complete-integration observation (storage/runtime/features), not WAM-Core-only.
## 8. Search/backtracking probes (audited summary, from search-probes/RESULTS.md)

Source: [`search-probes/RESULTS.md`](search-probes/RESULTS.md) (audited). Measured run artifacts: [`search-probes/artifacts/run-20261213T153000Z/`](search-probes/artifacts/run-20261213T153000Z/) (provenance/oracle/screens/measured samples/blocks). Harness `search-probes/run_search_probes.py` (self-test reported OK in that report). Status: **bounded exploratory, whole-process, correctness-first**, three roles (`historical_wam`, `current_wam`, `vm`). **Not phase-isolated, not WAM-Core attribution, not confirmatory.**

- **Design (measured):** 15 screened cases, all comparable across all three roles (no non-comparable cases). File-loaded unique facts + one `!(collapse (match &self ...))` per case; independent deterministic oracle (exact multiset/count, no duplicates). Run `20261213T153000Z`, `--timeout 120 --screen-timeout 120`, 1 warmup + 5 measured reps per case/role (balanced rotation), fresh process per sample, serialized via `herdr-heavy`. Parity image `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`. Binaries: historical `/project/.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary --wam` sha256 `4f05d0d7...6b5f` (pins app `f1207fc`, Scryer `47f2c4e`); current/VM `/project/.scratch/wam-core/benchmark-63/bin/mork-metta` sha256 `4d67e7a8...2177` (`--wam`/no flag; pins app `eec065f`, WAM-Core `82d2901`, MORK `47694d1`). Host/container context recorded (cpuset `0-7`, governor `powersave`, cgroup memory limit noted in source report).
- **Correctness/screen:** semantic screen 15/15 comparable; no unsupported/value/count mismatches, no nonzero exits/timeouts/UTF-8 errors. Known format difference: VM prints `( … )`/`()` vs WAM `[( … )]`/`[()]`. **Comparison used order-normalized multiset equality + count + no duplicates** (raw bytes preserved). Order-only differences were recorded (e.g. VM `search_many_selective_n100/n1000/n10000` showed `order_match=false` but multiset/count/no-dup matched and were accepted as ok); **no output-order guarantee is claimed**.
- **Measured counts:** 270 samples total (45 warmup excluded from measured tallies) = 3 roles × 15 cases × (1 warmup + 5 measured). **225 measured outputs** total; **225/225 measured ok**, 0 non-ok. 90 blocks total (15 warmup + 75 measured); all measured blocks all_ok. (Verified against `search-probes/RESULTS.md`.)
- **Scoped observations (whole-process only, descriptive):** startup dominates at small N (n=100 near WAM floor). At n=10000, nominal join-shaped cases are slower whole-process than simple exact/many/zero lookups in this sample (descriptive). Nominal `join_all_fail_n10000` vs `join_last_n10000` are similar in this sample (“last/all-fail” are nominal input constructions, not verified search-order/indexing-path measurements). WAM RSS grows at n=10000 (historical/current reported in source); VM ~24–27 MiB (process peak RSS). Cross-role differences are complete-integration/descriptive only.
- **Explicit non-claims / limits (exploratory):** **No claimed branch count or isolated cost.** Whole-process only; no in-process phase timers, no Callgrind/perf/DHAT in this run. No measured branch checks/backtracking steps or verified search-order/indexing-path decisions. Small sample (5 measured/case), single container context, no randomized interleaving, no bootstrap CIs, no host-load threshold gate beyond recorded loadavg. **Affinity not independently pinned/verified (unpinned affinity):** runs used recorded container/cgroup cpuset/governor context only; no proven CPU pinning. Order not guaranteed (order-normalized comparison). VM/WAM format and execution-model differences apply; historical-vs-current differences not attributable to WAM-Core alone. Cases limited to unique-fact collapse+match probes (no duplicate-fact semantics, rules/negation/cut/mutable-search cases covered here).
