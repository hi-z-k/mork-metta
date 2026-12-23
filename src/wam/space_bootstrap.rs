//! Space bootstrap planner and executor for `&self` assertions during `Wam::load`.
//!
//! Owns ground-fact eligibility, contiguous direct-batch packing into `MorkSpace`,
//! flush-before-ineligible ordering, and chunked Prolog fallback execution.

use std::collections::{HashMap, HashSet};

use scryer_prolog::{LeafAnswer, Machine, Term};

use crate::atom::{Atom, Numeric, expr_data};
use crate::parser::Expr;

use super::WamError;
use super::lower::{Lowerer, conjunction};
use super::mork_space::SharedMorkSpaces;
use super::query::QueryEngine;

/// Without `mork/interning`, `ParDataParser::tokenizer` truncates symbols above 63 bytes and
/// `Tag::SymbolSize` debug-asserts `1..=63`.
pub(super) const MAX_MORK_SYMBOL_BYTES: usize = 63;

/// `mork_expr::ExprZipper::write_arity` encodes `LongArity` in 14 bits (`0..=16383`).
pub(super) const MAX_MORK_LIST_ARITY: usize = 16_383;

/// Depth cap for recursive lowering/conversion of ground `Expr` trees.
pub(super) const MAX_GROUND_FACT_DEPTH: usize = 256;

/// Target batch size when packing contiguous eligible ground facts.
pub(super) const DIRECT_BATCH_CAP: usize = 512;

/// Maximum Prolog goals combined into a single fallback query chunk.
pub(super) const FALLBACK_CHUNK_GOALS: usize = 512;

/// `wam-core`'s `DebrayAllocator` inserts `Perm` slot indices into the temporary-register
/// `in_use` bitset during head/first-occurrence compilation, so keeping each helper's shared
/// variables `<= 128` stays safely below `MAX_ARITY = 255`.
pub(super) const MAX_HELPER_SHARED_VARS: usize = 128;

/// Safe recursion bound for iterative validation before `Lowerer::fact` recurses.
pub(super) const MAX_FALLBACK_FACT_DEPTH: usize = 1024;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum SpaceAssertOp {
    Put,
    Add,
}

#[derive(Debug, PartialEq)]
pub(super) enum InstallStep {
    DirectBatch(Vec<Atom>),
    Fallback(Vec<Term>),
}

/// Cumulative diagnostics for space bootstrap execution on a `Wam` instance.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct BootstrapStats {
    pub direct_facts: usize,
    pub direct_batches: usize,
    pub fallback_units: usize,
    pub fallback_chunks: usize,
    pub prolog_goals_compiled: usize,
}

/// Converts `expr` into a `MorkSpace` `Atom` iff it consists solely of ground symbols and
/// `i64`-range integers whose encoding matches `Lowerer::fact` -> `MorkHooks::add`.
///
/// Rejects (returns `None` so the caller falls back to the established Prolog path):
/// - Variables (`$...`)
/// - Empty symbols (`""`), symbols > 63 bytes, and `"[]"` (which lowers as `Term::Atom("[]")` -> `()`)
/// - `(cons h t)` forms (kept on the established fallback path conservatively)
/// - Decimals, integers outside `i64`, and strings
/// - Lists exceeding MORK's 14-bit arity or nesting depth cap
pub(super) fn ground_fact_to_atom(expr: &Expr) -> Option<Atom> {
    ground_fact_to_atom_inner(expr, 0)
}

fn ground_fact_to_atom_inner(expr: &Expr, depth: usize) -> Option<Atom> {
    if depth > MAX_GROUND_FACT_DEPTH {
        return None;
    }
    match expr {
        Expr::Symbol(s) => {
            if s.starts_with('$') || s.is_empty() || s.len() > MAX_MORK_SYMBOL_BYTES || s == "[]" {
                return None;
            }
            let canonical = match s.as_str() {
                "true" => "True",
                "false" => "False",
                other => other,
            };
            Some(Atom::sym(canonical))
        }
        Expr::Number(Numeric::Int(i)) if i64::try_from(i).is_ok() => {
            Some(Atom::Num(Numeric::Int(i.clone())))
        }
        Expr::Number(_) | Expr::Str(_) => None,
        Expr::List(items) => {
            if items.len() > MAX_MORK_LIST_ARITY {
                return None;
            }
            if items.len() == 3 && matches!(&items[0], Expr::Symbol(h) if h == "cons") {
                return None;
            }
            let mut atoms = Vec::with_capacity(items.len());
            for item in items.iter() {
                atoms.push(ground_fact_to_atom_inner(item, depth + 1)?);
            }
            Some(Atom::Expr(expr_data(atoms)))
        }
    }
}

/// Plans ordered `DirectBatch` and single-query bounded-helper `Fallback` steps, flushing before
/// every transition.
pub(super) fn plan_install_steps<'a>(
    ops: impl IntoIterator<Item = (&'a Expr, SpaceAssertOp)>,
    lowerer: &mut Lowerer<'_>,
    direct_enabled: bool,
) -> Result<(Vec<InstallStep>, BootstrapStats), WamError> {
    let mut steps = Vec::new();
    let mut stats = BootstrapStats::default();
    let mut direct_batch = Vec::new();
    let mut current_fallback = Vec::new();
    let mut fallback_unit_idx = 0usize;

    for (expr, op) in ops {
        if direct_enabled
            && op == SpaceAssertOp::Put
            && let Some(atom) = ground_fact_to_atom(expr)
        {
            flush_fallback(&mut current_fallback, &mut steps, &mut stats);
            direct_batch.push(atom);
            stats.direct_facts += 1;
            if direct_batch.len() >= DIRECT_BATCH_CAP {
                steps.push(InstallStep::DirectBatch(std::mem::take(&mut direct_batch)));
                stats.direct_batches += 1;
            }
            continue;
        }

        if !direct_batch.is_empty() {
            steps.push(InstallStep::DirectBatch(std::mem::take(&mut direct_batch)));
            stats.direct_batches += 1;
        }

        validate_fallback_expr(expr)?;
        let mut term = lowerer.fact(expr)?;
        let mut unit = lowerer.take_deferred();
        super::hoist_large_subterms(&mut term, &mut unit);
        let goal = match op {
            SpaceAssertOp::Put => {
                Term::Compound("space_put_".into(), vec![Term::Atom("&self".into()), term])
            }
            SpaceAssertOp::Add => Term::Compound(
                "space_add_".into(),
                vec![Term::Atom("&self".into()), term, Term::Var("_".into())],
            ),
        };
        unit.push(goal);
        super::scope_term_vars(&mut unit, fallback_unit_idx);
        fallback_unit_idx += 1;
        stats.fallback_units += 1;
        stats.prolog_goals_compiled += unit.len();
        current_fallback.append(&mut unit);
    }

    if !direct_batch.is_empty() {
        steps.push(InstallStep::DirectBatch(direct_batch));
        stats.direct_batches += 1;
    }
    flush_fallback(&mut current_fallback, &mut steps, &mut stats);

    Ok((steps, stats))
}

fn flush_fallback(
    current_fallback: &mut Vec<Term>,
    steps: &mut Vec<InstallStep>,
    stats: &mut BootstrapStats,
) {
    if !current_fallback.is_empty() {
        stats.fallback_chunks += 1;
        steps.push(InstallStep::Fallback(std::mem::take(current_fallback)));
    }
}

fn validate_fallback_expr(expr: &Expr) -> Result<(), WamError> {
    let mut stack = vec![(expr, 0usize)];
    while let Some((cur, depth)) = stack.pop() {
        if depth > MAX_FALLBACK_FACT_DEPTH {
            return Err(WamError(format!(
                "space assertion nesting depth {depth} exceeds limit {MAX_FALLBACK_FACT_DEPTH}"
            )));
        }
        if let Expr::List(items) = cur {
            if items.len() > MAX_MORK_LIST_ARITY {
                return Err(WamError(format!(
                    "space assertion list arity {} exceeds MORK limit {MAX_MORK_LIST_ARITY}",
                    items.len()
                )));
            }
            for item in items.iter() {
                stack.push((item, depth + 1));
            }
        }
    }
    Ok(())
}

