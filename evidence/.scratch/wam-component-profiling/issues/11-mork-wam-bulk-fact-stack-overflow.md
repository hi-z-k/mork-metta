# MORK-WAM crashes on ~20k top-level space facts (Rust stack overflow)

Type: task
Status: ready-for-agent
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: none
Related: long-probe smoke [report](/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/phase-instrumentation/long-probes/results/smoke-real-host-20261214T000633Z/report.md)

## Summary

MORK-WAM aborts with a **Rust main-thread stack overflow** when a MeTTa source contains roughly **19,350+** top-level **space facts** (non-equation definitions installed via `space_put_`). The long-probe workloads `join_none_20000` and `broad_match_20000` use **20,000** such facts, so the smoke run stops before any meaningful timing.

The **VM backend** and the passing long case `inc_rule_20000` are not affected by this exact failure mode.

## What we observed

| Case | VM | MORK-WAM | Notes |
|------|----|----------|-------|
| `inc_rule_20000` | pass | pass | One rule + 20,000 `!(inc n)` queries (rules path, not bulk `space_put_`) |
| `join_none_20000` | pass | **abort** | exit **-6**, empty stdout, stderr: `thread 'main' has overflowed its stack` |
| `broad_match_20000` | pass | **abort** | same |

- Failure happens on **plain** and **instrumented** binaries (not phase-timer noise).
- **Facts only** reproduce: a file of `(jn 1)..(jn N)` with **no** query overflows between **N≈19,380** and **N=20,000** on the pinned host binary under `.scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta`.
- Earlier search probes used **10,000** facts (`search_join_none_n10000`) and completed; they sit below this threshold.
- Increasing `RUST_MIN_STACK` did **not** reliably fix **N=20,000** in quick tests; treat stack tuning as a workaround only until the load path is fixed.

## Root cause (hypothesis, high confidence)

In `Wam::load` ([`src/wam/mod.rs`](/home/hi-z-k/Projects/mork-metta/src/wam/mod.rs)):

1. Each top-level non-equation fact becomes `space_put_(&self, Atom)`.
2. All asserts are combined with `conjunction(asserts)` ([`src/wam/lower.rs`](/home/hi-z-k/Projects/mork-metta/src/wam/lower.rs)), producing a **left-nested** chain of **~20,000** Prolog goals in **one** clause.
3. That clause is compiled and executed once via `run_query` during load.

The depth of that term / compile / execute path recurses on the **Rust** stack and exceeds the default limit. This is an **interface shape** problem: bulk MORK space install is expressed as one giant Prolog conjunction instead of a **small, chunked** load interface.

Nested `match` + `collapse` in the long-probe **queries** may add cost later, but the crash occurs **before** the query runs when facts alone are loaded.

## Fix directions (no implementation in this ticket)

Pick one or combine; prefer deepening over one-off stack hacks.

1. **Chunk `space_put_` asserts** during load (e.g. batches of 256–1024 goals per auxiliary query). Minimal seam change; preserves Prolog bootstrap.
2. **Bulk-install seam**: add a narrow Rust API on the **Extension API** / MORK hook path to insert ground atoms without materializing a single mega-goal. Better **locality** and **leverage** for tests and benchmarks.
3. **Regression tests**: golden or unit test that loads **≥20,000** ground facts into `&self` on MORK-WAM; assert no abort and stable match behavior.
4. **Benchmark hygiene**: until fixed, cap long-probe fact counts at **≤15,000** or document that 20k is an expected fail; collector should classify **SIGABRT/stack overflow** separately from oracle mismatch.

## Acceptance criteria

- MORK-WAM loads `join_none_20000.metta` and `broad_match_20000.metta` without stack overflow on default host stack.
- Answers match the independent oracle in `long-probes/oracle.json` (same contract as smoke collector).
- A permanent test prevents recurrence (fact count ≥ 20,000).
- Long-probe phase smoke can re-run for timing (separate ticket / blocked work on profiling).

## Evidence paths

- Smoke report: `.scratch/wam-component-profiling/phase-instrumentation/long-probes/results/smoke-real-host-20261214T000633Z/report.md`
- stderr samples: `raw/stderr/meas-it1-plain-wam-join_none_20000.err` (stack overflow message)
- Repro (host): `mork-metta --wam` on `long-probes/inputs/join_none_20000.metta` or synthetic `(jn i)` facts-only file with **N=20000**

## Comments

_Investigation recorded 2026-12-14; implementation explicitly out of scope for the parent request._
## Progress update — 2026-12-16

A chunked stack fix passes 20,000-fact tests in the current branch and pinned MORK-WAM variant. It remains open for integration and review of cross-chunk multiple-answer behavior and oversized individual groups.

## Plan

This ticket stops the stack overflow. Direct fact loading is ticket 17.

### Already done

- Cause: one Prolog conjunction of about 20,000 `space_put_` goals overflows the Rust stack near 19,380 facts.
- A 512-goal chunked loader passes 20,000-fact tests on the current branch and on the pinned MORK-WAM copy in `../ground-fact-install-17/` (`0001-stack-fix-eec065f.patch`).
- `join_none_20000`, `broad_match_20000`, and facts-only loads exit 0 on that variant.

### Remaining work

1. Keep the chunk size at 512 unless a test shows a smaller bound is required. Do not raise `RUST_MIN_STACK` as the fix.
2. Add a permanent regression on the pinned MORK-WAM tree: facts-only N=20000 must not abort; N just below the old cliff must still return the empty join and the 2,000 broad-match answers.
3. Add one test where an earlier chunk yields more than one answer and a later chunk still sees the right atoms. Record whether backtracking across chunks changes answers. If it does, document the difference before calling the fix behavior-preserving.
4. Add one test with a single fact whose lowered goal list is larger than one chunk. It must fail cleanly or split safely. It must not build an unbounded conjunction.
5. Land the chunked loader on the pinned MORK-WAM line. The current branch uses a different space store, so a pass there is not this ticket's close.
6. Leave bulk skipping of Prolog goals to ticket 17.

### Done when

The pinned MORK-WAM binary loads 20,000 ground facts on the default stack, the two long-probe queries match `oracle.json`, and the two behavior tests above exist.
