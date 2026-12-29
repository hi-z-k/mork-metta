# 58: Import-mode parity: extensionless paths, importer-relative paths, Python imports

Status: needs-triage
Type: task
Blocked by: None

## Problem

The WAM import implementation added in [07](../../wam-golden-parity/issues/07-wam-metta-import.md) covers literal `(import! &self (library NAME))` and literal `.metta` file paths only. On the parity checkpoint (`cc8207d`), the remaining VM import modes fail or fall through as inert data:

- **Extensionless and non-`.metta` paths:** `parse_metta_import_target` (`src/wam/lower.rs:262-279`) accepts only `(library NAME)`, `(library "NAME")`, and symbol/string targets ending in `.metta`. Extensionless paths (such as `../lib/lib_he`, `lib/lib_he`, `fibsmart`), `.pl` paths (`lib/lib_zar.pl`), `.py` paths (`"python_import_file.py"`), dynamic `$var` paths, and non-`&self` spaces return `None`; `b_import` (`src/wam/lower.rs:2868-2886`) returns `Ok(false)` and the expression falls through as inert data (`[(import! &self ...)]`).
- **Python import failure observed:** On `cc8207d`, `!(import! &self "helper.py")` is explicitly tested in `src/wam/mod.rs:849-857` as falling through to inert data `"[(import! &self \"helper.py\")]"`. Correspondingly, `examples/python_import.metta` (`!(import! &self "python_import_file.py")` followed by `py-call` on `python_import_file.greet` / `python_import_file.add`) is skipped in `tests/golden/SKIP.md:34` (`python_import: count mismatch 1 vs 3`): the import does not execute on WAM (no `.py` import handling in `preload_imports` or `PyHostHooks`), leaving the expression as data and causing the subsequent `py-call` to fail because the Python module was never loaded.
- **Path resolution order (`library` and importer-relative):** `preload_imports` (`src/wam/mod.rs:592-635`) always resolves `Library(name)` as `lib/{name}.metta` relative to the process CWD (unlike VM `probe_library_import` in `src/eval/machine/vm/run.rs:104-126`, which searches `import_search_dirs` for `.metta`, `.pl`, and `.py`). For `File(path)`, WAM checks `cwd_path.exists() || current_dir == Path::new(".")` first and falls back to `current_dir.join(path)` (`Wam::eval` passes `Path::new(".")` at `src/wam/mod.rs:352`), whereas VM `resolve_import_path` (`src/eval/io.rs:156-178`) searches `.`, `import_dir`, `lib`, `../lib`, `import_dir/lib`, `parent_cwd/lib`, and `parent_cwd`, each with and without `.metta`.

## Evidence provenance

- Historical ticket [07](../../wam-golden-parity/issues/07-wam-metta-import.md) (`examples/prolog_lib_zar.metta` parity via `(library lib_zar)` + `import_prolog_functions_from_file_pred`; note 07 deliberately excluded Python/Prolog file imports and unrelated VM import modes).
- Parity checkpoint `cc8207d` / WAM-Core `82d2901`:
  - WAM: `src/wam/lower.rs:262-279, 2868-2886` (`parse_metta_import_target`, `b_import`), `src/wam/mod.rs:118, 352, 592-652, 780-865` (`preload_imports`, `collect_metta_imports`, unit tests asserting `"helper.py"` and `import! &other` remain inert data).
  - Observed Python import gap: `examples/python_import.metta`, `tests/golden/SKIP.md:34`.
  - VM: `src/eval/io.rs:28-75, 148-178` (`eval_import`, `resolve_import_path`), `src/eval/machine/vm/compiler.rs:1092-1120`, `src/eval/machine/vm/run.rs:104-126, 2281-2342, 2410-2490` (`probe_library_import`, `Opcode::ImportFile` / `PythonImport` / `PrologImport` / `ImportDynamic`), `src/eval/python.rs:150+` (`eval_py_import_library`).

## Decision needed

Which VM import modes must WAM mirror, in what order, and with what precedence: extensionless file paths, importer-relative paths, absolute paths, `library` names (including `.pl`/`.py` library fallback), Python module imports (`.py`), Prolog file/consult imports (`.pl`), and non-literal/`&other` space targets. Record the decision before implementation.

## Acceptance checks

- [ ] Complete and verify the VM-vs-WAM `import!` parity matrix with observed behavior (`file:line` provenance for resolved path, success, repeated import, missing target, extensionless, importer-relative, `library`, Python `.py`, Prolog `.pl`).
- [ ] Decide and record the required parity set; explicitly list modes WAM will not support.
- [ ] For each supported mode, add a focused parity test comparing VM and WAM output and resolution order (including `examples/python_import.metta` if `.py` imports are included).
- [ ] Unsupported modes fail with a clear error instead of silently falling through as inert data (updating the `helper.py` / unsupported-form test expectations in `src/wam/mod.rs:843-860` if changed).
- [ ] Repeated/cyclic imports still dedupe by canonical path; `examples/prolog_lib_zar.metta` parity is preserved; no golden regression from 94 PASS / 1 FAIL / 8 TIMEOUT.
