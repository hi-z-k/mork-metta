# Phase instrumentation artifact (pinned eec065f)

Artifact-only instrumentation for backend-native WAM/VM phase timing on pinned
`eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`. No main-checkout source is modified.

## Layout

- `src-eec065f/` - clean source extracted from pinned rev (unmodified)
- `src-eec065f-plain/` - plain build copy (unmodified)
- `src-eec065f-instrumented/` - instrumented copy (phase_profile feature)
- `patches/` - patch(es) against pinned source
- `scripts/` - build + smoke runner scripts
- `inputs/` - tiny deterministic probes
- `manifests/` - probe list / pinned revision / hashes
- `results/` - run outputs (raw logs, samples, phases, reports)

## Safety / scope

- Preserves WAM double-parse and VM load/slow-form order.
- Adds disjoint backend-native timers only (feature `phase_profile`).
- Emits phase JSON on stderr/sidecar only when `MORK_PHASE_PROFILE=1`.
- No timed build claims; plain binary is the timing control.
- Bounded smoke before any larger matrix.
