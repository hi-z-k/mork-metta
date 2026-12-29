# Wire long-probe suite into the phase-instrumentation pipeline

Type: task
Status: ready-for-agent
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: 11
Related: [09 collect benchmark evidence](09-collect-benchmark-evidence.md), [long-probes README](../phase-instrumentation/long-probes/README.md)

## Problem

Long workloads exist as an **isolated package** under `phase-instrumentation/long-probes/` with their own runner (`run_long_probe_phase.py`) and **120s** timeout contract. The audited matrix runner (`scripts/run_phase_matrix.py`) still:

- Hardcodes four short probes under `phase-instrumentation/inputs/`
- Defaults `--timeout-cap 30`
- Does not discover `long-probes/manifest.json` or `oracle.json`

So component profiling work on ticket **09** cannot absorb long-probe results without ad hoc invocations, and the smoke that failed on ticket 11 is **off the main map path**.

## Exploration findings

- Long-probe collector reuses phase marker validation by importing `run_phase_matrix.py` as a module (good **leverage**).
- Duplication: backend binary resolution, provenance, warmup/iteration policy, report schema differ between runners.
- `inc_rule_20000` passed in smoke; `join_none_20000` / `broad_match_20000` blocked on ticket 11 — pipeline should still **reserve** slots and skip or `process_abort` classify (ticket 13) until fixed.

## Proposed direction

1. Add a **suite** concept: `short` (existing PROBES) vs `long` (manifest-driven cases).
2. Single entry command documented in `RESULTS.md` / ticket 09 that runs short + long with correct timeout caps.
3. Provenance records suite id, input SHA from `long-probes/manifest.json`, and oracle hash.
4. Do not merge oracle semantics: long-probes keep **independent expected answers** in `oracle.json`; short probes keep plain-run golden parity unless explicitly unified later.

## Acceptance criteria

- One documented command (or flag) runs long-probes after ticket 11 fix with `--timeout-cap 120` (or equivalent).
- Phase matrix or thin wrapper writes results under a predictable artifact root (e.g. `phase-instrumentation/long-probes/results/`).
- Ticket 09 evidence checklist references long cases where space + collapse matter.
- Blocked by 11 so CI/manual runs do not permanently fail on known stack overflow.

## Non-goals

- Changing probe definitions or oracle math.
- Container-only runs (host path used in smoke is valid if labeled in provenance).

## Comments

Unexplored integration gap from long-probes README inspection. Implementation after bulk load fix.
## Progress update — 2026-12-16

The long-probe collector and synthetic tests exist, and a real smoke run found 20,000-fact stack overflows. Complete pipeline integration and validation with the corrected MORK-WAM variant.

## Plan

This ticket connects the long probes to the phase runner after the stack fix is on the binary you time.

### Already done

- `long-probes/run_long_probe_phase.py` runs the three long inputs and checks `oracle.json`.
- `scripts/run_phase_matrix.py` still has four short probes and a 30-second cap.
- The first real smoke aborted on the two 20,000-fact WAM cases.

### Remaining work

1. Wait until ticket 11 is on the pinned MORK-WAM binary. Do not time the old binary.
2. Add a `--suite long` flag, or a one-line wrapper, that reads `long-probes/manifest.json`, uses timeout 120 seconds, and writes under `long-probes/results/<stamp>/`.
3. Record input sha256, oracle sha256, binary sha256, and suite name in provenance.
4. Keep long-probe answer rules. Do not replace them with the short probe's plain-run golden.
5. If a process aborts, ticket 13's class must appear in the report. A missing phase marker after an abort is not a second failure.
6. Run one smoke: VM and stack-fixed MORK-WAM, one iteration, three cases. Save the report. A full timing matrix stays in ticket 09.

### Done when

One command runs the long suite, the 20,000-fact cases exit 0 on the fixed binary, and the report path is linked from ticket 09.
