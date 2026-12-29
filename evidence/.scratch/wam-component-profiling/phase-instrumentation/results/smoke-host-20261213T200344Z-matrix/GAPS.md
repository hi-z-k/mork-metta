# Precise gaps (post-smoke audit follow-up, 20261213T200344Z)

## Fixed in this pass (reporting/provenance only first)
- Runner now records `execution_mode` and does **not** claim container image execution for host runs (`image_execution_claimed=false`, image ref recorded as provenance only).
- Provenance records plain/instrumented binary SHA256, plain/instrumented source trees, patch file + patch SHA256.
- Runner enforces per-sample stdout parity (plain vs instrumented) and non-instrumentation stderr parity (phase JSON lines stripped) and reports failures.
- Report explicitly flags missing/partial phase records and overhead >10%.
- Report states: "Unmeasured residual is reported as `process_wall_ns - sum(phases[*].ns)` only. No cause is inferred."
- Old result artifacts were not modified.

## Instrumentation implemented (behavior-preserving, disjoint, testable)
- WAM CLI source read in `main.rs` (`std::fs::read_to_string` before `--wam` run) is now timed as `SourceRead` (1 call). Evidence: manual run shows `SourceRead calls=1` for WAM; smoke matrix shows `SourceRead calls=1` for all WAM probes (previous matrix showed 0).
- WAM import file read in `preload_imports` (`std::fs::read_to_string` for imported target) is now timed as `SourceRead` (disjoint; no active phase at call site). Not exercised by current smoke probes (no imports).

## Remaining precise gaps (not instrumented; no behavior change)

### VM
- Process argv parsing, `std::thread::Builder::spawn`/`join`, and worker-thread teardown are outside all phase timers. `Startup` measures only `Runtime::with_space(...)` inside eval worker.
- `println!` I/O for result output is outside `Format` (Format measures `Atom::to_sexpr_string()` only).
- `load_metta_file`: file open+mmap+span scan+data/slow split are in `SourceRead` (single boundary). Post-parse data-atom collection loop is inside `Parse` timer; `bulk_atoms` Vec allocation is before Parse timer. `format!("!{}", form)` in `process_form` is outside Parse timer.
- Slow-form definition install times `expr_to_atom + add_atom` as `LoadCompileInstall`; slow-form runnable times `eval_with_state + results.next()` as `Execute`.
- No VM `QueryLowerCompile` phase exists (reported as 0 by design; not equivalent to WAM).
- `process_top_form` returns only first runnable result (`results.next()`), matching current VM behavior; this is not a timing gap but a semantic boundary to remember.

### WAM
- `std::fs::canonicalize`, candidate-path resolution, and imported-path dedupe checks in `preload_imports` are unmeasured (small; around timed SourceRead/import load). `load_from_dir` recursion is self-timed but the caller-side resolution is not.
- CLP scan `src.contains("#+")` is unmeasured; the resulting `use_module(library(clpz))` query drain is timed as `Execute`.
- Collection/lowering/metadata passes inside load/eval are timed as `LoadCompileInstall`/`QueryLowerCompile` at coarse block boundaries; internal sub-boundaries (sig/def/rule collection vs lowering vs add_clauses) are not separately split.
- `MORK_WAM_DUMP` debug printing (when enabled) is outside explicit phase timers but would occur inside timed regions if enabled; debug-only.
- Assert-query `run_query("$qN")` during load is timed as `Execute` (machine action), not `LoadCompileInstall`.

### Cross-cutting
- No in-process historical WAM phase timers (different codebase/revision).
- Residual is process-wall minus phase-sum; it includes unmeasured process/runtime/OS/thread/IO overhead. No cause inferred.
- Smoke is bounded (smoke mode, 1 warmup + 1 measured iteration); not a timed performance claim.
