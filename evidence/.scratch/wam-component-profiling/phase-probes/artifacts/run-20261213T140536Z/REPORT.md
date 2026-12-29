# Phase probe run 20261213T140536Z

- created: 2026-12-13T14:06:46Z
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
| historical_wam | cold_single | 3.9654 | 3.9322..4.1021 | 3.3213 | 24184 | 6/6 |
| historical_wam | batch_n | 0.3845 | 0.3805..0.3926 | 0.3205 | 23990 | 6/6 |
| current_wam | cold_single | 4.2555 | 4.1929..4.2992 | 3.6033 | 27866 | 6/6 |
| current_wam | batch_n | 0.4304 | 0.4106..0.4475 | 0.3597 | 27014 | 6/6 |
| vm | cold_single | 0.7024 | 0.5906..0.7087 | 0.0903 | 20440 | 6/6 |
| vm | batch_n | 0.0701 | 0.0102..0.0709 | 0.0088 | 20440 | 6/6 |

## Descriptive linear residual (NOT a measured phase)

Model: `cold_sum = N*(overhead + marginal)` and `batch = overhead + N*marginal` => `overhead = (cold_sum - batch)/(N-1)`, `marginal = (batch-overhead)/N`. Descriptive only.

| Role | Overhead median s (residual) | Overhead min..max | Marginal/query median s (residual) | Marginal min..max | pairs |
|---|---:|---:|---:|---:|---:|
| historical_wam | 0.3978 | 0.3941..0.4130 | -0.001516 | -0.002834..-0.000150 | 6 |
| current_wam | 0.4248 | 0.4203..0.4319 | 0.000370 | -0.002025..0.002675 | 6 |
| vm | 0.0703 | 0.0577..0.0769 | -0.000024 | -0.006666..0.001316 | 6 |

## Failures

- none

## Artifacts

- `/out/run-20261213T140536Z/provenance.json`
- `/out/run-20261213T140536Z/oracle.json`
- `/out/run-20261213T140536Z/summary.json`
- `/out/run-20261213T140536Z/samples.jsonl`
- `/out/run-20261213T140536Z/blocks.jsonl`
- `/out/run-20261213T140536Z/inputs/`
- `/out/run-20261213T140536Z/raw/`
