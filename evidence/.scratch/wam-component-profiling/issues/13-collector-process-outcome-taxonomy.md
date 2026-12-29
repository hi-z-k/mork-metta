# Classify process abort vs oracle failure in phase collectors

Type: task
Status: ready-for-agent
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: none
Related: long-probe smoke [report](/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/phase-instrumentation/long-probes/results/smoke-real-host-20261214T000633Z/report.md), [11 stack overflow](11-mork-wam-bulk-fact-stack-overflow.md)

## Problem

When MORK-WAM aborts (stack overflow, **exit -6**), the long-probe collector records:

- `kind: oracle_failure` (because `oracle_pass` requires `exit_code == 0`)
- `kind: missing_phase` (instrumented run never wrote a phase marker)
- `kind: plain_instrumented_mismatch` (stderr hashes differ because both runs aborted with slightly different thread ids in the message)

These are **misleading** for profiling gates: they look like answer or timer bugs, not **process crash**.

## Exploration findings

**Long-probe runner:** [`.scratch/wam-component-profiling/phase-instrumentation/long-probes/run_long_probe_phase.py`](/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/phase-instrumentation/long-probes/run_long_probe_phase.py)

- `validate_*` only inspects **stdout** + `exit_code` + `timed_out` (lines ~176–257).
- `aggregate_report` maps any failed validation to `oracle_failure` (lines ~723–736).
- stderr is stored and hashed for **plain/instrumented parity**, not for **outcome class**.
- Known abort stderr: `thread 'main' has overflowed its stack` + `fatal runtime error: stack overflow`.

**Phase matrix runner:** [`.scratch/wam-component-profiling/phase-instrumentation/scripts/run_phase_matrix.py`](/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/phase-instrumentation/scripts/run_phase_matrix.py)

- Uses `exit_code != 0` in parity/overhead paths similarly; no first-class `process_abort` kind.

**Tests:** `test_long_probe_phase.py` covers oracle and stderr parity with fakes; no case for `exit_code=-6` + stack message.

## Proposed interface (collector seam)

Add a small **outcome classifier** used before oracle validation:

| Class | Signals | Gate behavior |
|-------|---------|---------------|
| `ok` | exit 0, not timed out | run oracle + phase checks |
| `timeout` | runner killed child | fail; no oracle |
| `process_abort` | exit &lt; 0 or stderr matches stack overflow / SIGABRT patterns | fail fast; **do not** emit `plain_instrumented_mismatch` or `missing_phase` as separate kinds |
| `oracle_failure` | exit 0 but stdout semantics fail | current behavior |

Report `failure.kind` = `process_abort` with `exit_code`, `stderr_subclass` (e.g. `rust_stack_overflow`), optional `stderr_sha256`.

## Acceptance criteria

- Synthetic tests: fake binary exits -6 with stack stderr → single `process_abort`, zero `plain_instrumented_mismatch` for that pair.
- Smoke replay on saved artifacts: join_none/broad_match WAM failures classify as `process_abort`, not three kinds.
- Shared helper imported by long-probe runner **and** phase matrix (or duplicated minimally with one test file each).
- Documented in long-probes README under “Failure taxonomy”.

## Non-goals

- Fixing MORK-WAM crashes (ticket 11).
- Treating VM vs WAM answer shape differences as abort.

## Comments

Architecture review candidate: *Classify process abort in collectors* (Speculative → promoted after smoke). Implementation not started.

## Plan

This ticket labels crashes correctly. It does not fix the crash.

### Already done

- The long-probe runner stores stderr but classifies a non-zero exit as `oracle_failure`, then often adds `missing_phase` and `plain_instrumented_mismatch`.
- The 20,000-fact smoke stderr is `thread 'main' has overflowed its stack` with exit -6.

### Remaining work

1. Add one function used by `run_long_probe_phase.py` and `scripts/run_phase_matrix.py`. Input: exit code, timeout flag, stderr bytes. Output: `ok`, `timeout`, `process_abort`, or `run_finished`.
2. Treat exit below 0, or stderr containing `stack overflow` or `SIGABRT`, as `process_abort`. Do not also emit `oracle_failure`, `missing_phase`, or `plain_instrumented_mismatch` for that pair.
3. If the process finished (exit 0) and the answer is wrong, keep `oracle_failure`.
4. Tests: fake exit -6 with the stack message yields one `process_abort`. Replay the saved smoke stderr files for `join_none_20000` and `broad_match_20000` and expect the same class.
5. Add a short "Failure taxonomy" section to `long-probes/README.md`.

### Done when

The saved smoke report, if regenerated with the new collector, shows two WAM aborts and no false oracle mismatch for those cases.
