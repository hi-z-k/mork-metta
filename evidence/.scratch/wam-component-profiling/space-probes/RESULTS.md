# Space probes: add/load + match (exact/broad/selective), unique facts

Status: **bounded exploratory whole-process measurement** (1 warmup + 6 measured iterations, 3 roles, 11 cases = 231 samples; 198 measured, 0 failures, 18/18 measured blocks correct). Not confirmatory; not a phase-isolated space-engine attribution.

## Question

For unique facts only, how do the three frozen roles compare on space add/load plus
match queries, at multiple sizes and selectivities, when correctness is checked by
an independently derived exact answer/count oracle?

## Roles (pinned, sha256-verified by harness)

| Role | Binary (container path) | SHA-256 | Size |
|---|---|---|---:|
| historical_wam | `/project/.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary --wam` | `4f05d0d7eb260c08445ace3401fd2b0ee99fdcd18a8c2d3d99f704ee98906b5f` | 271,988,848 |
| current_wam | `/project/.scratch/wam-core/benchmark-63/bin/mork-metta --wam` | `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177` | 280,430,256 |
| vm | `/project/.scratch/wam-core/benchmark-63/bin/mork-metta` | `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177` | 280,430,256 |

Pinned revisions (from provenance): historical app `f1207fc`, Scryer `47f2c4e7`; current app `eec065f`, WAM-Core `82d2901`, MORK `47694d1`. Same parity image as prior component probes: `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`.

## Design

- **Unique facts only.** Every inserted fact is unique (`(ek i v)`, `(bk i g)`, `(sk i g)`, etc.). No duplicate facts.
- **Sizes:** N = 100, 1,000, 10,000.
- **Shapes (load path, file facts + one collapse match query):**
  - `load_exact_nN`: N facts `(ek i v)`, v=`(i*7+3)%100003` (deterministic unique payload). Query exact key `K=N/2+1`: `!(collapse (match &self (ek K $v) $v))`. Expected: exactly 1 answer.
  - `load_selective_nN`: N facts `(sk i g)`, g=`i%100`. Query `g==0`: `!(collapse (match &self (sk $i 0) $i))`. Expected: N/100 answers (1 / 10 / 100).
  - `load_broad_nN`: N facts `(bk i g)`, g=`i%10`. Query `g==0`: `!(collapse (match &self (bk $i 0) $i))`. Expected: N/10 answers (10 / 100 / 1000).
- **Add path (small, confounded):** `add_exact_n100`, `add_broad_n100` use `!(add-atom &self ...)` for 100 facts then one collapse match. This covers the `add-atom` mutation path but confounds add-atom evaluation/printing with space insertion.
- **Oracle (independently derived):** expected answer set/count computed by the deterministic generator before any role runs; not taken from any role output. Recorded in `oracle.json` with input hashes.
- **Correctness check:** exact answer count + order-normalized exact multiset equality + no-duplicates check. Raw stdout/stderr preserved. Prefix lines checked for add-atom cases.
- **Ordering/duplicate semantics:** roles may differ in output order and format. Observed: VM prints bare `(10 100 90 ...)` in a different order than WAM `[(10 20 30 ...)]` for the same broad query (same set, same count, no duplicates). Oracle normalizes order for comparison and records raw output; it does **not** treat different order as wrong. No duplicate facts/answers were expected or observed.
- **Protocol:** 7 iterations (iteration 0 warmup, 6 measured). Balanced role rotation per iteration (`historical_wam,current_wam,vm` rotated). One fresh process per sample. `taskset -c 0` affinity inside container. 30s timeout cap. Serialized with `herdr-heavy`.
- **Captured per sample:** wall (monotonic), wait4 CPU user/sys/total, peak RSS, minor/major faults, ctx switches, exit/signal/timeout, stdout/stderr bytes, sha256, oracle fields, load/meminfo/cgroup/cpu provenance.

## Results (measured medians, 6 samples per role/case)

Wall is whole-process monotonic time; CPU is wait4 user+sys. VM wall shows scheduling inflation in some samples (wall >> CPU) as seen in prior phase probes; use CPU for VM cost interpretation.

| Case | shape/size | hist wall s | hist CPU s | hist RSS KB | cur wall s | cur CPU s | cur RSS KB | VM wall s | VM CPU s | VM RSS KB | oracle/count |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| load_exact_n100 | exact / 100 | 0.4073 | 0.3416 | 24,420 | 0.4519 | 0.3870 | 24,912 | 0.0688 | 0.0084 | 24,380 | ok/1 |
| load_selective_n100 | selective 1% / 100 | 0.3885 | 0.3245 | 24,380 | 0.4297 | 0.3651 | 24,746 | 0.0704 | 0.0091 | 24,380 | ok/1 |
| load_broad_n100 | broad 10% / 100 | 0.3874 | 0.3233 | 24,380 | 0.4293 | 0.3648 | 25,788 | 0.0710 | 0.0097 | 24,380 | ok/10 |
| load_exact_n1000 | exact / 1000 | 0.4123 | 0.3471 | 30,108 | 0.4557 | 0.3911 | 27,286 | 0.0733 | 0.0120 | 24,380 | ok/1 |
| load_selective_n1000 | selective 1% / 1000 | 0.4064 | 0.3422 | 30,356 | 0.4591 | 0.3944 | 27,530 | 0.0743 | 0.0129 | 24,380 | ok/10 |
| load_broad_n1000 | broad 10% / 1000 | 0.4113 | 0.3469 | 30,556 | 0.4876 | 0.4225 | 28,380 | 0.0746 | 0.0132 | 24,380 | ok/100 |
| load_exact_n10000 | exact / 10000 | 0.6430 | 0.5754 | 131,856 | 0.8357 | 0.7679 | 86,832 | 0.0978 | 0.0369 | 24,380 | ok/1 |
| load_selective_n10000 | selective 1% / 10000 | 0.6296 | 0.5616 | 131,674 | 0.8206 | 0.7567 | 86,756 | 0.0474* | 0.0456 | 24,380 | ok/100 |
| load_broad_n10000 | broad 10% / 10000 | 0.6243 | 0.5561 | 131,502 | 0.8677 | 0.7997 | 86,796 | 0.1082* | 0.0465 | 24,380 | ok/1000 |
| add_exact_n100 | add-atom exact / 100 | 0.3974 | 0.3318 | 24,618 | 0.4298 | 0.3648 | 26,078 | 0.0713 | 0.0098 | 24,380 | ok/1 |
| add_broad_n100 | add-atom broad 10% / 100 | 0.4094 | 0.3437 | 24,786 | 0.3828 | 0.3628 | 26,796 | 0.0711 | 0.0098 | 24,380 | ok/10 |

\* VM wall inflated relative to CPU on some samples (scheduling/idle); see Limitations.

## Observations (bounded)

1. **All oracles passed.** 198/198 measured samples: exact count, order-normalized exact answer set, and no-duplicates checks passed for every role/case. No wrong answers, timeouts, nonzero exits, or UTF-8 errors.
2. **Startup dominates at small N for WAMs.** For N=100→1000, historical WAM CPU median moves ~0.34s→0.35s and current WAM ~0.37s→0.40s (whole process), barely above noise; at N=10000 it rises to ~0.56s historical / ~0.77-0.80s current. This means the per-fact/match delta is only visible at 10k in this whole-process setup.
3. **VM whole-process CPU scales with size but remains far below WAM here.** VM CPU median ~0.009s (n=100) → ~0.013s (n=1000) → ~0.037-0.047s (n=10000). This is whole-process (includes startup) and not a space-only phase.
4. **Shape/selectivity has small effect vs size at these sizes.** For each role at fixed N, exact/selective/broad medians are close (differences within run noise for N<=1000; at N=10000 broad is slightly higher for current WAM). The 1000-result broad case also includes larger output serialization.
5. **Ordering differs across roles; semantics preserved.** VM returned broad-match results in a different order than both WAMs (e.g. `(10 100 90 80 70 60 50 40 30 20)` vs `[(10 20 30 40 50 60 70 80 90 100)]`), same set/count, no duplicates. Oracle handled this by explicit order-normalized comparison.
6. **Add-atom path (n=100) is comparable to load path at this tiny size** and carries extra eval/print overhead; not used for scaling claims.
7. **RSS scales with loaded facts for WAMs at 10k** (historical ~132 MB, current ~87 MB peak RSS median) but stays ~24 MB for VM in these cases (RSS is process peak / ru_maxrss, not space-only allocation).

## Limitations

- **Whole-process only; confounded.** Includes process startup, parsing, fact loading/add-atom eval, space insertion, query evaluation, answer formatting, and teardown. No isolated space-engine phase timing. Cannot attribute deltas to MORK/space alone.
- **Startup dominates small sizes.** N=100/1000 differences are mostly startup noise for WAMs; only N=10000 shows a clear size effect.
- **Not WAM-Core attribution.** Historical and current WAM differ in app revision, Scryer/runtime, storage integration, and features (historical uses distinct dynamic Prolog store; current uses MORK hooks). Differences are integration-level.
- **VM wall inflation.** Some VM samples show wall >> CPU (same pattern as phase probes). CPU is stable and used for interpretation; wall is reported but not used as the VM cost claim.
- **Small bounded sample.** 6 measured blocks per role/case, single CPU affinity (`taskset -c 0`), rotation only (no randomized interleaving), no host-load threshold gate, no bootstrap CI. Not confirmatory.
- **No duplicate-fact semantics tested.** Task requested unique facts only; duplicates were intentionally absent. Duplicate-handling differences (known from multiquery probes) are not exercised here.
- **Output formatting is part of cost.** WAM bracketed format and VM bare format differ; broad n=10000 returns 1000 elements so formatting/printing is included.
- **Add-atom cases are confounded** (N eval/print results + 1 query) and only at n=100.
- **Single environment.** One container image, one host/kernel/cgroup context as recorded in provenance.

## Artifacts

` .scratch/wam-component-profiling/space-probes/`

- `run_space_probes.py` — deterministic generator, independent oracle, runner.
- `README.md` — reproduction command.
- `artifacts/run-20261213T144233Z/` — measured run:
  - `provenance.json` (hashes/revisions/image/CPU/cgroup/load/meminfo/argv)
  - `oracle.json` (expected answers/counts per case, input hashes)
  - `inputs/*.metta` (exact inputs)
  - `raw/*.stdout|stderr` (per-sample raw outputs)
  - `samples.jsonl` (per-sample records)
  - `blocks.jsonl` (per-role/iteration blocks)
  - `summary.json` (aggregates)
- `artifacts/smoke-20261213/` — smoke run (also passing, preserved).

## Reproduction

See `README.md`. Heavy execution was serialized via `herdr-heavy`.
