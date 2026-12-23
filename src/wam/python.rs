//! WAM-side host hook bridging `'$host_call'/4` and `'$host_eval'/3` to Python.
//!
//! Opaque Python objects stay stored in a Rust-side handle table keyed by
//! monotonic `u64` IDs, surfaced on the WAM heap as `'$gnd'(Id)`.

use wam_core::{HostCallError, HostCallHooks, Term};

#[cfg(feature = "python-bridge")]
use std::collections::HashMap;
#[cfg(feature = "python-bridge")]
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

/// WAM compound functor wrapping an opaque Python object handle: `'$gnd'(Id)`.
pub(super) const GND: &str = "$gnd";

/// Special `$host_call` target wrapper indicating name/value resolution without invocation.
pub(super) const PY_RESOLVE: &str = "$py_resolve";

/// Special `$host_call` target wrapper returning a converted MeTTa value as a Python value.
pub(super) const PY_VAL: &str = "$py_val";

/// Special `$host_call` target representing an empty MeTTa tuple `()`.
pub(super) const PY_EMPTY_TUPLE: &str = "$py_empty_tuple";

/// WAM exception functor thrown by host Python calls.
pub(super) const HOST_ERROR: &str = "$host_error";

/// `HostCallHooks` implementation forwarding WAM Python requests to PyO3.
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

}
