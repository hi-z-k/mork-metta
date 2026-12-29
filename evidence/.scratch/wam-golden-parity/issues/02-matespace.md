# Investigate matespace correctness and scaling

Status: complete
Blocked by: None

Cases: failure `matespace_small`; timeouts `matespace`, `matespace2`, `matespacefast`. Preserve old ticket 46's 2026-11-26 acceptance as history, but the user requested work on the remaining cases. Compare ordered side effects, match snapshots and `collapse` behavior between backends using reduced inputs and the published WAM-Core. Record results before deciding whether the accepted evaluation-order difference should change. Profile larger inputs separately; do not assume all four have one root cause.

Acceptance: each case has an isolated reproduction and cause; any behavior change has a focused VM comparison and existing snapshot/cut parity coverage; no expected outputs or 10-second limit are weakened.


## Decision boundary (2026-12-04)

The reduced probes isolate two observable causes: `matespace_small` first diverges in match order after `expand` (same generated atoms, different MORK/VM enumeration order), and its later counts diverge as branch-local `add-atom` side effects interact with backtracking/snapshot evaluation. WAM also returns `()` for `add-atom` where VM returns `true`. Larger `matespace`/`matespace2` results diverge in counts and timeout behavior, while `matespacefast` returns the same 12,286 results but is slower on WAM (1.627 s vs 0.384 s).

No semantics change is authorized by the historical ticket 46 decision; its acceptance of the small-case difference is preserved. Any future correctness fix needs a maintainer decision on match ordering, branch-local side effects, and duplicate result multiplicity before changing semantics.

## Larger-case audit (2026-12-04)

The larger timeouts are isolated as output-volume/collection cost, with evaluation-order differences recorded separately from the timeout cause:

- `matespace`: WAM K=8 returned 162,945 rows in the recorded reduced probe; K=9 timed out at the unchanged 10-second cap. The golden asks for 1,063,919 rows at K=300. Its final `collapse (match ...)` materializes the result list. Runtime approaches the timeout while producing a much smaller result, so the golden timeout is explained by generation plus full-result materialization. Reduced counts differ from VM (for example K=3: 133 vs 154), consistent with the already documented depth-first side-effect visibility difference.
- `matespace2`: WAM K=40 returned 19,160 rows in 9.439 seconds; K=80 requests 1,297,533 rows. Its interleaved `expand`/`mate` loop has distinct work from `matespace`, and the final match also materializes every row. VM times out even on reduced K=1, so that VM behavior is recorded as a reference limitation, not treated as evidence of WAM parity.
- `matespacefast`: both backends return the same K=12 count (12,286), with WAM taking 1.627 seconds vs VM's 0.384 seconds. The binary rewrite requests 1,572,862 rows at golden K=19; its timeout follows exponential output growth combined with the measured WAM throughput gap.

Evidence and raw tables: [Ticket 02 audit](../diagnostics/ticket02-audit.md), [reduced scaling results](../diagnostics/matespace-scaling/outputs/results.tsv). No expected outputs or timeouts were changed. The accepted `matespace_small` difference remains historical. Any change to depth-first effects or result multiplicity still needs a separate semantics decision.
