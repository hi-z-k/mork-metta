# 19 — Prototype direct writes of ordinary data atoms
Status: ready-for-human
Approval: implementation authorized

The corrected candidate is implemented in `active`. Independent checks matched 11 binding and mutation reproducers and found no golden verdict changes. The unchanged Scale example improved from a 36.596 s median to 13.578 s across three completed pairs, but still timed out in all three 10 s runs. See [verification](../ticket19-verification-corrected/REPORT.md) for source hashes, commands and raw measurements. Scale remains open.

Scale took 37.241 s for 1M writes and 2.952 s for the no-write control. The instrumented run entered rule_add_ one million times with zero rule hits. The dispatch cost estimate includes several predicates and measurement overhead.

In src/wam/lower.rs lower add-atom to a direct call to the existing MORK add hook only for a statically valid literal space reference and an atom whose evaluated head is provably ordinary data. Preserve argument evaluation, space validity checks that can still fail, immediate visibility, return value and error timing. Keep src/wam/prelude.pl's space_add_ path for unresolved spaces, variable heads and possible Rule atoms. Do not batch writes.

Compare insert/read/remove interleavings, duplicates, invalid references, and dynamic Rule atoms against baseline. Capture the 100k and 1M write/control pairs, dispatch counts and the unchanged scale example including all five queries. Stop if dispatch does not fall or the gain disappears on uninstrumented runs. Record an intermediate speedup separately if the original example still times out.

Use the [profile report](../diagnostics/full-profile/REPORT.md) and [raw measurements](../diagnostics/full-profile/matrix-run-1/results.tsv). Build baseline and candidate from the same integration revision in the parity container. Serialize trials under herdr-heavy. After warmup, alternate three baseline/candidate pairs and record raw outputs, exit codes, binary hashes, wall time and peak RSS. Count a timeout as fixed only when the unchanged golden example passes all three candidate runs under 10 s with matching answers and no new golden regressions.
