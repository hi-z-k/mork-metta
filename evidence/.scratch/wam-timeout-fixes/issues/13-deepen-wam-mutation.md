# Deepen WAM mutation for data atoms

Status: ready-for-agent

Recommendation: Worth exploring, supported by the write ablation. [Scale](04-scale.md) and [Matespace](03-matespace.md) own the original fixture verdicts. [Query execution](11-deepen-wam-query-execution.md) owns the read path.

## Evidence and hypothesis

On the archived `cc8207d` release binary with Core `82d2901`, two alternating Scale runs averaged 3.431 s with 100k writes and 0.600 s when the write calls were replaced with empty results. Two Matespacefast K=13 generation runs averaged 1.842 s with recursive writes and 0.521 s with those writes replaced. The recursion remains in both controls. Separate fixture assertions verify the loaded or absent sample atom. The differences cover term construction, dispatch, conversion and storage together. A previous host-only timer put conversion inside the adapter plus storage around 0.50–0.57 s per 100k inserts, with different executable instrumentation. These observations justify isolating the rest of the path. [Raw data and command](../diagnostics/architecture-experiments/README.md)

Full-size controls sharpen the scope. Scale’s 1M insert-only probe timed out at 10 s, while its no-write control finished in 3.026 s. Query changes alone cannot make the current Scale load pass. Matespacefast K=19 generation timed out with and without recursive writes. Include recursive evaluation in the investigation and do not treat faster writes as sufficient for that fixture.

Hypothesis: conversion and dispatch for ordinary data atoms cost enough that one fast path at the mutation seam serves both workloads. Counter-evidence would be phase counters showing that store insertion, recursive control or required heap work dominates the achievable saving.

## Work

1. Use the probe pair in `diagnostics/architecture-experiments/run.py` and its original-size derivatives. In a disposable build, count and time `space_resolve_`, `space_put_`, `space_add_` and `rule_add_` in `src/wam/prelude.pl`, Core `src/machine/system_calls.rs::{space_hook_input,sp_hadd}`, and `src/wam/mork_space.rs::MorkHooks::add` through `src/space/core.rs::MorkSpace::add_atom`. Record nested timers and measure timer overhead against the original release binary.
2. If phase counts show material conversion work, prototype one compact conversion path for proven ordinary data atoms. Keep `SpaceHooks::add` fallback behavior and validate named space resolution, exact stored terms and visible write order. Keep Rule atom handling at the same mutation seam and retain the Core's language and store independence. Consider batch writes only with proof of no intervening reads, observed writes, or altered error timing.
3. Benchmark identical inputs with and without the candidate. Include full-size insert-only and generation-only probes and the original Scale and Matespacefast goldens. Keep phase and whole-process results separate. Stop the proposed fast path if its measured scope cannot contribute enough toward 10 s.

## Acceptance

- Match baseline write/read traces, resulting atoms, Rule atom visibility, duplicate insert behavior, errors, and effects followed by cut or failure.
- Report wall time, CPU, peak RSS, add count and measured phase savings over three alternating release trials.
- Keep the original fixture and 10 s gate. Verify the full Scale and Matespacefast expected outputs in three serial runs and the WAM golden harness before marking any timeout fixed. If read or evaluator costs still exceed the budget, record those remaining costs separately.
