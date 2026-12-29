# Permutations timeout
Status: ready-for-agent
Baseline: K=7 takes 16.02 s for 35,280 results; K=8 expects 362,880 and times out. Simple direct templates already stream matches; collapse collects results.
Spec: profile conjunction generation and result collection in `src/wam/lower.rs`, `src/wam/prelude.pl` and WAM-Core as needed; implement a measured optimization preserving order, snapshot and early-stop semantics.
Acceptance: original golden passes within 10 s; reduced counts/order and effectful snapshot fallback tests pass; record timings and memory.

Next: use the existing K=6 and K=7 fixtures under `../../wam-golden-parity/diagnostics/permutations-reduced-helper/inputs/`; measure first-answer enumeration, full enumeration and collapse result construction independently in a disposable instrumented build. Keep snapshot and mutation semantics intact, capture elapsed time and peak RSS, and compare against an uninstrumented control before selecting an optimization. K=7 previously required about 16–17 s for all 35,280 results; current direct streaming avoids the intermediate `findall`, so do not attribute the delay to that removed step.

## Implementation pass

The scratch count prototype kept the original enumeration goal and stored a constant for each result when only the list length was used. Empty, duplicate and effectful count cases agreed with baseline. K=6 averaged 1.97 s baseline and 1.94 s combined prototype. The original golden still times out. See the [implementation report](../implementation-pass/REPORT.md).
