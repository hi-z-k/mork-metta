# Independent audit of multiquery v2

Date: 2026-12-13. Scope: item 3 of `HANDOFF.md` — `run_v2.py`,
`run_probes_v2.py`, `README_v2.md`, `RESULTS_v2.md` and `artifacts-v2/`.
Read-only for measurements: no benchmark binaries were run, no heavy jobs were
started, and `baseline-run/`, `callgrind-3way/` and other workers' files were
not touched. Baseline and Callgrind were not modified.

## Verdict

- **Artifacts are usable.** Both complete sequences are internally consistent
  and pass a strict answer oracle that was re-derived independently of the
  runner.
- **Authoritative latest runs:** `run-20261210T045527Z` and
  `probes-20261210T045527Z` (the ids in `LATEST` and `LATEST_PROBES`). Their
  provenance matches the current harness files:
  - `run_v2.py` `8c645602ff8e776ddf9793c8d71b7bdab1b7dff518078074606fe37fd8a8c66e`
  - `run_probes_v2.py` `effe07b638ac764ebe4c30056d8010f987082583750e24a1992052c336890905`
- **Earlier complete runs:** `run-20261210T045146Z` and
  `probes-20261210T045146Z` are also valid, but were produced by earlier harness
  revisions (`929a9a9d…` and `be575954…`) that are not retained. The tables and
  percentages in `RESULTS_v2.md` are from this earlier sequence.
- **No harness code was changed.** No defect affecting these artifacts was
  found. Editing the harness now would invalidate the recorded hashes, so the
  provenance gap and two robustness limitations are recorded below instead.
- Real runs contain no timeout, non-UTF-8, signal or launch failure. Those paths
  were exercised by the bundled selftest and by independent bounded fake-process
  tests.

## Verification performed

### Independent artifact checker

A separate checker (not importing `run_v2`) re-derived the oracle from the
inputs and probe sources and checked all four run directories:

- timing expected output parsed from `inputs/batch.metta` and each
  `inputs/cold_NN.metta`; probe expected output derived from the probe programs;
- exact line equality including duplicate multiplicity and order, WAM `[…]`
  versus VM bare list;
- raw stdout/stderr existence, SHA-256, byte counts, strict UTF-8, empty stderr;
- exact `taskset -c 0 …` argv, 30 s cap, affinity, rc/signal/timeout/flags;
- input hashes, `wait4` CPU fields, CPU sum and percentage, peak RSS;
- every block sum/max/count and correctness flag; every summary median and
  derived value; failure lists; provenance oracle hash, input hashes, binary
  hashes against the host files, and image digest against Podman;
- that all raw files are referenced and there are no unreferenced raw files.

Result: **23,490 checks, 0 failures** across:

| Directory | samples | blocks | measured blocks | status |
|---|---:|---:|---:|---|
| `run-20261210T045146Z` | 231 | 42 | 36/36 correct | all `ok` |
| `run-20261210T045527Z` | 231 | 42 | 36/36 correct | all `ok` |
| `probes-20261210T045146Z` | 105 | 21 | 18/18 correct | all `ok` |
| `probes-20261210T045527Z` | 105 | 21 | 18/18 correct | all `ok` |

Oracle files are byte-identical between the two timing runs and between the two
probe runs. Timing inputs are byte-identical; their provenance paths differ only
because each run writes its own input directory.

Host binary hashes match provenance:

- historical: `4f05d0d7…`, 271,988,848 bytes;
- current/VM binary: `4d67e7a8…`, 280,430,256 bytes;
- image `localhost/mork-parity@sha256:794a6fce…` exists on the host with the
  recorded digest.

### Bundled selftest

```bash
python3 .scratch/wam-component-profiling/multiquery/run_v2.py \
  --selftest --out /tmp/opencode/selftest-audit
```

Result: **7/7 PASS**, 0.88 s. The two recorded container selftests
(`selftest-20261210T045147Z`, `selftest-20261210T045528Z`) are also 7/7 with
expected raw files.

### Additional bounded edge tests

Fake Python processes only, no benchmark binaries:

| Case | Observed |
|---|---|
| child ignores SIGTERM | escalated to SIGKILL; bounded 0.604 s; partial stdout kept; rusage present |
| child dies on SIGTERM | `killed_with=SIGTERM`; bounded 0.305 s; partial stdout kept |
| 2 MiB stdout then exit | 2,097,152 bytes captured, no pipe deadlock |
| child forks grandchild | process-group kill removed the grandchild |
| stderr invalid UTF-8 | `status=non_utf8`, replacements counted, rc 0 |
| cap 0.05 s | `timeout`, bounded |
| 1 MiB partial before timeout | full partial output retained |
| descendant holds stdout after parent exits | see limitation L1 |

Full matrix and probe suite were also driven end-to-end with fake role
binaries:

- healthy matrix: 66 samples, 6/6 measured blocks, exit 0;
- non-zero exit in one cold sample: 2 failures recorded, other 64 samples still
  collected, partial stdout kept, exit 2;
- missing current/VM binary (shared path): 44 `launch_error`, 22 `ok`, raw
  files empty, exit 2;
- timeout in one cold sample: 2 `timeout`, 64 `ok`, partial stdout kept,
  exit 2;
- probe suite: 30 samples, 3/3 measured blocks, exclusions preserved, oracle
  hash correct, exit 0; one wrong probe answer gives 2 `wrong_answer`, exit 2.

## Findings

### F1. `RESULTS_v2.md` pointed at the earlier run and old harness hashes

`RESULTS_v2.md` said the final run was `20261210T045146Z` and quoted harness
hashes `929a9a9d…` / `be575954…`. The current `LATEST` / `LATEST_PROBES` are
`20261210T045527Z`, whose provenance matches the current files `8c645602…` /
`effe07b6…`.

The numbers in the old tables are correct for the earlier run, but they are not
the latest artifacts. The earlier statement that current WAM is ~13.7 % slower
on the cold block does not replicate: the latest run gives ~9.1 % slower on
cold and ~10.5 % slower on batch. This is why the tables should not be quoted
as the current result without the run id. Fixed in a documentation note in
`RESULTS_v2.md`; the original tables are left intact and labelled as the
earlier run.

### F2. First-run harness source is not retained

The first sequence's `run_v2.py` / `run_probes_v2.py` hashes are recorded, but
the source text was replaced before the second run and `__pycache__` was
regenerated. The first-run outputs are oracle-correct and internally
consistent, but cannot be byte-reproduced from the current harness alone. Use
the latest sequence for quoting and the first sequence only as a replication.

### F3. Probe provenance does not fingerprint the imported core module

`run_probes_v2.py` records only its own SHA-256 in `provenance.json`, not the
imported `run_v2.py` that supplies `capture_process`, the oracle and provenance.
Thus a probe run cannot prove which capture implementation produced it from
provenance alone. The materialised `oracle.json` and per-sample expected hashes
still make scoring auditable, so this does not invalidate the current results.
A future harness revision should record imported local module hashes as well.

### L1. Descendant holding stdout can exceed the timeout cap

If the direct child exits while a descendant keeps stdout open, no process
timeout is armed. `capture_process` can then block while joining/closing the
pipe readers. Test with a 5 s cap: parent exited in 0.19 s, but the call
returned after 11.19 s, `output_drain_timeout` was set, and late descendant
output appeared in `stdout_text` while `status` remained `ok`.

No measured sample has `output_drain_timeout` or `reap_timeout` set, and the
benchmark binaries do not fork in these runs, so the recorded artifacts are
unaffected. Fixing this would change the harness hash; left documented.

### L2. Summary timestamps do not bracket the run

`summary.json` sets `created_at_utc` and `finished_at_utc` at the same moment,
after sampling. `elapsed_s` starts after setup (provenance/input writing and
binary hashing). Use the run id / `provenance.created_at_utc` for the start
time. This is metadata only.

## Latest timing numbers (2026-12-10T04:55:27Z run)

Medians over six measured iterations, excluding warmup. `cold` is the sum of
ten fresh processes; `batch` is one process with ten queries.

| Role | condition | wall (s) | CPU (s) | peak RSS (KB) |
|---|---|---:|---:|---:|
| historical_wam | batch | 0.3428 | 0.3364 | 21,504 |
| historical_wam | cold | 3.5093 | 3.4611 | 21,748 |
| current_wam | batch | 0.3787 | 0.3716 | 25,046 |
| current_wam | cold | 3.8274 | 3.7725 | 25,380 |
| vm | batch | 0.0096 | 0.0085 | 21,312 |
| vm | cold | 0.0946 | 0.0826 | 21,312 |

Descriptive only:

- startup estimate: 0.352 s historical, 0.383 s current, 0.0094 s VM;
- marginal per-query estimate is indistinguishable from zero/negative;
- current/historical: ×1.105 batch, ×1.091 cold;
- VM is roughly 36–40× faster than WAM on whole-process wall time for these
  tiny probes.

Matched probes (latest run), median per-probe wall time:

| Probe | historical | current | VM |
|---|---:|---:|---:|
| `01_superpose_dup` | 0.3480 | 0.3805 | 0.0093 |
| `04_superpose_order` | 0.3572 | 0.3786 | 0.0094 |
| `05_empty` | 0.3750 | 0.4315 | 0.0105 |
| `06_nested` | 0.3628 | 0.4133 | 0.0095 |
| `07_two_queries` | 0.3497 | 0.3914 | 0.0093 |

Probe block medians: historical 1.8056 s / 22,284 KB; current 2.0348 s /
26,086 KB; VM 0.0493 s / 22,284 KB.

## Commands used

```bash
# independent artifact verification
python3 /tmp/opencode/audit_v2.py

# bundled bounded selftest on the host
python3 .scratch/wam-component-profiling/multiquery/run_v2.py \
  --selftest --out /tmp/opencode/selftest-audit

# independent timeout/error/pipe/process-group edge tests
python3 /tmp/opencode/harness_edge_tests.py

# end-to-end fake-binary matrix and probe suites
python3 /tmp/opencode/matrix_e2e_tests.py
python3 /tmp/opencode/probes_e2e_tests.py

# provenance cross-checks
sha256sum .scratch/wam-component-profiling/multiquery/run_v2.py \
          .scratch/wam-component-profiling/multiquery/run_probes_v2.py
podman image inspect localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  --format '{{.Id}} {{.Digest}}'
```

The test scripts under `/tmp/opencode/` are audit scaffolding, not repository
files. The selftest output was written under `/tmp` so `artifacts-v2/` was not
modified.

## Usability of `artifacts-v2/`

Use `run-20261210T045527Z` and `probes-20261210T045527Z` for the current
harness. Keep the earlier sequence as a replication, not as the quoted latest
result. Treat all of it as exploratory: six measured blocks per cell, tiny
inputs, no randomized block design, no host-load threshold and no confidence
intervals. Whole-process wall time includes startup, parsing, evaluation and
teardown; it is not eval-only time.
