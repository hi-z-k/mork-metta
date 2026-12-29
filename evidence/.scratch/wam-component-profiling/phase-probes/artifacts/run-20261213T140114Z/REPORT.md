# Phase probe run 20261213T140114Z

- created: 2026-12-13T14:02:10Z
- image: localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f
- N distinct queries: 10 (`!(+ i 0)` for i=1..10, distinct answers)
- iterations: 7 (1 warmup, 6 measured)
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
| historical_wam | cold_single | 3.2208 | 3.1950..3.4854 | 0.0000 | n/a | 6/6 |
| historical_wam | batch_n | 0.3187 | 0.3091..0.3386 | n/a | n/a | 6/6 |
| current_wam | cold_single | 3.5677 | 3.4877..3.7518 | 0.0000 | n/a | 6/6 |
| current_wam | batch_n | 0.3637 | 0.3441..0.4059 | n/a | n/a | 6/6 |
| vm | cold_single | 0.0886 | 0.0873..0.1093 | 0.0000 | n/a | 6/6 |
| vm | batch_n | 0.0088 | 0.0087..0.0129 | n/a | n/a | 6/6 |

## Descriptive linear residual (NOT a measured phase)

Model: `cold_sum = N*(overhead + marginal)` and `batch = overhead + N*marginal` => `overhead = (cold_sum - batch)/(N-1)`, `marginal = (batch-overhead)/N`. Descriptive only.

| Role | Overhead median s (residual) | Overhead min..max | Marginal/query median s (residual) | Marginal min..max | pairs |
|---|---:|---:|---:|---:|---:|
| historical_wam | 0.3224 | 0.3179..0.3512 | -0.000733 | -0.002653..0.002069 | 6 |
| current_wam | 0.3558 | 0.3464..0.3718 | 0.000989 | -0.000732..0.003412 | 6 |
| vm | 0.0088 | 0.0087..0.0107 | 0.000005 | -0.000142..0.000216 | 6 |

## Failures

- none

## Artifacts

- `/out/run-20261213T140114Z/provenance.json`
- `/out/run-20261213T140114Z/oracle.json`
- `/out/run-20261213T140114Z/summary.json`
- `/out/run-20261213T140114Z/samples.jsonl`
- `/out/run-20261213T140114Z/blocks.jsonl`
- `/out/run-20261213T140114Z/inputs/`
- `/out/run-20261213T140114Z/raw/`
