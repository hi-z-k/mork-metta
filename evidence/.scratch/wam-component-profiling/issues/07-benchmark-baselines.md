# Freeze the two WAM baselines and the VM reference

Type: task
Label: wayfinder:task
Status: done
Parent: [Map WAM costs against the VM](../map.md)

## Question

Decide the revision, build, feature and workload contract for three configurations.

- **Historical WAM:** the vendored Scryer implementation at mork-metta `f1207fcd5150d234ca38ba09b9928198e29b96cd`, Scryer `47f2c4e7cf9232137e2d43c7190c5504eb1a0045` plus that revision's patches, with its pre-MORK storage path.
- **Current WAM:** mork-metta `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` with published WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127` and MORK hooks. This is the pinned starting baseline. Any newer candidate needs its own verified build and baseline.
- **VM reference:** the VM backend from the current WAM application revision, using the same binary where feasible. An old-revision VM run is an optional control if app-level changes confound a result.

Freeze sources, dependency pins, patch sets, binaries, build flags, toolchain, container digest, affinity and available features. Smoke-test all three and classify feature differences before selecting the comparable suite. Preserve the original eight workloads, size curves, goldens and edge cases. Reuse existing inputs by hash where compatible. Declare cold and warm weights, timing margins and correctness gates before new collection. A historical-to-current difference is a comparison of complete integrations. Attribute a gain to Core, lowering or storage only with a compatible same-source control that varies one factor.

Inputs: [historical provenance and smoke evidence](../../wam-timeout-fixes/issues/09-performance-bisect.md), [original protocol](../../wam-core/benchmark-63/PROTOCOL.md), [original experiment scope](../../wam-core/issues/63-vm-wam-correctness-and-performance.md).

## Tools and preflight

Pin the release toolchain, Criterion.rs version, Valgrind version and container image digest. Smoke-test the native and Callgrind builds against the same expected output on all three configurations. Record the CPU flags for each build and whether the host exposes the hardware events needed by `perf stat`. Use Hyperfine for a quick CLI timing check if needed. [Callgrind](https://valgrind.org/docs/manual/cl-manual.html), [perf stat](https://man7.org/linux/man-pages/man1/perf-stat.1.html), [Hyperfine](https://github.com/sharkdp/hyperfine).
## Progress update — 2026-12-16

Pinned historical WAM, current WAM and VM binaries were recorded for exploratory probes. Confirm the baseline required for each remaining comparison before closing.

## Plan

This ticket freezes which binary is the control. It does not implement a speedup.

### Already done

- Historical WAM, pinned MORK-WAM (`eec065f` + WAM-Core `82d2901`), and the VM reference are named in this ticket.
- Exploratory probe binaries exist under `phase-instrumentation/` and `ground-fact-install-17/bin/`.

### Remaining work

1. Write one freeze note, `../BASELINES.md`, with three rows: historical SpaceStore-WAM, pinned MORK-WAM, VM. Each row records git revision, Scryer pin, patch list, binary path, sha256, feature flags, and CPU target.
2. Add a fourth row for the working branch `perf/mork-wam-architecture` and state that it is not the MORK-WAM baseline. Its space store is not the pinned MORK hook store.
3. Copy the comparison rules from `PERFORMANCE-GUIDE.md` into the freeze note: load1 stop at 2.0, at least ten balanced samples, raw stdout and stderr kept, governor recorded. Mark `powersave` as a known limit of the 2026-12-14 runs.
4. Name the workload contract for later tickets: `facts_only_20000`, `join_none_20000`, `broad_match_20000`, `inc_rule_20000`, plus one cold empty process and one countdown. Do not add new sizes in this ticket.
5. Smoke each frozen binary on one small file and record exit code. Do not time them.

### Done when

`BASELINES.md` exists, every later ticket can point at one row, and no ticket treats the current branch and pinned MORK-WAM as the same store.

## Completion update — 2026-12-16

- Created [BASELINES.md](../BASELINES.md) with H/W/V rows plus row B (`perf/mork-wam-architecture`, 4714d6d) marked **not** the MORK-WAM baseline (different store/integration than pinned eec065f+WAM-Core 82d2901 MORK hooks).
- Copied comparison rules from [PERFORMANCE-GUIDE.md](../PERFORMANCE-GUIDE.md) (load1 >= 2.0 stop, >=10 balanced samples default, raw stdout/stderr kept, governor recorded; `powersave` noted as 2026-12-14 limit).
- Named workload contract: `facts_only_20000`, `join_none_20000`, `broad_match_20000`, `inc_rule_20000`, cold empty process (`phase-instrumentation/inputs/empty.metta`), countdown (named; no input file found/selected — must be frozen before measurement; no new sizes added).
- Smoke (not timed, input `phase-instrumentation/inputs/one_runnable_const.metta`, expected `3`): container H `/historical` sha `4f05d0d7...` exit 0; container W `MORK_BACKEND=wam /bench/bin/mork-metta` sha `4d67e7a8...` exit 0; container V `MORK_BACKEND=vm` same binary exit 0. Host plain eec065f sha `031ecfa3...` exit 0 for WAM and VM. Host historical-compatible sha `c2afad70...` could not execute on host (missing `libpython3.13.so.1.0`); container H smoke covers frozen historical binary.
- Unresolved: historical original build flags/CPU target not fully recorded; container binaries identified by sha256+image digest (not standalone host files); host historical-compatible binary hash differs from container historical binary (do not equate without provenance).
