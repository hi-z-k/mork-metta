# 18 — Integrate the Holbenchmark callable specialization
Status: ready-for-human
Approval: implementation authorized

## Implementation and verification

Implemented in the `active` checkout at app revision `cc8207d`. The change is uncommitted and includes guards for quoted recursive arguments, generated predicate names, arithmetic failure semantics and a lifetime limit of 256 generated specializations. Focused WAM tests passed, including the review regression cases.

The corrected candidate completed Holbenchmark in 7.809, 7.407 and 7.716 seconds, with matching output. The baseline timed out in all three 10-second runs and completed in 19.312 seconds with a 40-second limit. The golden comparison was 95 passes, one failure and seven timeouts versus 94 passes, one failure and eight timeouts on the baseline. Holbenchmark was the only changed verdict.

Evidence, source hashes and exact commands are in [the corrected verification report](../ticket18-verification-corrected/REPORT.md). The existing `matespace_small` failure and seven timeouts remain.

The ticket 17 candidate completed unchanged Holbenchmark in 7.061, 7.055 and 7.029 s. The completed comparison produced four matching answers. Review the [candidate patch](../callable-prototype/candidate.patch) against the [prototype results](../callable-prototype/REPORT.md).

Apply the reviewed changes to src/wam/lower.rs and src/wam/mod.rs on the MORK-integrated WAM branch. Limit direct dispatch to the proven arithmetic targets and arities covered by ticket 17. Verify that specialization remains valid across repeated install/eval calls. If subsequent definitions can invalidate an emitted predicate, preserve generic dispatch for that case.

Compare ordered answers, errors and effect order for recursion, unknown arity, quoted or escaping functions, arithmetic type errors, dynamic rule changes and cross-install redefinitions. Include a test for stale specialization after redefinition. Accept integration only after focused WAM tests and the full golden harness pass their existing gates, all previously passing examples still pass, and unchanged Holbenchmark gives four correct answers under 10 s in three measured candidate runs.

Use the [profile report](../diagnostics/full-profile/REPORT.md) and [raw measurements](../diagnostics/full-profile/matrix-run-1/results.tsv). Build baseline and candidate from the same integration revision in the parity container. Serialize trials under herdr-heavy. After warmup, alternate three baseline/candidate pairs and record raw outputs, exit codes, binary hashes, wall time and peak RSS. Count a timeout as fixed only when the unchanged golden example passes all three candidate runs under 10 s with matching answers and no new golden regressions.
