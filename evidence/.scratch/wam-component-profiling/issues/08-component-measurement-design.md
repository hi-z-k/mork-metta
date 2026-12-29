# Design complete component probes and cost attribution

Type: task
Label: wayfinder:task
Status: done
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: 07

## Question

Decide which controlled operations, correctness oracles and measurement boundaries cover all three configurations. Expand the [component probe matrix](02-define-component-coverage.md) and [source inventory](../../wam-core/benchmark-63/COMPONENT-INVENTORY-DRAFT.md) across both WAM implementations and the VM. Cover process and machine startup, parsing and loading, compilation and installation, calls and arithmetic, matching and search, storage and mutation, representation and allocation, results and output, bridges, caches and scheduling, and budgets and diagnostics.

Every row needs a source/owner, public entry point or scoped probe, controlled input, expected answer or effect, comparable units and a cost attribution rule. Mark shared, separate, unsupported and unobservable paths explicitly. Check answer order, duplicate counts, state and errors where applicable. Measure first answer and full consumption under equivalent semantics. Use direct MORK controls where supported and account for the historical store as a distinct implementation.

Define cold launch, initialized instance, installed program, first query, repeated queries and teardown. Choose where setup and teardown fall for each probe. Quantify instrumentation overhead and account for nested and parallel work without double-counting. Pin a Callgrind-compatible release build and check its outputs against the native build. Use instruction counts to explain paths and native timings for user-facing gains.

Inputs: [first Callgrind report](../../wam-core/benchmark-63/callgrind-01/REPORT.md), [multiple-query report](../../wam-core/benchmark-63/callgrind-02/REPORT.md), [full WAM phase capture](../../wam-timeout-fixes/diagnostics/full-profile/REPORT.md).

## Tools and measurement roles

- Start with Criterion.rs for repeated library timings. Use batched setup when each iteration needs a fresh fixture, `Instant` for coarse phase boundaries, and the existing process runner for complete CLI timings with oracle checks. [Criterion setup and measurement loops](https://docs.rs/criterion/latest/criterion/struct.Bencher.html), [Instant](https://doc.rust-lang.org/std/time/struct.Instant.html).
- Use scoped Callgrind collection for instruction counts and caller/callee attribution. Keep `callgrind_annotate` output with the raw profile. Use KCachegrind to explore expensive call paths. [Callgrind manual](https://valgrind.org/docs/manual/cl-manual.html).
- Use Linux `perf stat` on native release runs where host permissions and counters allow it. Use targeted DHAT probes when allocation churn is suspected. Check whether each allocator's allocations are visible and corroborate with process RSS. [perf stat](https://man7.org/linux/man-pages/man1/perf-stat.1.html), [DHAT](https://valgrind.org/docs/manual/dh-manual.html).
- Consider Gungraun once matched library probes are stable and instruction-count regression checks are useful. Keep Hyperfine for quick command-line checks. The existing runner owns the formal benchmark schedule and evidence. [Gungraun](https://github.com/gungraun/gungraun), [Hyperfine](https://github.com/sharkdp/hyperfine).

Prerequisites

- [Freeze the two WAM baselines and the VM reference](07-benchmark-baselines.md)
## Progress update — 2026-12-16

Space, arithmetic, search and phase probes exist. Phase measurements remain incomplete and backend phase boundaries differ.

## Plan

This ticket decides what each probe measures. It does not collect a new matrix.

### Already done

- Space, arithmetic, search, and phase probes exist under `.scratch/wam-component-profiling/`.
- Long probes exist but are not on the short phase-matrix list.

### Remaining work

1. Make a table with one row per cost: process start, library load, parse, rule Install, space fact install, query prepare, query execute, match transfer, print. For each row name the owner (VM backend, MORK-WAM host, Core, MORK space), the input file, the expected answer, and whether the probe is cold or warm.
2. Mark rows that are already measured and rows that are not. Startup (16), match copy (19), and numeric loop (20) are not measured. Fact install (17) has a whole-process number only.
3. State that VM and WAM phase names are not the same clock. A phase delta is not a VM-versus-WAM ranking.
4. Point long space cases at ticket 15. Do not redesign their oracles.
5. Leave Callgrind as attribution only. Wall time stays the decision clock.

### Done when

The table is in this ticket or in `../PROBE-MATRIX.md`, and tickets 09 and 10 can cite a row id for every new run.

## Completion update — 2026-12-16

- Created [PROBE-MATRIX.md](../PROBE-MATRIX.md) with row IDs P01–P11 covering required costs (P01 process start, P02 library load, P03 parse, P04 rule install, P05 space fact install, P06 query prepare, P07 query execute, P08 match transfer, P09 print) plus P10 numeric loop and P11 long-space pipeline context.
- Each row names owner, controlled input, expected answer/effect oracle, cold/warm boundary, and measurement status.
- Marked status per evidence: startup (P01/ticket 16) not measured; match transfer (P08/ticket 19) not measured; numeric loop (P10/ticket 20) not measured as isolated component; fact install (P05/ticket 17) whole-process number only (ground-fact-install-17 validated run). Others not isolated / whole-process only where noted.
- Stated explicitly: VM and WAM phase names/scopes are not the same clock; phase delta is not a VM-versus-WAM ranking. Wall time is decision clock; Callgrind attribution only.
- Long space cases point to ticket 15 for pipeline/oracle handling; no oracle redesign.
- Unresolved: no comparable VM-vs-WAM isolated phase clock (phase-collector validation not decision-grade; VM wall mostly unmeasured); countdown input not frozen (named in BASELINES.md); ticket 15 wiring still needed for long-probe phase-matrix path.
