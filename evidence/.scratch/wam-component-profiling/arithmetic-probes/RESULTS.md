# Arithmetic/dispatch scaling probes (tickets 08/09)

Status: **bounded exploratory whole-process measurement** (1 warmup + 5 measured iterations, 3 roles, 13 cases = 234 samples; 195 measured, 0 oracle failures). Not a phase-isolated arithmetic/dispatch measurement. No speed claims for non-equivalent outputs.

Harness note (2026-12-13 fix, no rerun): `run_arithmetic_probes.py` was fixed to retain original stdout/stderr bytes, validate UTF-8 strictly from bytes, and classify invalid UTF-8 as failed without crashing while retaining original bytes/hashes. Focused synthetic self-tests (valid UTF-8, invalid UTF-8, timeout child) pass. Changed harness SHA-256: `1dc27f7dbdc2c4be04f9058c2379b25ec5fb8e0ec577f681af52a2b466737d05`. The historical measured run below used the prior harness SHA-256 `a3dfd3b267b11ecfd8d05dc41685883e33d890d6715b76de58d38adf8ca50f3a`; existing run artifacts were preserved and not regenerated. Current harness SHA-256 (verified, no rerun): `9bfa5de7f3deb1ab4ba1560b333fda32511d03eb65ff0de8cb5c45c34b503a31`. Known limitation: escaped `setsid` descendants holding pipes trigger a bounded `incomplete_capture` failure but cannot be killed by the original process group; the runner assumes benchmark children do not daemonize. The existing self-test covers only the same-process-group case.

## Question / scope

Design and run bounded three-role arithmetic/dispatch scaling probes for historical WAM, current eec065f WAM, and VM. Cover small-integer and big-integer arithmetic paths where all roles agree, plus a simple rule-dispatch path; vary sizes; use distinct inputs (no identical-query caching elision); record unsupported/mismatched cases.

This continues tickets 08 (measurement design / component coverage) and 09 (collect evidence) with an isolated arithmetic/dispatch slice. It does **not** complete full component coverage.

## Roles (pinned, sha256-verified by harness)

| Role | Binary (container path) | SHA-256 | Size (bytes) |
|---|---|---|---:|
| historical_wam | `/project/.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary --wam` | `4f05d0d7eb260c08445ace3401fd2b0ee99fdcd18a8c2d3d99f704ee98906b5f` | 271,988,848 |
| current_wam | `/project/.scratch/wam-core/benchmark-63/bin/mork-metta --wam` | `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177` | 280,430,256 |
| vm | `/project/.scratch/wam-core/benchmark-63/bin/mork-metta` | `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177` | 280,430,256 |

Pinned revisions (provenance): historical app `f1207fcd5150d234ca38ba09b9928198e29b96cd`, Scryer `47f2c4e7cf9232137e2d43c7190c5504eb1a0045`; current app `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`, WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127`, MORK `47694d1adf9ae5d7afc87a533b35b6f8f126e7b9`.

## Design

- **Isolated artifacts:** `.scratch/wam-component-profiling/arithmetic-probes/` only (script + artifacts + this report). No other files altered.
- **Whole-process measurement:** one fresh process per sample; wall clock (monotonic) + `wait4` CPU user/sys/total + peak RSS/minor/major faults/ctx switches. Includes process startup, parsing/loading, evaluation, output formatting, teardown. **Not** an isolated arithmetic/dispatch phase.
- **Balanced order:** 6 iterations (iteration 0 warmup, 5 measured). Roles rotated per iteration (`historical_wam,current_wam,vm` rotated by `it % 3`).
- **Distinct inputs / no identical-query caching elision:** every query uses a distinct argument `i` (1..N), so expressions and expected answers differ per query. Distinct inputs do not rule out all semantic optimization, but they prevent trivial identical-query memoization from collapsing the workload.
- **Independent exact oracles:** expected answer values computed by Python from the case definition (not copied from any backend output). Oracle comparison is exact stdout string equality (UTF-8, rc==0, not timed out) against the role's expected formatting (`[value]` for WAM, `value` for VM). Raw stdout/stderr bytes and SHA-256 are saved per sample.
- **Varied sizes / repeated queries:** each case is one process evaluating N distinct queries in one input file (`N` varies by case). This is a repeated-query batch workload (N queries per process), not N separate processes.
- **Big-integer path:** uses `BIG = 10^34 + 7` (35-digit integer) added to `i`; all roles agreed on exact outputs in smoke/manual checks and in measured runs.
- **Unsupported/mismatched cases:** recorded explicitly; excluded from speed claims (see below).

### Cases (13 comparable timed cases)

| Case | Kind/path | N | Distinct query shape | Oracle (first..last value) |
|---|---|---:|---|---|
| `arith_small_add_n10/100/1000/10000` | arithmetic / small_integer_add | 10,100,1000,10000 | `!(+ i 1000)` | `1001..(1000+N)` |
| `arith_small_mul_n10/100/1000` | arithmetic / small_integer_mul | 10,100,1000 | `!(* i 7)` | `7..(7*N)` |
| `arith_big_add_n10/100/1000` | arithmetic / big_integer_add | 10,100,1000 | `!(+ 10000000000000000000000000000000007 i)` | `...008..(...007+N)` |
| `dispatch_inc_n10/100/1000` | dispatch / rule_dispatch_plus_add | 10,100,1000 | `(= (inc $x) (+ $x 1))` then `!(inc i)` | `2..(N+1)` |

All case inputs and expected-value hashes are in `artifacts/run-20261213T160000Z/oracle.json`.

## Execution / provenance

- **Command (exact):**

```bash
herdr-heavy podman run --rm \
  -v "$PWD:/project:ro" \
  -v "$PWD/.scratch/wam-component-profiling/arithmetic-probes/artifacts:/out:rw" \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  bash -lc 'taskset -c 0 python3 /project/.scratch/wam-component-profiling/arithmetic-probes/run_arithmetic_probes.py \
    --root /project --out /out/run-20261213T160000Z \
    --image localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
    --iterations 6 --warmups 1 --timeout 120 --affinity 0'
```

- **Runtime:** podman container, image `localhost/mork-parity@sha256:794a6fce...`, affinity `taskset -c 0` (recorded; not independently verified by harness), timeout 120s/sample.
- **Host/container context (from provenance):** hostname `bd6478f221d2`, CPU `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (8 logical), governor `powersave`, cgroup `cpu.max=max 100000`, `cpuset.cpus.effective=None` (not exposed), `memory.max=max`.
- **Load/mem (provenance/summary):** loadavg start not recorded as a separate field beyond container /proc (end loadavg `1m=1.368, 5m=0.802, 15m=0.607`); MemAvailable start `6857644 kB` / end `6754380 kB` (of 15844324 kB), SwapFree start `25116340 kB` / end `25117548 kB`.
- **Artifacts:** `artifacts/run-20261213T160000Z/` (`provenance.json`, `oracle.json`, `inputs/`, `raw/*.stdout|*.stderr`, `samples.jsonl`, `blocks.jsonl`, `summary.json`). Smoke (`artifacts/smoke-20261213/`, 1 warmup + 1 measured) also preserved with 0 failures.

## Results (measured medians, 5 measured samples per role/case; warmup excluded from this table)

All measured samples: **195/195 oracle-match** (0 wrong answers, 0 timeouts, 0 nonzero exits, 0 UTF-8 errors). Totals: 234 samples (39 warmup + 195 measured), 0 failures. `summary.json` contains both warmup and measured groups (`warmup: true|false` per group); the table below reports measured groups only.

| Case | Role | ok/n | wall median s | wall min..max s | CPU median s | max RSS median KB |
|---|---|---:|---:|---:|---:|---:|
| arith_small_add_n10 | historical_wam | 5/5 | 0.3355 | 0.3343..0.3458 | 0.3203 | 24,120 |
| arith_small_add_n10 | current_wam | 5/5 | 0.3750 | 0.3648..0.4177 | 0.3515 | 24,524 |
| arith_small_add_n10 | vm | 5/5 | 0.0220 | 0.0212..0.0221 | 0.0074 | 24,120 |
| arith_small_add_n100 | historical_wam | 5/5 | 0.3351 | 0.3346..0.3775 | 0.3213 | 24,120 |
| arith_small_add_n100 | current_wam | 5/5 | 0.3881 | 0.3653..0.4082 | 0.3637 | 24,520 |
| arith_small_add_n100 | vm | 5/5 | 0.0220 | 0.0211..0.0326 | 0.0088 | 24,120 |
| arith_small_add_n1000 | historical_wam | 5/5 | 0.3557 | 0.3547..0.4071 | 0.3373 | 24,120 |
| arith_small_add_n1000 | current_wam | 5/5 | 0.3861 | 0.3849..0.4987 | 0.3713 | 24,120 |
| arith_small_add_n1000 | vm | 5/5 | 0.0315 | 0.0313..0.0323 | 0.0141 | 24,120 |
| arith_small_add_n10000 | historical_wam | 5/5 | 0.5281 | 0.5265..0.5691 | 0.5071 | 30,364 |
| arith_small_add_n10000 | current_wam | 5/5 | 0.5791 | 0.5589..0.6611 | 0.5601 | 32,752 |
| arith_small_add_n10000 | vm | 5/5 | 0.0818 | 0.0817..0.1029 | 0.0645 | 24,120 |
| arith_small_mul_n10 | historical_wam | 5/5 | 0.3455 | 0.3352..0.3872 | 0.3272 | 24,120 |
| arith_small_mul_n10 | current_wam | 5/5 | 0.3756 | 0.3649..0.3873 | 0.3526 | 24,372 |
| arith_small_mul_n10 | vm | 5/5 | 0.0212 | 0.0211..0.0220 | 0.0076 | 24,120 |
| arith_small_mul_n100 | historical_wam | 5/5 | 0.3451 | 0.3352..0.3761 | 0.3273 | 24,120 |
| arith_small_mul_n100 | current_wam | 5/5 | 0.3961 | 0.3749..0.4183 | 0.3749 | 24,600 |
| arith_small_mul_n100 | vm | 5/5 | 0.0220 | 0.0211..0.0221 | 0.0092 | 24,120 |
| arith_small_mul_n1000 | historical_wam | 5/5 | 0.3561 | 0.3549..0.4478 | 0.3376 | 24,120 |
| arith_small_mul_n1000 | current_wam | 5/5 | 0.4168 | 0.3851..0.4170 | 0.3917 | 24,120 |
| arith_small_mul_n1000 | vm | 5/5 | 0.0321 | 0.0313..0.0322 | 0.0139 | 24,120 |
| arith_big_add_n10 | historical_wam | 5/5 | 0.3467 | 0.3364..0.4187 | 0.3244 | 24,120 |
| arith_big_add_n10 | current_wam | 5/5 | 0.3758 | 0.3669..0.5611 | 0.3542 | 24,564 |
| arith_big_add_n10 | vm | 5/5 | 0.0219 | 0.0211..0.0221 | 0.0080 | 24,120 |
| arith_big_add_n100 | historical_wam | 5/5 | 0.3859 | 0.3546..0.4898 | 0.3667 | 24,120 |
| arith_big_add_n100 | current_wam | 5/5 | 0.4167 | 0.3868..0.5102 | 0.3936 | 25,616 |
| arith_big_add_n100 | vm | 5/5 | 0.0219 | 0.0211..0.0222 | 0.0091 | 24,120 |
| arith_big_add_n1000 | historical_wam | 5/5 | 0.5382 | 0.5269..0.6502 | 0.5146 | 41,324 |
| arith_big_add_n1000 | current_wam | 5/5 | 0.5985 | 0.5871..0.6397 | 0.5813 | 43,872 |
| arith_big_add_n1000 | vm | 5/5 | 0.0314 | 0.0313..0.0323 | 0.0153 | 24,120 |
| dispatch_inc_n10 | historical_wam | 5/5 | 0.3664 | 0.3353..0.3774 | 0.3461 | 24,120 |
| dispatch_inc_n10 | current_wam | 5/5 | 0.3748 | 0.3646..0.3852 | 0.3537 | 24,504 |
| dispatch_inc_n10 | vm | 5/5 | 0.0213 | 0.0211..0.0220 | 0.0080 | 24,120 |
| dispatch_inc_n100 | historical_wam | 5/5 | 0.3776 | 0.3367..0.4373 | 0.3615 | 24,120 |
| dispatch_inc_n100 | current_wam | 5/5 | 0.3955 | 0.3758..0.4273 | 0.3784 | 24,672 |
| dispatch_inc_n100 | vm | 5/5 | 0.0214 | 0.0211..0.0220 | 0.0089 | 24,120 |
| dispatch_inc_n1000 | historical_wam | 5/5 | 0.3555 | 0.3456..0.3567 | 0.3397 | 24,120 |
| dispatch_inc_n1000 | current_wam | 5/5 | 0.3982 | 0.3858..0.4475 | 0.3824 | 25,448 |
| dispatch_inc_n1000 | vm | 5/5 | 0.0314 | 0.0313..0.0336 | 0.0190 | 24,120 |

## Unsupported / mismatched cases (recorded, no speed claim)

| Case | Check | Observed | Status |
|---|---|---|---|
| `repr_mismatch_bool_lt` (`!(< 1 2)`) | manual runtime check in same parity image/container (exact command below) | historical WAM: `[True]`; current WAM: `[True]`; VM: `true` | **representation mismatch** (boolean literal casing). Semantically equivalent but not strict-string comparable; excluded from timed/speed comparison. |

Manual check command (exact):

```bash
herdr-heavy podman run --rm -v "$PWD:/project:ro" -w /project \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  bash -lc 'H=.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary; C=.scratch/wam-core/benchmark-63/bin/mork-metta; tmp=$(mktemp -d); printf "!(< 1 2)\n" > "$tmp/bool.metta"; echo "==HIST=="; "$H" --wam "$tmp/bool.metta"; echo "==CUR=="; "$C" --wam "$tmp/bool.metta"; echo "==VM=="; "$C" "$tmp/bool.metta"; rm -rf "$tmp"'
```

No unsupported arithmetic case was found among the tested integer add/mul/dispatch shapes; the only recorded non-comparable case is the boolean representation mismatch above.

## Observations (bounded, descriptive)

1. **Correctness:** 195/195 measured samples matched the independently derived exact oracle (and 39/39 warmups). No wrong answers, timeouts, crashes, nonzero exits, or UTF-8 errors.
2. **Startup dominates small/medium N for WAMs (whole-process).** For small_add, historical WAM CPU median moves 0.320s (n=10) -> 0.321s (n=100) -> 0.337s (n=1000) -> 0.507s (n=10000). Current WAM: 0.352s -> 0.364s -> 0.371s -> 0.560s. The n<=1000 delta is small relative to whole-process cost; n=10000 shows clear scaling above startup.
3. **VM scales with N but remains far below WAM in whole-process CPU here.** VM small_add CPU median: 0.007s (n=10) -> 0.009s (n=100) -> 0.014s (n=1000) -> 0.065s (n=10000). Wall is slightly higher than CPU (scheduling/idle effect visible), so CPU is the safer cost signal.
4. **Big-integer add path is measurably costlier than small-int add at same N for WAMs.** At n=1000: historical big_add CPU median 0.515s vs small_add 0.337s; current 0.581s vs 0.371s; VM 0.015s vs 0.014s. All outputs agreed (exact big integers).
5. **Dispatch (user rule + add) is similar to small arithmetic at these sizes.** dispatch_inc_n1000 CPU medians: historical 0.340s, current 0.382s, VM 0.019s - same order as small add/mul n=1000. This is a flat one-rule dispatch shape, not deep/nested dispatch.
6. **No identical-query caching confound by construction.** Every query argument differs (`i` varies) and every answer differs; oracle requires the exact per-query sequence.

## Limitations

- **Whole-process only; confounded.** Includes startup, parse/load, evaluation, output formatting, and teardown. Not an isolated arithmetic unit, dispatch unit, or engine phase.
- **Startup-dominated for n<=1000 on WAMs.** Per-operation deltas at small/medium N are within startup/noise scale; scaling claims should only be read from the size trend (especially n=10000 small_add and n=1000 big_add), and even then as whole-process.
- **Not a WAM-Core-only attribution.** Historical and current WAM differ in application revision, Scryer/runtime, storage integration, and features. Differences are integration-level whole-process differences.
- **Small sample / no confirmatory statistics.** 5 measured blocks per role/case, rotation but no randomized interleaving, no host-load threshold gate, no bootstrap CI/confidence intervals.
- **Single environment/affinity.** One parity image/container, `taskset -c 0` recorded only (not independently verified by harness), cpuset cgroup not exposed.
- **Pipe-holder/daemonized descendants.** Escaped `setsid` descendants holding pipes trigger a bounded `incomplete_capture` failure, but cannot be killed by the original process group; the runner assumes benchmark children do not daemonize. The existing self-test covers only the same-process-group case.
- **Limited operation shapes.** Integer `+`/`*`, big-int `+` (35-digit), and one flat user-rule dispatch (`inc`). No division/float, no nested dispatch chains, no mixed-type arithmetic, no failure-path arithmetic.
- **Output formatting included.** WAM bracketed vs VM bare formatting differs; oracle handles this by role-specific expected strings. Boolean representation mismatch was found and excluded.
- **VM wall/CPU note.** Some VM wall values can exceed CPU due to scheduling/idle effects; CPU is the more stable VM cost signal (same pattern seen in prior phase probes).

## Reproduction / artifacts

- Harness: `.scratch/wam-component-profiling/arithmetic-probes/run_arithmetic_probes.py`
- Focused self-test (no binaries/heavy benchmarks): `python3 .scratch/wam-component-profiling/arithmetic-probes/run_arithmetic_probes.py --self-test`
- Measured run: `.scratch/wam-component-profiling/arithmetic-probes/artifacts/run-20261213T160000Z/`
- Smoke run: `.scratch/wam-component-profiling/arithmetic-probes/artifacts/smoke-20261213/`
- Raw per-sample stdout/stderr: `.../run-20261213T160000Z/raw/`
- Per-sample records: `.../run-20261213T160000Z/samples.jsonl` (includes warmup + measured samples; wall/CPU/RSS/faults/ctx-switches, raw hashes, oracle fields, loadavg before/after)
- Block records: `.../run-20261213T160000Z/blocks.jsonl`
- Provenance: `.../run-20261213T160000Z/provenance.json`
- Oracle: `.../run-20261213T160000Z/oracle.json`
- Summary: `.../run-20261213T160000Z/summary.json` (contains both warmup and measured groups; `warmup` flag distinguishes them)
