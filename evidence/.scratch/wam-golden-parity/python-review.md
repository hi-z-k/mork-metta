# WAM Python Bridge (`py-call` / `py-eval`) Technical Review

Scope: read-only inspection of `/home/hi-z-k/Projects/mork-metta-wam-integration` at branch `fix/wam-golden-parity` (`0d57d9f`), limited to `src/eval/python.rs`, `src/wam/lower.rs`, `src/wam/mod.rs`, `src/wam/prelude.pl`, `Cargo.toml`, `examples/python.metta`, `examples/torch.metta`, and `tests/golden_harness.rs`, plus lightweight non-mutating environment checks.

---

## 1. Checked Facts: Current VM Python Bridge (`src/eval/python.rs`)

### Entry Points
- **`eval_py_call(args: &[Expr], env: &Env, _funcs: &FnTable) -> Result<NDet, String>`** (`src/eval/python.rs:18-44`)
  - Validates `args.len() == 1` (single expression argument).
  - Under `#[cfg(feature = "python-bridge")]`: acquires the GIL via `pyo3::Python::with_gil(|py| ...)`, evaluates `expr_to_py(&args[0], env, _funcs, py)?`, converts the resulting `Bound<'_, PyAny>` back via `atom_from_py(&py_obj)`, and returns `Ok(NDet::single(...))`.
  - Under `#[cfg(not(feature = "python-bridge"))]`: returns `Err("py-call: python-bridge feature not enabled. Rebuild with --features python-bridge".into())`.
- **`eval_py_eval(args: &[Expr], _env: &Env, _funcs: &FnTable) -> Result<NDet, String>`** (`src/eval/python.rs:47-77`)
  - Requires `args.len() == 1` with `Expr::Str(code)`; converts to `CString` and calls `py.eval(&c_code, None, None)`, then `atom_from_py(&result)`.
  - Without `python-bridge`, returns `Err("py-eval: python-bridge feature not enabled. Rebuild with --features python-bridge".into())`.
- **`eval_py_import_library(file_path: &std::path::Path) -> Result<(), String>`** (`src/eval/python.rs:153-201`)
  - Uses a process-global `static VENV_INIT: OnceLock<Result<(), String>>` to run `init_venv_path(py)` (`src/eval/python.rs:81-108`) once, then prepends `file_path.parent()` to `sys.path` and imports the file stem.
  - **`init_venv_path` is NOT called by `eval_py_call` or `eval_py_eval`** (`src/eval/python.rs:18-77`).
- **`expr_to_py` and `resolve_python_name`** (`src/eval/python.rs:408-562`)
  - `Expr::Symbol(name)`: if `$`-prefixed, resolves `env.get(name)` and calls `atom_to_py(&val, py)`; otherwise calls `resolve_python_name(name, py)`.
  - `Expr::Str(s)`: `PyString::new(py, s)`.
  - `Expr::Number(Int|Dec)`: `i64` / `f64` (string fallback if overflow/unparseable).
  - `Expr::List(items)`:
    - Empty `[]`: evaluates `"()"` to Python empty tuple `()`.
    - Nested `(py-call ...)`: strips outer `py-call` and recurses into `expr_to_py`.
    - Nested `(py-eval "code")`: evaluates `"code"` via `py.eval`.
    - General `(func arg1 ...)`: resolves `func` (`Expr::Str(name)` via `resolve_python_name`, else `expr_to_py`), evaluates each `arg` through the MeTTa evaluator `run_rs(Arc::new(arg.clone()), env.clone(), funcs, &mut None)` taking the first result (or `Atom::sym("()")` on empty), converts each argument via `atom_to_py(&atom, py)`, and invokes `func_obj.call1(&args_tuple)`.
  - `resolve_python_name(name: &str, py)` (`src/eval/python.rs:525-562`): splits `name` on `.`, looks up `parts[0]` on `builtins` first and falls back to `py.import(parts[0])`, then walks `parts[1..]` with `.getattr(...)`. Note: leading-dot method names such as `.tolist` (`examples/torch.metta:4`) split to `["", "tolist"]` (`parts[0] == ""`), which `resolve_python_name` has no special handling for.

### Data & Object Identity Representation
- **`atom_from_py`** (`src/eval/python.rs:213-276`):
  - `None` -> `Atom::expr(vec![])` (`()`).
  - `bool` (checked before `int`) -> `Atom::sym("true" | "false")`.
  - `i64` / `i128` -> `Atom::num(i)`.
  - `f64` -> `Atom::decimal(&f.to_string())`, falling back to `Atom::sym(&f.to_string())` for `NaN`/`inf`.
  - `str` -> `Atom::str_val(&s)`.
  - `list` / `tuple` -> recursive `Atom::expr(items)`.
  - `dict` -> recursive `Atom::expr` of `(key val)` pairs.
  - Any other Python object -> opaque `Atom::Gnd(Arc::new(PyObjectGrounded { obj: pyo3::Py<pyo3::types::PyAny> }))` (`src/eval/python.rs:272-282`).
- **`PyObjectGrounded` identity & equality** (`src/eval/python.rs:280-325`):
  - Retains the live `pyo3::Py<pyo3::types::PyAny>` reference across calls (e.g., `set-attribute $obj foo ...` in `examples/python.metta:3-11` mutates the object in place; subsequent `get-attribute $obj foo` reads the mutated instance).
  - `eq_gnd`: checks `self.obj.as_ptr() == other.obj.as_ptr()`, else calls Python `.eq(...)` under GIL (`.unwrap_or(false)`).
  - `hash_gnd`: calls Python `.hash()` under GIL (`.unwrap_or(0) as u64`).
  - `display_metta`: calls Python `str(obj)` under GIL, falling back to `<PyObject at 0x...>`.
- **`atom_to_py`** (`src/eval/python.rs:329-401`):
  - `Atom::Sym(s)` and `Atom::Str(s)`: attempt `parse::<i64>()`, then `parse::<f64>()`, else `PyString::new(py, s)`.
  - `Atom::Num`: `i64` / `f64` with string fallback.
  - `Atom::Expr`: recursive `PyList`.
  - `Atom::Closure`: string `(|-> (<params>) <body>)`.
  - `Atom::Gnd`: downcasts to `PyObjectGrounded` and passes the live Python object (`py_obj.obj.bind(py).clone().into_any()`); other grounded types fall back to `PyString(g.display_metta())`.

### Exception Representation
- All failures in `eval_py_call`, `eval_py_eval`, `eval_py_import_library`, `expr_to_py`, `atom_to_py`, and `resolve_python_name` format `PyErr` / validation errors as `Err(format!("...: {}", e))` (`Result<_, String>`).
- `PyObjectGrounded::{display_metta, eq_gnd, hash_gnd}` swallow Python errors into fallback values rather than propagating `Err`.

---

## 2. Checked Facts: WAM Host Boundary Status & Golden Failure Mechanism

- **Existing WAM host boundary (`src/wam/mod.rs`, `src/wam/prelude.pl`)**:
  - `Wam::new()` (`src/wam/mod.rs:47-54`) constructs `wam_core::MachineBuilder::default().build()` and registers `machine.set_space_hooks(MorkHooks::default())`.
  - In `src/wam/prelude.pl:129-143`, the **only** host-boundary predicates invoked by WAM Prolog are `'$sp_hadd'/2` (`space_put_` / `space_remove_` using `'$host_remove'(A)`) and `'$sp_hmatch'/3` (`space_match_` / `space_atoms_`).
  - Host exceptions surface in WAM as `LeafAnswer::Exception(Term::Compound("$space_error", [Term::Atom(message)]))` and are unwrapped to `Err(WamError(message))` in `Wam::eval` (`src/wam/mod.rs:299-308`) and `run_query_item_to_result` (`src/wam/mod.rs:325-342`).
- **No callable Python/FFI host boundary exists in WAM**:
  - `BUILTINS` (`src/wam/lower.rs:68-167`) has **no** `"py-call"` or `"py-eval"` handler.
  - `src/wam/mod.rs` and `src/wam/prelude.pl` contain no PyO3 integration, no opaque Python object wrapper or handle table, and no host-call dispatch beyond space hooks.
  - Consequently, in `examples/python.metta` and `examples/torch.metta`, `(py-call ...)` hits the unknown-head constructor branch (`src/wam/lower.rs:360-367`), returning literal unevaluated lists `['py-call', ...]`, so both golden tests fail comparison against expected numeric/list values (`STATUS-wam.md` at `0d57d9f`: `python: FAIL exp [true] act [false]`, `torch: FAIL exp [true] act [false]`).

---

## 3. Checked Facts: Feature Gates & Golden Harness

- **`Cargo.toml` (`lines 8-24`)**:
  - `default = []`
  - `python-bridge = ["dep:pyo3"]` with `pyo3 = { version = "0.23", optional = true, features = ["auto-initialize"] }`
  - `wam = ["dep:wam-core"]` with `wam-core = { git = "https://github.com/hi-z-k/WAM-Core.git", rev = "36974932a0918a55357917d7b70326918d509667", optional = true }`
  - `wam` does **not** imply `python-bridge`, and `python-bridge` does **not** imply `wam`.
- **`tests/golden_harness.rs` (`lines 76-85, 168-173`)**:
  - Invokes `env!("CARGO_BIN_EXE_mork-metta")` with `--wam` when `MORK_BACKEND=wam`.
  - Any WAM binary built solely with `--features wam` (without `--features python-bridge`) will compile without `pyo3`. Thus WAM Python support must remain cleanly gated on `#[cfg(feature = "python-bridge")]`, returning a deterministic error without panicking when `python-bridge` is disabled (matching VM `eval_py_call`).

---

## 4. Concrete Minimal Implementation Seam (Design Proposal)

To support `(py-call ...)` and `(py-eval ...)` in WAM without breaking `wam`-only builds or modifying `examples/*.metta` / goldens:

### Runtime Value & Handle Table (`src/wam/mod.rs`, `src/wam/lower.rs`, `src/wam/prelude.pl`)
1. **Opaque object representation in Prolog & `Wam`**:
   - Define `pub(super) const PY_OBJ: &str = "$py";` (`'$py'(HandleInt)`) alongside `STR` and `DEC` in `src/wam/lower.rs`.
   - Maintain a per-session handle table inside the host hook state (e.g., `#[cfg(feature = "python-bridge")] py_handles: Arc<Mutex<Vec<pyo3::Py<pyo3::types::PyAny>>>>` storing live Python references across Prolog backtracking, `let*`, and `findall`/`collapse`, freed when `Wam` drops).
   - In `prelude.pl`:
     - `repr_cs_('$py'(Id), ...)` -> formatted display via host or `"<PyObject>"` (required if `repr` is called on Python objects).
     - `get_metatype_p('$py'(_), 'Grounded')` (`atom` / `integer` guard as needed).
     - `metta_eq_('$py'(A), '$py'(B))`: pointer/Python equality when `A \== B` (or `A == B` for same handle).
   - In `back(t: &Term)` (`src/wam/mod.rs:344-388`): map `Term::Compound("$py", [Term::Integer(_)])` to a display/symbolic representation or `Expr::Str` / `WamError` (matching how `show` formats grounded values if returned to top-level `!` queries).

### Lowering (`src/wam/lower.rs`)
Add `"py-call"` and `"py-eval"` to `BUILTINS`:
```rust
fn b_py_eval(&mut self, _h: &str, rest: &[Expr], out: &Term, goals: &mut Vec<Term>) -> Result<bool, String>
fn b_py_call(&mut self, _h: &str, rest: &[Expr], out: &Term, goals: &mut Vec<Term>) -> Result<bool, String>
```
- **Lowering contract for `(py-call expr)`**:
  - `expr` is NOT a regular MeTTa call at top level:
    - If `expr` is `Expr::List([head, args @ ..])`:
      - Nested `(py-call inner)` / `(py-eval code)`: unwrap/recurse cleanly.
      - Otherwise: keep `head` unevaluated (as `Term::Atom(sym)` or `'$str'(s)` when `Expr::Str(s)`), lower each `arg` in `args` with `self.operand(arg, goals)` (evaluating MeTTa subexpressions/variables while leaving bare symbol literals like `shape` as atoms), producing `target` + `arg_terms`.
      - Emit goal `py_call_p(head_term, arg_terms_list, out.clone())` in `prelude.pl`.
    - If `expr` is bare `Expr::Symbol(s)`: if `$`-prefixed (`V_name`), pass variable term; else pass `Term::Atom(s)` to `py_resolve_p(sym, out.clone())`.
  - Observable behavior:
    - `(= (make-object) (py-call (types.SimpleNamespace)))` compiles `make-object(Out) :- py_call_p('types.SimpleNamespace', [], Out)`.
    - `(= (get-attribute $obj $name) (py-call (getattr $obj $name)))` passes live `'$py'(Id)` in `V_obj` and atom/string in `V_name`.
    - `(= (tensor2list $x) (py-call (.tolist $x)))` sends `'.tolist'` + `[V_x]` cleanly to the host bridge.

### Host-Call Boundary Seam (Prolog -> Rust)
**Two architectural options** (checked vs unverified boundary note below):
- **Option A — Dedicated channel on existing `SpaceHooks` (`prelude.pl` + `mork_space.rs` / `mod.rs`)**:
  - `prelude.pl` implements `py_call_p(Fn, Args, Out) :- '$sp_hmatch'('&py_call', py_call(Fn, Args), [Out]).` and `py_eval_p(Code, Out) :- '$sp_hmatch'('&py_eval', Code, [Out]).`
  - `MorkHooks` (registered at `src/wam/mod.rs:49`) intercepts `space == "&py_call"` / `"&py_eval"` inside `matches(...)`: parses `Term` args (converting `'$dec'(A)` -> `f64`, `'$str'(S)` -> `PyString`, `'$py'(Id)` -> live `Py<PyAny>`, `Term::List` -> `PyList`, `Term::Integer` -> `i64`/`i128`, `Term::Atom` -> `f64`/`i64`/resolved name or `str`), invokes Python under `Python::with_gil`, and maps the return value back to a `Term` (`'$py'(NewId)` for opaque objects, `Term::Float` for floats, `Term::Integer` for ints, `'$str'` for `str`, `Term::Atom("true"|"false")` for `bool`, `Term::List` for sequences/dicts, `Term::List(vec![])` for `None`).
  - Errors return `Err(...)` from the hook, which `wam-core` throws as `'$space_error'(Message)` (`src/wam/mod.rs:299-308`), converting into `Err(WamError(Message))`.
  - Under `#[cfg(not(feature = "python-bridge"))]`, intercepts still run and return `Err("py-call: python-bridge feature not enabled. Rebuild with --features python-bridge")` identically to VM.
- **Option B — First-class host predicate in `wam-core`**:
  - Add a dedicated foreign predicate / `HostHooks` trait to `wam-core` (e.g., `Machine::set_host_hooks(...)` implementing `call(name: &str, args: &[Term]) -> Result<Term, String>`), avoiding overloading `&py_call` onto the space-matching hook.

**Hypothesis / Unverified Boundary Note (beyond the 8 allowed files):**
- Whether `wam-core`'s `sp_hmatch` permits `'$sp_hmatch'('&py_call', py_call(Fn, Args), [Out])` cleanly when `args` contains nested `Term::Compound` / floats / arbitrary atoms **without** validating space syntax or choking on `'$py'(Id)` conversion in `mork_space.rs` / `wam-core` is **not directly verified**, because `wam-core` and `src/wam/mork_space.rs` were outside the permitted inspection set.

---

## 5. Checked Facts & Hypotheses: Python & PyTorch Environment Blockers

### Observed Environment State (Checked Facts)
1. **Default `python3` in `PATH` lacks `torch`**:
   - `which python3` -> `/usr/bin/python3` (`Python 3.14.8`).
   - `/usr/bin/python3 -c "import torch"` fails with `ModuleNotFoundError: No module named 'torch'`.
2. **Working `python3.13` + `torch` lives outside default `PATH` in Miniconda**:
   - Environment variables: `VIRTUAL_ENV` is unset; `CONDA_EXE=/opt/miniconda3/bin/conda`, `CONDA_PYTHON_EXE=/opt/miniconda3/bin/python`, `CONDA_SHLVL=0`.
   - No `.venv` directory exists in `/home/hi-z-k/Projects/mork-metta-wam-integration`, `/home/hi-z-k/Projects/mork-metta`, `/home/hi-z-k/Projects`, or `/home/hi-z-k`.
   - `/opt/miniconda3/bin/python` is **Python 3.13.15** and successfully imports `/home/hi-z-k/.local/lib/python3.13/site-packages/torch/__init__.py` (`2.14.1+cpu`).
3. **`init_venv_path` gap (`src/eval/python.rs:81-108, 161`)**:
   - `init_venv_path` only scans `VIRTUAL_ENV` or `.venv/pyvenv.cfg` (up to 5 ancestors), and is invoked **only** by `eval_py_import_library`, never by `eval_py_call` or `eval_py_eval`.
4. **Cargo feature & PyO3 version blockers**:
   - `Cargo.toml:20` pins `pyo3 = "0.23"` (`python-bridge` feature), which is **not** enabled by `default = []` or `wam = ["dep:wam-core"]`. Building `cargo test --features wam` does not enable `python-bridge`.
   - **Hypothesis (requires build check if needed)**: `pyo3 = "0.23"` predates Python 3.14, so compiling `--features python-bridge` with `/usr/bin/python3` (3.14.8) on `PATH` will likely fail in `pyo3-build-config` unless `PYO3_PYTHON=/opt/miniconda3/bin/python` (3.13.15) or `PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1` is set (and even with abi3 forward compat against 3.14, `torch` is only installed for 3.13).
5. **Syntax gap in `examples/torch.metta` (`line 4`) vs `src/eval/python.rs:530`**:
   - `examples/torch.metta:4` writes `(= (tensor2list $x) (py-call (.tolist $x)))`.
   - In `src/eval/python.rs:525-562`, `resolve_python_name` splits on `.` without special-casing a leading `.`, yielding `parts = ["", "tolist"]`. A WAM (and VM if unpatched elsewhere) `py-call` dispatcher supporting `examples/torch.metta` must treat a leading `.method` head as invoking `args[0].getattr("method")?.call1(&args[1..])`.
   - Note also `examples/python.metta:12` compares `(get-attribute $obj foo)` (Python `float`) against literal `3.141592653589793` (`Expr::Number(Dec)`), requiring WAM's existing float-vs-`'$dec'` equality parity (`metta_eq_`).
