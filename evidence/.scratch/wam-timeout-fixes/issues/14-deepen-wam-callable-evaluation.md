# Deepen WAM callable evaluation for known targets

Status: ready-for-agent

Recommendation: Worth exploring, supported by the callable ablation. [Holbenchmark](05-holbenchmark.md) owns the original fixture verdict.

## Evidence and hypothesis

The paired test replaces calls to the callable parameter with the equivalent direct addition in a disposable fixture while preserving arguments, recursion, data sizes and checks. Every reduced stage has the same passing assertions. The four differences include changed lowering, arithmetic handling and dispatch. They do not isolate a single instruction or measure a compiler implementation. [Raw data and command](../diagnostics/architecture-experiments/README.md)

The unmodified full workload took 26.297 s. The direct-call probe took 9.353 s and returned all four expected results. The full pair used a 35 s diagnostic cap. At the explicit 10 s cap, the rewritten fixture passed in 8.723 s once and timed out once. Measure the variance and aim for 8 s in the actual compiler prototype. Map peak RSS rose on both direct runs, while full fixture RSS fell from 469,200 to 379,140 KiB.

Hypothesis: proving a stable callable target in the lowerer avoids rebuilding and resolving the same call each recursive step. A general implementation should capture a meaningful fraction of the fixture-level savings. Remaining heap and recursion costs may still exceed 10 s.

## Work

1. Pin the application at `cc8207d` and Core at `82d2901`. Use the paired generic and direct call inputs in `diagnostics/architecture-experiments/run.py`. Compare dynamic call counts, arithmetic guards, heap allocation and phase times. Separate map, fold, repeated apply and polynomial cases.
2. Inspect `src/wam/lower.rs::body`, `b_arith`, and the existing numeric fast copy, plus `apply_p` in `src/wam/prelude.pl`. Prototype one form of callable target specialization behind the current evaluation seam. Select specialization only where target, arity and semantics are proven across calls and recursion. Keep dispatch and fallback policy local to the callable module.
3. Measure the actual compiler change on unchanged `examples/holbenchmark.metta`, rather than timing only the rewritten probe. Record code size, allocations, elapsed time and peak RSS. Map may allocate more while running faster. If runtime changes still miss 10 s, profile the remaining recursion and result construction separately.

## Acceptance

- Preserve generic and partial calls, known and runtime lambda calls, decimal and symbolic behavior, user definitions and redefinitions, evaluation order, errors and recursion.
- Verify the unchanged four-answer Holbenchmark golden in three serial runs under 10 s, then the full WAM golden harness at the original cap. Include paired wall and CPU times, RSS, exact binaries, and outputs.
- Do not credit this change with improving Hyperpose unless measured independently. Scheduler and prime arithmetic are separate work in [ticket 12](12-deepen-hyperpose-scheduling.md).
