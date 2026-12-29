# WAM Python Bridge: Host Callback API Design

**Repository:** `/home/hi-z-k/Projects/mork-metta-wam-integration`
**WAM-Core dependency:** `https://github.com/hi-z-k/WAM-Core.git@36974932a0918a55357917d7b70326918d509667`
**Goal:** Add a general host callback API in WAM-Core so the WAM backend can support `py-call`/`py-eval` (Python bridge) with object identity preservation and error propagation, without overloading space callbacks.

---

## 1. Current state

### WAM-Core side (`/home/hi-z-k/Projects/WAM-Core/src/`)

**`Term` representation** (`src/machine/lib_machine/mod.rs:58-80`):
```rust
#[non_exhaustive]
#[derive(Debug, Clone, PartialEq)]
pub enum Term {
    Integer(Integer),
    Rational(Rational),
    Float(f64),
    Atom(String),
    String(String),
    List(Vec<Term>),
    Compound(String, Vec<Term>),
    Var(String),
}
```
`Term` is `#[non_exhaustive]` — WAM-Core can add variants; external crates (mork-metta) cannot pattern-match exhaustively. No opaque "grounded object" variant exists. There is no native way to carry an opaque Python object reference through WAM-Core and get the same object back.

**Space hooks** (`src/machine/space_hooks.rs`):
```rust
pub trait SpaceHooks: Send {
    fn add(&mut self, space: &str, term: &Term) -> Result<(), SpaceHookError>;
    fn remove(&mut self, space: &str, term: &Term) -> Result<(), SpaceHookError>;
    fn matches(&mut self, space: &str, pattern: &Term) -> Result<Vec<Term>, SpaceHookError>;
}
pub struct SpaceHookError(String);
```
`SpaceHooks` is purpose-built for space storage/matching only. `mork-metta` implements it via `MorkHooks` (`src/wam/mork_space.rs`), converting WAM-Core `Term` ↔ mork-metta `Atom` through `space_expr`/`space_term`. The dispatch (`$sp_hadd`/`$sp_hmatch`) lives in `src/machine/system_calls.rs:7490`/`7515` and errors surface as `$space_error` Prolog exceptions thrown via `throw_space_error` (line 7482).

**Hook registration** (`src/machine/metta_install.rs:169`):
```rust
pub fn set_space_hooks(&mut self, hooks: impl crate::SpaceHooks + 'static)
```
Stored in `IndexStore.space_hooks: Option<Box<dyn SpaceHooks>>` (`machine_indices.rs:245`). Dispatched as `CallSpHAdd`/`ExecuteSpHAdd`/`CallSpHMatch`/`ExecuteSpHMatch` in `dispatch.rs:4494`.

### mork-metta side (`/home/hi-z-k/Projects/mork-metta-wam-integration/src/`)

**VM Python bridge** (`src/eval/python.rs`):
- `PyObjectGrounded` wraps `pyo3::Py<PyAny>` — preserves Python object identity via `Py<PyAny>` pointer equality (`eq_gnd` line 307-309).
- `Atom::Gnd(Arc<dyn Grounded>)` — `Grounded` trait (`src/atom.rs:88`) with `display_metta()`, `eq_gnd()`, `hash_gnd()`, `as_any()`.
- `atom_from_py()` (line 213): converts Python → `Atom`; non-convertible objects become `Atom::Gnd(PyObjectGrounded)`.
- `atom_to_py()` (line 329): converts `Atom` → Python; `Atom::Gnd(PyObjectGrounded)` extracts the original `Py<PyAny>` (line 390-392), preserving identity.
- `expr_to_py()` (line 408): converts MeTTa `Expr` → Python objects; handles leading-dot method calls `(.method receiver arg...)` and normal function calls.
- `eval_py_call()`/`eval_py_eval()` return `Result<NDet, String>`.

**WAM side:** No Python bridge exists at all. `src/wam/lower.rs` BUILTINS table (line 68-169) has no `py-call`/`py-eval` entries. `src/wam/prelude.pl` has no Python predicates. WAM golden STATUS shows `python: FAIL`, `torch: FAIL` (both return `[false]`).

---

## 2. Design: Host Callback API

### Core idea

WAM-Core's `Term` has no opaque grounded-object variant, so Python object identity cannot flow through `Term` directly. Instead:

1. WAM-Core exposes a new `HostCallHooks` trait (separate from `SpaceHooks`, per the Python bridge review's warning against overloading space callbacks as a general foreign-call API).
2. The host maintains a side table `HashMap<u64, PyObject>` keyed by a u64 ID.
3. Grounded objects cross the WAM boundary as `Term::Compound("$gnd", [Term::Integer(id)])` — the ID is the handle; the host resolves it back to the real Python object.
4. Errors cross as `$host_error` Prolog exceptions, mapped to `WamError` on the mork-metta side (mirroring `$space_error` handling in `src/wam/mod.rs:301-308`).

---

## 3. Exact file paths, signatures, and steps

### Phase 1: WAM-Core — new `HostCallHooks` trait

**File:** `/home/hi-z-k/Projects/WAM-Core/src/machine/host_call_hooks.rs` (new)

```rust
//! Host callbacks for general host calls (e.g. Python bridge) from WAM-Core.

use std::{error::Error, fmt};

use crate::Term;

/// An error from a host call operation.
#[derive(Debug)]
pub struct HostCallError(String);

impl HostCallError {
    pub fn new(message: impl Into<String>) -> Self {
        Self(message.into())
    }
}

impl fmt::Display for HostCallError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl Error for HostCallError {}

/// Host callbacks invoked by `'$host_call'/3` and `'$host_eval'/2`.
///
/// The host is responsible for maintaining any object-identity side table
/// (e.g. `HashMap<u64, PyObject>`) so that grounded values cross the WAM
/// boundary and return as the same object.
pub trait HostCallHooks: Send {
    /// Call a host function. `func` is a WAM-Core Term naming the host
    /// function; `args` are already-converted argument terms. Returns the
    /// result term, or a host error.
    ///
    /// # Errors
    /// Returns a host error if the call cannot be performed.
    fn call(&mut self, space: &str, func: &Term, args: &[Term]) -> Result<Term, HostCallError>;

    /// Evaluate a host expression string. Returns the result term.
    ///
    /// # Errors
    /// Returns a host error if evaluation fails.
    fn eval(&mut self, space: &str, code: &str) -> Result<Term, HostCallError>;
}

impl fmt::Debug for dyn HostCallHooks {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("HostCallHooks")
    }
}
```

**Export:** `src/lib.rs` — add to existing `pub use machine::space_hooks::{...}` line (line 53):
```rust
pub use machine::space_hooks::{SpaceHookError, SpaceHooks};
pub use machine::host_call_hooks::{HostCallError, HostCallHooks};
```

### Phase 2: WAM-Core — register hooks on Machine

**File:** `/home/hi-z-k/Projects/WAM-Core/src/machine/machine_indices.rs`

Add field to `IndexStore` (near `space_hooks` at line 245):
```rust
pub(super) host_call_hooks: Option<Box<dyn super::host_call_hooks::HostCallHooks>>,
```
Initialize in `IndexStore::new()` with `host_call_hooks: None`.

**File:** `/home/hi-z-k/Projects/WAM-Core/src/machine/metta_install.rs`

Add method on `Machine` (near `set_space_hooks` at line 169):
```rust
/// Registers host callbacks for `'$host_call'/3` and `'$host_eval'/2`.
pub fn set_host_call_hooks(&mut self, hooks: impl crate::HostCallHooks + 'static) {
    self.indices.host_call_hooks = Some(Box::new(hooks));
}
```

### Phase 3: WAM-Core — system calls `$host_call`/`$host_eval`

**File:** `/home/hi-z-k/Projects/WAM-Core/src/machine/system_calls.rs`

Add two system-call functions following the `sp_hadd`/`sp_hmatch` pattern (around line 7490):

```rust
/// '$host_call'(+Space, +Func, +Args, -Result): invoke HostCallHooks::call.
pub(crate) fn sp_host_call(&mut self) {
    let Some((space, func, args)) = self.host_call_input() else {
        self.machine_st.fail = true;
        return;
    };
    let Some(hooks) = self.indices.host_call_hooks.as_mut() else {
        self.machine_st.fail = true;
        return;
    };
    match hooks.call(&space, &func, &args) {
        Ok(result) => {
            // unify result with output register
            self.unify_host_call_result(result);
        }
        Err(err) => self.throw_host_error(&err.to_string()),
    }
}

/// '$host_eval'(+Space, +Code, -Result): invoke HostCallHooks::eval.
pub(crate) fn sp_host_eval(&mut self) {
    let Some((space, code)) = self.host_call_eval_input() else {
        self.machine_st.fail = true;
        return;
    };
    let Some(hooks) = self.indices.host_call_hooks.as_mut() else {
        self.machine_st.fail = true;
        return;
    };
    match hooks.eval(&space, &code) {
        Ok(result) => {
            self.unify_host_call_result(result);
        }
        Err(err) => self.throw_host_error(&err.to_string()),
    }
}
```

Add helpers:
```rust
/// Read (space, func, args-list) from registers 1,2,3 for $host_call.
fn host_call_input(&mut self) -> Option<(String, Term, Vec<Term>)> { ... }

/// Read (space, code-string) from registers 1,2 for $host_eval.
fn host_call_eval_input(&mut self) -> Option<(String, String)> { ... }

/// Throw a '$host_error' Prolog exception (mirrors throw_space_error).
fn throw_host_error(&mut self, message: &str) { ... }

/// Unify a result Term with the output register.
fn unify_host_call_result(&mut self, result: Term) { ... }
```

**Dispatch** (`src/machine/dispatch.rs`): Add `CallHostCall`/`ExecuteHostCall`/`CallHostEval`/`ExecuteHostEval` instructions mirroring `CallSpHAdd` pattern (line 4494).

**Instruction table** (`src/instructions.rs`): Add `SpHostCall`/`SpHostEval` variants near `SpHAdd`/`SpHMatch` (around line 1042).

### Phase 4: WAM-Core — Prolog builtins in `machine/mod.rs`

**File:** `/home/hi-z-k/Projects/WAM-Core/src/machine/mod.rs`

In `import_builtin_impls` (line 157), register `'$host_call'/4` and `'$host_eval'/3` as builtin predicates (near `$sp_hadd`/`$sp_hmatch` registrations). Add to `add_impls_to_indices` the corresponding instruction execution entries.

### Phase 5: mork-metta — implement `HostCallHooks` with PyO3

**File:** `/home/hi-z-k/Projects/mork-metta-wam-integration/src/wam/python_host.rs` (new)

```rust
use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use wam_core::{HostCallError, HostCallHooks, Term};
use pyo3::prelude::*;
use pyo3::types::PyAnyMethods;

use crate::atom::{Atom, Numeric};
use crate::parser::{Expr, expr_to_atom, atom_to_expr};

pub struct PyHostHooks {
    objects: Mutex<HashMap<u64, pyo3::Py<pyo3::types::PyAny>>>,
    next_id: Mutex<u64>,
}

impl Default for PyHostHooks {
    fn default() -> Self {
        Self {
            objects: Mutex::new(HashMap::new()),
            next_id: Mutex::new(1),
        }
    }
}

impl HostCallHooks for PyHostHooks {
    fn call(&mut self, space: &str, func: &Term, args: &[Term]) -> Result<Term, HostCallError> {
        Python::with_gil(|py| -> Result<Term, HostCallError> {
            let py_func = term_to_py_func(func, py)?;
            let py_args: Vec<_> = args.iter().map(|a| term_to_py_arg(a, py)).collect::<Result<_, _>>()?;
            let args_tuple = PyTuple::new(py, &py_args);
            let result = py_func.call1(args_tuple)
                .map_err(|e| HostCallError::new(format!("py-call: call failed: {e}")))?;
            Ok(py_to_term(&result, py)?)
        })
    }

    fn eval(&mut self, space: &str, code: &str) -> Result<Term, HostCallError> {
        Python::with_gil(|py| -> Result<Term, HostCallError> {
            let result = py.eval(code, None, None)
                .map_err(|e| HostCallError::new(format!("py-eval: error: {e}")))?;
            Ok(py_to_term(&result, py)?)
        })
    }
}
```

Key identity-preserving functions:

- `term_to_py_arg()`: converts a WAM-Core `Term` to a Python object. For `Term::Compound("$gnd", [Term::Integer(id)])`, looks up `id` in the side table and returns the stored `Py<PyAny>` (identity preserved). For other terms, converts via the existing `Atom` ↔ Python path (`term → Atom → atom_to_py`).
- `py_to_term()`: converts a Python object → WAM-Core `Term`. For objects that PyO3 can't convert to basic types, assigns a new u64 ID, stores the `Py<PyAny>` in the side table, returns `Term::Compound("$gnd", [Term::Integer(id)])`.

**File:** `/home/hi-z-k/Projects/mork-metta-wam-integration/src/wam/mod.rs`

In `Wam::new()` (line 47-63), register hooks:
```rust
machine.set_host_call_hooks(PyHostHooks::default());
```
Add import: `use mork_space::MorkHooks;` already exists; add `use wam_core::HostCallHooks;` (already imported via `wam_core::*`?) — need explicit import of `PyHostHooks`.

### Phase 6: mork-metta — lower `py-call` to `$host_call`

**File:** `/home/hi-z-k/Projects/mork-metta-wam-integration/src/wam/lower.rs`

Add to BUILTINS table (after line 169):
```rust
("py-call", |l, h, r, o, g| l.b_py_call(h, r, o, g)),
("py-eval", |l, h, r, o, g| l.b_py_eval(h, r, o, g)),
```

Add methods (following `b_translate_predicate` pattern at line 1311):
```rust
fn b_py_call(&mut self, _h: &str, rest: &[Expr], out: &Term, goals: &mut Vec<Term>) -> Result<bool, String> {
    let [e] = rest else { return Ok(false) };
    // Lower e as quoted data (the Python expression tree), then call $host_call.
    let t = self.quoted(e)?;
    self.drain_deferred(goals);
    // $host_call(space, func, args, out)
    goals.push(Term::Compound(
        "$host_call".into(),
        vec![Term::Atom("&self".into()), t, Term::List(vec![]), out.clone()],
    ));
    Ok(true)
}

fn b_py_eval(&mut self, _h: &str, rest: &[Expr], out: &Term, goals: &mut Vec<Term>) -> Result<bool, String> {
    let [Expr::Str(code)] = rest else { return Ok(false) };
    goals.push(Term::Compound(
        "$host_eval".into(),
        vec![Term::Atom("&self".into()), Term::Atom(code), out.clone()],
    ));
    Ok(true)
}
```

### Phase 7: Error propagation

**File:** `/home/hi-z-k/Projects/mork-metta-wam-integration/src/wam/mod.rs`

In `Wam::eval()` answer loop (line 291-312), add a `$host_error` arm mirroring `$space_error` (line 301-308):
```rust
Ok(LeafAnswer::Exception(Term::Compound(name, args)))
    if name == "$host_error" =>
{
    if let [Term::Atom(message)] = args.as_slice() {
        return Err(WamError(message.clone()));
    }
    return Err(WamError(format!("{name}({args:?})")));
}
```

In `Wam::load()` (line 253), replace the `if let Ok(LeafAnswer::Exception(t))` with `run_query_item_to_result(item)?` (already done per current code).

---

## 4. Compatibility decisions needing maintainer input

| Decision | Options | Recommendation |
|----------|---------|----------------|
| Grounded object representation across WAM boundary | `Term::Compound("$gnd", [Term::Integer(id)])` with host side table vs. adding `Term::Grounded` variant to WAM-Core | Side table — no WAM-Core `Term` enum change needed |
| `py-call` argument evaluation | Evaluate MeTTa args before crossing to Python (current design) vs. pass raw | Evaluate — matches VM `expr_to_py` behavior |
| `py-eval` code source | MeTTa string literal only vs. any expression | String literal only — matches VM `eval_py_eval` |
| Error surface | `$host_error` Prolog exception → `WamError` vs. `Atom` error value | `$host_error` exception — mirrors `$space_error`, consistent with WAM-Core error idiom |

---

## 5. Verification plan

1. Build WAM-Core with new trait/system calls (no mork-metta changes needed yet).
2. Implement `PyHostHooks` in mork-metta `src/wam/python_host.rs`.
3. Add `py-call`/`py-eval` lowering in `src/wam/lower.rs`.
4. Add `$host_error` handling in `src/wam/mod.rs`.
5. Run `cargo test --release --locked --offline --features wam,python-bridge --test python_method_parity` — all 5 tests must pass.
6. Run WAM golden harness — `python` and `torch` must transition from `FAIL` to `PASS` without regressing the 92-pass baseline.
7. Run `tests/wam_metta.rs` lib tests — no regressions.

---

## 6. Files summary

| File | Action |
|------|--------|
| `WAM-Core/src/machine/host_call_hooks.rs` | New: `HostCallError`, `HostCallHooks` trait |
| `WAM-Core/src/lib.rs` | Export `HostCallError`, `HostCallHooks` |
| `WAM-Core/src/machine/machine_indices.rs` | Add `host_call_hooks` field to `IndexStore` |
| `WAM-Core/src/machine/metta_install.rs` | Add `Machine::set_host_call_hooks` |
| `WAM-Core/src/machine/system_calls.rs` | Add `sp_host_call`, `sp_host_eval`, helpers, `throw_host_error` |
| `WAM-Core/src/machine/dispatch.rs` | Add `CallHostCall`/`ExecuteHostCall`/`CallHostEval`/`ExecuteHostEval` |
| `WAM-Core/src/instructions.rs` | Add `SpHostCall`/`SpHostEval` instruction variants |
| `WAM-Core/src/machine/mod.rs` | Register `$host_call`/`$host_eval` builtins |
| `mork-metta-wam-integration/src/wam/python_host.rs` | New: `PyHostHooks` implementing `HostCallHooks` |
| `mork-metta-wam-integration/src/wam/mod.rs` | Register hooks in `Wam::new()`; add `$host_error` arm in `eval` |
| `mork-metta-wam-integration/src/wam/lower.rs` | Add `py-call`/`py-eval` to BUILTINS + `b_py_call`/`b_py_eval` |
