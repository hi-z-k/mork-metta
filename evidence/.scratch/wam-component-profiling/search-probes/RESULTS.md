# Search/backtracking probe results (tickets 08/09)

Status: **bounded exploratory run completed (screen + measured)**. Whole-process, correctness-first, three-role search/match/backtracking probes. Not phase-isolated, not WAM-Core attribution, not confirmatory.

## Artifacts

- Harness: `run_search_probes.py` (self-test: `SELF_TEST_OK cases=15`).
- Measured run: `artifacts/run-20261213T153000Z/` (container screen+measure, authoritative).
- Earlier host smoke screen: `artifacts/smoke-screen-2/` (historical role ok; current/VM failed to launch on host with missing `libpython3.13.so.1.0` — confirms container is required; not a semantic result).
- Per-sample raw stdout/stderr bytes: `artifacts/run-20261213T153000Z/*/raw/`.
- Machine-readable: `provenance.json`, `oracle.json`, `screen/summary.json`, `measured/summary.json`, `measured/samples.jsonl`, `measured/blocks.jsonl`.

## Provenance (measured run)

| Item | Value |
|---|---|
| Run id | `run-20261213T153000Z` |
| Mode | `both` (screen then measured), `--timeout 120 --screen-timeout 120 --reps 5 --warmups 1` |
| Image | `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f` |
| Historical binary | `/project/.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary --wam`, sha256 `4f05d0d7...6b5f`, size 271988848 |
| Current WAM / VM binary | `/project/.scratch/wam-core/benchmark-63/bin/mork-metta` (`--wam` / no flag), sha256 `4d67e7a8...2177`, size 280430256 |
| Pins | historical app `f1207fc`, Scryer `47f2c4e`; current app `eec065f`, WAM-Core `82d2901`, MORK `47694d1` |
| Roles | `historical_wam`, `current_wam`, `vm` (balanced rotation per block) |
| Host (container view) | 8 logical CPUs (`Intel(R) Core(TM) i5-1145G7 @ 2.60GHz`), governor `powersave`, cgroup memory.max `8589934592`, cpuset `0-7` |
| Serialization | invoked via `herdr-heavy` |

## Cases (15, all screened comparable)

All cases use file-loaded unique facts + one `!(collapse (match &self ...))` query. Oracle is independently derived by the generator (deterministic, answer multiset/count). Comparison is order-normalized exact multiset equality plus count and no-duplicate check; raw output preserved. The comparator accepts order-only differences as success (`ok` / `exact_multiset_match`) when multiset/count/no-duplicate match; output order is not guaranteed.

| Shape | N | Expected answers | Meaning (nominal input construction) |
|---|---:|---:|---|
| `zero_absent_key` | 100/1000/10000 | 0 | N facts present; exact-key query for absent key => zero answers |
| `one_exact` | 100/1000/10000 | 1 | N facts; exact-key lookup => one answer |
| `many_selective` | 100/1000/10000 | N/10 | N facts; select `i%10==0` => many answers |
| `join_late_success` | 100/1000/10000 | 1 | N left facts (`1..N`) + right side contains only key `N`; answer is `N`. This is a nominal "last-key" input, not a verified late-search-order/backtracking-path measurement |
| `join_all_fail` | 100/1000/10000 | 0 | N left facts (`1..N`) + right side contains no matching key; zero answers. Nominal "all-fail" input construction; no measured branch-check/backtracking count |

## Semantic screen

- 15/15 cases comparable across all 3 roles (`screen_non_comparable=[]`).
- No unsupported cases, no duplicate/value/count mismatches, no nonzero exits, no timeouts, no UTF-8 errors.
- Observed output format difference (known/expected): VM prints `( ... )` / `()`; WAM roles print `[( ... )]` / `[()]`.
- Observed order difference (no order guarantee): for `search_many_selective_n100/n1000/n10000`, VM measured samples had `order_match=false` but `multiset_match=true`, `count_match=true`, no duplicates, and were classified as `ok` / `exact_multiset_match` (5 measured + 1 warmup sample per size; 18 samples total). Historical/current WAM samples for those cases had `order_match=true`. Example (`many_selective_n100`): VM raw `(10 100 90 80 70 60 50 40 30 20)`, historical raw `[(10 20 30 40 50 60 70 80 90 100)]`, same sorted multiset/count. Raw bytes preserved for audit.

## Measured results

- 1 warmup per case/role (excluded) + 5 measured reps = 270 samples total (90 blocks x 3 roles); **225/225 measured ok**, 0 non-ok.
- 15 warmup blocks + 75 measured blocks = 90 blocks total; all measured blocks `all_ok=true`. (See `measured/blocks.jsonl`.)
- Medians over 5 measured samples per role/case (whole-process wall/CPU seconds, peak RSS MiB):

| Case | hist wall | cur wall | vm wall | hist cpu | cur cpu | vm cpu | hist RSS | cur RSS | vm RSS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| search_zero_absent_n100 | 0.373 | 0.400 | 0.009 | 0.369 | 0.396 | 0.010 | 23.8 | 26.3 | 23.8 |
| search_zero_absent_n1000 | 0.373 | 0.444 | 0.014 | 0.369 | 0.439 | 0.015 | 28.7 | 26.7 | 23.8 |
| search_zero_absent_n10000 | 0.604 | 0.828 | 0.042 | 0.598 | 0.825 | 0.051 | 128.5 | 82.1 | 23.8 |
| search_one_exact_n100 | 0.358 | 0.418 | 0.009 | 0.354 | 0.413 | 0.009 | 23.8 | 24.2 | 23.8 |
| search_one_exact_n1000 | 0.373 | 0.449 | 0.012 | 0.369 | 0.445 | 0.012 | 28.6 | 26.7 | 23.8 |
| search_one_exact_n10000 | 0.614 | 0.821 | 0.035 | 0.606 | 0.814 | 0.040 | 128.5 | 82.1 | 23.8 |
| search_many_selective_n100 | 0.359 | 0.394 | 0.010 | 0.354 | 0.389 | 0.011 | 23.8 | 24.3 | 23.8 |
| search_many_selective_n1000 | 0.400 | 0.426 | 0.014 | 0.395 | 0.422 | 0.015 | 29.0 | 26.9 | 23.8 |
| search_many_selective_n10000 | 0.612 | 0.834 | 0.045 | 0.599 | 0.833 | 0.055 | 128.1 | 82.1 | 23.8 |
| search_join_last_n100 | 0.350 | 0.405 | 0.010 | 0.346 | 0.401 | 0.010 | 23.8 | 24.4 | 23.8 |
| search_join_last_n1000 | 0.404 | 0.490 | 0.016 | 0.398 | 0.486 | 0.017 | 28.3 | 26.2 | 23.8 |
| search_join_last_n10000 | 0.722 | 1.341 | 0.082 | 0.713 | 1.337 | 0.094 | 116.5 | 78.8 | 26.6 |
| search_join_none_n100 | 0.365 | 0.400 | 0.010 | 0.361 | 0.395 | 0.010 | 23.8 | 24.2 | 23.8 |
| search_join_none_n1000 | 0.390 | 0.483 | 0.016 | 0.386 | 0.479 | 0.017 | 28.2 | 26.1 | 23.8 |
| search_join_none_n10000 | 0.695 | 1.364 | 0.077 | 0.687 | 1.360 | 0.090 | 116.6 | 79.0 | 26.7 |

## Observations (scoped, whole-process only)

- **Correctness/oracle:** all screened/measured samples matched the independent oracle by exact multiset+count with no duplicates across all three roles (225/225 measured `ok`). Order-only differences were not hidden: they are recorded as `order_match=false` in comparisons and were accepted as `ok` only because multiset/count/no-duplicate matched (observed for VM `many_selective` cases; see Semantic screen). No output-order guarantee is claimed.
- **Startup dominance at small N:** n=100 cases are near the WAM startup floor (~0.35-0.42s hist/cur) and do not isolate search cost. n=1000 remains mostly startup-dominated for WAMs.
- **Join-shaped whole-process signal at n=10000:** nominal join cases (N left candidates with a right-side lookup in the query structure) are slower than simple exact/many/zero lookups at the same N for WAMs (current ~1.34-1.36s vs ~0.82-0.83s; historical ~0.70-0.72s vs ~0.60-0.61s). VM also rises (~0.08-0.09s CPU vs ~0.04-0.05s). This is consistent with extra whole-process work in these join-shaped inputs, but it is not a phase-isolated search/backtracking cost and does not measure branch-check count or indexing path.
- **Nominal last-key/all-fail join cases:** `join_all_fail_n10000` (right side has no matching key) and `join_last_n10000` (right side contains only key `N`) have similar whole-process cost to each other within this small sample; both are above simple lookup at n=10000. This is reported as a whole-process observation only. "Last" is nominal (key `N` by construction), not a verified late search-order position; no branch/backtracking-step count was measured.
- **Cross-role (descriptive only):** VM is much faster whole-process; historical WAM is faster than current WAM on these cases. This is a complete-integration observation (different runtime/storage/features/builds), not a WAM-Core-only delta.
- **RSS:** WAM RSS grows at n=10000 (historical ~117-129 MiB, current ~79-82 MiB) while VM stays ~24-27 MiB; process peak RSS, not allocation volume.

## Limitations / not claimed

- Whole-process only; no in-process phase timers, no Callgrind/`perf`/DHAT collected in this run. Observations are whole-process only.
- No claim of phase isolation or equal internal work. WAM and VM have different execution models and output formats.
- No output-order guarantee. Comparator accepts order-only differences as success when exact multiset/count/no-duplicate match; VM order differences were observed on `many_selective` cases and are documented above.
- No measured number of branch checks, backtracking steps, or indexing-path decisions. Join `last/all-fail` labels are nominal input constructions (right side contains only key `N` / no matching key), not verified search-order or engine-path measurements.
- Small sample (5 measured reps/case), single host/container context, no randomized interleaving, no bootstrap CI, no load-threshold gate beyond recording loadavg.
- No proven CPU pinning/affinity control. Runs were not independently CPU-pinned beyond recorded container/cgroup cpuset settings in provenance; governor was observed as `powersave`.
- Only unique-fact, collapse+match cases. No duplicate-fact search semantics, no rule-recursion search, no negation/cut, no Prolog-level backtracking API surface, no mutable-space-during-search cases.
- Historical vs current difference is not attributable to WAM-Core alone.
