# Multi-answer harness v2 — run results

Date: 2026-12-10 (UTC). Scope: **exploratory**, small-sample process-level
timing; not confirmatory.

- Runs: `20261210T045146Z` (first complete sequence, numbers below) and
  `20261210T045527Z` (regenerated with the current harness; `LATEST` /
  `LATEST_PROBES`)
- Container: `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`
- CPU pinning: `taskset -c 0` (rootless podman does not allow `--cpuset-cpus`)
- Timeout cap: 30 s per process
- Repetitions: 7 (iteration 0 = warmup; 6 measured)
- Execution: one `herdr-heavy` lock per sequence (selftest + timing + probes)
- Harness: first sequence `run_v2.py` (`929a9a9d…`) / `run_probes_v2.py`
  (`be575954…`); latest sequence and current tree `8c645602…` / `effe07b6…`

## Verification

| Check | Result |
|---|---|
| Bounded synthetic selftest (ok, wrong answer, timeout+partial, non-zero+partial, non-UTF-8, launch error, signal death) | 7/7 |
| Timing measured blocks | 36/36 correct |
| Timing samples | 231/231 `ok` |
| Matched probe measured blocks | 18/18 correct |
| Matched probe samples | 105/105 `ok` |
| Every sample has `wait4` user/system CPU + peak RSS | yes |
| Every sample has exact `taskset -c 0 …` argv and 30 s cap | yes |
| Every sample strict UTF-8 + strict oracle match | yes |

No timeouts, non-UTF-8 output, non-zero exits, signals or launch failures
occurred in the matched runs. The failure paths are exercised by the selftest
and are present in the record schema.

## Timing suite (10 collapse-over-superpose cases, with duplicates)

Numbers below are from the first sequence (`20261210T045146Z`); latest-sequence
values are in `AUDIT_v2.md`.

Medians over 6 measured iterations, excluding warmup. `cold` is the **sum of ten
fresh processes**; `batch` is **one process with ten queries**. Peak RSS is the
median of the per-block maximum.

| Role | condition | wall (s) | CPU (s) | peak RSS (KB) |
|---|---|---:|---:|---:|
| historical_wam | batch | 0.3522 | 0.3455 | 21,612 |
| historical_wam | cold | 3.5682 | 3.5103 | 21,612 |
| current_wam | batch | 0.3862 | 0.3810 | 22,934 |
| current_wam | cold | 4.0552 | 3.9887 | 24,340 |
| vm | batch | 0.0094 | 0.0085 | 21,612 |
| vm | cold | 0.0963 | 0.0832 | 21,612 |

Descriptive observations:

- Startup dominates these tiny cases. Cold/batch per-role ratios are about
  10x, as expected for ten processes versus one.
- The rough linear model gives startup ≈ 0.357 s (historical) and 0.408 s
  (current); the marginal per-query estimate is indistinguishable from zero
  within noise. Do not treat it as a precise eval-only cost.
- Current WAM is ~9.7% slower than historical WAM on the batch block and ~13.7%
  slower on the cold block in this run.
- VM is ~37–41x faster than WAM on wall time for these tiny probes, consistent
  with the earlier review; this is whole-process time, not eval-only.

## Matched probe suite

Numbers below are from the first sequence (`20261210T045146Z`); latest-sequence
values are in `AUDIT_v2.md`.

The five probe files that `RESULTS.md` established as equivalent across all
three roles. Each sample is one fresh process (cold by construction).

| Probe | historical WAM (s) | current WAM (s) | VM (s) |
|---|---:|---:|---:|
| `01_superpose_dup` | 0.3534 | 0.3905 | 0.0094 |
| `04_superpose_order` | 0.3530 | 0.3802 | 0.0092 |
| `05_empty` | 0.3604 | 0.4023 | 0.0104 |
| `06_nested` | 0.3506 | 0.3872 | 0.0093 |
| `07_two_queries` | 0.3530 | 0.3997 | 0.0094 |

Per-role block medians: historical 1.7961 s / 22,220 KB, current 1.9661 s /
25,140 KB, VM 0.0478 s / 22,220 KB.

Strict duplicate/order oracle passed for all 18 measured blocks, including
`[(1 2 2 3)]` and `[(z a z m a)]`.

Deliberately **excluded and not scored** (documented in the reviewed
`RESULTS.md` and preserved in `exploratory-20261210/`):

| Probe | Reason |
|---|---|
| `02_collapse_match` | current WAM drops the duplicate (`[(a b c)]`); VM drops and reorders (`(a c b)`) |
| `03_match_multi` | current WAM drops the duplicate; VM bare match returns only the first answer |
| `02b_collapse_match_nodup` | VM order differs |
| `03b_match_multi_nodup` | VM returns only the first answer |

These are recorded as excluded in `oracle.json`; they are not silently
normalised away.

## Artifacts

Under `.scratch/wam-component-profiling/multiquery/artifacts-v2/`:

- `run-20261210T045527Z/` — latest timing suite
  (`summary.json`, `provenance.json`, `oracle.json`, `samples.jsonl`,
  `blocks.jsonl`, `inputs/`, `raw/`); provenance matches the current harness
- `probes-20261210T045527Z/` — latest matched probe suite (same layout)
- `run-20261210T045146Z/`, `probes-20261210T045146Z/` — first complete
  sequence; the numbers in the tables above come from this sequence
- `selftest-20261210T045147Z/selftest.json`,
  `selftest-20261210T045528Z/selftest.json` — bounded harness checks, both 7/7
- `LATEST`, `LATEST_PROBES` — latest (second-sequence) run ids

See `AUDIT_v2.md` for the independent audit, the latest-run numbers and the
provenance caveats.

Preserved in `.scratch/wam-component-profiling/multiquery/exploratory-20261210/`:

- the in-flight ad-hoc job that was already running before this work started
  (`run_mq.py`, `mq_all.jsonl`, `hist_mq.json`) and its README.

## Audit note (2026-12-13)

An independent audit re-derived the strict oracle from the inputs and probe
programs and checked all four run directories: 23,490 checks, 0 failures. Both
sequences are complete (231/105 samples, 36/36 and 18/18 measured blocks) and
are usable. The latest sequence (`20261210T045527Z`) is the one reproducible
with the current harness hashes (`8c645602…` / `effe07b6…`); the first
sequence used earlier, unretained harness revisions and is retained as a
replication. In the latest sequence current WAM is ~10.5 % slower than
historical WAM on the batch block and ~9.1 % slower on the cold block; the
earlier ~9.7 % / ~13.7 % figures in the table above are specific to the first
sequence. See `AUDIT_v2.md` for full commands and caveats.

## Limitations

- Exploratory only: six measured blocks per role/condition, tiny inputs, no
  randomized block design, no host-load threshold, no bootstrap intervals.
- `herdr-heavy` serialises heavy jobs but does not control background host load.
- `taskset -c 0` pins one CPU; the container itself is not cpuset-limited.
- Whole-process wall time includes container-local process startup, load,
  parse/compile, evaluation and teardown. Phase costs are not isolated.
- Peak RSS is `ru_maxrss` from `wait4` (resident set, not virtual); it is a
  per-process maximum, not an average or a phase breakdown.
- Baseline (`baseline-run/`), Callgrind (`callgrind-3way/`) and other workers'
  files were not modified.
