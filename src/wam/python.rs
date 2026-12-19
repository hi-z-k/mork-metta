//! WAM extension callbacks bridging Python calls and evaluation.
//!
//! Opaque Python objects stay stored in a Rust-side handle table keyed by
//! monotonic `u64` IDs, surfaced on the WAM heap as `'$gnd'(Id)`.

use scryer_prolog::{ExtensionError, Term};
use std::sync::Arc;

#[cfg(feature = "python-bridge")]
use std::collections::HashMap;
use std::sync::Mutex;
#[cfg(feature = "python-bridge")]
use std::sync::atomic::{AtomicU64, Ordering};

#[cfg(feature = "python-bridge")]
use pyo3::prelude::*;
#[cfg(feature = "python-bridge")]
use pyo3::types::{
    PyAnyMethods, PyDict, PyDictMethods, PyList, PyListMethods, PyTuple, PyTupleMethods,
};

#[cfg(feature = "python-bridge")]
use super::lower::{DEC, STR};
#[cfg(not(feature = "python-bridge"))]
use crate::eval::python::{DISABLED_PY_CALL_ERROR, DISABLED_PY_EVAL_ERROR};
#[cfg(feature = "python-bridge")]
use crate::eval::python::{
    call_leading_dot_method, call_python_callable, eval_python_code, resolve_python_name,
    str_or_sym_to_py, validate_leading_dot_method,
};

pub(super) fn register_python_callbacks(machine: &mut scryer_prolog::Machine) {
    let hooks = Arc::new(Mutex::new(PyHostHooks::default()));
    let call_hooks = Arc::clone(&hooks);
    machine.register_foreign_call_with_bindings_typed("python_call", 3, move |args| {
        let Term::Atom(space) = &args[0] else {
            unreachable!("validated by Prolog")
        };
        let values = match &args[2] {
            Term::List(items) => items.clone(),
            Term::String(s) => s.chars().map(|c| Term::Atom(c.to_string())).collect(),
            Term::Atom(s) if s == "[]" => vec![],
            _ => unreachable!("validated by Prolog"),
        };
        call_hooks
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .call(space, &args[1], &values)
            .map(|value| (value, vec![]))
            .map_err(host_error)
    });
    machine.register_foreign_call_with_bindings_typed("python_eval", 2, move |args| {
        let Term::Atom(space) = &args[0] else {
            unreachable!("validated by Prolog")
        };
        let code = match &args[1] {
            Term::Atom(s) | Term::String(s) => s.as_str(),
            Term::List(items) if items.is_empty() => "",
            _ => unreachable!("validated by Prolog"),
        };
        hooks
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .eval(space, code)
            .map(|value| (value, vec![]))
            .map_err(host_error)
    });
}

fn host_error(error: String) -> ExtensionError {
    ExtensionError::Exception(Term::compound(HOST_ERROR, [Term::atom(error)]))
}

/// WAM compound functor wrapping an opaque Python object handle: `'$gnd'(Id)`.
pub(super) const GND: &str = "$gnd";

/// Special Python call target wrapper indicating name/value resolution without invocation.
pub(super) const PY_RESOLVE: &str = "$py_resolve";

/// Special Python call target wrapper returning a converted MeTTa value as a Python value.
pub(super) const PY_VAL: &str = "$py_val";

/// Special Python call target representing an empty MeTTa tuple `()`.
pub(super) const PY_EMPTY_TUPLE: &str = "$py_empty_tuple";

/// WAM exception functor thrown by host Python calls.
pub(super) const HOST_ERROR: &str = "$host_error";

/// Bridge forwarding WAM Python requests to PyO3.
#[cfg(feature = "python-bridge")]
pub(super) struct PyHostHooks {
    next_id: AtomicU64,
    objects: Mutex<HashMap<u64, Py<PyAny>>>,
}

#[cfg(feature = "python-bridge")]
impl Default for PyHostHooks {
    fn default() -> Self {
        Self {
            next_id: AtomicU64::new(1),
            objects: Mutex::new(HashMap::new()),
        }
    }
}

#[cfg(feature = "python-bridge")]
impl PyHostHooks {
    fn insert_object(&self, obj: &Bound<'_, PyAny>) -> Term {
        let id = self.next_id.fetch_add(1, Ordering::Relaxed);
        let mut objects = self
            .objects
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        objects.insert(id, obj.clone().unbind());
        Term::Compound(GND.into(), vec![Term::Integer(id.into())])
    }

    fn lookup_object<'py>(&self, id: u64, py: Python<'py>) -> Result<Bound<'py, PyAny>, String> {
        let objects = self
            .objects
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        let obj = objects
            .get(&id)
            .ok_or_else(|| format!("py-call: unknown Python object handle #{id}"))?;
        Ok(obj.bind(py).clone())
    }

    fn term_to_py<'py>(&self, term: &Term, py: Python<'py>) -> Result<Bound<'py, PyAny>, String> {
        match term {
            Term::Compound(name, args) if name == GND => match args.as_slice() {
                [Term::Integer(id)] => {
                    let handle = u64::try_from(id)
                        .map_err(|_| format!("py-call: invalid Python object handle {id}"))?;
                    self.lookup_object(handle, py)
                }
                _ => Err(format!("py-call: malformed handle term {term:?}")),
            },
            Term::Compound(name, args) if name == STR => match args.as_slice() {
                [Term::Atom(s)] => Ok(str_or_sym_to_py(s, py)),
                _ => Err(format!("py-call: malformed string term {term:?}")),
            },
            Term::Compound(name, args) if name == DEC => match args.as_slice() {
                [Term::Atom(s)] => {
                    if let Ok(val) = s.parse::<f64>() {
                        Ok(pyo3::types::PyFloat::new(py, val).into_any())
                    } else {
                        Ok(pyo3::types::PyString::new(py, s).into_any())
                    }
                }
                _ => Err(format!("py-call: malformed decimal term {term:?}")),
            },
            Term::Integer(i) => {
                let s = i.to_string();
                if let Ok(val) = s.parse::<i64>() {
                    Ok(val
                        .into_pyobject(py)
                        .expect("i64 conversion to Python int is infallible")
                        .into_any())
                } else {
                    Ok(pyo3::types::PyString::new(py, &s).into_any())
                }
            }
            Term::Float(f) => Ok(pyo3::types::PyFloat::new(py, *f).into_any()),
            Term::Atom(s) if s == "[]" => Ok(PyList::empty(py).into_any()),
            Term::Atom(s) => Ok(str_or_sym_to_py(s, py)),
            Term::List(items) => {
                let list = PyList::empty(py);
                for item in items {
                    list.append(self.term_to_py(item, py)?)
                        .map_err(|e| e.to_string())?;
                }
                Ok(list.into_any())
            }
            // Scryer WAM represents lists of one-character atoms as Term::String.
            Term::String(s) => {
                let list = PyList::empty(py);
                let mut buf = [0u8; 4];
                for ch in s.chars() {
                    let piece = ch.encode_utf8(&mut buf);
                    list.append(str_or_sym_to_py(piece, py))
                        .map_err(|e| e.to_string())?;
                }
                Ok(list.into_any())
            }
            Term::Compound(head, args) => {
                let list = PyList::empty(py);
                list.append(str_or_sym_to_py(head, py))
                    .map_err(|e| e.to_string())?;
                for arg in args {
                    list.append(self.term_to_py(arg, py)?)
                        .map_err(|e| e.to_string())?;
                }
                Ok(list.into_any())
            }
            Term::Var(name) => Err(format!("py-call: unbound variable '{name}'")),
            other => Err(format!("py-call: unsupported WAM term {other:?}")),
        }
    }

    fn terms_to_py<'py>(
        &self,
        terms: &[Term],
        py: Python<'py>,
    ) -> Result<Vec<Bound<'py, PyAny>>, String> {
        terms.iter().map(|t| self.term_to_py(t, py)).collect()
    }

    fn py_to_term(&self, obj: &Bound<'_, PyAny>) -> Result<Term, String> {
        if obj.is_none() {
            return Ok(Term::List(Vec::new()));
        }
        if let Ok(b) = obj.extract::<bool>() {
            return Ok(Term::Atom(if b { "true" } else { "false" }.to_string()));
        }
        if let Ok(i) = obj.extract::<i128>() {
            return Ok(Term::Integer(i.into()));
        }
        if let Ok(f) = obj.extract::<f64>() {
            if f.is_finite() {
                return Ok(Term::Float(f));
            }
            return Ok(Term::Atom(f.to_string()));
        }
        if let Ok(s) = obj.extract::<String>() {
            // `space_term_to_ast` in WAM-Core rejects `Term::String`, so use MeTTa's `$str(Atom)`.
            return Ok(Term::Compound(STR.into(), vec![Term::Atom(s)]));
        }
        if let Ok(list) = obj.downcast::<PyList>() {
            let mut items = Vec::with_capacity(list.len());
            for item in list.iter() {
                items.push(self.py_to_term(&item)?);
            }
            return Ok(Term::List(items));
        }
        if let Ok(tuple) = obj.downcast::<PyTuple>() {
            let mut items = Vec::with_capacity(tuple.len());
            for item in tuple.iter() {
                items.push(self.py_to_term(&item)?);
            }
            return Ok(Term::List(items));
        }
        if let Ok(dict) = obj.downcast::<PyDict>() {
            let mut items = Vec::with_capacity(dict.len());
            for (k, v) in dict.iter() {
                items.push(Term::List(vec![self.py_to_term(&k)?, self.py_to_term(&v)?]));
            }
            return Ok(Term::List(items));
        }
        Ok(self.insert_object(obj))
    }

    fn call_with_gil(&self, func: &Term, args: &[Term], py: Python<'_>) -> Result<Term, String> {
        match func {
            Term::Atom(tag) if tag == PY_EMPTY_TUPLE => Ok(Term::List(Vec::new())),
            Term::Compound(tag, inner) if tag == PY_EMPTY_TUPLE && inner.is_empty() => {
                Ok(Term::List(Vec::new()))
            }
            Term::Compound(tag, inner) if tag == PY_VAL => {
                let [val] = inner.as_slice() else {
                    return Err(format!("py-call: malformed value wrapper {func:?}"));
                };
                let py_val = self.term_to_py(val, py)?;
                self.py_to_term(&py_val)
            }
            Term::Compound(tag, inner) if tag == PY_RESOLVE => {
                let [target] = inner.as_slice() else {
                    return Err(format!("py-call: malformed resolve wrapper {func:?}"));
                };
                if matches!(target, Term::Compound(h, _) if h == GND) {
                    return Ok(target.clone());
                }
                match target {
                    Term::Atom(name) => {
                        let resolved = resolve_python_name(name, py)?;
                        self.py_to_term(&resolved)
                    }
                    Term::Compound(h, parts) if h == STR => {
                        let [Term::Atom(name)] = parts.as_slice() else {
                            return Err(format!("py-call: malformed string term {target:?}"));
                        };
                        let resolved = resolve_python_name(name, py)?;
                        self.py_to_term(&resolved)
                    }
                    other => {
                        let py_val = self.term_to_py(other, py)?;
                        self.py_to_term(&py_val)
                    }
                }
            }
            Term::Atom(head) => {
                if let Some(method_name) = validate_leading_dot_method(head, args.len())? {
                    let py_args = self.terms_to_py(args, py)?;
                    let res = call_leading_dot_method(head, method_name, &py_args, py)?;
                    self.py_to_term(&res)
                } else {
                    let callee = resolve_python_name(head, py)?;
                    let py_args = self.terms_to_py(args, py)?;
                    let res = call_python_callable(&callee, &py_args, py)?;
                    self.py_to_term(&res)
                }
            }
            Term::Compound(h, parts) if h == STR => {
                let [Term::Atom(name)] = parts.as_slice() else {
                    return Err(format!("py-call: malformed string term {func:?}"));
                };
                let callee = resolve_python_name(name, py)?;
                let py_args = self.terms_to_py(args, py)?;
                let res = call_python_callable(&callee, &py_args, py)?;
                self.py_to_term(&res)
            }
            other => {
                let callee = self.term_to_py(other, py)?;
                let py_args = self.terms_to_py(args, py)?;
                let res = call_python_callable(&callee, &py_args, py)?;
                self.py_to_term(&res)
            }
        }
    }
}

#[cfg(feature = "python-bridge")]
impl PyHostHooks {
    fn call(&mut self, _space: &str, func: &Term, args: &[Term]) -> Result<Term, String> {
        if let Term::Compound(tag, inner) = func
            && tag == "$py_import"
        {
            let [Term::Atom(path), Term::Atom(base)] = inner.as_slice() else {
                return Err("invalid Python import path".to_owned());
            };
            let resolved = resolve_python_import(path, std::path::Path::new(base))
                .ok_or_else(|| format!("import!: cannot find '{path}'"))?;
            let canonical = std::fs::canonicalize(resolved)
                .map_err(|e| format!("import!: cannot find '{path}': {e}"))?;
            crate::eval::python::eval_py_import_library(&canonical)?;
            return Ok(Term::Atom("True".into()));
        }
        Python::with_gil(|py| self.call_with_gil(func, args, py))
    }

    fn eval(&mut self, _space: &str, code: &str) -> Result<Term, String> {
        Python::with_gil(|py| {
            let res = eval_python_code(code, py, "py-eval: invalid code string", "py-eval: error")?;
            self.py_to_term(&res)
        })
    }
}

/// Fallback bridge when the `python-bridge` feature is disabled.
#[cfg(not(feature = "python-bridge"))]
#[derive(Default)]
pub(super) struct PyHostHooks;

#[cfg(not(feature = "python-bridge"))]
impl PyHostHooks {
    fn call(&mut self, _space: &str, _func: &Term, _args: &[Term]) -> Result<Term, String> {
        Err(DISABLED_PY_CALL_ERROR.to_owned())
    }

    fn eval(&mut self, _space: &str, _code: &str) -> Result<Term, String> {
        Err(DISABLED_PY_EVAL_ERROR.to_owned())
    }
}

#[cfg(feature = "python-bridge")]
fn resolve_python_import(path: &str, import_dir: &std::path::Path) -> Option<std::path::PathBuf> {
    let with_ext = format!("{path}.py");
    [
        std::path::PathBuf::from(path),
        std::path::PathBuf::from(&with_ext),
        import_dir.join(path),
        import_dir.join(with_ext),
    ]
    .into_iter()
    .find(|candidate| candidate.exists())
}

#[cfg(all(test, feature = "python-bridge"))]
#[path = "python_import_resolution_tests.rs"]
mod import_resolution_tests;
