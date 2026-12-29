# Phase instrumentation smoke report (20261213T200411Z)

- git_rev: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- execution_mode: `host` (image execution claimed: `False`)
- image_ref (provenance only unless container): `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`
- smoke: `True` warmups=1 iterations=1 timeout=30.0s taskset_cpu=0
- plain_bin_sha256: `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`
- instrumented_bin_sha256: `6a878c9cc0d80c9376eddce0547431a2c43a7a9cf3e4789a7000a1d115c7e013`
- plain_source_tree: `.scratch/wam-component-profiling/phase-instrumentation/src-eec065f-plain`
- instrumented_source_tree: `.scratch/wam-component-profiling/phase-instrumentation/src-eec065f-instrumented`
- patch_file: `.scratch/wam-component-profiling/phase-instrumentation/patches/eec065f-app-phase.20261213T200344Z.patch`
- patch_sha256: `cba1140987ab600b32d8f451aa6f58950823c59b94334404ae9a2f6b7e4737d2`
- plain_bin_sha256: `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`
- instrumented_bin_sha256: `6a878c9cc0d80c9376eddce0547431a2c43a7a9cf3e4789a7000a1d115c7e013`

## Correctness (stdout parity / exit / timeout / stderr-nonphase parity)

| probe | backend | kind | samples | oracle_pass | nonzero | timeout | missing_phase | stdout_parity_fail | stderr_nonphase_parity_fail |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | vm | plain | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| empty | vm | instrumented | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| empty | wam | plain | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| empty | wam | instrumented | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| def_only_10 | vm | plain | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| def_only_10 | vm | instrumented | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| def_only_10 | wam | plain | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| def_only_10 | wam | instrumented | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| one_runnable_const | vm | plain | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| one_runnable_const | vm | instrumented | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| one_runnable_const | wam | plain | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| one_runnable_const | wam | instrumented | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| ten_distinct_runnables | vm | plain | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| ten_distinct_runnables | vm | instrumented | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| ten_distinct_runnables | wam | plain | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| ten_distinct_runnables | wam | instrumented | 1 | 1/1 | 0 | 0 | 0 | 0 | 0 |

**FLAGS: no missing/partial phase records in measured samples.**

## Overhead (measured iterations only, oracle_pass only)

| probe | backend | plain median wall ns | instr median wall ns | overhead % | >10% flag | plain median user ns | instr median user ns |
|---|---|---:|---:|---:|---:|---:|---:|
| empty | vm | 8018020 | 8410171 | 4.89% |  | 3052999 | 3770000 |
| empty | wam | 347027918 | 369711088 | 6.54% |  | 328718000 | 351491000 |
| def_only_10 | vm | 8653294 | 8587746 | -0.76% |  | 2887000 | 2173999 |
| def_only_10 | wam | 356229487 | 346686452 | -2.68% |  | 340623000 | 327453000 |
| one_runnable_const | vm | 8255239 | 8799883 | 6.60% |  | 0 | 2954000 |
| one_runnable_const | wam | 353207517 | 350241456 | -0.84% |  | 328636000 | 333321000 |
| ten_distinct_runnables | vm | 8148777 | 8527383 | 4.65% |  | 3142000 | 954000 |
| ten_distinct_runnables | wam | 346751744 | 344358963 | -0.69% |  | 329402000 | 324130000 |

**FLAGS: no overhead >10% in measured oracle_pass samples.**

## Phase sums / residuals (instrumented, measured, oracle_pass)

Unmeasured residual is reported as `process_wall_ns - sum(phases[*].ns)` only. No cause is inferred.

| probe | backend | n | median process wall ns | median phase-sum ns | median residual ns | residual % of wall | max(sum-wall)/wall |
|---|---|---:|---:|---:|---:|---:|---:|
| empty | vm | 1 | 8410171 | 1056546 | 7353625 | 87.44% | -0.874373 |
| empty | wam | 1 | 369711088 | 361273718 | 8437370 | 2.28% | -0.022822 |
| def_only_10 | vm | 1 | 8587746 | 1120266 | 7467480 | 86.96% | -0.869551 |
| def_only_10 | wam | 1 | 346686452 | 338259936 | 8426516 | 2.43% | -0.024306 |
| one_runnable_const | vm | 1 | 8799883 | 1231409 | 7568474 | 86.01% | -0.860065 |
| one_runnable_const | wam | 1 | 350241456 | 341560410 | 8681046 | 2.48% | -0.024786 |
| ten_distinct_runnables | vm | 1 | 8527383 | 1226468 | 7300915 | 85.62% | -0.856173 |
| ten_distinct_runnables | wam | 1 | 344358963 | 335690031 | 8668932 | 2.52% | -0.025174 |

## Phase medians (instrumented, measured, oracle_pass, ns)

| probe | backend | Startup ns | SourceRead ns | Parse ns | LoadCompileInstall ns | QueryLowerCompile ns | Execute ns | Format ns | Startup calls | SourceRead calls | Parse calls | LoadCompileInstall calls | QueryLowerCompile calls | Execute calls | Format calls |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | vm | 677201 | 18070 | 361275 | 0 | 0 | 0 | 0 | 1 | 2 | 1 | 0 | 0 | 0 | 0 |
| empty | wam | 361240256 | 17795 | 8436 | 7231 | 0 | 0 | 0 | 1 | 1 | 2 | 2 | 0 | 0 | 0 |
| def_only_10 | vm | 679152 | 28400 | 326262 | 86452 | 0 | 0 | 0 | 1 | 2 | 11 | 10 | 0 | 0 | 0 |
| def_only_10 | wam | 337893409 | 29147 | 63577 | 273803 | 0 | 0 | 0 | 1 | 1 | 2 | 2 | 0 | 0 | 0 |
| one_runnable_const | vm | 743181 | 28665 | 362864 | 0 | 0 | 87299 | 9400 | 1 | 2 | 2 | 0 | 0 | 1 | 1 |
| one_runnable_const | wam | 341367839 | 25853 | 70606 | 16816 | 39894 | 34819 | 4583 | 1 | 1 | 2 | 2 | 1 | 1 | 2 |
| ten_distinct_runnables | vm | 690604 | 30476 | 396368 | 0 | 0 | 102121 | 6899 | 1 | 2 | 11 | 0 | 0 | 10 | 10 |
| ten_distinct_runnables | wam | 335346391 | 21214 | 82644 | 11113 | 129060 | 89030 | 10579 | 1 | 1 | 2 | 2 | 10 | 10 | 20 |

