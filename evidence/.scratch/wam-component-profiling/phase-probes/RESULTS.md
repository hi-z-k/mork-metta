# Phase probe: initialization vs repeated-query cost (tickets 08/09)

Status: **bounded exploratory measurement** (6 measured blocks per role/condition, 1 warmup). Whole-process native timing only.

## Question

Measure, as comparably as possible across the frozen historical WAM, current WAM, and VM binaries, the cost of an initialized process answering one query versus one process answering N distinct repeated queries. Guard against memoization and confirm correctness with distinct expected answers.

## Design

- Roles/binaries (pinned, sha256-verified at run start):
  - `historical_wam`: `/project/.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary --wam` (sha256 `4f05d0d7eb260c08445ace3401fd2b0ee99fdcd18a8c2d3d99f704ee98906b5f`, 271,988,848 bytes, app `f1207fc` + Scryer `47f2c4e7`).
  - `current_wam`: `/project/.scratch/wam-core/benchmark-63/bin/mork-metta --wam` (sha256 `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177`, 280,430,256 bytes, app `eec065f`).
  - `vm`: `/project/.scratch/wam-core/benchmark-63/bin/mork-metta` (same binary as current WAM).
- Query set: 10 distinct queries `!(+ i 0)` for i=1..10. Each has a distinct expected answer (`i`), so simple memoization keyed by the exact expression/answer cannot collapse the intended work; each answer is checked. Distinct inputs do not rule out all semantic caching or optimization.
- Conditions:
  - `cold_single`: 10 fresh processes, each runs one file containing one distinct query. Block sum = 10 process costs (10 startups + 10 one-query evaluations + 10 teardowns).
  - `batch_n` (N=10): 1 fresh process runs one file containing all 10 distinct queries in order. Block = 1 startup + 10 query evaluations + 1 teardown.
- Oracle: exact UTF-8 stdout, rc==0. WAM expects `[i]` per line; VM expects `i` per line. Batch expects 10 lines in query order.
- Schedule: 7 iterations total (iteration 0 warmup, 6 measured). Roles rotated by iteration (`ROLES[k:] + ROLES[:k]`). Each measured block is one role/condition/iteration.
- Runtime: parity container `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`, `taskset -c 0` inside container, `--timeout-cap 30`, `--affinity 0` recorded. Serialized via `herdr-heavy`.
- Capture: `os.wait4` rusage (user/sys CPU, max RSS, faults, ctx switches) + monotonic wall time; raw stdout/stderr bytes saved per sample; structured status/oracle fields in `samples.jsonl`.

## What this can and cannot support

**Supports (direct):**
- Whole-process wall/CPU/RSS for "one process, one distinct query" and "one process, N distinct queries" on the same pinned binaries.
- Correctness that every distinct query produced its distinct expected answer in both conditions.
- A descriptive algebraic residual under a linear model (reported below as *not a measured phase*).

**Does not support:**
- A measured initialization phase or a measured per-query phase. The binaries are frozen and not comparably instrumented; whole-process time includes process startup, file read/parse/load, evaluation, output formatting, and teardown.
- Attributing historical-vs-current difference to WAM-Core alone (different app revisions/storage/features; historical build flags not fully recorded).
- VM wall-time comparison from the primary run below for VM absolute wall (see limitation: VM wall inflation in rusage-fixed run; CPU is consistent).

## Primary run (rusage-fixed harness)

Artifact: `.scratch/wam-component-profiling/phase-probes/artifacts/run-20261213T140536Z/` (`summary.json`, `samples.jsonl`, `blocks.jsonl`, `provenance.json`, `oracle.json`, `REPORT.md`, `raw/`, `inputs/`).

- 231 samples total (33 warmup + 198 measured), 198/198 measured `ok`, 36/36 measured blocks all-ok, 0 failures.
- Load avg at end: 1m 0.96, 5m 0.86, 15m 0.98.

Medians below are sample medians: block columns are medians over the 6 measured blocks; per-process columns are medians over measured per-sample values (60 cold samples or 6 batch samples per role).

| Role | Condition | Block median wall s | Wall min..max s | Block median CPU s | Per-process median wall s | Per-process median CPU s | Max RSS median KB | ok/blocks |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| historical_wam | cold_single (10 proc) | 3.9654 | 3.9322..4.1021 | 3.3213 | 0.3913 | 0.3267 | 24,184 | 6/6 |
| historical_wam | batch_n (1 proc, 10 q) | 0.3845 | 0.3805..0.3926 | 0.3205 | 0.3845 | 0.3205 | 23,990 | 6/6 |
| current_wam | cold_single (10 proc) | 4.2555 | 4.1929..4.2992 | 3.6033 | 0.4200 | 0.3557 | 27,866 | 6/6 |
| current_wam | batch_n (1 proc, 10 q) | 0.4304 | 0.4106..0.4475 | 0.3597 | 0.4304 | 0.3597 | 27,014 | 6/6 |
| vm | cold_single (10 proc) | 0.7024 | 0.5906..0.7087 | 0.0903 | 0.0702 | 0.0089 | 20,440 | 6/6 |
| vm | batch_n (1 proc, 10 q) | 0.0701 | 0.0102..0.0709 | 0.0088 | 0.0701 | 0.0088 | 20,440 | 6/6 |

**VM wall inflation note:** 5/6 measured VM batch samples have wall ~0.070s but CPU ~0.0088s; 1/6 is 0.0102s wall (CPU 0.0092s). The same inflation also affects 58/60 measured VM cold samples (wall ~0.059-0.075s vs ~0.012-0.013s for the 2 non-inflated samples; CPU remains ~0.008-0.014s). The CPU is consistent across VM samples and matches the corroborating run. This indicates wall inflation from host/container scheduling in this run, not extra query work. Use VM CPU for cost interpretation; use the corroborating run below for VM wall.

## Corroborating run (valid wall, rusage-capture bug)

Artifact: `.scratch/wam-component-profiling/phase-probes/artifacts/run-20261213T140114Z/`.

Same design/inputs/image/affinity. Harness bug: used `proc.poll()` which reaped children before `os.wait4`, so CPU/RSS rusage fields are missing (null/0). Wall times and oracle checks are valid. 198/198 measured ok.

Intermediate run `run-20261213T140039Z/` (same harness bug) has valid oracle/wall but missing rusage (66/66 samples oracle-ok, CPU/rusage null); it is preserved as evidence but not summarized as a primary/corroborating table.

| Role | Condition | Block median wall s | Wall min..max s | ok/blocks |
|---|---|---:|---:|---:|
| historical_wam | cold_single (10 proc) | 3.2208 | 3.1950..3.4854 | 6/6 |
| historical_wam | batch_n (1 proc, 10 q) | 0.3187 | 0.3091..0.3386 | 6/6 |
| current_wam | cold_single (10 proc) | 3.5677 | 3.4877..3.7518 | 6/6 |
| current_wam | batch_n (1 proc, 10 q) | 0.3637 | 0.3441..0.4059 | 6/6 |
| vm | cold_single (10 proc) | 0.0886 | 0.0873..0.1093 | 6/6 |
| vm | batch_n (1 proc, 10 q) | 0.0088 | 0.0087..0.0129 | 6/6 |

This corroborates VM batch wall ~0.0088s / cold-sum ~0.0886s (≈0.0089s per process), consistent with VM CPU from the primary run.

## Descriptive linear residual (NOT a measured phase)

Linear model (descriptive only): `cold_sum = N*(overhead + marginal)` and `batch = overhead + N*marginal`, so `overhead = (cold_sum - batch)/(N-1)` and `marginal = (batch-overhead)/N`. This is an algebraic residual over whole-process measurements; it is **not** a measured initialization phase and **not** a measured per-query phase. It folds startup, parse/load, evaluation, output, and teardown into two parameters.

Primary run (rusage-fixed; medians are sample medians over 6 measured-block pairs):

| Role | Overhead residual median s | min..max s | Marginal/query residual median s | min..max s | pairs |
|---|---:|---:|---:|---:|---:|
| historical_wam | 0.3978 | 0.3941..0.4130 | -0.001516 | -0.002834..-0.000150 | 6 |
| current_wam | 0.4248 | 0.4203..0.4319 | 0.000370 | -0.002025..0.002675 | 6 |
| vm | 0.0703 | 0.0577..0.0769 | -0.000024 | -0.006666..0.001316 | 6 |

Corroborating run (valid VM wall, no rusage; medians are sample medians over 6 measured-block pairs):

| Role | Overhead residual median s | min..max s | Marginal/query residual median s | min..max s | pairs |
|---|---:|---:|---:|---:|---:|
| historical_wam | 0.3224 | 0.3179..0.3512 | -0.000733 | -0.002653..0.002069 | 6 |
| current_wam | 0.3558 | 0.3464..0.3718 | 0.000989 | -0.000732..0.003412 | 6 |
| vm | 0.0088 | 0.0087..0.0107 | 0.000005 | -0.000142..0.000216 | 6 |

The marginal-per-query residual is near zero (and sometimes negative) for all roles because these `(+ i 0)` queries are tiny relative to whole-process noise; this confirms the measurement cannot isolate per-query evaluation cost from these totals. The overhead residual is stable and roughly matches per-process whole cost, which is consistent with startup/teardown dominating these tiny queries — but that remains an algebraic interpretation, not a measured phase boundary.

## Findings (bounded)

1. **Correctness:** 198/198 measured samples in the primary run matched the exact distinct-answer oracle (and 198/198 in the corroborating run). No wrong answers, timeouts, nonzero exits, or UTF-8 errors.
2. **Whole-process one-query cost is dominated by process/init/teardown, not repeated query work, for these tiny queries.** A 1-process/10-distinct-query batch has nearly the same whole-process wall/CPU as a 1-process/1-query process (batch median 0.385s vs per-process cold median 0.391s historical; 0.430s vs 0.420s current; 0.0088s CPU both VM). The 10-process cold sum is ~10x the batch sum.
3. **The algebraic residual is not a phase measurement.** The near-zero/negative marginal residual shows the linear model cannot recover a meaningful per-query phase from this workload and measurement granularity; it should be treated only as a sanity check.
4. **Cross-role whole-process scale (descriptive):** for this tiny distinct-query workload, historical and current WAM whole-process costs are in the same sub-half-second band per process (historical ~0.32-0.40s, current ~0.36-0.43s depending on run), while VM is ~0.009s CPU / ~0.009s wall per process (corroborated). This is whole-process cost, not evaluation-only.
5. **No memoization elision observed in the observable outputs.** Distinct expressions/answers were required and all were produced in order; however, distinct inputs do not rule out all semantic caching or optimization inside the evaluated process.

## Limitations

- Direct comparable in-process phase instrumentation is not possible across frozen historical/current binaries; no phase timers were added. The user-requested "initialization vs repeated query cost" is therefore answered with controlled whole-process measurements plus explicit residual caveats, not measured phases.
- VM wall in the primary rusage-fixed run is inflated by host/container scheduling (CPU unaffected), affecting 58/60 measured VM cold samples and 5/6 measured VM batch samples. Report VM wall from the corroborating run; report CPU from primary.
- Small sample (6 measured blocks), single CPU affinity (`taskset -c 0`), no randomized cross-role interleaving beyond rotation, no host-load threshold gate. Not confirmatory.
- Workload is tiny integer addition (`(+ i 0)`); results characterize this probe, not general query costs.
- Historical/current binaries differ in revisions, storage, and features; differences are whole-integration differences.
- The first smoke/attempt run (`run-20261213T135948Z`) failed because the harness passed input on stdin instead of a file arg; fixed. The intermediate run (`run-20261213T140039Z`) had valid oracle/wall but missing rusage due to `proc.poll()` reaping (66/66 oracle-ok, rusage null); the following run (`run-20261213T140114Z`) had the same capture bug but a full measured matrix (198/198 oracle-ok, rusage missing). Both preserved as evidence; the bug was then fixed for the primary rusage-fixed run.
- No existing files outside `.scratch/wam-component-profiling/phase-probes/` were modified.

## Reproduction

From repo root (requires `podman` image present and `herdr-heavy` for serialized heavy execution):

```bash
# smoke (1 warmup + 1 measured)
herdr-heavy podman run --rm \
  -v "$PWD:/project:ro" \
  -v "$PWD/.scratch/wam-component-profiling/phase-probes/artifacts:/out:rw" \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  bash -lc 'taskset -c 0 python3 /project/.scratch/wam-component-profiling/phase-probes/run_phase_probes.py --root /project --out /out --image localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f --iterations 2 --warmups 1 --timeout-cap 30 --affinity 0'

# measured run (1 warmup + 6 measured)
herdr-heavy podman run --rm \
  -v "$PWD:/project:ro" \
  -v "$PWD/.scratch/wam-component-profiling/phase-probes/artifacts:/out:rw" \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  bash -lc 'taskset -c 0 python3 /project/.scratch/wam-component-profiling/phase-probes/run_phase_probes.py --root /project --out /out --image localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f --iterations 7 --warmups 1 --timeout-cap 30 --affinity 0'
```

Harness: `.scratch/wam-component-profiling/phase-probes/run_phase_probes.py`.
