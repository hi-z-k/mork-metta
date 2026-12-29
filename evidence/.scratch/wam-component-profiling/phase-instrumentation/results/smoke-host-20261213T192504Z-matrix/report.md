# Phase instrumentation smoke report (20261213T193302Z)

- git_rev: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- image: `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`
- smoke: `False` warmups=1 iterations=5 timeout=30.0s taskset_cpu=0
- plain_bin_sha256: `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`
- instrumented_bin_sha256: `f5e90a12749e9d389147aad8b21c771748d963d2ce074cf38997a9f7f6b8ce49`

## Correctness (stdout parity / exit / timeout)

| probe | backend | kind | samples | oracle_pass | nonzero | timeout | missing_phase |
|---|---|---:|---:|---:|---:|---:|---:|
| empty | vm | plain | 5 | 5/5 | 0 | 0 | 0 |
| empty | vm | instrumented | 5 | 5/5 | 0 | 0 | 0 |
| empty | wam | plain | 5 | 5/5 | 0 | 0 | 0 |
| empty | wam | instrumented | 5 | 5/5 | 0 | 0 | 0 |
| def_only_10 | vm | plain | 5 | 5/5 | 0 | 0 | 0 |
| def_only_10 | vm | instrumented | 5 | 5/5 | 0 | 0 | 0 |
| def_only_10 | wam | plain | 5 | 5/5 | 0 | 0 | 0 |
| def_only_10 | wam | instrumented | 5 | 5/5 | 0 | 0 | 0 |
| one_runnable_const | vm | plain | 5 | 5/5 | 0 | 0 | 0 |
| one_runnable_const | vm | instrumented | 5 | 5/5 | 0 | 0 | 0 |
| one_runnable_const | wam | plain | 5 | 5/5 | 0 | 0 | 0 |
| one_runnable_const | wam | instrumented | 5 | 5/5 | 0 | 0 | 0 |
| ten_distinct_runnables | vm | plain | 5 | 5/5 | 0 | 0 | 0 |
| ten_distinct_runnables | vm | instrumented | 5 | 5/5 | 0 | 0 | 0 |
| ten_distinct_runnables | wam | plain | 5 | 5/5 | 0 | 0 | 0 |
| ten_distinct_runnables | wam | instrumented | 5 | 5/5 | 0 | 0 | 0 |

## Overhead (measured iterations only, oracle_pass only)

| probe | backend | plain median wall ns | instr median wall ns | overhead % | plain median user ns | instr median user ns |
|---|---|---:|---:|---:|---:|---:|
| empty | vm | 9034932 | 9535867 | 5.54% | 1944000 | 2933000 |
| empty | wam | 389104484 | 386451136 | -0.68% | 369293999 | 367097000 |
| def_only_10 | vm | 8765980 | 9849539 | 12.36% | 1968999 | 993000 |
| def_only_10 | wam | 384744496 | 385542843 | 0.21% | 368034000 | 367106000 |
| one_runnable_const | vm | 9143259 | 9318898 | 1.92% | 3086000 | 2699999 |
| one_runnable_const | wam | 389499015 | 385663454 | -0.98% | 370764000 | 368940000 |
| ten_distinct_runnables | vm | 9054861 | 9277396 | 2.46% | 1994000 | 3109000 |
| ten_distinct_runnables | wam | 389437462 | 387150226 | -0.59% | 367490999 | 364757000 |

## Phase sums / residuals (instrumented, measured, oracle_pass)

| probe | backend | n | median process wall ns | median phase-sum ns | median residual ns | residual % of wall | max(sum-wall)/wall |
|---|---|---:|---:|---:|---:|---:|---:|
| empty | vm | 5 | 9535867 | 1116212 | 8344588 | 87.51% | -0.875074 |
| empty | wam | 5 | 386451136 | 376861488 | 9589648 | 2.48% | -0.022644 |
| def_only_10 | vm | 5 | 9849539 | 1201752 | 8806826 | 89.41% | -0.860939 |
| def_only_10 | wam | 5 | 385542843 | 377079446 | 8996927 | 2.33% | -0.021952 |
| one_runnable_const | vm | 5 | 9318898 | 1192418 | 8166688 | 87.64% | -0.840873 |
| one_runnable_const | wam | 5 | 385663454 | 376576519 | 9086935 | 2.36% | -0.022113 |
| ten_distinct_runnables | vm | 5 | 9277396 | 1245172 | 7993527 | 86.16% | -0.839079 |
| ten_distinct_runnables | wam | 5 | 387150226 | 378328276 | 9178247 | 2.37% | -0.022787 |

## Phase medians (instrumented, measured, oracle_pass, ns)

| probe | backend | Startup ns | SourceRead ns | Parse ns | LoadCompileInstall ns | QueryLowerCompile ns | Execute ns | Format ns | Startup calls | SourceRead calls | Parse calls | LoadCompileInstall calls | QueryLowerCompile calls | Execute calls | Format calls |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | vm | 706179 | 23272 | 365790 | 0 | 0 | 0 | 0 | 1 | 2 | 1 | 0 | 0 | 0 | 0 |
| empty | wam | 376835192 | 0 | 6683 | 16768 | 0 | 0 | 0 | 1 | 0 | 2 | 2 | 0 | 0 | 0 |
| def_only_10 | vm | 728895 | 36130 | 374931 | 75898 | 0 | 0 | 0 | 1 | 2 | 11 | 10 | 0 | 0 | 0 |
| def_only_10 | wam | 376678546 | 0 | 64753 | 310455 | 0 | 0 | 0 | 1 | 0 | 2 | 2 | 0 | 0 | 0 |
| one_runnable_const | vm | 714076 | 39608 | 391850 | 0 | 0 | 65051 | 3378 | 1 | 2 | 2 | 0 | 0 | 1 | 1 |
| one_runnable_const | wam | 376396594 | 0 | 59840 | 15576 | 48782 | 34492 | 4991 | 1 | 0 | 2 | 2 | 1 | 1 | 2 |
| ten_distinct_runnables | vm | 691897 | 33155 | 372318 | 0 | 0 | 106219 | 7430 | 1 | 2 | 11 | 0 | 0 | 10 | 10 |
| ten_distinct_runnables | wam | 378000113 | 0 | 80149 | 18685 | 129374 | 89648 | 16527 | 1 | 0 | 2 | 2 | 10 | 10 | 20 |

