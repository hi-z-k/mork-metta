# Long workload probes (phase-instrumentation, artifact-only)

Isolated deterministic inputs + independent expected oracles for longer
phase-instrumentation workloads. No existing runner/source/artifacts were
edited. No benchmarks were run.

## Files

- `inputs/inc_rule_20000.metta` — one inc rule + 20,000 distinct queries.
- `inputs/join_none_20000.metta` — 20,000 unique left facts + join with no matching right key (empty answer).
- `inputs/broad_match_20000.metta` — 20,000 unique facts + broad match selecting 2,000 integer answers.
- `oracle.json` — machine-readable independent expected answers + comparison contract.
- `manifest.json` — input/expected hashes and counts.
- `generate_long_probes.py` — deterministic generator and bounded self-test.

## Determinism / oracle independence

- Inputs are generated from fixed formulas only (no randomness, no timestamps).
- Expected answers are computed independently by the generator (`generate_long_probes.py`), not learned from any binary/runtime output.
- `manifest.json` records input SHA-256/byte counts and SHA-256 of the canonical expected answer JSON.
- The self-test verifies committed input bytes and oracle/manifest contents match the generator.

## Cases

### 1) `inc_rule_20000` (ordered sequence)
- Input: `(= (inc $x) (+ $x 1))` then `!(inc 1)`..`!(inc 20000)` (20,000 distinct queries).
- Expected: 20,000 answers in query emission order: `2..20001`.
- Display: WAM emits one line per query as `[<int>]`; VM emits `<int>`.
- Semantic comparison: normalize per backend display, then require exact ordered/positional sequence equality, count==20000, exact multiset equality guard, and no duplicates. Order/position mismatch is a failure.

### 2) `join_none_20000` (empty collapse multiset)
- Input: 20,000 unique facts `(jn 1)`..`(jn 20000)`, one `(jrnone nomatch)`, query `!(collapse (match &self (jn $x) (match &self (jrnone $x) $x)))`.
- Expected: empty answer (`()` / `[()]`), count 0.
- Display: WAM `[()]`, VM `()`.
- Semantic comparison: exact multiset equality (empty), count==0, no duplicates. A non-empty or duplicate result is a failure.

### 3) `broad_match_20000` (broad collapse multiset, 2,000 integer answers)
- Input: 20,000 unique facts `(bm i i%10)` for i=1..20000, query `!(collapse (match &self (bm $i 0) $i))`.
- Expected: 2,000 integer answers `10,20,...,20000` (independently computed by formula `i%10==0`).
- Display: WAM `[(...)]`, VM `(...)`, space-separated integer tokens.
- Semantic comparison: order-insensitive semantic pass; exact multiset equality required + count==2000 + no duplicates. Canonical expected is sorted ascending integers; output token order may differ across backends and order_match is informational only (not required for semantic pass when multiset/count/no-dup pass). Duplicates are failures.

## Assumptions

- These are whole-process MeTTa inputs; they are not phase-isolated measurements.
- Backend display differs (WAM bracketed/value forms vs VM forms); comparison normalizes as specified above.
- No output-order guarantee is claimed for collapse match results; broad_match semantic equality is multiset+count+no-dup.
- Inc-rule output order is defined by query emission order and is required to match.
- No duplicate facts/queries/expected answers; actual duplicates are failures.
- Timeout cap: **120 seconds** per process invocation.

## Existing phase runner (inspected, not modified)

Inspected: `.scratch/wam-component-profiling/phase-instrumentation/scripts/run_phase_matrix.py`.

Actual current source behavior (not old description):
- Hardcoded `PROBES` list (4 probes) and `inputs_dir = <root>/.scratch/wam-component-profiling/phase-instrumentation/inputs`; it does not auto-discover `long-probes/`.
- Supports `--warmups` (default 1, smoke caps to 1) and `--iterations` (default 6, smoke caps to 1); runs warmups then measured iterations.
- Default timeout cap `--timeout-cap 30.0` (CLI arg). This long-probe package documents **120s** as the timeout cap for these workloads; a future run must pass `--timeout-cap 120` (or equivalent) when using these inputs.
- Captures per-process samples via `wait4`/monotonic wall; records phase JSON from instrumented runs (`MORK_PHASE_PROFILE=1` sidecar) and validates phase schema/sum<=wall.
- Gating/acceptance (`compute_overhead_acceptance`): pass requires median overhead of matched valid iterations per probe/backend <= threshold (default 10%), no invalid phase records, no parity/oracle failures, and at least one valid pair overall. Warmups excluded.
- "Oracle" in this runner means golden stdout from a plain run per probe/backend plus stdout/stderr-nonphase parity and exit/timeout checks; it is not the independent expected-answer oracle in this directory (this directory provides the independent oracle).

## Failure taxonomy

`run_long_probe_phase.py` classifies process outcome before oracle/phase validation (shared helper: `scripts/process_outcome.py`).

| Kind | Signals | Collector behavior |
|---|---|---|
| `ok` | exit 0, not timed out | run oracle + phase checks; wrong answer becomes `oracle_failure` |
| `timeout` | runner killed process / timed out | report `timeout`; no oracle/phase/mismatch secondary failures |
| `process_abort` | negative exit (signal) or stderr matches stack overflow / SIGABRT / panic abort patterns | report `process_abort` with exit code + stderr subclass/hash; do not emit `oracle_failure`, `missing_phase`, or `plain_instrumented_mismatch` for that pair |
| `command_failure` | non-zero exit without abort signature | report `command_failure`; no oracle/phase/mismatch secondary failures |

For a plain+instrumented pair where both sides share the same non-ok outcome, the report emits one pair-level failure (not per-mode duplicates). Independent diagnostics (exit codes, stderr subclass, stderr hash) are preserved in the failure record and sample artifacts.

## Bounded self-test

Run from repo root:

```sh
python3 .scratch/wam-component-profiling/phase-instrumentation/long-probes/generate_long_probes.py --self-test
```

The test verifies generator invariants and that committed `inputs/*`, `oracle.json`, and `manifest.json` match the deterministic generator output and recorded hashes. It does not run binaries and does not benchmark.
