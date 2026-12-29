# Experiment Protocol — Ticket 64 (VM vs WAM Correctness, Performance, and Component Inventory)

Status: **FROZEN** (`protocol_version: 64-v2`)  
Source tickets: [64-experiment-protocol.md](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/64-experiment-protocol.md), [63-vm-wam-correctness-and-performance.md](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/63-vm-wam-correctness-and-performance.md), [65-component-coverage.md](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/65-component-coverage.md)

---

## 1. Pinned Environment, Revisions, Binary, and Container

### 1.1 Source and Dependency Pins

| Artifact | Value |
| --- | --- |
| Application checkout (worktree) | `/home/hi-z-k/.t3/worktrees/mork-metta/t3-95159cf6-2ea02329b8a41ee8` (branch `t3/fix-wam-load-temp-collisions`) |
| Application Git revision | `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` |
| Uncommitted worktree state | `tests/golden/STATUS-vm.md` modified prior to protocol run; left untouched (does not affect `src/` or compiled binary) |
| WAM-Core Git revision (`Cargo.lock`) | `82d2901fbfd72a4cdb905237edfa822bfff82127` (`wam-core 0.10.0`) |
| MORK Git revision (`Cargo.lock`) | `47694d1adf9ae5d7afc87a533b35b6f8f126e7b9` (`mork`, `mork-expr`, `mork-frontend`, `mork-interning` `0.1.0`) |
| PathMap Git revision (`Cargo.lock`) | `4f16b177d0c467983bf0df4f0b115d8d31ffbf66` (`pathmap 0.3.0`) |
| Key crate versions (`Cargo.lock`) | `pyo3 0.23.5`, `dlopen2 0.8.2`, `dashu 0.4.4`, `gxhash 3.5.0` (`#55bde471dc2e395dd17eb4e7055f323c0c29c19d`) |

### 1.2 Uninstrumented Release Binary and Feature Flags

Both VM (default) and WAM (`--wam`) execute the **exact same uninstrumented release binary**:

- Host path: [mork-metta](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/bin/mork-metta)
- Container path: `/bench/bin/mork-metta`
- SHA-256: `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177`
- Build profile: `release` (`opt-level = 3`, `[profile.release] debug = true`)
- Enabled features: `wam,python-bridge,prolog-bridge`
- Excluded features (documented):
  - `plugins`: **fails to compile** at `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` (4 compile errors in `src/eval/io.rs:22` and `src/plugin.rs:209,231,236`; see [build-release.log](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/build-release.log)). Marked **unsupported/uncompilable** at this pin.
  - `profile`: disabled in the primary uninstrumented binary so `ProfileGuard` compiles to a no-op.
- Compiler & flags: `rustc 1.98.0 (88d9e12ae 2026-08-18)`, `cargo 1.98.0 (797e8a9bc 2026-08-05)`, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`.

Exact build command (executed via `herdr-heavy` inside the parity container; log at [build-release-wam-py-prolog.log](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/build-release-wam-py-prolog.log)):

```bash
herdr-heavy podman run --rm \
  -v /home/hi-z-k/.t3/worktrees/mork-metta/t3-95159cf6-2ea02329b8a41ee8:/repo:ro \
  -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/target-release:/target \
  -v /home/hi-z-k/.cargo/registry:/cargo-cache/registry:ro \
  -v /home/hi-z-k/.cargo/git:/cargo-cache/git:ro \
  -w /repo \
  -e CARGO_HOME=/cargo-cache \
  -e RUSTC_BOOTSTRAP=1 \
  -e RUSTFLAGS="-C target-cpu=native" \
  -e CARGO_TARGET_DIR=/target \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  cargo build --release --locked --offline --features wam,python-bridge,prolog-bridge
```

### 1.3 Host Dependency Failure and Container Pinning

On the host, `python3` is `3.14.8` and `import torch` fails (`ModuleNotFoundError: No module named 'torch'`). Per Ticket 64, **both** backends are executed inside the existing parity container image pinned by digest:

- Image reference (digest-pinned): `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`
- Image ID: `bd7e7bc9ead05606fc0b066684904e836f6b963ac2fce7ecb4bbb7a5b5e020b7`
- Verified container dependencies:
  - Python `3.13.18` (`/opt/venv/bin/python`, `PYO3_PYTHON=/opt/venv/bin/python`, `PYTHONPATH=/opt/venv/lib/python3.13/site-packages`)
  - PyTorch `2.15.0+cpu`, NumPy `2.5.5`
  - SWI-Prolog `9.0.4` (`swi(9,0,4,[])`)
  - `ldd /bench/bin/mork-metta`: dynamically linked against `/usr/local/lib/libpython3.13.so.1.0`, `libssl.so.3`, `libcrypto.so.3`, `libgcc_s.so.1`, `libm.so.6`, `libc.so.6`.
- Smoke tests verified on both VM and WAM (`exit=0`, see [smoke-bridges.log](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/smoke-bridges.log)):
  - `python3 -c "import sys, torch, numpy; ..."` -> `py 3.13.18 torch 2.15.0+cpu numpy 2.5.5`
  - `swipl -g "current_prolog_flag(version_data, V), writeln(V), halt"` -> `swi(9,0,4,[])`
  - `examples/python.metta`, `examples/torch.metta`, `examples/translatepredicate.metta` -> all passed on both VM and WAM.

### 1.4 Hardware, Resource/Thread Policy, Reproducibility, and Timing Limits

| Parameter | Observed / Enforced Value |
| --- | --- |
| CPU model | `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (4 cores / 8 threads; 400–4400 MHz; L1d 192 KiB, L1i 128 KiB, L2 5 MiB, L3 8 MiB) |
| Host RAM / Swap | 15 GiB RAM, 30 GiB swap |
| Container memory limit | `--memory=8g --memory-swap=8g` (prevents swap thrashing from distorting measurements) |
| CPU affinity | `os.sched_setaffinity(0, {0})` applied by [runner.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/runner.py) in `preexec_fn` directly to each child process before `execve` (no `taskset` or `timeout` wrapper processes). Note: `podman --cpuset-cpus=0` fails under rootless cgroup v2 (`cpuset.cpus: no such file or directory`), and `taskset` outside `podman run` is reset by OCI init. |
| Thread & stack policy | All threads spawned by the binary inherit CPU affinity `{0}` so execution serializes onto logical CPU 0 without altering default pool creation: VM (`src/main.rs:47-63`) spawns an `eval-worker` thread (`8 MiB` stack) plus default `rayon` workers (`2 MiB` stacks) for parallel parsing/bulk load; WAM (`src/main.rs:20-38`) runs on the main OS thread (`8 MiB` default Linux stack, causing stack overflow on `foldall*` at `K >= 20000`); Python (`libpython3.13`), PyTorch/ATen, and SWI-Prolog threads likewise inherit `{0}`. |
| CPU frequency governor | `powersave` (`/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor`); unprivileged execution cannot switch to `performance`. Recorded in every run's provenance; mitigated via per-case warmups and balanced alternating pairs. |
| Background load serialization | Machine-wide `flock` via `/home/hi-z-k/.local/bin/herdr-heavy` (`herdr-heavy`). Pre-sample `/proc/loadavg` (1m/5m/15m) recorded for every invocation. |
| Timing limits & boundaries | Primary cap `cap_s = 10.0s`, diagnostic cap `cap_s = 120.0s`, escalation grace `kill_grace_s = 5.0s`. Explicit monotonic deadline (`os.pidfd_open` + `select.poll`, `WNOHANG` fallback) triggers process-group `SIGTERM`, then `SIGKILL` after `kill_grace_s` if `SIGTERM` is ignored, followed by `os.wait4` accounting (`ru_utime`, `ru_stime`, `ru_maxrss`, faults, context switches). End-to-end wall time includes spawn, dynamic linking (`libpython3.13`), runtime init, file load/parse, eval, and file-backed stdout serialization; short cases (`<100ms`) are dominated by startup (`~10ms` VM vs `~350ms` WAM, bounded by `comp_c1_startup_empty`). |
| Reproducibility & integrity | Seeds (`MANIFEST_SEED=20261208`, `SCHEDULE_SEED=640632026`), container digest, binary SHA-256, and all executed inputs (primary, `auxiliary_inputs` such as `helper_lib.metta`, and any warmup inputs) are verified by byte length and SHA-256 upfront and immediately before each case. Records persist incrementally to `run_metadata.json`, per-sample flushed+fsynced `results.jsonl` and `results.tsv`, and atomic `results.json`. |

Canonical container invocation for running the matrix (used in Ticket 66):

```bash
herdr-heavy podman run --rm --memory=8g --memory-swap=8g \
  -v /home/hi-z-k/.t3/worktrees/mork-metta/t3-95159cf6-2ea02329b8a41ee8:/repo:ro \
  -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63:/bench \
  -w /repo \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  python3 /bench/runner.py --manifest /bench/manifest.json --output-dir /bench/runs/<run-id>
```

For golden-harness verification in Ticket 66 (`tests/golden_harness.rs`), because the harness writes `tests/golden/STATUS-{backend}.md` and `tests/golden/passing-{backend}.txt`, execute against a disposable copy of revision `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` inside the same parity image without mutating the pinned worktree.

### 1.5 Profiler Permissions Assessment

- `/proc/sys/kernel/perf_event_paranoid = 2` and `/proc/sys/kernel/kptr_restrict = 0` on both host and container.
- `perf`, `valgrind`, `strace`, `lldb`, and `/usr/bin/time` are **absent** inside the parity container (`perf`, `valgrind`, `strace`, `/usr/bin/time` are also absent on the host; `gdb` exists on host only).
- **Supported profiling paths (kept strictly separate from primary uninstrumented runs):**
  1. Direct binary execution (`subprocess.Popen` in its own process group `os.setpgid(0, 0)` with `os.sched_setaffinity(0, {0})`), explicit monotonic deadline + process-group `SIGTERM`/`SIGKILL` termination, and `os.wait4` kernel resource accounting (`ru_utime`, `ru_stime`, `ru_maxrss`, `ru_minflt`, `ru_majflt`, `ru_nvcsw`, `ru_nivcsw`) on every primary run via [runner.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/runner.py).
  2. VM `--features profile` (`src/profile.rs` `ProfileGuard` + `MORK_PROFILE_MEM=1`) in a separate instrumented binary build.
  3. Explicit WAM/MORK phase instrumentation patch in an isolated checkout (adapting the ticket 15/16 checkpoint pattern), quantifying instrumentation overhead against the uninstrumented release binary.
  4. Hardware PMU sampling (`perf record` / `perf stat`) is **blocked** without host root privileges / `perf` installation and `perf_event_paranoid <= 1`; symbol tables remain available via `debug = true` (`objdump`, `nm`, `readelf`).

---

## 2. Frozen Manifest, Workloads, Component Cases, and Correctness Oracles

All 84 frozen cases, byte lengths, SHA-256 digests, generator seeds (`MANIFEST_SEED=20261208`), independent expected values, balanced order schedules (`SCHEDULE_SEED=640632026`), and exact commands are frozen in:

- Manifest: [manifest.json](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/manifest.json)
- Generator: [generate_manifest.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/generate_manifest.py)
- Inputs directory: [inputs/](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/inputs/)

### 2.1 Eight Benchmark Workloads (Small, Medium, Near-Limit, Golden, Diagnostic 120s)

| Group | Workload | Primary 10s-cap Size Grid | Separate 120s Diagnostic | Pilot Notes & Observed Boundaries |
| --- | --- | --- | --- | --- |
| Compute | `fib` | `15` (small), `25` (medium), `30` (golden), `32` (near-limit, ~7.02s WAM), `33` (WAM 10s cap) | `fib_33_diag120` | VM memoizes function calls (~10 ms up to `N=36`); WAM runs exponential recursion and hits 10s at `N=33`. |
| Compute | `fibsmart` | `100` (golden), `10000` (small), `50000` (medium), `150000` (near-limit) | — | Big-integer tail recursion; at `N=150000`, WAM is faster (`2.42s`, `1.27 GiB`) vs VM (`5.41s`, `2.47 GiB`), startup <15% on WAM and <1% on VM. |
| Compute | `factorial` | `10` (golden), `4000` (small), `25000` (medium), `50000` (near-limit) | — | Big-integer non-tail recursion; at `N=50000` (213,238 digits), VM `4.02s` / WAM `3.72s`. Must use file-backed stdout (`>64 KiB` pipe deadlock observed in pilot!). |
| Space queries | `foldallmatch` | `golden`, `100_broad`, `1000_{zero,selective,broad}`, `10000_{zero,selective,broad}`, `30000_broad` | — | Selective hits ~1% (`mod 100 == 7`), zero hits 0, broad hits 100%. WAM suffers Rust thread stack overflow (`SIGABRT` `rc=-6`) at `K >= 20000` (`30000_broad` frozen as failure boundary). |
| Space queries | `foldallspacecount` | `golden`, `100_broad`, `1000_{zero,selective,broad}`, `10000_{zero,selective,broad}`, `30000_broad` | — | Same zero/selective/broad selectivity grid; WAM overflows main stack at `K >= 20000` (`30000_broad` frozen as failure boundary). |
| Scaling | `peano` | `20` (small), `50` (medium), `150` (near-limit both), `200` (WAM 10s cap), `300` (golden, VM ~9.11s / WAM TIMEOUT) | `peano_300_diag120` | Quadratic space scan + dedup check; WAM hits 10s between `K=150` (`4.72s`) and `K=200`. |
| Scaling | `permutations` | `4` (small, `5!=120`), `5` (`6!=720`), `6` (medium, `7!=5040`), `7` (VM near-limit `8!=40320` / WAM TIMEOUT), `8` (golden `9!=362880`, both TIMEOUT) | `permutations_7_diag120`, `permutations_8_diag120` | Multi-way `!=` join over `&self`; WAM hits 10s at `M=7`, both hit 10s at golden `M=8`. |
| Scaling | `scale` | `1000` (small), `10000` (medium), `50000` (medium-high), `150000` (near-limit both, WAM ~9.23s), `200000` (WAM 10s cap), `1000000` (golden, both TIMEOUT) | `scale_200000_diag120` | Bulk `add-atom` + 5 query shapes (`q-all`, `q-first`, `q-second`, `q-rel`, `q-both`); `K=1000000` golden hits 10s on both. |

### 2.2 Correctness Edge Cases and Expected Failures

- **Empty program:** `edge_empty_program` (`; empty program`) -> `exit=0`, `0` output lines on both.
- **Empty query (uncollapsed & collapsed):** `edge_empty_uncollapsed` (`!(empty)`) -> VM `0` lines, WAM `[]`; `edge_empty_collapsed` (`!(collapse (empty))`) -> VM `()`, WAM `[()]`.
- **Singleton:** `edge_singleton` (`(item 42)`) -> `[(42)]`.
- **Duplicates:**
  - `edge_duplicate_eval_clauses`: distinct clauses `(= (dup a) 7)`, `(= (dup b) 7)`, `(= (dup c) 8)` -> multiset `[7, 7, 8]` (must **not** deduplicate!).
  - `edge_duplicate_space_facts`: identical facts `(d 1)` `(d 1)` `(d 2)` -> MORK PathMap set deduplicates stored facts -> multiset `[1, 2]`.
- **No match:** `edge_no_match` -> `[()]`.
- **Many-answer (200 facts with duplicate values):** `edge_many_answer_200` -> exact 200-element multiset equality (preserves multiplicity).
- **Ordered answer:** `edge_ordered_superpose` (`!(collapse (superpose (3 1 2 2 5)))`) -> exact ordered list `[3, 1, 2, 2, 5]`.
- **First-answer (`once`):** `edge_once_first_answer` -> `10` (note: uncollapsed bare `!(g)` prints only first answer on VM CLI via `results.next()` vs all answers on WAM CLI, so `!(once ...)` is used for cross-backend first-answer parity).
- **Expected failures:**
  - `edge_expected_parse_error` (`!(+ 1 2`): `exit != 0` (`1`) and stderr contains `"unclosed '('"` (VM) or `"unexpected end of input"` (WAM).
  - `edge_expected_missing_import` (`!(import! &self "nonexistent_file_xyz.metta")`): `exit != 0` (`1`) and stderr contains `"import!: cannot find"`.

### 2.3 Ticket 65 Component Inventory Cases

All 8 rows in Ticket 65 are mapped in `manifest.json` (`comp_c1_*` through `comp_c8_*`), covering:
1. CLI, parsing, symbols, types & initialization (`comp_c1_startup_empty`, `comp_c1_parse_2000_facts`, `comp_c1_repeated_100q`)
2. Compilation & installation (`comp_c2_compile_50_a4`, `comp_c2_compile_400_a4`, `comp_c2_compile_400_a1`)
3. Dispatch, builtins & control flow (`comp_c3_direct_loop_5000`, `comp_c3_higher_order_map_200`)
4. Matching, unification & search (`comp_c4_deep_unify_20`, `comp_c4_branch_search_all`, `comp_c4_branch_search_once`)
5. MORK space & state (`comp_c5_space_mutate_1000`, `comp_c5_space_exact_5000`)
6. Representation & memory (`comp_c6_repr_build_1000`)
7. Answer handling & output (`comp_c7_answer_1000`)
8. Imports, bridges & optional paths (`comp_c8_import_metta`, `comp_c8_py_minimal`, `comp_c8_py_torch_golden`, `comp_c8_prolog_tp_golden`, `comp_c8_prolog_append_100`; `plugins` documented as compile-broken at `eec065f`).

### 2.4 Permitted Output Normalization and Checker Verification

Implemented in [checker.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/checker.py):

1. **Backend wrapper stripping:** WAM wraps each top-level `!` output line in `[...]`; VM prints bare lines (`X` vs `[X]`). Uncollapsed empty queries emit `""` (0 lines) on VM and `[]` on WAM.
2. **Strict stdout & malformed-output validation:** `mork-metta` emits `test` diagnostics (`is ..., should ...`) to **stderr**, not stdout. [checker.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/checker.py) preserves all non-empty stdout lines without suppressing `is `, `, should `, `Error`, `thread `, or `note:` banners, rejects blank lines and NUL bytes in stdout, validates balanced parentheses/brackets/strings and non-empty comma items in WAM `[...]` lines, rejects `❌` in stderr on `golden_test_true`, and rejects unexpected stdout or signal crashes on `expected_error`.
3. **Top-level `import!` emission difference:** In `comp_c8_import_metta`, VM top-level `!(import! ...)` returns `None` (1 output line `42`) while WAM prints `[True]` (2 output lines `True`, `42`), explicitly encoded via `exact_scalar_by_backend`. Its imported file `helper_lib.metta` is tracked in `auxiliary_inputs` and SHA-256 verified before execution.
4. **Order & duplicate preservation:** `exact_list_ordered` checks exact sequence & multiplicity; `exact_multiset_unordered` checks sorted multiset equality (duplicates strictly preserved).
5. **Deliberately wrong-answer, malformed-output, and timeout verification:**
   - `checker.py --self-test`: 37 synthetic tests pass (validates scalar/ordered/multiset/golden/empty/error passes, wrong answers, `timed_out=True` on `SIGTERM` `-15` and `SIGKILL` `-9`, `rc=124` without deadline classified as `CRASH`, unclosed/extra/double brackets, trailing/leading commas, unbalanced parens, unclosed strings, blank lines, NUL bytes, non-suppressed `is`/`Error`/`thread` stdout, and `expected_error` signal/stdout guards).
   - `runner.py --self-test`: 12 focused tests pass (direct execution with `pgid==pid` and `sched_setaffinity==[0]`, `wait4` accounting, `SIGTERM` and ignored-`SIGTERM` -> `SIGKILL` process-group timeout termination and `TIMEOUT` classification, primary/helper/warmup input corruption rejection before execution, per-case warmup recording, wrong-answer/malformed-output rejection, and incremental record preservation across mid-run abort).
   - Live binary wrong-answer test (`fib(16)=987` checked against `fib_15` oracle `610`): rejected on both VM and WAM (`verdict=FAIL`, `detail=line 0 expected [610], got ['987']`; see [pilot_verify_manifest.log](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/pilot_verify_manifest.log)).

---

## 3. Metrics, Thresholds, Sampling Design, and Validity Rules

### 3.1 Metrics

- **Primary metric:** End-to-end **wall-clock time** (`wall_s`, `time.monotonic()`) per single-child invocation with file-backed `stdout`/`stderr`.
- **Secondary metrics:**
  - **CPU time:** `cpu_s = user_s + sys_s` (`os.wait4` `ru_utime + ru_stime`).
  - **Peak RSS:** `rss_kib` (`os.wait4` `ru_maxrss`), plus minor/major faults and voluntary/involuntary context switches.
- **Derived / workload-specific metrics:**
  - **Throughput:** facts/s, answers/s, or iterations/s (computed from `wall_s` and fixed input count).
  - **First-answer proxy:** end-to-end `once` invocation time, including startup and output, compared with all-answer `collapse` (e.g., `comp_c4_branch_search_once` vs `comp_c4_branch_search_all`, plus `comp_c1_startup_empty` and `comp_c1_repeated_100q` for startup amortization). Isolated first-answer latency requires internal instrumentation and is not established by this proxy.

### 3.2 Practical Difference Threshold

- **Predeclared practical difference threshold:** **5.0%** on the paired `VM / WAM` wall-time ratio (i.e. `[0.95, 1.05]` equivalence band around `1.0`).
- For Ticket 67 reporting, a backend is declared to have a meaningful advantage on a cell only when **both** backends complete correctly (`PASS`) and the 95% block-resampled uncertainty interval for the paired ratio lies strictly outside `[0.95, 1.05]`.

### 3.3 Predeclared Pair Count from Pilot Variability

Five alternating pilot pairs were measured across representative medium cases ([pilot_var.log](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/pilot_var.log)):

| Pilot Case | VM Median (s) | VM CV | WAM Median (s) | WAM CV | Paired Ratio (`VM/WAM`) Median | Ratio CV |
| --- | --- | --- | --- | --- | --- | --- |
| `fibsmart_50000` | `0.9904` | `2.17%` | `0.7123` | `8.34%` | `1.4054` | `8.98%` |
| `factorial_12000` | `0.3624` | `1.29%` | `0.6048` | `10.99%` | `0.6012` | `9.83%` |
| `foldallmatch_10000` | `0.1233` | `8.65%` | `0.9591` | `5.67%` | `0.1284` | `11.53%` |
| `peano_50` | `0.0716` | `7.08%` | `0.6840` | `8.96%` | `0.1027` | `12.03%` |
| `scale_10000` | `0.2190` | `3.51%` | `0.8031` | `1.30%` | `0.2720` | `4.53%` |

- Observed paired-ratio CVs under `powersave` range from `4.53%` to `12.03%`.
- **Predeclared fixed pair count:**
  - **Main 10-second matrix:** **$N = 10$ pairs per cell** ($\ge 7$, consisting of 5 independent 2-pair blocks, each balanced 1 `vm-first` + 1 `wam-first` in random order using `SCHEDULE_SEED = 640632026`, yielding exact 5/5 order balance). At CV $\approx 10\%$, $N=10$ yields standard error $\approx 3.2\%$ and 95% CI half-width $\approx 7.2\%$.
  - **Separate 120-second diagnostic cap cells (`*_diag120`):** **$N = 3$ pairs** (kept strictly separate from the 10-second primary matrix).

### 3.4 Warmup, Timeout, Interference, and Data Preservation Rules

1. **Per-case warmup exclusion:** Every selected case executes one warmup invocation per backend (`vm`, `wam` on that case's command, `pair = 0`, `sample_kind = "warmup"`, `is_warmup = true`, `order_mode = "warmup"`) immediately before its measured pairs (`pair = 1..N`), warming file page cache, shared libraries (`libpython3.13`, `torch`, `libswipl`), and CPU frequency state. All `pair = 0` (`is_warmup = true`) records are **strictly excluded** from all final estimates. Any optional `--session-warmup-id` input is likewise verified before execution and excluded (`pair = 0`).
2. **Pilot isolation:** All pilot logs and files (`pilot_*`) remain strictly separated and are **never** merged into final Ticket 66/67 estimates.
3. **Timeout & censoring rule:** Main matrix cases enforce `cap_s = 10.0s`; diagnostic cases (`*_diag120`) enforce `cap_s = 120.0s`. When the explicit `time.monotonic()` deadline expires, [runner.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/runner.py) sends `SIGTERM` to the child's process group (`-pgid`), waits `kill_grace_s = 5.0s`, escalates to `SIGKILL` on `-pgid` if the process ignored `SIGTERM` or stayed alive, reaps via `os.wait4`, and sets `timed_out = true` explicitly. [checker.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/checker.py) classifies `timed_out = true` as `TIMEOUT` regardless of signal exit code (`-15` or `-9`), while partial `stdout`/`stderr` files are preserved. Paired runtime ratios are computed **only** over measured pairs (`is_warmup = false`) where both backends return `PASS` (`ok = true`). Completion rates are reported explicitly alongside medians.
4. **Machine interference & repeat criterion:**
   - Every run executes under `herdr-heavy` (`flock`) and logs `/proc/loadavg` immediately before each child launch.
   - A sample is flagged as `interference_suspected` if `loadavg_1m_pre >= 2.0`, if an unscheduled heavy background process overlaps the run, or if a single sample exhibits $>3\times$ wall-time inflation with normal CPU time (`cpu_s / wall_s < 0.5` on a non-sleeping CPU workload).
   - **No original sample is ever deleted or overwritten.** If interference invalidates a block, the original flagged samples are preserved in `results.json`/`results.tsv` and a full fresh balanced 2-pair block is appended for replacement analysis, with both raw and interference-filtered summaries disclosed.
