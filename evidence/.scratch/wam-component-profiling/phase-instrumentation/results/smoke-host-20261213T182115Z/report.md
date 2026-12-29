# Phase instrumentation smoke report (20261213T183322Z)

- git_rev: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- image: `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`
- smoke: `True` warmups=1 iterations=1 timeout=30.0s taskset_cpu=0
- plain_bin_sha256: `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`
- instrumented_bin_sha256: `b87c21b50dd631c33cf9efb15bf51e2676a1e1d6d9052e7dc71f103c4cbfe6ea`

## Correctness (stdout parity / exit / timeout)

| probe | backend | kind | samples | oracle_pass | nonzero | timeout | missing_phase |
|---|---|---:|---:|---:|---:|---:|---:|
| empty | vm | plain | 1 | 1/1 | 0 | 0 | 0 |
| empty | vm | instrumented | 1 | 1/1 | 0 | 0 | 0 |
| empty | wam | plain | 1 | 1/1 | 0 | 0 | 0 |
| empty | wam | instrumented | 1 | 1/1 | 0 | 0 | 0 |
| def_only_10 | vm | plain | 1 | 1/1 | 0 | 0 | 0 |
| def_only_10 | vm | instrumented | 1 | 1/1 | 0 | 0 | 0 |
| def_only_10 | wam | plain | 1 | 1/1 | 0 | 0 | 0 |
| def_only_10 | wam | instrumented | 1 | 1/1 | 0 | 0 | 0 |
| one_runnable_const | vm | plain | 1 | 1/1 | 0 | 0 | 0 |
| one_runnable_const | vm | instrumented | 1 | 1/1 | 0 | 0 | 0 |
| one_runnable_const | wam | plain | 1 | 1/1 | 0 | 0 | 0 |
| one_runnable_const | wam | instrumented | 1 | 1/1 | 0 | 0 | 0 |
| ten_distinct_runnables | vm | plain | 1 | 1/1 | 0 | 0 | 0 |
| ten_distinct_runnables | vm | instrumented | 1 | 1/1 | 0 | 0 | 0 |
| ten_distinct_runnables | wam | plain | 1 | 1/1 | 0 | 0 | 0 |
| ten_distinct_runnables | wam | instrumented | 1 | 1/1 | 0 | 0 | 0 |

## Overhead (measured iterations only, oracle_pass only)

| probe | backend | plain median wall ns | instr median wall ns | overhead % | plain median user ns | instr median user ns |
|---|---|---:|---:|---:|---:|---:|
| empty | vm | 8196585 | 8749203 | 6.74% | 4175000 | 3939000 |
| empty | wam | 345162525 | 361087755 | 4.61% | 333814000 | 351323000 |
| def_only_10 | vm | 8598460 | 8851932 | 2.95% | 2843000 | 1974999 |
| def_only_10 | wam | 349857644 | 355764807 | 1.69% | 337263000 | 338985000 |
| one_runnable_const | vm | 8496205 | 8929450 | 5.10% | 2864000 | 2960000 |
| one_runnable_const | wam | 362461002 | 353866320 | -2.37% | 349288000 | 339339000 |
| ten_distinct_runnables | vm | 9849326 | 10645753 | 8.09% | 2908000 | 6287000 |
| ten_distinct_runnables | wam | 362016375 | 378316410 | 4.50% | 345848999 | 362880000 |

## Phase sums / residuals (instrumented, measured, oracle_pass)

| probe | backend | n | median process wall ns | median phase-sum ns | median residual ns | residual % of wall | max(sum-wall)/wall |
|---|---|---:|---:|---:|---:|---:|---:|
| empty | vm | 1 | 8749203 | 921292 | 7827911 | 89.47% | -0.894700 |
| empty | wam | 1 | 361087755 | 352911429 | 8176326 | 2.26% | -0.022644 |
| def_only_10 | vm | 1 | 8851932 | 1043345 | 7808587 | 88.21% | -0.882134 |
| def_only_10 | wam | 1 | 355764807 | 346777722 | 8987085 | 2.53% | -0.025261 |
| one_runnable_const | vm | 1 | 8929450 | 1082355 | 7847095 | 87.88% | -0.878788 |
| one_runnable_const | wam | 1 | 353866320 | 345351916 | 8514404 | 2.41% | -0.024061 |
| ten_distinct_runnables | vm | 1 | 10645753 | 1405544 | 9240209 | 86.80% | -0.867971 |
| ten_distinct_runnables | wam | 1 | 378316410 | 368543680 | 9772730 | 2.58% | -0.025832 |

## Phase medians (instrumented, measured, oracle_pass, ns)

| probe | backend | Startup ns | SourceRead ns | Parse ns | LoadCompileInstall ns | QueryLowerCompile ns | Execute ns | Format ns | Startup calls | SourceRead calls | Parse calls | LoadCompileInstall calls | QueryLowerCompile calls | Execute calls | Format calls |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | vm | 601084 | 18383 | 301825 | 0 | 0 | 0 | 0 | 1 | 2 | 1 | 0 | 0 | 0 | 0 |
| empty | wam | 352895335 | 0 | 7949 | 8145 | 0 | 0 | 0 | 1 | 0 | 2 | 2 | 0 | 0 | 0 |
| def_only_10 | vm | 596133 | 31609 | 222281 | 193322 | 0 | 0 | 0 | 1 | 2 | 11 | 10 | 0 | 0 | 0 |
| def_only_10 | wam | 346459351 | 0 | 44359 | 274012 | 0 | 0 | 0 | 1 | 0 | 2 | 2 | 0 | 0 | 0 |
| one_runnable_const | vm | 618938 | 32112 | 371740 | 0 | 0 | 56213 | 3352 | 1 | 2 | 2 | 0 | 0 | 1 | 1 |
| one_runnable_const | wam | 345206862 | 0 | 47980 | 9700 | 53596 | 28766 | 5012 | 1 | 0 | 2 | 2 | 1 | 2 | 2 |
| ten_distinct_runnables | vm | 786671 | 41365 | 470078 | 0 | 0 | 99980 | 7450 | 1 | 2 | 11 | 0 | 0 | 10 | 10 |
| ten_distinct_runnables | wam | 368148655 | 0 | 77615 | 13091 | 162780 | 122161 | 19378 | 1 | 0 | 2 | 2 | 10 | 20 | 20 |

