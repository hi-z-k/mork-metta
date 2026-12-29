# Replacement Collection Addendum (Experiment 63)

This addendum implements the PROTOCOL.md section 3.4.4 replacement policy without
changing any frozen input, primary result, analyzer, or existing runner file.

New files only:

- `replacement_plan.py` - deterministic planner.
- `replacement_runner.py` - exclusive replacement executor.
- `REPLACEMENTS.md` - this addendum.

Primary files are preserved. No original sample, `results.jsonl`, `results.json`,
`run_metadata.json`, manifest case, or binary is deleted or rewritten.

## 1. What the planner does

`replacement_plan.py` reads:

1. the frozen `manifest.json`;
2. a completed primary `results.jsonl` (and its sibling `run_metadata.json` /
   `results.json` when present).

It excludes warmups exactly like `analyze_results.py`, calls
`analyze_results.detect_interference` on the measured records, and maps every
flagged measured sample to its original 2-pair block:

```
original_block_id = (original_pair - 1) // 2
```

Rule details:

- A flag on either backend in a pair selects the whole 2-pair block; both pairs
  and both backends are repeated.
- Every affected block is included. Adjacent selected blocks are not merged.
- A flagged timeout/crash is included when `detect_interference` flags it. The
  detector's load-average criterion applies regardless of verdict.
- A case with exactly three pairs (the `*_diag120` cells) is repeated as a whole
  three-pair cell with its original schedule and is marked
  `replacement_kind = "whole_cell_repeat"` / `whole_cell_repeat = true`.
- A 2-pair replacement block reuses the manifest `order_schedule` at the original
  pair positions. The planner refuses to emit a 2-pair block unless it contains
  one `vm-first` and one `wam-first` pair.
- The plan contains no timestamp or random value, so the same inputs yield the
  same canonical JSON.

The plan pins and records:

- manifest path and SHA-256;
- primary `results.jsonl` path, SHA-256, record count, measured count, and excluded
  warmup count;
- aggregate run status evidence (`run_metadata.json` and/or sibling
  `results.json`);
- release binary container/host paths, pinned SHA-256, and observed on-disk
  SHA-256 when available;
- original manifest pins;
- affected blocks, flagged samples with detector reasons, replacement sample
  identities, original pair/block linkage, and block balance.

Replacement identities are explicit:

```
<case_id>::rb<block-id>::orig-p<original-pair>::<backend>   # 2-pair block
<case_id>::wc::orig-p<original-pair>::<backend>             # 3-pair diagnostic
<case_id>::warmup::<backend>                                # per-case warmup
```

Each measured replacement record also carries `replacement_pair`,
`original_pair`, `original_block_id`, `replacement_kind`, and the
`block_flagged_samples` that caused its block to be selected.

## 2. What the runner does

`replacement_runner.py` refuses to reuse an existing output directory. It creates
a new directory containing:

```
raw/                              # per-sample stdout/stderr, preserved even on failure
results.jsonl                     # append + flush + fsync after every sample
results.tsv                       # tabular mirror with replacement identities
results.json                      # aggregate final state and all samples
plan_progress.json                # completed/pending cases and blocks
replacement_plan.json             # exact plan snapshot used for the run
replacement_run_metadata.json     # pins, environment, threshold, timestamps
```

Execution rules:

- Reuses `runner.run_once` for process-group timeout handling, CPU affinity, raw
  file-backed output, and `wait4` accounting.
- Reuses `checker.check_sample` for `PASS`/`FAIL`/`TIMEOUT`/`CRASH` verdicts.
- Verifies manifest, primary results, plan, and binary hashes before execution.
- Verifies primary/auxiliary/warmup inputs through `runner.verify_case_inputs`.
- Runs exactly one warmup per backend per selected case (`pair = 0`,
  `is_warmup = true`); warmups are excluded from downstream estimates.
- Uses the case's original `cap_s`, `kill_grace_s`, and CPU affinity.
- Executes plan blocks in deterministic order with the original schedule.
- Checks host `/proc/loadavg` before each case warmup and before each block.
  The run is quiet only when the 1-minute value is strictly `< 2.0`.
- If preflight is not quiet, writes `status = "stopped_unquiet_preflight"`,
  records the load value and pending cases/blocks, preserves every completed
  sample, and exits with code `3`. It does not retry, spin, or skip the block.
- If interrupted, writes `status = "interrupted"` and preserves all completed
  samples and raw files.

## 3. Commands

Self-tests (synthetic fixtures only; no benchmark measurements):

```sh
cd /home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63
python3 replacement_plan.py --self-test
python3 replacement_runner.py --self-test
```

Generating a plan from the frozen primary run:

```sh
python3 replacement_plan.py \
  --manifest manifest.json \
  --primary-results runs/ticket66-primary-20261208T155500Z/results.jsonl \
  --output runs/replacement-plan-20261208.json

python3 replacement_runner.py \
  --plan runs/replacement-plan-20261208.json \
  --output runs/replacement-20261208T000000Z \
  --dry-run
```

Actual replacement execution (only when the machine is quiet and the same
`/bench` + `/repo` environment as the primary run is available):

```sh
python3 replacement_runner.py \
  --plan runs/replacement-plan-20261208.json \
  --output runs/replacement-20261208T000000Z \
  --cwd /repo
```

`--plan-sha256` can pin the plan file explicitly. `--quiet-threshold` overrides
the plan's preflight threshold for testing only.

## 4. Verification performed

The implementation was verified with synthetic fixtures only:

- `replacement_plan.py --self-test`: 16/16 passed. Covers flagged 2-pair block
  selection, flagged timeout inclusion, all affected pairs included, explicit
  identities, block balance, 3-pair whole-cell diagnostics, clean-case omission,
  deterministic plans, hash-pin accept/reject, planner rejection of a mismatched
  manifest pin, and no-overwrite plan output.
- `replacement_runner.py --self-test`: 16/16 passed. Covers quiet preflight,
  threshold equality rejection, exclusive output directory, balanced schedule,
  timeout preservation, raw partial output preservation, explicit identities,
  completed aggregate status, pinned hashes/environment, unquiet clean stop with
  unfinished plan preserved, unbalanced schedule rejection, and tampered input
  hash rejection.
- Planner smoke test against the frozen manifest and
  `runs/ticket66-primary-20261208T155500Z/results.jsonl` produced a deterministic
  plan summary: 78 selected cases, 345 blocks, 1390 measured replacement samples,
  156 per-case warmups. This smoke test wrote only to `/tmp` and ran no
  measurements.
- `replacement_runner.py --dry-run` accepted that plan, re-verified manifest,
  primary results, and binary hashes, and created no output directory.

No actual benchmark measurements were executed.

## 5. Limitations and non-goals

- `analyze_results.py` is unchanged and still does not consume replacement
  blocks. Replacement results are a separate artifact and require downstream
  analysis explicitly aware of `replacement_id` / `original_pair` linkage.
- The plan intentionally selects every affected block, so a noisy primary run
  can select most of the matrix. The smoke plan selected 78 cases and 345 blocks
  on the existing frozen data.
- Preflight detects only host-wide 1-minute load average. It cannot detect CPU
  steal, memory pressure, thermal throttling, or other interference after a block
  starts.
- A quiet preflight that later becomes noisy is recorded per sample by
  `runner.run_once` (`loadavg_1m_pre`) but does not automatically stop the current
  block; the next block boundary is the stop point.
- The runner preserves the manifest's command paths verbatim. Actual execution
  must use the same `/bench` and `/repo` environment as the primary run. The plan
  records both container and host binary paths so the runner can resolve whichever
  hash-matching binary exists.
- The 3-pair diagnostic whole-cell repeat has one balanced 2-pair block plus one
  unpaired pair, matching the original diagnostic design. It is not a balanced
  three-pair block and is not treated as confirmatory.
- The planner requires evidence that the primary run completed (`run_status =
  "completed"` in `run_metadata.json` or sibling `results.json`). A bare
  `results.jsonl` without that evidence is rejected.
- Plan output and runner output never overwrite existing paths. Neither script
  deletes data, retries a blocked run, or runs the analyzer.
