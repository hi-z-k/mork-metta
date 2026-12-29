# 67 — Report correctness, performance and component strengths in Markdown

Status: superseded

Remaining work moved to [Report results and rank WAM optimizations](../../wam-component-profiling/issues/10-report-and-rank-optimizations.md). Existing artifacts remain evidence from the original comparison.
Type: task
Blocked by: 66

Write results under .scratch/wam-core/benchmark-63/. Deliver RESULTS.md with the workload/size matrix, COMPONENTS.md with the complete inventory and attribution, and REPRODUCE.md with exact commands, hashes, raw data locations and analysis steps. Link the frozen PROTOCOL.md. Include failures, timeouts, missing measurements and independent verification.

Report sample counts, medians, dispersion and paired VM/WAM ratios with 95% uncertainty intervals (resample independent paired blocks and disclose method and small-sample limits). For each workload, identify a meaningful advantage only if its interval clears the predeclared practical threshold and results are correct. Otherwise report inconclusive, equivalent within the margin when supported, or incomparable. Treat the many component comparisons as exploratory. Include scaling curves or tables, resource trade-offs, profiler overhead and threats to validity.

For each component state which backend excels, under what inputs, with what uncertainty, and what fraction of application time that component consumes. Include counterexamples and boundary costs. Label any possible reuse as a hypothesis. The deliverable ends at the user's review of the Markdown results. The LaTeX paper follows later using the user's template. Hybrid-core implementation is a separate project.
