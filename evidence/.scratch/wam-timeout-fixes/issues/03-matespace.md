# Matespace timeouts
Status: ready-for-agent
Cases: matespace, matespace2, matespacefast. Prior reduced probes show large result growth, effect-order differences and a WAM throughput gap.
Spec: separately profile rewrite generation and final collection for each case; implement a shared safe optimization where evidence supports it in the relevant WAM/space files. Preserve current ordering, multiplicity and side effects.
Acceptance: all three original goldens pass within 10 s and reduced ordered snapshots and side-effect regressions pass. Record each case independently.

First disposable phase probes: `matespacefast` generation alone took 19.7 s at K=16; full collection exceeded 20 s. K=14 generation took 5.70 s and full collection 7.30 s. These single runs include container startup and may have CPU contention; peak RSS was unavailable. Generation itself must improve for the K=19 golden. Fixtures and raw results: `../../wam-golden-parity/diagnostics/matespace-phase/`.

## matespace2 phase comparison (2026-12-05)

In the prebuilt `localhost/mork-parity:local` release binary, reduced K=20 took 1.671 s with the final `match` replaced by `done` (40 rewrite answers) and 1.750 s with final `match` and `collapse` (4,780 answers). Both exit 0; timings include separate Podman startup, are single runs and lack RSS. Fixtures and outputs: `../matespace2-phase/`. This suggests the rewrite dominates at this size; it does not precisely isolate final collection, because the substituted result changes the number of final answers.

Command for each fixture: `podman run --rm -v <absolute-matespace2-phase>:/probe:ro -v mork-golden-target:/target:ro -w /probe localhost/mork-parity:local timeout 12 /target/release/mork-metta --wam <generate|collect>.metta`. Generate fixtures from `../../wam-golden-parity/diagnostics/matespace-scaling/inputs/matespace2_K8.metta` by changing the final K to 20; for generation replace the final `(match &self (num $1) (num $1))` with `done`.

Next: repeat isolated timings and instrument rewrite rule calls, host matching, conversion, mutations and final collection in a disposable checkout for K=20 and K=40, with peak RSS. Select an optimization only after identifying the dominant phase; verify current WAM counts, order, branch-local effects, snapshot and cut behavior. VM's K=1 timeout and prior WAM/VM count differences make VM alone insufficient as the reference.

## Implementation pass

The count prototype passed the scratch write-during-evaluation comparison. All three original Matespace cases still timed out, consistent with the reduced generation-only evidence. See the [implementation report](../implementation-pass/REPORT.md).
