# Phase probe run 20261213T140039Z

- created: 2026-12-13T14:00:56Z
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
| historical_wam | cold_single | 3.1636 | 3.1636..3.1636 | 0.0000 | n/a | 1/1 |
| historical_wam | batch_n | 0.3196 | 0.3196..0.3196 | n/a | n/a | 1/1 |
| current_wam | cold_single | 3.5868 | 3.5868..3.5868 | 0.0000 | n/a | 1/1 |
| current_wam | batch_n | 0.3428 | 0.3428..0.3428 | n/a | n/a | 1/1 |
| vm | cold_single | 0.0811 | 0.0811..0.0811 | 0.0000 | n/a | 1/1 |
| vm | batch_n | 0.0082 | 0.0082..0.0082 | n/a | n/a | 1/1 |

## Descriptive linear residual (NOT a measured phase)

Model: `cold_sum = N*(overhead + marginal)` and `batch = overhead + N*marginal` => `overhead = (cold_sum - batch)/(N-1)`, `marginal = (batch-overhead)/N`. Descriptive only.

| Role | Overhead median s (residual) | Overhead min..max | Marginal/query median s (residual) | Marginal min..max | pairs |
|---|---:|---:|---:|---:|---:|
| historical_wam | 0.3160 | 0.3160..0.3160 | 0.000358 | 0.000358..0.000358 | 1 |
| current_wam | 0.3604 | 0.3604..0.3604 | -0.001762 | -0.001762..-0.001762 | 1 |
| vm | 0.0081 | 0.0081..0.0081 | 0.000011 | 0.000011..0.000011 | 1 |

## Failures

- none

## Artifacts

- `/out/run-20261213T140039Z/provenance.json`
- `/out/run-20261213T140039Z/oracle.json`
- `/out/run-20261213T140039Z/summary.json`
- `/out/run-20261213T140039Z/samples.jsonl`
- `/out/run-20261213T140039Z/blocks.jsonl`
- `/out/run-20261213T140039Z/inputs/`
- `/out/run-20261213T140039Z/raw/`
