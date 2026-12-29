# Phase probe run 20261213T135948Z

- created: 2026-12-13T13:59:50Z
- image: localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f
- N distinct queries: 10 (`!(+ i 0)` for i=1..10, distinct answers)
- iterations: 2 (1 warmup, 1 measured)
- timeout cap: 30.0s per process
- affinity requested: 0

## Guardrails

- Memoization guard: each query is a distinct expression with a distinct expected answer.
- Correctness: exact UTF-8 stdout match per role (WAM `[i]`, VM `i`), rc==0.
- **Not a measured phase:** cold/batch difference is a whole-process algebraic residual under a linear model; it includes startup/parse/load/eval/output/teardown and is not directly instrumented.
- Direct comparable in-process phase instrumentation is not available across the frozen historical and current binaries.

## Measured block medians (whole-process)

| Role | Condition | Median wall s | Min..Max wall s | Median CPU s | Max peak RSS KB | ok/blocks |
|---|---|---:|---:|---:|---:|---:|
| historical_wam | cold_single | 0.0490 | 0.0490..0.0490 | 0.0000 | n/a | 0/1 |
| historical_wam | batch_n | 0.0049 | 0.0049..0.0049 | n/a | n/a | 0/1 |
| current_wam | cold_single | 0.0578 | 0.0578..0.0578 | 0.0000 | n/a | 0/1 |
| current_wam | batch_n | 0.0056 | 0.0056..0.0056 | n/a | n/a | 0/1 |
| vm | cold_single | 0.0574 | 0.0574..0.0574 | 0.0000 | n/a | 0/1 |
| vm | batch_n | 0.0057 | 0.0057..0.0057 | n/a | n/a | 0/1 |

## Descriptive linear residual (NOT a measured phase)

Model: `cold_sum = N*(overhead + marginal)` and `batch = overhead + N*marginal` => `overhead = (cold_sum - batch)/(N-1)`, `marginal = (batch-overhead)/N`. Descriptive only.

| Role | Overhead median s (residual) | Overhead min..max | Marginal/query median s (residual) | Marginal min..max | pairs |
|---|---:|---:|---:|---:|---:|
| historical_wam | n/a | n/a | n/a | n/a | 0 |
| current_wam | n/a | n/a | n/a | n/a | 0 |
| vm | n/a | n/a | n/a | n/a | 0 |

## Failures

- {"condition": "batch_n", "iteration": 1, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 1, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 2, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 3, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 4, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 5, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 6, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 7, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 8, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 9, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 10, "role": "current_wam", "status": "nonzero_exit"}
- {"condition": "batch_n", "iteration": 1, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 1, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 2, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 3, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 4, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 5, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 6, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 7, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 8, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 9, "role": "vm", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 10, "role": "vm", "status": "nonzero_exit"}
- {"condition": "batch_n", "iteration": 1, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 1, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 2, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 3, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 4, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 5, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 6, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 7, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 8, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 9, "role": "historical_wam", "status": "nonzero_exit"}
- {"condition": "cold_single", "iteration": 1, "query_i": 10, "role": "historical_wam", "status": "nonzero_exit"}

## Artifacts

- `/out/run-20261213T135948Z/provenance.json`
- `/out/run-20261213T135948Z/oracle.json`
- `/out/run-20261213T135948Z/summary.json`
- `/out/run-20261213T135948Z/samples.jsonl`
- `/out/run-20261213T135948Z/blocks.jsonl`
- `/out/run-20261213T135948Z/inputs/`
- `/out/run-20261213T135948Z/raw/`
