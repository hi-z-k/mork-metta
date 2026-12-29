# Scale timeout
Status: ready-for-agent
Baseline: 1M direct match completes in 41.488 s; 100k insertion alone takes 4.092 s. Deep-term stack crash is fixed.
Spec: profile insertion, conversion and result collection separately; optimize measured hot paths in WAM host hooks, space or Core while retaining exact results and deep-term safety.
Acceptance: scale golden passes within 10 s; 1M count and existing deep-result regressions pass; record elapsed time and peak RSS.

## Insertion profile (2026-12-04)

A disposable copy with its own Cargo target measured the 100,000 insert-only fixture twice in the parity container. Both runs passed: wall time was 6.422 s and 8.000 s; conversion inside `MorkHooks::add` took 0.150 s and 0.173 s; MORK insertion plus space lookup took 0.349 s and 0.399 s. Each run executed 100,000 adds. The remaining 5.923 s and 7.428 s includes WAM execution, host dispatch, heap conversion, startup and instrumentation; these measurements do not split that remainder. Timing varied and peak RSS was not captured.

Exact build and measurement commands, fixture, instrumentation details and raw output paths are recorded in [scale insertion profile](../../wam-golden-parity/diagnostics/scale-add-profile/REPORT-scale.md). Next profile WAM-Core host-call conversion and compiled recursive execution before choosing a fix. Result collection at 1M remains to be profiled separately. Ticket remains open until the original acceptance criteria pass.

## Next measurement and halt condition

With a CPU slot and identical checkpoint C binaries, separately time the existing 100k `load` and `all` fixtures twice in alternating order, verifying exit and exact output and capturing peak RSS. The elapsed difference includes final query and result construction, not only conversion; use instrumented Core boundary counters before attributing it. Stop before proposing changes if outputs differ, a run times out, memory metrics are unavailable, or variance prevents distinguishing phases; record the limitation instead of treating subtraction as a precise profile.

## Implementation pass

The scratch insertion patch reuses an existing space entry to avoid allocating its name. The 100k insert-only pairs moved in opposite directions with matching outputs. The million-atom golden still timed out. See the [implementation report](../implementation-pass/REPORT.md).
