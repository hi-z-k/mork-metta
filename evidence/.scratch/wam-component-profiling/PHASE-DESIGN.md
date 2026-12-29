# Phase instrumentation design (WAM + VM, pinned eec065f)

Status: **design only**. No source/build changes and no heavy runs were performed. This document specifies an exact, low-overhead, native phase-measurement design to implement later in a **separate isolated experimental artifact** (not the main checkout). Verified against actual pinned `eec065f` source (`eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`, "Fix temporary variable collisions when loading WAM facts"). **No timed build yet.**

## 0. Goal and non-goals

Goal: directly measure native wall-clock cost of **startup, loading, query lowering/compile, execution, and formatting** for the **current WAM** and **current VM** paths on pinned `eec065f` source, with output correctness checks and overhead controls.

Non-goals:
- No historical-WAM in-process instrumentation (historical binary is a different codebase/revision; only whole-process/external profiling is comparable there).
- No Callgrind/instruction-count substitution for native wall time (Callgrind remains a path-attribution tool; see ticket 08).
- No optimization work.
- No changes to default behavior/output when instrumentation is disabled.

## 1. Existing evidence and historical limitations (inputs)

Read for this design: `.scratch/wam-component-profiling/COMPONENTS.md`; issues `07`-`10`; `.scratch/wam-component-profiling/phase-probes/RESULTS.md`; `.scratch/wam-component-profiling/HANDOFF.md`; `.scratch/wam-component-profiling/RESULTS.md`; `.scratch/wam-core/benchmark-63/callgrind-02/REPORT.md`; `.scratch/wam-timeout-fixes/diagnostics/full-profile/REPORT.md` (+ `provenance.json`, patches).

| Evidence | What it measures | Limitation for this question |
|---|---|---|
| `phase-probes` (`run_phase_probes.py`, run `20261213T140536Z`) | Whole-process native wall/CPU/RSS for cold-single vs batch-N (`(+ i 0)`, 10 distinct queries), WAM+VM+historical, oracle-checked. | No in-process phase boundaries; VM wall inflated in primary run (CPU ok); algebraic residual is explicitly not a measured phase. |
| `full-profile` (cc8207d app, WAM-Core 82d2901, instrumented patch) | WAM-only scoped counters (`Wam::new`, `add_clauses`, `run_query`, MORK encode/lookup/insert/verify) in isolated plain+instrumented binaries; byte-equal stdout parity on completed pairs. | WAM-only; older app pin (`cc8207d`) not `eec065f`; instrumentation lived in WAM-Core/app patch with Prolog-visible `$prof_*` hooks and many counters (broader than needed); some counters nested inside execution (MORK hooks) so they are sub-breakdowns, not additive to top-level phases unless scoped by convention. |
| `callgrind-02` | Instruction counts for `Wam::new` vs `Wam::eval`/query under Callgrind (compatible build). | Instruction counts, not native wall time; different build/env; no VM phase split. |
| `src/profile.rs` (`ProfileGuard`, feature `profile`) | Per-function inclusive/self wall time + `/proc/self/statm` "VMem growth" + interning/HashMap overhead. | Function-level profiler, not named phase contract; allocates/interns strings; reads procfs; uses thread-locals with stack; can nest (by design) and is unsuitable as a low-overhead phase oracle. VM-only call site today (`print_profile_summary` in `main.rs:67`, behind worker thread). |
| `baseline-run` / `RESULTS.md` / benchmark-63 | Whole-process timings/correctness matrices. | No phase attribution. |

Historical limitations to carry into the design:
- **Double-parse in WAM CLI path is real and must be preserved**: at eec065f `run_source` parses with `parse_forms(src)?` then constructs `Wam::new()` then calls `wam.load(src)?`, and `load()` delegates to `load_from_dir()` which parses again with `parse_forms(src)?` (`src/wam/mod.rs:637-650`, `:96-98`, `:100-334`). Imported `.metta` targets are also read and loaded through `load_from_dir()` recursively (`:556-604`, call at `:599`), so import parsing/loading is part of real behavior. A phase probe must **record both parse passes** (separately or as two calls of the same phase kind) and must **not** introduce a `load_parsed` optimization / behavior change.
- **VM load/execution entanglement**: `Runtime::load_file()` delegates to `eval::io::load_metta_file()` (`src/lib.rs:88-96`, `src/eval/io.rs:191-395`). `load_metta_file()` scans spans, splits data/slow forms, parallel-parses data atoms, bulk-inserts data atoms, then processes slow forms sequentially. Slow-form handling parses each form and then calls `process_top_form()` (`:385-395`, `:430-475`). `process_top_form()` does **`add_atom` only** for definitions (`:460-465`) and executes runnables via `eval_with_state(..., None)` returning the first result (`:466-473`). There is no existing "load definitions only, then run query" API matching WAM's shape.
- **Formatting boundary differs**: WAM `run_source` formats inside eval collection by calling `show()` and joining results per runnable (`:651-657`) before returning `Vec<String>`; VM `main` formats after `load_file()` returns via `Atom::to_sexpr_string()` (`src/main.rs:55-59`).
- **Startup is not one thing**: process/CLI/startup thread spawn, runtime construction (`Runtime::with_space` / `Wam::new()`), and WAM prelude/module loading are distinct. The existing binaries conflate process startup and runtime init. VM also runs in a named worker thread (`main.rs:45-68`).
- **No direct historical parity for phase timers**: frozen historical WAM cannot be instrumented in this tree. Historical comparison remains whole-process/callgrind only.
- **Nested/interleaved timer double-counting risk**: `ProfileGuard` nests by pushing child duration to parent; a naive phase guard reused for sub-phases would double-count if both parent and child are summed. The new design must make top-level reported phases disjoint and use nonoverlap timestamps when parse/eval/format interleave.
- **Backend-native phases are not necessarily equivalent**: WAM has explicit query-lower/compile and per-answer decode opportunities; VM interleaves slow-form parse/install/eval inside file loading and has no WAM-style query-lower phase. Reports must not claim cross-backend phase equivalence beyond named intent.

## 2. Pinned source / artifact contract (ticket 07 alignment)

Implement in an isolated artifact only:

```
.scratch/wam-component-profiling/phase-instrumentation/
  README.md
  DESIGN-REF.md                # symlink/copy note pointing to this design
  patches/
    eec065f-app-phase.patch    # app-only instrumentation (preferred)
  scripts/
    build_plain.sh
    build_instrumented.sh
    run_phase_matrix.py        # runs plain+instrumented, checks parity/overhead
  manifests/
    probes.tsv                 # probe id, backend, input path, expected stdout hash/path
  inputs/                      # tiny deterministic .metta probes (checked in)
  results/<run-id>/
    provenance.json
    samples.jsonl              # one row per process invocation
    phases.jsonl               # one row per phase sample (instrumented runs only)
    stdout/<sample>.out
    stderr/<sample>.err
    report.md
```

Pin/provenance (must be recorded in `provenance.json` for every run):
- app rev: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` (pinned baseline per tickets/components).
- WAM-Core rev: `82d2901fbfd72a4cdb905237edfa822bfff82127` (current WAM baseline; no Core change in this design).
- image: `localhost/mork-parity@sha256:...` (digest-pinned; reuse the parity image used by baseline/phase-probes unless a recorded reason requires another).
- toolchain: container rustc/cargo, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, release profile, `--features wam` for WAM-capable binary.
- CPU/affinity/OS/container id, `taskset` core, load-average snapshot before/after.
- exact command lines, input SHA256, plain/instrumented binary SHA256, patch SHA256.

Isolation rules:
- Build from clean checkouts under the artifact (or `/tmp` inside container) at pinned rev; apply patch only there.
- Never modify `/home/hi-z-k/Projects/mork-metta` source, `Cargo.lock` in main checkout, or existing benchmark runners.
- Run heavy builds/runs via `herdr-heavy` (per AGENTS.md).
- Do not treat instrumented binary timings as production timings; plain binary is the timing/control binary.

## 3. Measurement primitive (low overhead, no double counting)

Add a tiny app-local module, compiled only with `cfg(feature = "phase_profile")`:

- new file: `src/phase_profile.rs` (app patch only; no WAM-Core patch needed for the top-level phases).
- Cargo feature: `phase_profile = []` (off by default; no dependency changes).
- optional env gate: `MORK_PHASE_PROFILE=1` enables emission; counters still compile when feature is on but emission can be skipped. Prefer compile-time feature for zero overhead in plain builds.

Data model (fixed-size, no alloc in hot path):

```rust
#[repr(u8)]
#[derive(Copy, Clone)]
pub enum Phase {
    Startup = 0,          // runtime/machine construction
    SourceRead = 1,       // file read / mmap+scan boundary (optional sub-phase; see §4)
    Parse = 2,            // parse source/forms
    LoadCompileInstall = 3, // defs/facts/type processing/lowering/install into runtime/machine
    QueryLowerCompile = 4,  // per-query lowering/compile/add_clauses before execution
    Execute = 5,          // evaluation / machine run_query
    Format = 6,           // result-to-string / line assembly / answer decode
    _Count = 7,
}

pub struct PhaseStats { pub ns: u64, pub calls: u32 } // Copy, no heap
```

Storage:
- `thread_local! { static PHASE_NS: Cell<[u64; N]>; static PHASE_CALLS: Cell<[u32; N]>; static ACTIVE: Cell<u8>; }`
- `ACTIVE` holds `NO_PHASE = 0xFF` or the active exclusive phase index.
- **Thread-local / same-thread rule**: VM workload runs on the named `eval-worker` thread in `main.rs`; phase counters are thread-local, so VM emission must happen on that same worker thread (or snapshot handed out explicitly). Do not emit from main thread after joining unless the snapshot was transferred.

API (manual start/stop, not nested RAII):

```rust
pub fn start(p: Phase) -> PhaseToken; // debug_assert ACTIVE==NO_PHASE; sets ACTIVE=p; returns start Instant/u64
pub fn stop(tok: PhaseToken);          // debug_assert ACTIVE==tok.phase; adds elapsed to that phase only; clears ACTIVE
pub fn record(p: Phase, ns: u64);      // for measured blocks where start/stop is awkward; same non-nesting rule
pub fn snapshot() -> PhaseReport;      // fixed array copy
pub fn emit_jsonl_stderr(report: &PhaseReport, meta: &PhaseMeta); // one JSON line at end, stderr/sidecar
```

No-double-counting / interleaving rules (normative):
1. **Only top-level phases are started/stopped.** `SourceRead`/`Parse`/`LoadCompileInstall` are top-level load sub-phases *only when the caller uses the split instrumentation*; otherwise `LoadCompileInstall` may represent the whole load boundary and the unused sub-phases remain zero. Never record both a whole-load phase and its sub-phases for the same work.
2. **Exclusive invariant**: `start` panics in debug / returns no-op in release if another phase is active. This prevents accidental nesting.
3. **Nonoverlap timestamps for interleaved work**: when parse/eval/format interleave (VM slow-form parse then eval; WAM `run_query` answer then `back()` decode), stop the current phase before starting the next and restart after. Accumulate into the same phase bucket via `calls += 1` / `ns += elapsed`. No overlapping intervals are ever attributed to two phases.
4. **No child-to-parent subtraction**. Counters are additive per phase only.
5. **No allocation / no procfs / no string interning** in `start/stop/record`.
6. **One emission point** at process end (or after probe completes), outside timed phases.
7. **Phase timers measure in-process regions only**. Process wall/CPU/RSS remains the outer truth from the runner (`wait4`/monotonic) as in phase-probes.

Schema / output contract (instrumented runs):
- `phases.jsonl` row kind `phase_sample`: one row per process invocation/probe sample. Required fields: `schema` (`wam.phase_sample.v1`), `run_id`, `git_rev`, `backend` (`wam`|`vm`), `binary` (`plain`|`instrumented`), `probe`, `input_sha256`, `exit_code`, `timed_out` (bool), `stdout_sha256` (or null on timeout/error), `stderr_sha256`, `phase_profile_present` (bool), `phases` (object of `Phase -> {ns,calls}` for all known phases), `process_wall_ns` (runner), `process_user_ns`, `process_sys_ns`, `maxrss_kb`.
- `samples.jsonl` row kind `process_sample`: runner-observed `wait4`/monotonic wall, command, timeout, oracle verdict, partial-output flags.
- Error/timeout/partial outputs: keep raw stdout/stderr files. If timed out or nonzero exit, record `oracle_pass=false`, keep any emitted phase row as `partial=true` (or omit if absent) and exclude from timing medians; never synthesize missing phase values.
- `unmeasured_residual_ns = process_wall_ns - sum(phases[*].ns)` is computed by the report generator and may be negative only within timer-granularity tolerance; large positive residual means unmeasured work (CLI/thread spawn/IO/proc/OS). Residual is **not** a phase.

Overhead control:
- Plain build: feature disabled => all calls compile to nothing (inline empty functions / dead cfg).
- Instrumented build: feature enabled.
- Report overhead as median(instrumented plain-probe process wall / plain plain-probe process wall) over >=5 pairs, same inputs/binary flags except feature. Also report phase-sum residual. Instrumented timings are not production timings; no timed build claim in this design.

## 4. Phase boundaries by backend

The implementation must expose callable boundaries. Do **not** rely on `main.rs`'s current black-box paths for phase attribution; add library-level probe entry points used by a small bench driver (in artifact, can be `examples/` or `benches/` or a `[[bin]]` under artifact-only patch).

### 4.1 VM (default runtime / MorkSpace path)

Relevant current boundaries (verified at eec065f):
- runtime startup: `Runtime::with_space(Box::new(mork_metta::space::MorkSpace::new()))` (`src/main.rs:51-56` inside worker thread; `src/lib.rs:48-52` constructor). Includes `MorkSpace::new()`, `FnTable::with_space`, `register_builtins`.
- source/load: `Runtime::load_file(&path)` (`src/lib.rs:88-96`) -> `eval::io::load_metta_file` (`src/eval/io.rs:191-395`).
- parse/scan/load internals (order must be preserved):
  1. open+mmap+`bytes` (`:198-207`)
  2. span scan collecting `(start,end,is_bang,start_line)` (`:208-303`)
  3. split into `data_indices` / `slow_indices` by `!`/`is_data_form` (`:305-317`)
  4. parallel parse of data atoms with rayon (`:319-359`)
  5. bulk insert data atoms via `add_atoms_bulk` (`:361-364`)
  6. sequential slow path: reconstruct UTF-8 `content`, then for each slow form call `process_form` which parses (`parse_forms`) then dispatches to `process_top_form` (`:366-395`, `:430-450`)
- definition install: `process_top_form` for `Definition` does `expr_to_atom`, `add_atom`, returns `Ok(None)` (`:460-465`). **Definitions are `add_atom` only; do not claim `compile_definition`/cache in this path.**
- runnable execution: `process_top_form` for `Runnable` calls `eval_with_state(&expr, env, funcs, None)` and returns first result (`:466-473`).
- formatting: `main.rs` prints `result.to_sexpr_string()` after `load_file()` returns (`:57-59`), on the same worker thread.

Proposed VM phase mapping (disjoint, per probe run; backend-native, **not equivalent to WAM phases**):

| Phase | Start | Stop | Notes |
|---|---|---|---|
| `Startup` | before `Runtime::with_space(...)` | after it returns | Includes `MorkSpace::new`, `FnTable::with_space`, `register_builtins`. Excludes thread spawn and arg parsing. |
| `SourceRead` | before `File::open`/mmap in `load_metta_file` | after mmap/map + bytes/span scan inputs ready | Optional split. If not split, leave zero and attribute to `LoadCompileInstall`/`Parse` per chosen boundary; do not double-count. |
| `Parse` | around span scan/data-form parse/slow-form `parse_forms` regions | after parsed atoms/forms ready, before mutation/eval | **Interleaved with eval on slow path**: for each slow form, record `Parse` around `parse_forms` only, stop, then record `LoadCompileInstall` or `Execute`. Data-form parallel parse is a Parse region ending before bulk insert. Use nonoverlap timestamps; preserve existing order. |
| `LoadCompileInstall` | before `add_atoms_bulk` / definition `add_atom` install | after install completes | Includes `add_atoms_bulk` and definition `add_atom` only (eec065f). No `compile_definition` claim. |
| `Execute` | before `eval_with_state(...)` for a runnable | after it returns first/collected result(s) | Runnable-in-file execution only. Do not include formatting. |
| `Format` | before `Atom::to_sexpr_string()` / output line assembly | after string produced | Formatting only; excludes `println!` IO unless separately measured. |

VM API/boundary changes (artifact patch, minimal, no behavior change):
1. Instrument `load_metta_file` with cfg-gated nonoverlap phase calls at the exact existing blocks; **do not reorder** scan/data insertion/slow-form execution. Preferred shape is small internal helpers or inline start/stop blocks around existing code:
   - scan/read region (`SourceRead` optional) -> span scan may be counted as `Parse` or `SourceRead` but pick one.
   - parallel data parse (`Parse`) then bulk insert (`LoadCompileInstall`) - naturally disjoint.
   - slow path: for each slow form, `Parse` around parse, then `LoadCompileInstall` for definition add_atom, or `Execute` for runnable eval. Because slow forms interleave parse+install/eval by design, use nonoverlap timestamps per form.
2. Add a probe driver that can run **load-only** (file with no `!` runnables) and **load+run** (file with one or N runnables) so loading and execution can be separated. This is required because current VM CLI mixes them; the driver must call the same library path and preserve order.
3. For "query lowering/compile" parity with WAM: record VM as `QueryLowerCompile = 0, calls = 0` and document that VM has no separate query-lowering phase; do not fake it.
4. **Thread-local emission**: keep counters thread-local and emit the phase JSON record on the same worker thread that executed the VM workload (inside the spawned eval worker), before thread exit. Main thread must not assume counters are visible.

### 4.2 WAM (`--wam` / `wam::run_source` path)

Relevant current boundaries (verified at eec065f):
- startup/init: `Wam::new()` (`src/wam/mod.rs:66-96`) builds machine, sets hooks, runs `use_module(library(lists))` and `use_module(library(os))`, consults `prelude.pl`.
- load entry: `Wam::load(src)` delegates to `load_from_dir(src, ".")` (`:96-103`).
- `load_from_dir` order (must be preserved): CLP scan (`src.contains("#+")` then `use_module(library(clpz))` query drain, `:101-107`) -> `parse_forms(src)?` (`:107`) -> collect/preload imports (recursive `load_from_dir` per imported file, `:108-120`, `:556-604`) -> collect imported_prolog_funcs/translator rules/dynamic import flags (`:121-145`) -> collect type sigs (`:146-159`) -> collect equation defs / extend `translator_eqs` (`:160-168`) -> collect dynamic names / partition dyn defs (`:170-214`) -> build asserts (facts, specializations, equation-as-fact when `matches_equations`, dyn defs) using one `assert_lowerer` (`:216-255`) -> lower rules/aux + optional `match-types` rule, sort, assemble clauses, add dynamic dispatch clauses (`:257-299`) -> `machine.add_clauses(clauses)?` (`:320`) -> if asserts non-empty: add `$qN` assert query clause and run it, checking each item (`:321-333`).
- query lower/compile: `Wam::eval(e)` (`:306-399`) collects/preloads imports, updates imported-prolog/translator metadata, increments query id, computes dynamic defs, lowers body goals, builds clause, takes aux clauses, `machine.add_clauses(cl)`.
- execution: `self.machine.run_query(&query)` loop (`:383-399`).
- result decode/format: `back(term)?` per answer inside eval loop (`:388` / back at `:343`); `show()`/join in `run_source` per runnable (`:651-657`).
- `run_source`: parses once (`parse_forms(src)?`), creates `Wam::new()`, then calls `wam.load(src)?` which parses again inside `load_from_dir`; then evaluates runnables from the already-parsed `forms` (`:637-650`). **This double parse is intentional/real and must be preserved.**

Proposed WAM phase mapping (disjoint, backend-native; **not equivalent to VM phases**):

| Phase | Start | Stop | Notes |
|---|---|---|---|
| `Startup` | before `Wam::new()` | after returns | Includes lists/os module loads + prelude consult. |
| `Parse` | before each `parse_forms(src)` / `parse_forms(&imported_src)` actually executed by preserved paths | after forms AST ready | **Record both parse passes** in `run_source` (the explicit parse and the parse inside `load`/`load_from_dir`), and record import parses too when they occur. No `load_parsed` optimization. Use call counts to distinguish. |
| `LoadCompileInstall` | around load work that is not parse/execute/assert-query-run | after install step completes | Covers CLP scan/import-dir resolution/read orchestration metadata passes, sig/def collection, lowering, `add_clauses`. Preserve existing order. Do **not** count CLP/import preload file parse as LoadCompileInstall; count those parses as `Parse`. |
| `QueryLowerCompile` | at `Wam::eval` entry after metadata/import handling as chosen, before lowering/body compile | after `self.machine.add_clauses(cl)?` returns, before `run_query` | Includes query lowering, aux clause collection, clause add. Metadata/import side effects before lowering may be counted as `LoadCompileInstall` or a documented pre-query setup slice, but pick one boundary and keep it disjoint. |
| `Execute` | before `self.machine.run_query(...)` | after answer loop completes | Includes engine execution and answer iteration overhead. Assert-query execution during load (`run_query("$qN")`) is also `Execute` with metadata `kind=load_assert` (not LoadCompileInstall), preserving disjointness by machine action. |
| `Format` | before `back(term)` / before `show()` formatting | after formatted string/Expr ready | `back()` happens per answer; use **nonoverlap timestamps** around each `back()` inside the answer loop (stop Execute, start Format, stop Format, continue Execute). `show()`/join in `run_source` is also `Format`. Do not nest. |

WAM API/boundary changes (artifact patch, minimal, no behavior change):
1. **No `load_parsed` optimization.** Keep `run_source` double-parse and `load_from_dir` parse behavior intact. Instrument by adding cfg-gated phase start/stop around the existing parse calls and around load/eval regions.
2. Preserve CLP scan/import dir order exactly. Instrumentation may add timestamps around the CLP scan block, import preload loop, and parse calls, but must not reorder checks/loads.
3. In `load_from_dir`, classify work by machine action with nonoverlap timestamps: `Parse` for `parse_forms`; `LoadCompileInstall` for collection/lowering/add_clauses; `Execute` for assert-query `run_query` drain; `Format` not expected here except any explicit decode if added later.
4. In `eval`, wrap lower/compile/add_clauses as `QueryLowerCompile`; wrap `run_query` iteration as `Execute`; wrap each `back()` as `Format` using nonoverlap timestamps.
5. In `run_source`, record first parse, startup (`Wam::new`), load (which includes second parse), per-runnable eval, and per-runnable `show()`/join formatting.
6. Keep `MORK_WAM_DUMP` behavior unchanged (outside timed regions or accept as debug-only).

Concrete file targets for the eec065f artifact patch:
- `src/wam/mod.rs`: add cfg-gated phase calls in `run_source`/`load_from_dir`/`eval` without changing parse/load order.
- `src/phase_profile.rs` (new): counters/emission.
- `src/lib.rs`: `pub mod phase_profile;` behind cfg/feature.
- `src/main.rs`: emit phase report at end when feature enabled (after workload, before process exit); do not print to stdout.
- optionally `src/eval/io.rs` / `src/lib.rs`: VM boundaries as in §4.1.
- `Cargo.toml`: add `phase_profile` feature.

No WAM-Core changes required for these top-level phases. (The old full-profile patched WAM-Core for engine/MORK internal counters; that is optional follow-up evidence, not part of the minimal top-level design.)

## 5. Probes and correctness oracles

Use tiny deterministic probes in `inputs/` (artifact-owned). Every probe has an expected stdout file/hash and exit code.

Minimum probe set (covers requested phases):

| Probe | Backend mode | Purpose | Expected oracle |
|---|---|---|---|
| `empty.metta` | VM + WAM | startup + minimal load/parse path | exit 0, empty stdout (VM: no runnables; WAM: no runnables). |
| `def_only_10.metta` | VM + WAM | loading/compile/install without query execution | exit 0, empty stdout. |
| `one_runnable_const.metta` (`!(+ 1 2)`) | VM + WAM | startup+load+query/exec+format | exact stdout line(s): VM `3`, WAM `[3]` (or pinned actual at eec065f; capture golden from plain pinned build before instrumented comparison). |
| `ten_distinct_runnables.metta` (`!(+ 1 0)`..`!(+ 10 0)`) | VM + WAM | repeated query/exec/format; first-vs-later visible by per-call counts | exact 10 lines in order. |
| `load_then_query_split` (driver mode) | VM + WAM | separates load from query where API allows | same outputs as split equivalent. |

Oracle rules:
- Capture stdout/stderr/exit code per run; compare stdout bytes to golden (exact, UTF-8).
- A run with wrong stdout, nonzero exit, timeout, or missing phase record (instrumented mode) is `FAIL` for correctness and excluded from timing summaries.
- Phase-profile emission goes to stderr or a sidecar file (`MORK_PHASE_PROFILE_OUT=<path>`), never stdout.
- For WAM, compare instrumented vs plain stdout byte-for-byte on same input.
- For VM, same.
- **Error/timeout/partial outputs**: preserve raw stdout/stderr/exit/timeout metadata for every run. Partial output is not a pass. If the process times out, kill/wait is recorded and no timing median uses it; any partial phase record is marked `partial=true`.

Output schema (`phases.jsonl`, one record per process/run):

```json
{"schema":"wam.phase_sample.v1","kind":"phase_sample","run_id":"...","git_rev":"eec065f","backend":"wam|vm","binary":"plain|instrumented","probe":"one_runnable_const","exit_code":0,"timed_out":false,"partial":false,"stdout_sha256":"...","stderr_sha256":"...","phase_profile_present":true,"phases":{"Startup":{"ns":0,"calls":1},"SourceRead":{"ns":0,"calls":0},"Parse":{"ns":0,"calls":2},"LoadCompileInstall":{"ns":0,"calls":1},"QueryLowerCompile":{"ns":0,"calls":1},"Execute":{"ns":0,"calls":1},"Format":{"ns":0,"calls":2}}}
```

Notes:
- `Parse.calls` may be >1 for WAM `run_source` because double-parse is preserved (record both).
- `Format.calls` may be >1 when `back()` is timed per answer (WAM) and/or final show/format is timed separately.
- VM `QueryLowerCompile` is expected to be zero/unavailable by design.
- Backends are reported separately; do not compare phase names as equivalent cross-backend costs.

`samples.jsonl` carries runner-observed `wait4` wall/user/sys/maxrss plus oracle verdict (`kind=process_sample`, `schema=wam.process_sample.v1`).

## 6. Runner / overhead controls

Runner (`scripts/run_phase_matrix.py`, stdlib only) mirrors phase-probes discipline:
- run inside parity container, `taskset -c 0` (or recorded affinity), `--timeout-cap 30` for tiny probes.
- 1 warmup + >=6 measured iterations per probe/backend/binary; rotate order by iteration.
- one process per sample (no in-process batching that confuses startup).
- collect `os.wait4` rusage + monotonic wall.
- record load average; flag/report if load threshold policy differs from original protocol (ticket 07).
- produce `report.md` with medians/min/max and per-phase medians.

Overhead/validity checks (must be reported):
1. **Output parity**: plain and instrumented stdout identical for every probe.
2. **Phase-sum residual**: `residual_ns = process_wall_ns - sum(phase_ns)`. Report residual; large residual means boundaries missed work (expected to include process/CLI/IO/thread spawn/print). Residual is not attributed.
3. **Instrumentation overhead**: compare plain vs instrumented process wall on same probe; target <5% median for these coarse phases. If >10%, record as high-overhead and do not use absolute instrumented walls as production claims.
4. **No double-count check**: assert in report generator that `sum(phase_ns) <= process_wall_ns * 1.05` (5% tolerance for timer granularity) per sample; flag violations. Also assert no phase has impossible call counts (e.g. Execute calls = 0 for runnable probe).
5. **Stability**: report min/max; do not claim confirmatory result from <6 measured blocks.
6. **No timed build yet**: this design does not include or claim timed build measurements; build commands may be recorded for reproduction later but build timing is out of scope.

## 7. Execution plan for the implementation ticket (actionable)

1. Create artifact dir and `inputs/` probes; write golden stdout files from current pinned plain eec065f binaries.
2. Add `src/phase_profile.rs` + feature plumbing in a clean eec065f checkout patch.
3. Instrument WAM `run_source`/`load_from_dir`/`eval` with nonoverlap phase timestamps **without changing double-parse or CLP/import/load order** (§4.2). Record both run_source parse passes.
4. Instrument VM `load_metta_file`/slow-form path with nonoverlap phase timestamps **without changing scan/data insertion/slow-form execution order**; keep definition install as `add_atom` only; add probe driver for load-only and load+run (§4.1).
5. Add stderr/sidecar JSON emission (gated by `MORK_PHASE_PROFILE=1` or feature+env), emitted on the VM worker thread for VM runs.
6. Build plain and instrumented binaries in container via `herdr-heavy`; record hashes/provenance. **No timed build measurement.**
7. Run smoke (1 warmup + 1 measured) for all probes/backends; verify output parity and phase JSON presence.
8. Run measured matrix (>=6 measured) for plain+instrumented; generate report.
9. Validate: no double-count violations, overhead within threshold, residual explained, error/timeout/partial outputs handled.

## 8. Risks / follow-ups (explicit)

- **VM runnable-inside-load** remains a semantic coupling; instrumentation must separate parse/install from runnable execution timing with nonoverlap timestamps **without changing evaluation order** or scan/data insertion/slow-form order.
- **WAM assert-query during load** executes engine work during `load_from_dir()`; classify/count it explicitly as `Execute` (`kind=load_assert`) with nonoverlap timestamps to avoid hiding execution inside loading.
- **WAM double parse is intentional**: `run_source` parses then `load` parses again. Do not "fix" it in this design; record both parse passes.
- **MORK-space internal costs** (encode/lookup/insert/verify) are inside VM load/install and WAM hook execution; this design does not sub-attribute them. The old full-profile MORK counters can be a follow-up patch if needed, but they must remain sub-counters (not added to top-level phase sum).
- **Thread spawn in main.rs** is process/startup overhead outside Runtime startup; VM counters are thread-local and must be emitted on the eval worker thread.
- **First-query vs steady-state**: for WAM, `add_clauses` and machine codegen may differ first vs later; probes should include repeated distinct queries (existing phase-probes pattern) and report per-call counts.
- **Backend-native phases are not equivalent**: do not compare WAM/VM phase buckets as apples-to-apples except where semantics are explicitly aligned.
- **Historical WAM**: out of scope for in-process timers; keep whole-process/callgrind evidence separate.
- **No timed build**: build timing is intentionally excluded from this design.

## 9. Source verification (eec065f, read-only)

Verified against `git show eec065f:<path>` in this repo (no source/build changes):

- `src/wam/mod.rs:637-650` `run_source`: parses with `parse_forms(src)?`, constructs `Wam::new()`, calls `wam.load(src)?` (double parse), then evaluates runnables from the already-parsed forms and formats with `show()`/join.
- `src/wam/mod.rs:96-103` `load` delegates to `load_from_dir(src, ".")`.
- `src/wam/mod.rs:100-334` `load_from_dir`: CLP `#+` scan + `use_module(library(clpz))` drain (`:101-107`); `parse_forms(src)?` (`:107`); import collection/preload (`preload_imports` reads file and recursively calls `load_from_dir`, `:556-604`); metadata/sig/def/dynamic/assert/lowering passes; `machine.add_clauses(clauses)?` (`:320`); assert `$qN` query run when asserts exist (`:321-333`).
- `src/wam/mod.rs:306-399` `eval`: import/metadata handling, lower body, `add_clauses`, `run_query` loop, `back(term)?` per answer (`:343`).
- `src/wam/mod.rs:420-477` `back`: decodes answer terms (continues to `:485` in this file).
- `src/wam/mod.rs:621-635` `show`: formats expressions for output.
- `src/eval/io.rs:191-395` `load_metta_file`: open/mmap, span scan, data/slow split, parallel parse data atoms, `add_atoms_bulk`, sequential slow-form `process_form` (parse then process).
- `src/eval/io.rs:430-450` `process_form`: parses (`parse_forms`) then `process_top_form`.
- `src/eval/io.rs:452-475` `process_top_form`: Definition => `expr_to_atom` + `add_atom` only; Runnable => `eval_with_state` returns first result.
- `src/main.rs:24-75` CLI: WAM path reads source and calls `wam::run_source`; VM path spawns worker thread, builds `Runtime::with_space(MorkSpace::new())`, calls `load_file`, prints `to_sexpr_string()`, prints profile summary on worker thread.

## 10. Acceptance criteria for the eventual implementation

- [ ] Plain and instrumented binaries built from pinned eec065f checkout in isolated artifact; provenance recorded.
- [ ] No main-checkout source/build modified.
- [ ] WAM and VM both emit disjoint phase records for startup/loading/query-lower-compile/execute/format (VM query-lower-compile explicitly zero/unavailable by design; backend-native phases not claimed equivalent).
- [ ] WAM double parse is preserved and both parse passes are recorded (no `load_parsed` optimization).
- [ ] CLP scan/import dir and VM scan/data insertion/slow-form execution order preserved; VM definition load remains `add_atom` only.
- [ ] Interleaved parse/eval and WAM `back()` per-answer use nonoverlap timestamps; VM worker emission happens on same thread.
- [ ] Stdout parity passes for all measured probes; error/timeout/partial outputs recorded and excluded from timing medians.
- [ ] Phase-sum <= process wall (+timer tolerance) for every sample; no nested double-count; unmeasured residual reported.
- [ ] Overhead reported (plain vs instrumented); no timed build claim.
- [ ] Results written under `.scratch/wam-component-profiling/phase-instrumentation/results/<run-id>/` with raw artifacts and reproduction commands.
