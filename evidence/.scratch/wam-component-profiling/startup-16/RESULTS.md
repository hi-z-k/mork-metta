# Ticket 16: Reduce Cold Startup in the Embedded Core

All work, binaries, tests, and measurements are isolated under `.scratch/wam-component-profiling/startup-16/`. Shared repository code (`src/`, `vendor/scryer-prolog/`, `tests/`) and clean pinned directories (`phase-instrumentation/src-eec065f-plain/`, `target-plain-host/`) were left untouched.

## Provenance

- **Pinned app revision**: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- **Pinned Core revision**: `WAM-Core` `82d2901fbfd72a4cdb905237edfa822bfff82127`
- **Compiler & build flags**: `rustc 1.98.0 (88d9e12ae 2026-08-18)`, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, `cargo build --release --features wam --offline --jobs 2` under `herdr-heavy`
- **Baseline binary (`bin/mork-metta-baseline`)**: `sha256: 33303a61257cb094d5aeb1b8d9f9b8678095316cb3cba252003a05541065b44b` (built from clean `phase-instrumentation/src-eec065f-plain`)
- **Candidate binary (`bin/mork-metta-cand`)**: `sha256: 93b7bda7cf08c43e1163a765f63bd0a4372f9b2646ba97a53811758b3d772caa` (built from `src-eec065f-cand`, patch `patches/0001-embedded-startup-eec065f.patch`, `sha256: 104fd6d9c9ed49e825fc94d27900dcbb2389b10e9b63d842db4bd7789789f710`)
- **Probe binary (`target/release/startup_probe`)**: built from `src-eec065f-probe/src/bin/startup_probe.rs`
- **Host / CPU / Governor**: `taskset -c 0` (logical CPU 0), `governor = powersave`, `load1 < 2.0` gate enforced before every block (`herdr-heavy` serialized)

---

## Step 1 & Step 2: Fresh-Process Stage Timings and Library Ablation

Harness: `probe_bench.py` (`herdr-heavy`, `taskset -c 0`, 1 warmup + 10 balanced blocks per mode, `load1 < 2.0` gate).
Raw records: `runs/probe-step1-step2/{provenance.json,samples.jsonl,summary.json}`.

Command:
```bash
herdr-heavy python3 .scratch/wam-component-profiling/startup-16/probe_bench.py \
  --out-dir .scratch/wam-component-profiling/startup-16/runs/probe-step1-step2 \
  --blocks 10 --warmup 1 --load-limit 2.0 --wait-load-s 300 \
  --modes empty_main build build_lists build_lists_os build_lists_os_prelude wam_new \
          notop_build notop_lists notop_lists_os notop_lists_os_prelude \
          notop_lists_prelude_no_os notop_lists_minprelude_no_os \
          notop_lists_no_prelude_imports notop_os_prelude_no_lists
```

| Mode | Description | Median (ms) | 95% CI (ms) | Min..Max (ms) |
|---|---|---:|---|---:|
| `empty_main` | Empty Rust `main()` process baseline | 6.55 | [6.29, 6.66] | 6.11..6.87 |
| `build` | Default `MachineBuilder::default().build()` | 270.73 | [269.16, 273.38] | 266.96..275.48 |
| `build_lists` | Default `build()` + `use_module(library(lists)).` | 271.27 | [267.65, 280.09] | 264.32..335.61 |
| `build_lists_os` | Default `build()` + `lists` + `os` | 272.01 | [266.91, 274.37] | 265.64..280.51 |
| `build_lists_os_prelude` | Default `build()` + `lists` + `os` + `prelude.pl` | 348.02 | [342.42, 365.55] | 339.40..380.52 |
| `wam_new` | Unchanged `Wam::new()` (with hooks) | 351.15 | [344.54, 371.34] | 341.71..473.01 |
| `notop_build` | `with_toplevel(":- module('$toplevel', []).\n").build()` | 116.25 | [113.91, 118.12] | 112.50..144.00 |
| `notop_lists` | `notop_build` + `use_module(library(lists)).` | 115.80 | [114.83, 121.13] | 113.62..124.31 |
| `notop_lists_os` | `notop_build` + `lists` + `os` | 149.88 | [147.44, 156.68] | 145.34..171.47 |
| `notop_lists_os_prelude` | `notop_build` + `lists` + `os` + full `prelude.pl` | 221.61 | [220.29, 230.50] | 218.07..330.42 |
| `notop_lists_prelude_no_os` | `notop_build` + `lists` + full `prelude.pl` (no `os`) | 216.96 | [212.28, 226.92] | 210.19..237.36 |
| `notop_lists_minprelude_no_os` | `notop_build` + `lists` + `prelude.pl` w/o `charsio`/`between` | 188.55 | [186.47, 190.28] | 184.49..201.81 |
| `notop_lists_no_prelude_imports` | `notop_build` + `lists` + `prelude.pl` w/o all 3 `use_module`s | 187.98 | [186.09, 190.98] | 183.10..197.06 |
| `notop_os_prelude_no_lists` | `notop_build` + `os` + full `prelude.pl` (no `lists` in `user`) | 221.62 | [217.35, 224.53] | 215.22..227.02 |

### What `default_toplevel()` Contributes (from `inspect_predicates.txt` & WAM-Core `82d2901`)

1. **`user` predicates**: Default `src/toplevel.pl` (658 lines) exports only `repl/0` into `user` (`user_predicates` adds `repl/0` alongside `term_expansion/2` and `goal_expansion/2`). Its two `user:term_expansion/2` rules handle `:- op(Pri, Spec, [Op|...])` and `:- include(File)`, neither of which is used in `prelude.pl`, `lib/*.pl`, `examples/`, or `tests/`.
2. **Transitive module loads into `'$toplevel'`**: `toplevel.pl` loads `charsio`, `error`, `files`, `iso_ext`, `lambda`, `lists`, `si`, `os`, `format`, `$project_atts`, and `$atts` into `'$toplevel'` (19,908 bytes of `$toplevel` predicate listing in `inspect_predicates.txt`).
   - Because `default_toplevel` already compiled `lists` and `os`, `Wam::new()`'s `use_module(library(lists))` and `use_module(library(os))` appeared nearly free (~0.5 ms and ~0.7 ms) on the default path, while `MachineBuilder::default().build()` actually paid **270.73 ms**.
3. **Why `with_toplevel("")` panics and why `MIN_TOPLEVEL` works**: `WAM-Core 82d2901` (`src/machine/mod.rs:322-333`) calls `self.indices.modules.get(&atom!("$toplevel")).unwrap()/unreachable!()`. Passing `":- module('$toplevel', []).\n"` creates an empty `$toplevel` module cleanly; `loader.pl:140`'s `clause('$toplevel':started, _)` check on error paths falls cleanly into `builtins.pl:1091` (`'$no_such_predicate' -> '$fail'`) and prints/fails without error.
4. **Per-library ablation with minimal `$toplevel`**:
   - **`library(lists)`**: Already loaded by `project_attributes.pl` inside `load_special_forms()`. Importing `lists` into `user` takes **0 ms** (`115.80 ms` vs `116.25 ms`) and provides `append/3`, `member/2`, `length/2`, `foldl/4`, `maplist/2`, `maplist/3`, `nth0/3` needed by `prelude.pl` and `lower.rs`. **Keep.**
   - **`prelude.pl` unused `charsio` and `between`**: Neither `charsio` nor `between` predicates are referenced in `prelude.pl`, `lower.rs`, `mod.rs`, or `lib/*.pl`. Removing them (while keeping `library(iso_ext)` for `call_with_inference_limit/3` in `hyperpose_`, costing ~0.6 ms) saves **28.4 ms** (`188.55 ms` vs `216.96 ms`).
   - **`library(os)`**: When `toplevel.pl` is disabled, eager `use_module(library(os))` costs **+34.08 ms** (`149.88 ms` vs `115.80 ms`) because `os.pl` imports `charsio` (which pulls `between`, `dcgs`, `iso_ext`, `error`, `lists`) and `si`. Only Prolog-bridge code (`lib/lib_zar.pl` calling `os:argv/1`) uses `os`. Deferring `use_module(library(os))` to `Wam::ensure_os()` when Prolog-bridge/`os:` forms appear (matching `library(clpz)`'s existing `#+` gate) preserves `prolog_lib_zar.metta` and `callPredicate`/`succeedsPredicate` with `os:argv` while saving **33.06 ms** (`188.55 ms` vs `221.61 ms`) on all non-Prolog-bridge MeTTa runs without moving cost to non-bridge queries.

---

## Step 3 & Step 4: Candidate Implementation & Correctness Verification

Changes in `src-eec065f-cand/` (`patches/0001-embedded-startup-eec065f.patch`):
- `src/wam/mod.rs`: `EMBEDDED_TOPLEVEL = ":- module('$toplevel', []).\n"` via `MachineBuilder::default().with_toplevel(EMBEDDED_TOPLEVEL)`, `os: bool` + `ensure_os()`, `expr_needs_os`, `expr_needs_clp`, keeping `use_module(library(lists)).`, `MorkHooks::default()`, `PyHostHooks::default()`, and `consult_module_string("user", include_str!("prelude.pl"))`.
- `src/wam/prelude.pl`: removed unused `:- use_module(library(charsio)).` and `:- use_module(library(between)).`; kept `:- use_module(library(iso_ext)).`.
- `tests/wam_startup_correctness.rs`: added 6 correctness tests covering empty source, constant queries, first & second queries, `collapse` & `hyperpose`, `lib_zar` import & direct `os:argv`/`argv`/explicit `between` import, CLP (`#+`), bad sources (parse error, `$space_error`, missing import, bad `callPredicate`, post-error recovery), and two-machine isolation (`&self` atoms, rules, `bind!` state).

### Verification Results (after final edit, `--release --features wam`, `herdr-heavy`)

- `rustfmt --edition 2024 --check` on modified candidate files (`src/wam/mod.rs`, `tests/wam_startup_correctness.rs`): clean (`exit 0`).
- `cargo clippy --features wam --lib --tests`: 0 warnings in modified candidate code (2 pre-existing warnings in `src/wam/mod.rs:66,708` from `eec065f`).
- `--lib wam::`: **33 passed; 0 failed** (including `wam_import_lib_and_direct_paths`).
- `--test wam_startup_correctness`: **6 passed; 0 failed**.
- `--test wam_install`: **2 passed; 0 failed**.
- `--test wam_smoke`: **2 passed; 0 failed**.
- `--test wam_metta`: **33 passed; 0 failed**.
- CLI `examples/prolog_lib_zar.metta` (`--wam` run from `src-eec065f-cand/`): identical output `[True]`, `[True, True]`, `[true]` on baseline and candidate.
- `golden_harness` (`MORK_BACKEND=wam --release --features wam`, run before final `rustfmt`-only reformat of `expr_needs_os`):
  - Baseline `src-eec065f-plain`: `total=103 PASS=92 FAIL=1 TIMEOUT=8 CRASH=2` (failures: `["python", "torch"]`, because `python-bridge` feature is not enabled).
  - Candidate `src-eec065f-cand`: `total=103 PASS=92 FAIL=1 TIMEOUT=8 CRASH=2` (identical failing list `["python", "torch"]`; 0 new failures/timeouts/crashes).

---

## Step 6: Matched 3-Way Benchmark (`runs/matched-3way-20261216/`)

Harness: `bench_startup.py` (`herdr-heavy`, `taskset -c 0`, 1 warmup + 12 measured balanced blocks covering each of the 6 role permutations twice, `load1 < 2.0` gate before every block, `governor = powersave`, `timeout = 120.0s`).
Raw records: `runs/matched-3way-20261216/{provenance.json,samples.jsonl,summary.json,raw/{stdout,stderr}/*}`.

Command:
```bash
herdr-heavy python3 .scratch/wam-component-profiling/startup-16/bench_startup.py \
  --out-dir .scratch/wam-component-profiling/startup-16/runs/matched-3way-20261216 \
  --blocks 12 --warmup 1 --load-limit 2.0 --wait-load-s 600
```

- **Gate & execution**: `195` total invocations (`180` measured), `max load1_before_block = 1.979`, `max load1_after_sample = 1.979`, `post_sample_load >= 2.0 count = 0`, `non_zero_exit = 0`, `oracle_pass_all = true`, semantic equivalence `true` on all 5 cases.

### Wall Time (Process Exit) & Time to First Answer

| Case | Metric | `baseline_wam` Med (ms) | `cand_wam` Med (ms) | `vm` Med (ms) | `base / cand` [95% CI] | `vm / cand` [95% CI] |
|---|---|---:|---:|---:|---|---|
| `cold_empty` | Exit wall | 381.48 | 202.51 | 8.47 | **1.884x** `[1.844, 1.926]` | 0.042x `[0.041, 0.043]` |
| `first_const` | Exit wall | 382.23 | 204.58 | 8.39 | **1.868x** `[1.827, 1.939]` | 0.041x `[0.040, 0.043]` |
| `first_const` | 1st answer | 380.52 | 203.50 | 7.56 | **1.870x** `[1.828, 1.941]` | 0.037x `[0.036, 0.039]` |
| `collapse_basic` | Exit wall | 376.17 | 202.03 | 8.53 | **1.862x** `[1.833, 1.918]` | 0.042x `[0.040, 0.044]` |
| `collapse_basic` | 1st answer | 374.46 | 200.92 | 7.69 | **1.864x** `[1.835, 1.922]` | 0.038x `[0.036, 0.040]` |
| `countdown_5000` | Exit wall | 380.17 | 206.64 | 40.02 | **1.840x** `[1.779, 1.851]` | 0.194x `[0.188, 0.199]` |
| `countdown_5000` | 1st answer | 378.62 | 205.61 | 38.79 | **1.841x** `[1.782, 1.854]` | 0.189x `[0.183, 0.194]` |
| `inc_rule_20000` (ctrl) | Exit wall | 1043.38 | 863.12 | 229.47 | **1.209x** `[1.167, 1.228]` | 0.266x `[0.259, 0.269]` |
| `inc_rule_20000` (ctrl) | 1st answer | 1021.94 | 842.69 | 202.68 | **1.213x** `[1.172, 1.233]` | 0.241x `[0.233, 0.243]` |

### Peak RSS

- On `inc_rule_20000` (`bench_startup.py` `os.wait4` `ru_maxrss`): `vm = 28,212 KB`, `baseline_wam = 36,368 KB`, `cand_wam = 36,624 KB`.
- Caveat on `bench_startup.py` small-case `ru_maxrss`: `bench_startup.py` reported `24,848 KB` identically across all 3 roles on `cold_empty`, `first_const`, `collapse_basic`, and `countdown_5000` because the parent `python3` runner's RSS (~24.8 MB) floored child `ru_maxrss` via `fork`. A separate minimal-parent `os.wait4` check on `cold_empty` measured `vm = 11,904 KB`, `baseline_wam = 20,816 KB`, `cand_wam = 17,816 KB` (-3,000 KB).

---

## Step 5: Prepared Library Image

Because ~182 ms of Prolog boot compilation still remains after Step 2 (vs `8.47 ms` VM), a separate design note analyzing a prepared library image and its per-machine mutable rebinding constraints (`arena.code_index_tbl`, `f64_tbl`, `streams`, `dynamic` predicates, `global_variables`, `rng`, `TypedArenaPtr` literals, hooks) is recorded in [PREPARED_IMAGE_NOTE.md](PREPARED_IMAGE_NOTE.md). It is **not** implemented in this change.

---

## Decision & Caveats

- **Decision: Keep.**
  - Under the shared `PERFORMANCE-GUIDE.md` adoption rule (lower 95% CI bound `> 1.05x` vs baseline WAM, no new failures/golden regressions, control `inc_rule_20000` not slowed by `> 5%`), the candidate achieves **1.884x** `[1.844, 1.926]` on `cold_empty`, **1.870x** `[1.828, 1.941]` on `first_const` first answer, **1.864x** `[1.835, 1.922]` on `collapse_basic` first answer, **1.840x** `[1.779, 1.851]` on `countdown_5000`, and **1.209x** `[1.167, 1.228]` on the `inc_rule_20000` control.
  - Time to first correct answer improves by the exact ~177–179 ms saved in `Wam::new()`, confirming no startup cost was shifted onto first queries for MeTTa workloads.
- **Caveats**:
  1. **CPU governor**: Host scaling governor was `powersave` on `cpu0`.
  2. **VM gap remains**: Candidate WAM (`202.51 ms` cold empty) remains ~24x slower than the VM (`8.47 ms`) because `WAM-Core` still compiles `builtins`, `loader`, `attributed_variables`, `project_attributes`, `lists`, `iso_ext`, and `prelude.pl` on every `Wam::new()`.
  3. **Lazy `library(os)` caveat**: Programs that dynamically construct Prolog-bridge or `os:` calls at runtime via `(parse ...)` + `(eval ...)` without any static Prolog-bridge symbol (`callPredicate`, `succeedsPredicate`, `assertzPredicate`, `retractPredicate`, `translatePredicate`, `import_prolog_function`, or `os:...`) in loaded source/eval AST would not trigger `ensure_os()` unless they explicitly call `use_module(library(os))`.
  4. **`golden_harness` feature scope**: `golden_harness` ran with `--features wam` (without `python-bridge`), reproducing the identical `92/103` pass count and `["python", "torch"]` failure list as unchanged `eec065f`; `golden_harness` ran on `cand` just prior to the `rustfmt`-only reformat of `expr_needs_os`, while `--lib wam::`, `wam_startup_correctness`, `wam_install`, `wam_smoke`, and `wam_metta` all ran and passed after the final format.
  5. **Small-case RSS floor**: See Peak RSS note above regarding `bench_startup.py`'s `24,848 KB` parent-`fork` floor vs the minimal-parent `cold_empty` check (`20,816 KB -> 17,816 KB`).

---

## Review Follow-up (`rev2`, 2026-12-17)

Addressed the two review findings in `src-eec065f-cand/` while preserving all prior artifacts (`bin/mork-metta-baseline`, `bin/mork-metta-cand`, `patches/0001-embedded-startup-eec065f.patch`, `runs/probe-step1-step2/`, `runs/matched-3way-20261216/`):

1. **Dynamic `parse`/`eval` & OS symbol detection (`src/wam/mod.rs`)**:
   - Expanded `expr_needs_os` beyond static bridge/`os:` tokens to cover runtime expression-construction/evaluation/host forms (`eval`, `parse`, `call`, `reduce`, `py-call`, `py-eval`), module-qualified `os` (`(: os ...)`), and all exported `library(os)` predicates (`argv`, `raw_argv`, `getenv`, `setenv`, `unsetenv`, `shell`, `pid`), recursively across `Wam::load_from_dir` (including preloaded `import!`s) and `Wam::eval`.
   - Kept lazy `library(os)` instead of eager `use_module(library(os))` in `Wam::new()` because covering `parse`/`eval`/`call`/`reduce`/`py-call`/`py-eval`, `os`, and `library(os)` exports closes the dynamic-call gap without giving up the ~33 ms cold-start savings on ordinary MeTTa programs; if a program uses `parse`/`eval`, `os` loads once before evaluation.
2. **Checked `ensure_os()` / `ensure_prolog_module()` (`src/wam/mod.rs`)**:
   - Replaced the fire-and-forget `ensure_os()` (and duplicated `clpz` / `lists` query loops) with `ensure_prolog_module(machine, loaded, module_query) -> Result<(), WamError>`, which returns `Err` on `LeafAnswer::False`, `LeafAnswer::Exception`, `Err`, or empty answers and sets `*loaded = true` **only after** the import succeeds.
   - `Wam::load_from_dir` also parses forms and preloads `import!`s before checking `#+` / `ensure_os()`, preserving parse and missing-import error precedence.
3. **Candidate `rev2` artifacts & verification (after final edit, `--release --features wam`, `herdr-heavy`)**:
   - **Candidate binary (`bin/mork-metta-cand-rev2`)**: `sha256: b9cbee6455af07e3bbc3b96237b04890d674623f2a462ab3f52ddab255747943`
   - **Patch (`patches/0002-embedded-startup-eec065f-rev2.patch`)**: `sha256: 4c225427b0365554d9c24ba6c5067dccb498c753071a58e023879af054056f6e`
   - `rustfmt --edition 2024 --check` on `src/wam/mod.rs` and `tests/wam_startup_correctness.rs`: clean (`exit 0`).
   - `cargo clippy --features wam --lib --tests --offline --jobs 2`: 0 warnings in modified candidate code (2 pre-existing `eec065f` warnings at `src/wam/mod.rs:66,758`).
   - `--lib wam::`: **35 passed; 0 failed** (including `ensure_prolog_module_sets_loaded_only_after_success_and_retries_after_failure` and `expr_needs_os_detects_dynamic_parse_eval_and_direct_os_forms`).
   - `--test wam_startup_correctness`: **9 passed; 0 failed** (including `dynamic_parse_eval_os_and_clp_work_across_load_eval_and_imports`, `dynamic_os_and_import_errors_preserve_semantics`, and `baseline_vs_candidate_binary_parity` across 18 baseline-vs-candidate CLI cases).
   - `--test wam_install`: **2 passed; 0 failed**.
   - `--test wam_smoke`: **2 passed; 0 failed**.
   - `--test wam_metta`: **33 passed; 0 failed**.
   - `golden_harness` (`MORK_BACKEND=wam --release --features wam`): `total=103 PASS=92 FAIL=1 TIMEOUT=8 CRASH=2` (identical `["python", "torch"]` failure list as baseline `eec065f`).
4. **Matched 3-Way Benchmark (`runs/matched-3way-rev2-20261217/`)**:
   - Command:
     ```bash
     herdr-heavy python3 .scratch/wam-component-profiling/startup-16/bench_startup.py \
       --cand-bin /home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/startup-16/bin/mork-metta-cand-rev2 \
       --out-dir /home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/startup-16/runs/matched-3way-rev2-20261217 \
       --blocks 12 --warmup 1 --load-limit 2.0 --wait-load-s 600
     ```
   - Gate & execution: `195` total samples (`180` measured), `max load1_before_block = 1.978`, `max load1_after_sample = 2.069` (`post_sample_load >= 2.0 count = 9`), `non_zero_exit = 0`, `oracle_pass_all = true`, semantic equivalence `true` on all 5 cases.
   - Results:
     - `cold_empty` wall: `base = 386.12 ms`, `cand = 207.23 ms`, `vm = 8.83 ms`, `base/cand = 1.863x [1.832, 1.896]`
     - `first_const` wall: `base = 388.88 ms`, `cand = 209.11 ms`, `vm = 8.98 ms`, `base/cand = 1.860x [1.821, 1.897]` (1st answer: `387.01 ms -> 207.76 ms`, `1.863x [1.824, 1.900]`)
     - `collapse_basic` wall: `base = 387.60 ms`, `cand = 209.67 ms`, `vm = 8.46 ms`, `base/cand = 1.849x [1.809, 1.898]` (1st answer: `385.76 ms -> 208.32 ms`, `1.852x [1.812, 1.899]`)
     - `countdown_5000` wall: `base = 396.10 ms`, `cand = 217.13 ms`, `vm = 41.09 ms`, `base/cand = 1.824x [1.775, 1.897]` (1st answer: `394.16 ms -> 215.90 ms`, `1.826x [1.776, 1.899]`)
     - `inc_rule_20000` (ctrl) wall: `base = 1064.08 ms`, `cand = 894.15 ms`, `vm = 231.95 ms`, `base/cand = 1.190x [1.161, 1.222]` (1st answer: `1042.91 ms -> 873.46 ms`, `1.194x [1.165, 1.227]`)
