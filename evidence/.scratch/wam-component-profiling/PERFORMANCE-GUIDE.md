# MORK-WAM performance guide

Goal: beat the VM on agreed workloads while preserving MeTTa answers, effects and completion rates. These are proposed experiments. No speedup is established.

## Choose the workload first

| Order | Ticket | First decision |
|---|---|---|
| 1 | [16 · Reduce cold startup in the embedded Core](issues/16-embedded-startup.md) | Can embedded startup avoid top-level compilation without moving it into the first query? |
| 2 | [17 · Install eligible ground facts directly in MORK space](issues/17-ground-fact-install.md) | Can ground data bypass executable goals after the stack fix is verified? |
| 3 | [18 · Avoid compiling a fresh wrapper for every query](issues/18-query-install.md) | Does the cost come from parsing the generated call, installing wrappers or copying definitions? |
| 4 | [19 · Reduce copying when returning MORK matches](issues/19-match-transfer.md) | Does match transfer matter when the space is already loaded? |
| 5 | [20 · Reduce work per recursive numeric step](issues/20-numeric-loop.md) | Is the repeated work in lowering or Core execution? |

Start with 16 for cold command-line use. For sustained compute, start with 20 for recursion or 18 for batches of small calls. For space-heavy workloads, use 17 before 19 to separate loading from matching. These ranks reflect evidence and implementation risk. They are not measured savings.

## Source and ownership

Use the [pinned application](phase-instrumentation/src-eec065f-plain/src/) at eec065f and WAM-Core 82d2901. Resolve Core paths from that revision in its own repository. Preserve the pinned copies and Cargo caches. Put any future variants in isolated sources. Record exact revisions and hashes for both trees. The benchmark integration has MorkHooks and $sp_hadd. The current feat/wam-core checkout and historical SpaceStore-WAM use a different store. Their results cannot isolate the cost of Core.

The [stack ticket](issues/11-mork-wam-bulk-fact-stack-overflow.md) remains a prerequisite for large fact comparisons on MORK-WAM. Its current-branch tests do not validate eec065f. Keep the original 20k failures, exercise multiple successful alternatives across batches, and test a single oversized group. Use [13](issues/13-collector-process-outcome-taxonomy.md) for abort classification and [15](issues/15-wire-long-probes-into-phase-pipeline.md) for comparable phase collection. Treat [14](issues/14-wam-bulk-load-vm-parity-spacehooks.md) as a decision about which store path to use. Ticket 17 covers only the already integrated MORK path.

## Comparison rules

1. Freeze the workload mix, weights, margins, caps and exclusion rules under [07](issues/07-benchmark-baselines.md) before measuring. Report cold process, first answer, and warm full consumption separately. Never remove failed cases from the score silently.
2. Use [ADR 0001](../../docs/adr/0001-oracle-test-verdict-first.md) and both golden baselines. Check the exact output of every timed process. For order-insensitive cases compare counts and multisets, preserving duplicates. Verify mutations, errors and side effects. Never compare first-only VM output to all WAM answers.
3. Compare unchanged VM, unchanged MORK-WAM and one candidate change from matched release builds. A shared-store change requires a rebuilt VM control too. Use herdr-heavy, the same CPU and governor, record load and stop starting blocks at one-minute load ≥2.0. Preserve failed and noisy records. Follow [09](issues/09-collect-benchmark-evidence.md) for replacement and pairing rules.
4. Use Criterion.rs for warm operations with setup outside timing and fresh equivalent state. Use uninstrumented wall time for end-to-end decisions. Record CPU, peak RSS, failures and sample order. Use Callgrind for attribution only. Inspect [phase validation](RESULTS.md) before trusting a timer. Report uncovered time. Different phase names and scopes need separate interpretation.
5. Proposed default if 07 has no stricter rule: use at least ten balanced pairs per case, resample whole order-balanced blocks for a 95% interval, and disclose the sample size and all exclusions. Record baseline WAM time divided by candidate time separately from VM time divided by candidate time. A ratio above one favors the candidate.
6. Proposed adoption rule: require the lower interval bound above 1.05 versus baseline WAM on the target workload, no new failures or golden regressions, and investigate any control slowdown above 5%. Call a VM win only when the lower bound for VM/candidate also exceeds 1.05 on the declared workload. A suite claim requires its predeclared weighted geometric mean and interval, full coverage and per-family results. Otherwise report inconclusive or workload-specific results. Freeze these proposals before use.

## Evidence to return

For each ticket attach commands, inputs, binaries, raw measurements, correctness verdicts, phase or instruction evidence, counterexamples, memory cost and rollback conditions. Send the measured ranking to [10](issues/10-report-and-rank-optimizations.md). The [existing results](RESULTS.md) are exploratory. The earlier VM and MORK-WAM host timer comparison covered tiny programs, with about 87–91% of VM wall time unattributed. Do not infer a VM speedup from a phase delta.
