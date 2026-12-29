# Baseline three-configuration run: historical WAM, current WAM, VM

Status: **completed exploratory collection**. One clean primary block set (0/216 measured samples load-flagged) and one contaminated exploratory block set are preserved. The numbers are balanced, oracle-checked whole-process timings. They are not confirmatory and do not isolate WAM-Core.

Date: 2026-12-13 (UTC). Scope: only `.scratch/wam-component-profiling/baseline-run/`. The reviewed `run.py`, `multiquery/` and `callgrind-3way/` files were not modified.

## 1. What was done

- Reviewed the paused `run.py` and replaced it with `run_v2.py`; the original is retained as evidence.
- Screened all 12 candidate cases on all three roles with exact answer checks. All 12 were comparable and none were excluded.
- Ran one warmup per case and role, then six balanced role-permutation blocks per case.
- Collected 216 measured processes plus 36 warmups in each run, with exact stdout/stderr preserved, `wait4` CPU/RSS accounting, strict UTF-8 checks, timeouts and structured statuses.
- Collected a first run at 13:00 UTC that was fully load-flagged; collected a replacement clean run at 13:08 UTC after the competing heavy job finished. Only the clean run is used in the primary table.

## 2. Provenance

| Item | Value |
|---|---|
| Primary run | `20261213T130806Z` |
| Primary artifact directory | `artifacts/20261213T130806Z/` |
| Container output path | `/out` (host directory above) |
| Image | `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`, ID `bd7e7bc9ead05606fc0b066684904e836f6b963ac2fce7ecb4bbb7a5b5e020b7` |
| Historical binary | `/historical`, SHA-256 `4f05d0d7eb260c08445ace3401fd2b0ee99fdcd18a8c2d3d99f704ee98906b5f` |
| Current WAM and VM binary | `/bench/bin/mork-metta`, SHA-256 `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177` |
| Manifest | `/bench/manifest.json`, SHA-256 `2ad492fb27b0f4b8c04298802e37b5abe08b316198b4ee57572ea8ba950b2df0` |
| Pins recorded in provenance | historical app `f1207fc`, historical Scryer `47f2c4e`; current app `eec065f`, WAM-Core `82d2901`, MORK `47694d1` |
| CPU / affinity | Intel i5-1145G7, 8 logical CPUs; every child pinned to logical CPU 0 |
| Governor | `powersave` on CPU 0 (recorded, not changeable unprivileged) |
| Container memory limit | 8 GiB (`memory.max = 8589934592`) |
| Host kernel | `7.2.15-1-omarchy` |
| Load rule | quiet when host 1-minute load average is `< 2.0` |

The container-generated `provenance.json` records the container mount path as `container_out_dir` (`/out`). The canonical host run id and image inspection are in `artifacts/20261213T130806Z/RUN.json`. Binary hashes are verified before any sample; a mismatch aborts the run.

## 3. Runner review (`run.py` → `run_v2.py`)

The paused runner was not usable as-is for a correctness-gated comparison. The main gaps and the replacement behavior:

| Concern | `run.py` | `run_v2.py` |
|---|---|---|
| Oracle | Reads only `expected.values[0]` and assumes `[value]` for WAM. | Materialises a per-role oracle; rejects cases with anything other than one expected value. |
| Case selection | Fixed list, measured without checking that all roles agree. | A screen phase runs every candidate once per role; only all-role `PASS` cases are measured. |
| Answer match | `.strip()` comparison accepts extra whitespace; `errors='replace'` hides invalid UTF-8. | Strict UTF-8; exact `value` or `[value]` plus one optional trailing newline. |
| Failure handling | `subprocess.run(timeout=...)`; partial output and process-group cleanup are not structured. | `Popen` + `wait4`, `SIGTERM` then `SIGKILL`, partial output retained, `timed_out`/`killed_with`/`reap_timeout` recorded. |
| Resource data | Wall time only. | Wall, user/system CPU, peak RSS, faults and context switches from `wait4`. |
| Status | One `FAIL` for wrong answer, non-zero exit or crash. | Separate `ok`, `wrong_answer`, `non_utf8`, `nonzero_exit`, `timeout`, `launch_error`. |
| Provenance | Binary/input hashes, image string, kernel, affinity. | Adds observed input hashes per sample, CPU model/governor, cgroup memory, exact argv, environment digest, script hash, run id, load pre/post. |
| Load | Records `getloadavg()` only. | Flags each sample against `load1 < 2.0` and summarises counts. |
| Output isolation | `metadata.json` overwritten; results opened with `x`. | Caller supplies a fresh directory; JSON writes are atomic; raw stdout/stderr per sample. |
| Warmups | Recorded only as a phase. | `rep = -1`, summarised separately and excluded from estimates. |
| Balance | Six role permutations per case. | Same six permutations, plus one warmup per role; order and repetition are explicit in each record. |

The replacement's synthetic self-test (OK, wrong answer, non-zero exit, invalid UTF-8, signal death, timeout with partial output) passes 6/6. The command is in section 8.

## 4. Comparability screen

All 12 candidates passed on all three roles with exact output:

`fib_15`, `fib_25`, `foldallmatch_100_broad`, `foldallmatch_1000_selective`, `foldallspacecount_1000_broad`, `peano_20`, `permutations_4`, `comp_c1_parse_2000_facts`, `comp_c2_compile_50_a4`, `comp_c3_direct_loop_5000`, `comp_c5_space_mutate_1000`, `comp_c6_repr_build_1000`.

No case was excluded. WAM printed the collapsed list `[<value>]`; VM printed `<value>`. The whole measured set had zero non-UTF-8 outputs, zero stderr bytes, zero timeouts and zero wrong answers. Every measured block reproduced a single stdout hash per case/role.

The restriction to single-answer cases is deliberate: a bare VM run prints the first answer, while WAM prints all answers. Cases with duplicate or multiple answers are not equivalent work at the CLI boundary and were not timed here.

## 5. Primary results

Six measured blocks per case, paired by block. Times are medians in seconds; ratios are median paired block ratios with a percentile bootstrap 95% interval over the six blocks. RSS columns are medians of process peak RSS over the six measured samples, in MiB (a `wait4` process peak, not allocation volume).

`hist/VM` and `cur/VM` are the VM speedup factors (higher means the VM is faster). `cur/hist` is the current-WAM time divided by the historical-WAM time (above 1 means current is slower).

| Case | Historical WAM s | Current WAM s | VM s | hist/VM | cur/VM | cur/hist | Hist RSS | Cur RSS | VM RSS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fib_15` | 0.338 | 0.366 | 0.012 | 27.86 [26.94, 31.95] | 30.21 [29.54, 33.87] | 1.08 [1.04, 1.13] | 27.7 | 34.7 | 16.3 |
| `fib_25` | 0.464 | 0.606 | 0.012 | 38.60 [37.96, 40.73] | 50.69 [48.61, 51.46] | 1.29 [1.22, 1.35] | 27.9 | 34.7 | 16.3 |
| `foldallmatch_100_broad` | 0.330 | 0.366 | 0.012 | 27.50 [23.50, 27.98] | 30.73 [27.40, 32.10] | 1.11 [1.10, 1.22] | 80.0 | 34.7 | 16.3 |
| `foldallmatch_1000_selective` | 0.378 | 0.406 | 0.014 | 26.32 [25.49, 31.14] | 27.99 [26.84, 29.08] | 1.05 [0.91, 1.10] | 279.0 | 36.1 | 16.3 |
| `foldallspacecount_1000_broad` | 0.395 | 0.422 | 0.029 | 13.10 [11.79, 14.55] | 14.50 [12.43, 15.72] | 1.08 [1.04, 1.12] | 268.1 | 36.2 | 17.0 |
| `peano_20` | 0.350 | 0.400 | 0.018 | 18.86 [14.39, 19.48] | 21.52 [16.37, 21.97] | 1.14 [1.12, 1.15] | 39.8 | 34.8 | 16.3 |
| `permutations_4` | 0.357 | 0.377 | 0.015 | 23.21 [21.25, 28.18] | 26.15 [23.20, 28.89] | 1.05 [0.97, 1.25] | 37.9 | 34.8 | 16.2 |
| `comp_c1_parse_2000_facts` | 0.390 | 0.430 | 0.015 | 26.17 [25.07, 27.11] | 29.16 [26.24, 30.62] | 1.11 [1.04, 1.14] | 285.1 | 39.3 | 16.4 |
| `comp_c2_compile_50_a4` | 0.347 | 0.376 | 0.012 | 28.77 [25.89, 29.46] | 30.55 [30.09, 32.38] | 1.11 [1.03, 1.19] | 29.9 | 35.1 | 16.3 |
| `comp_c3_direct_loop_5000` | 0.336 | 0.373 | 0.052 | 6.33 [5.60, 6.56] | 7.02 [6.36, 7.31] | 1.11 [1.09, 1.16] | 27.9 | 34.8 | 16.9 |
| `comp_c5_space_mutate_1000` | 0.727 | 0.428 | 0.027 | 27.09 [25.43, 27.85] | 15.72 [14.63, 18.41] | 0.59 [0.57, 0.66] | 290.9 | 34.7 | 16.4 |
| `comp_c6_repr_build_1000` | 0.347 | 0.368 | 0.031 | 10.90 [10.23, 11.48] | 11.75 [11.12, 12.10] | 1.08 [1.02, 1.13] | 27.7 | 34.7 | 18.0 |

Aggregate descriptions (medians of the 12 case-level ratios):

- current/historical: min 0.59, median 1.10, max 1.29; geometric mean 1.05.
- historical/VM: min 6.33, median 26.24, max 38.60.
- current/VM: min 7.02, median 27.07, max 50.69.

## 6. Observations, with scope

1. **These whole-process times appear startup-dominated; that is an inference from a separately measured WAM startup floor, not a phase decomposition in this dataset.** The fastest medians are 0.338 s (historical) and 0.366 s (current), close to the separately measured WAM startup floor of roughly 0.35–0.40 s. Most cases differ from that floor by less than the case-to-case overhead. Ratios for `fib_15`, `comp_c2`, `comp_c6`, `foldallmatch_100_broad` and `permutations_4` therefore likely mostly describe process launch, load and output, not evaluation. The larger `fib_25` (1.29) and `peano_20` (1.14) differences are more likely to contain work beyond startup, but this run cannot separate it.
2. **Current WAM's median current/historical ratio was above 1 on 11 of 12 cases** in the clean block set, by 5–29%. Two of those intervals contain parity (`foldallmatch_1000_selective` and `permutations_4`). The exception was `comp_c5_space_mutate_1000`, where current WAM was 41% faster (0.428 s vs 0.727 s). Because historical and current are different integrations (different storage, lowering and features), none of these differences isolates WAM-Core.
3. **The VM is 6–51× faster in whole-process wall time**, but this includes a much smaller startup. The gulf is largest where WAM startup dominates and smallest (`comp_c3_direct_loop_5000`, 6.3–7.0×) where the loop runs longer.
4. **Historical WAM has a large median process-peak-RSS signature on space-heavy cases.** Four cases exceeded 260 MiB median process peak RSS: `comp_c1_parse_2000_facts` (285 MiB), `comp_c5_space_mutate_1000` (291 MiB), `foldallmatch_1000_selective` (279 MiB) and `foldallspacecount_1000_broad` (268 MiB). Current WAM stayed near 35–39 MiB and the VM near 16–18 MiB median process peak RSS. The historical peak is a process peak (from `wait4`), not an allocation-volume measurement. The elevated historical time and RSS on `comp_c5` co-occur; this is consistent with the historical store being the differentiator, but it is a complete-integration observation.
5. **The clean run reproduced the contaminated run's pattern.** The first run's block set was entirely load-flagged (load1 3.87–9.74), but its case-level current/historical ratios matched the clean run closely (for example 1.10 vs 1.11, 1.32 vs 1.29, 0.60 vs 0.59). The clean run is still preferred because its 216 measured samples were all below the pre-run load threshold.

## 7. Load, interference and limitations

- **Primary run load:** pre-run 1-minute load average 1.26–1.40 (median 1.31); 0/216 measured samples flagged. The 5-minute average was 3.83–4.51 and the 15-minute average 4.33–4.57, reflecting the heavy Callgrind job that had just finished. No competing heavy process was observed while this run collected. `herdr-heavy` did not wait for the lock on the primary run; it did wait before the first run.
- **First run:** `herdr-heavy` waited for a competing job. During measurement the 1-minute load was 3.87–9.74 (median 6.00); all 216 samples were flagged. That block set is preserved at `artifacts/20261213T125800Z/` and is **not** used in the primary table.
- **Concurrent work observed:** another worker's Callgrind job ran before the primary collection. No Callgrind, multiquery or benchmark files were edited by this task.
- **Not controlled:** the host governor is `powersave`; there is no CPU isolation or cgroup CPU pinning beyond per-child affinity; background desktop work remains. The pre-run 1-minute load rule cannot detect CPU steal, thermal throttling or interference that begins after a sample starts.
- **Whole-process only:** no phase isolation, no instruction counts and no formatting/teardown separation were collected here. Callgrind instruction shares from other artifacts must not be converted into native wall-time shares.
- **Historical build provenance:** the historical binary's original build flags are not fully recorded in the earlier build log. The binary is hash-pinned, but its compiler flags are less well documented than the current binary's.
- **Statistical scope:** six blocks per case. The intervals are percentile bootstrap over those six paired ratios and are descriptive. They do not correct for load, multiple comparisons or the startup-dominated workload mix.
- **Coverage:** only single-answer cases from the baseline candidate list were measured. Duplicate/order-sensitive answers, multi-answer enumeration, imports, bridges, Python/Prolog, threads and error limits remain outside this run.

## 8. Reproduction

The clean run used this host command (paths abbreviated only in the `-v` source paths; the actual repo root is `/home/hi-z-k/Projects/mork-metta`):

```sh
herdr-heavy podman run --rm --memory=8g --memory-swap=8g \
  -v "$PWD/.scratch/wam-component-profiling/baseline-run:/runner:ro" \
  -v "$PWD/.scratch/wam-core/benchmark-63:/bench:ro" \
  -v "$PWD/.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary:/historical:ro" \
  -v "$PWD/.scratch/wam-component-profiling/baseline-run/artifacts/20261213T130806Z:/out:rw" \
  -w /bench -e PYTHONUNBUFFERED=1 \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  python3 /runner/run_v2.py --mode both --out /out --run-id 20261213T130806Z \
    --image localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f
```

Validate the harness without touching the benchmark binaries:

```sh
python3 .scratch/wam-component-profiling/baseline-run/run_v2.py \
  --mode selftest --out /tmp/baseline-selftest
```

The runner checks both binary hashes and every input hash before collecting. A fresh output directory is required; existing `samples.jsonl` files are opened with exclusive-create semantics.

## 9. Artifacts

Primary clean run:

- `artifacts/20261213T130806Z/RUN.json` — host-side run id, image inspection, load, command and artifact hashes.
- `artifacts/20261213T130806Z/provenance.json` — container-visible pins, binaries, manifest, CPU/cgroup, environment digest and oracle.
- `artifacts/20261213T130806Z/oracle.json` — per-case, per-role expected lines and match rule.
- `artifacts/20261213T130806Z/screen/summary.json` — all-roles-PASS selection.
- `artifacts/20261213T130806Z/measured/summary.json` — medians, paired ratios and load status.
- `artifacts/20261213T130806Z/measured/samples.jsonl` — one record per process, including raw hashes and resource data.
- `artifacts/20261213T130806Z/measured/blocks.jsonl` — the 72 measured three-role blocks.
- `artifacts/20261213T130806Z/measured/raw/` and `screen/raw/` — exact stdout/stderr bytes for every process.
- `artifacts/20261213T130806Z/run.log` — complete collection log.

Contaminated exploratory run, retained for audit:

- `artifacts/20261213T125800Z/RUN.json` — records the lock wait and all-load-flagged status.
- `artifacts/20261213T125800Z/` — same layout as above.

## 10. Remaining work

- Add a directly measured empty-program startup case (`comp_c1_startup_empty`) so the startup floor is internal to the same protocol, not borrowed from prior evidence.
- Repeat the clean protocol on an idle machine with a randomized or pre-registered order and a larger block count if confirmatory ratios are needed.
- Add phase-isolated probes for parse/load, lowering/installation, first query and later queries; do not subtract medians from independent processes.
- Reconcile the duplicate/multi-answer results in `../multiquery/RESULTS.md` without treating first-answer VM output as all-answer WAM output.
- Only after a compatible same-source control exists should a difference be attributed to WAM-Core rather than the complete historical/current integration.
