# Multi-answer benchmark harness, schema v2

`run_v2.py` is a versioned, separate replacement for the reviewed `run.py`.
The original `run.py`, `run_probes.py`, `probes/`, and `artifacts/` are left
untouched. The completed exploratory job is preserved under
`exploratory-20261210/`.

## What changed from the reviewed `run.py`

| Concern | `run.py` | `run_v2.py` |
|---|---|---|
| Timeout | `subprocess.run` raises; no record | `Popen` + `wait4`, SIGTERM then SIGKILL, partial output retained |
| Non-UTF-8 | `.decode()` crashes | strict decode check + replacement text + raw bytes retained |
| Non-zero exit / signal | only `correct=False` | structured `status`, `returncode`, `signal`, raw partial output |
| Launch failure | crashes the run | structured `launch_error` record |
| CPU / RSS | wall only | `ru_utime`, `ru_stime`, `ru_maxrss` from `os.wait4` |
| Provenance | partial | exact argv, cap, affinity, environment hash, binaries, inputs, cgroup |
| Oracle | strict but implicit | strict and materialised to `oracle.json` |
| Failure handling | aborts on first mismatch | keeps running; summary lists all failures |
| Repeats | overwrites `artifacts/` | unique `artifacts-v2/run-<UTC>/` |

## Cold versus batch semantics

- **cold**: each of the ten queries runs in a fresh process. The cold block is
  the *sum of ten processes*, so it includes ten startups and ten query costs.
- **batch**: all ten queries run in one process. The batch block is *one
  process*, so it includes one startup and ten query costs.

Therefore compare the **cold block sum** with the **batch block total**. A
single cold sample is not comparable to the batch total. `summary.json` also
reports a deliberately rough linear-model estimate:

```
estimated_per_process_startup_s = (cold_block - batch_block) / (10 - 1)
estimated_marginal_per_query_s  = (batch_block - startup) / 10
```

These estimates are descriptive, not confirmatory: they assume fixed startup
and equal per-query cost, and host load can make the marginal value negative.

## Strict duplicate/order oracle

The ten cases are:

```metta
!(collapse (superpose (i i+1 i+1 i+2)))   ; i = 0..9
```

`superpose` deliberately repeats `i+1`, so a backend that deduplicates or
reorders answers fails. Expected output, materialised in `oracle.json`:

- `historical_wam`, `current_wam`: `[(i i+1 i+1 i+2)]` (one line; batch: ten
  lines in query order)
- `vm`: `(i i+1 i+1 i+2)` (one line; batch: ten lines in query order)

`oracle_ok` requires `returncode == 0`, strict UTF-8, and exact line equality
(including multiplicity and order). No sorting, deduplication or whitespace
normalisation is applied.

## Structured sample record

`samples.jsonl` has one record per process. Important fields:

- `status`: `ok | wrong_answer | non_utf8 | nonzero_exit | timeout | launch_error`
- `timed_out`, `killed_with` (`SIGTERM`/`SIGKILL`), `reap_timeout`
- `returncode`, `signal`, `launch_error`
- `utf8_ok`, `stdout_replacements`, `stdout_bytes`, `stdout_sha256`
- `cpu_user_s`, `cpu_system_s`, `cpu_total_s`, `cpu_percent_of_wall`
- `peak_rss_kb`, `peak_rss_mib`
- `argv` (exact executed command, including `taskset -c 0` when applied),
  `argv_requested`, `timeout_cap_s`, `affinity`, `cwd`
- `input`, `input_sha256`, `expected_line_sha256`, `stdout_line_sha256`,
  `oracle_ok`
- `stdout_path`, `stderr_path` (raw bytes, including partial output)

Blocks (`blocks.jsonl`) sum wall/CPU per role/condition/iteration and take the
maximum peak RSS. `summary.json` contains medians excluding iteration 0
(warmup), status counts, and the failure list.

## Suites

- `run_v2.py` — **timing suite**: ten synthetic collapse-over-superpose cases,
  cold and batch, seven iterations (iteration 0 = warmup). This is the fixed
  replacement for `run.py`.
- `run_probes_v2.py` — **matched probe suite**: the five probe files that the
  reviewed `RESULTS.md` established as semantically equivalent across all three
  roles (`01_superpose_dup`, `04_superpose_order`, `05_empty`, `06_nested`,
  `07_two_queries`). Each probe is one fresh process (cold by construction).
  The four non-comparable probes (`02`, `03`, `02b`, `03b`) are recorded in the
  oracle as excluded and are not scored; their exploratory outputs remain under
  `exploratory-20261210/`.

Both use the same structured capture path, strict oracle and provenance.

## Outputs

Each invocation writes a unique directory:

```
artifacts-v2/
  LATEST                 # latest timing run id
  LATEST_PROBES          # latest matched-probe run id
  run-<UTC>/             # timing suite
  probes-<UTC>/          # matched probe suite
  selftest-<UTC>/        # bounded harness checks
    provenance.json      # image, binaries, inputs, env hash, cgroups, argv, caps
    oracle.json          # materialised strict oracle
    summary.json         # medians, derived costs, status counts, failures
    samples.jsonl        # one structured record per process
    blocks.jsonl         # one aggregate per role/condition/iteration
    inputs/              # exact batch and cold inputs (timing suite only)
    raw/                 # raw stdout/stderr bytes per sample
```

## Verify the harness (bounded, host)

```bash
python3 .scratch/wam-component-profiling/multiquery/run_v2.py --selftest
```

This runs fake processes only: OK output, wrong answer, timeout with partial
stdout, non-zero exit with partial stdout, invalid UTF-8, missing executable,
and signal death. It asserts the structured fields and finishes in under a
second. See `selftest.json` in the emitted directory.

## Run the matched probes (container, under the heavy lock)

The current binary needs the parity image's `libpython3.13`, so the matrix runs
inside `localhost/mork-parity`; the harness itself is mounted read-only and the
output directory is writable:
The `--cpuset-cpus` podman flag is unavailable in this rootless setup, so CPU
pinning is applied with `taskset -c 0` inside the container and recorded in
each sample's exact `argv`.

```bash
cd /path/to/mork-metta
herdr-heavy podman run --rm \
  -v "$PWD:/project:ro" \
  -v "$PWD/.scratch/wam-component-profiling/multiquery/artifacts-v2:/out:rw" \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  bash -lc 'python3 /project/.scratch/wam-component-profiling/multiquery/run_v2.py --selftest --out /out && \
            python3 /project/.scratch/wam-component-profiling/multiquery/run_v2.py \
              --root /project --out /out \
              --image localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
              --iterations 7 --timeout-cap 30 --affinity 0 && \
            python3 /project/.scratch/wam-component-profiling/multiquery/run_probes_v2.py \
              --root /project --out /out \
              --image localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
              --iterations 7 --timeout-cap 30 --affinity 0'
```

Exit codes: `0` all measured blocks correct; `2` at least one structured
failure (`timeout`, `wrong_answer`, `non_utf8`, `nonzero_exit`,
`launch_error`); `1` selftest failed.

## Scope

Only files under `.scratch/wam-component-profiling/multiquery/` are added or
changed. Baseline (`baseline-run/`) and Callgrind (`callgrind-3way/`, other
workers' artifacts) are not modified.
