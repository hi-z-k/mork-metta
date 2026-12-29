# Phase instrumentation smoke report (20261213T212134Z)

- git_rev: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- execution_mode: `host` (image execution claimed: `False`)
- image_ref (provenance only unless container): `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`
- smoke: `False` warmups=1 iterations=10 timeout=30.0s taskset_cpu=0
- plain_bin_sha256: `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`
- instrumented_bin_sha256: `6a878c9cc0d80c9376eddce0547431a2c43a7a9cf3e4789a7000a1d115c7e013`
- plain_source_tree: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/phase-instrumentation/src-eec065f-plain`
- instrumented_source_tree: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/phase-instrumentation/src-eec065f-instrumented`
- plain_source_tree_sha256: `cd00a12a1aaf0d846121d347bd910790404c9f479a9823cd5a397062b3fd8aa7`
- instrumented_source_tree_sha256: `9ae02b1c2acb9abdaa84992d0e86b007f00f19ec06cc8c8aeb68351e6d56dc26`
- patch_file: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/phase-instrumentation/patches/eec065f-app-phase.20261213T200344Z.patch`
- patch_sha256: `cba1140987ab600b32d8f451aa6f58950823c59b94334404ae9a2f6b7e4737d2`
- plain_bin_sha256: `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`
- instrumented_bin_sha256: `6a878c9cc0d80c9376eddce0547431a2c43a7a9cf3e4789a7000a1d115c7e013`

## Correctness (stdout parity / exit / timeout / stderr-nonphase parity)

Nonphase stderr parity compares original bytes after removing phase-marker lines only (no newline/UTF-8 normalization).

| probe | backend | kind | samples | oracle_pass | nonzero | timeout | missing_phase | invalid_phase | stdout_parity_fail | stderr_nonphase_parity_fail |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | vm | plain | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| empty | vm | instrumented | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| empty | wam | plain | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| empty | wam | instrumented | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| def_only_10 | vm | plain | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| def_only_10 | vm | instrumented | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| def_only_10 | wam | plain | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| def_only_10 | wam | instrumented | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| one_runnable_const | vm | plain | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| one_runnable_const | vm | instrumented | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| one_runnable_const | wam | plain | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| one_runnable_const | wam | instrumented | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| ten_distinct_runnables | vm | plain | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| ten_distinct_runnables | vm | instrumented | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| ten_distinct_runnables | wam | plain | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |
| ten_distinct_runnables | wam | instrumented | 10 | 10/10 | 0 | 0 | 0 | 0 | 0 | 0 |

**FLAGS: no missing/invalid/partial phase records in measured samples.**

## Acceptance (overhead gate)

- gate: median overhead of matched valid iterations per probe/backend <= threshold; no invalid phase records; no parity/oracle failures; at least one valid pair overall
- threshold_pct: 10.0
- PASS: `True`
- invalid_phase_record_count: 0
- parity_or_oracle_failure_count: 0
- no_valid_pairs: False

## Overhead (matched valid iterations only)

Valid pair = same probe/backend/iteration, measured, plain+instrumented oracle_pass, exit 0, no timeout, stdout parity ok, stderr-nonphase parity ok (original bytes), instrumented phase present+valid (schema/kind/required keys/nonnegative ints/sum<=wall). Raw per-pair records preserved in provenance.json `acceptance_raw_pairs`.

| probe | backend | matched pairs | valid pairs | plain median wall ns | instr median wall ns | overhead median % | overhead max % | >10% | plain median user ns | instr median user ns |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | vm | 10 | 10 | 9644890.0 | 9906594.5 | 6.75% | 15.03% |  | 2978999.5 | 3008500.0 |
| empty | wam | 10 | 10 | 416802898.0 | 400761195.5 | -4.51% | 25.17% |  | 390488000.0 | 380629000.0 |
| def_only_10 | vm | 10 | 10 | 9790900.0 | 9648419.0 | -1.79% | 16.53% |  | 2017999.0 | 2965499.5 |
| def_only_10 | wam | 10 | 10 | 403600067.0 | 405427582.0 | 0.24% | 4.35% |  | 381064500.0 | 379638000.0 |
| one_runnable_const | vm | 10 | 10 | 9186104.0 | 9899752.0 | 8.40% | 13.77% |  | 3393999.0 | 2935499.5 |
| one_runnable_const | wam | 10 | 10 | 398818210.5 | 403844605.0 | 3.74% | 22.72% |  | 379989000.0 | 385336000.0 |
| ten_distinct_runnables | vm | 10 | 10 | 10155564.0 | 9677896.0 | -3.31% | 448.51% |  | 2767499.5 | 2902000.0 |
| ten_distinct_runnables | wam | 10 | 10 | 422901541.0 | 417025176.5 | -1.15% | 10.21% |  | 402388499.5 | 393303000.0 |

**ACCEPTANCE PASS**: no invalid phase records, no parity/oracle failures, valid matched pairs present, median overhead <= 10%.

## Phase sums / residuals (instrumented, measured, oracle_pass)

Unmeasured residual is reported as `process_wall_ns - sum(phases[*].ns)` only. No cause is inferred.

| probe | backend | n | median process wall ns | median phase-sum ns | median residual ns | residual % of wall | max(sum-wall)/wall |
|---|---|---:|---:|---:|---:|---:|---:|
| empty | vm | 10 | 9906594.5 | 1060571.0 | 8986340.5 | 90.71% | -0.874091 |
| empty | wam | 10 | 400761195.5 | 390879448.5 | 10198299.0 | 2.54% | -0.020233 |
| def_only_10 | vm | 10 | 9648419.0 | 1230958.5 | 8464506.5 | 87.73% | -0.853579 |
| def_only_10 | wam | 10 | 405427582.0 | 395092384.0 | 10541459.5 | 2.60% | -0.023374 |
| one_runnable_const | vm | 10 | 9899752.0 | 1232715.5 | 8596676.0 | 86.84% | -0.841282 |
| one_runnable_const | wam | 10 | 403844605.0 | 393971731.5 | 9930506.0 | 2.46% | -0.018323 |
| ten_distinct_runnables | vm | 10 | 9677896.0 | 1211250.5 | 8510563.5 | 87.94% | -0.864206 |
| ten_distinct_runnables | wam | 10 | 417025176.5 | 406646846.5 | 10164270.5 | 2.44% | -0.022955 |

## Phase medians (instrumented, measured, oracle_pass, ns)

| probe | backend | Startup ns | SourceRead ns | Parse ns | LoadCompileInstall ns | QueryLowerCompile ns | Execute ns | Format ns | Startup calls | SourceRead calls | Parse calls | LoadCompileInstall calls | QueryLowerCompile calls | Execute calls | Format calls |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | vm | 689417.5 | 24983.0 | 369168.0 | 0.0 | 0.0 | 0.0 | 0.0 | 1.0 | 2.0 | 1.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| empty | wam | 390837299.0 | 26586.0 | 6679.5 | 9073.5 | 0.0 | 0.0 | 0.0 | 1.0 | 1.0 | 2.0 | 2.0 | 0.0 | 0.0 | 0.0 |
| def_only_10 | vm | 670209.5 | 41572.0 | 447395.5 | 77534.0 | 0.0 | 0.0 | 0.0 | 1.0 | 2.0 | 11.0 | 10.0 | 0.0 | 0.0 | 0.0 |
| def_only_10 | wam | 394710562.0 | 43418.5 | 65623.0 | 281792.0 | 0.0 | 0.0 | 0.0 | 1.0 | 1.0 | 2.0 | 2.0 | 0.0 | 0.0 | 0.0 |
| one_runnable_const | vm | 720503.5 | 44085.0 | 419952.0 | 0.0 | 0.0 | 50887.5 | 9809.5 | 1.0 | 2.0 | 2.0 | 0.0 | 0.0 | 1.0 | 1.0 |
| one_runnable_const | wam | 393777824.5 | 30830.0 | 55342.5 | 11231.5 | 40084.0 | 34051.5 | 6371.5 | 1.0 | 1.0 | 2.0 | 2.0 | 1.0 | 1.0 | 2.0 |
| ten_distinct_runnables | vm | 662691.5 | 36470.5 | 410357.0 | 0.0 | 0.0 | 91772.0 | 7914.5 | 1.0 | 2.0 | 11.0 | 0.0 | 0.0 | 10.0 | 10.0 |
| ten_distinct_runnables | wam | 406217825.5 | 32361.0 | 82959.5 | 12102.0 | 121876.0 | 95024.5 | 13199.0 | 1.0 | 1.0 | 2.0 | 2.0 | 10.0 | 10.0 | 20.0 |

