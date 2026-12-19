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

fn collect_term_vars_iter(root: &Term, out: &mut Vec<String>, seen: &mut HashSet<String>) {
    let mut stack = vec![root];
    while let Some(term) = stack.pop() {
        match term {
            // Keep `"_"` as a named variable: `wam-core`'s `to_ast` maps `Term::Var("_")` to
            // `VarPtr::from("_")` rather than `AnonVar`, so unchunked conjunctions share `"_"`
            // across goals (e.g. `space_add_` output arg).
            Term::Var(v) => {
                if seen.insert(v.clone()) {
                    out.push(v.clone());
                }
            }
            Term::List(items) | Term::Compound(_, items) => {
                for item in items.iter().rev() {
                    stack.push(item);
                }
            }
            _ => {}
        }
    }
}

fn pack_var_tree(mut terms: Vec<Term>, max_len: usize) -> Term {
    while terms.len() > max_len {
        let mut next = Vec::with_capacity(terms.len().div_ceil(max_len));
        let mut iter = terms.into_iter();
        loop {
            let chunk: Vec<Term> = iter.by_ref().take(max_len).collect();
            if chunk.is_empty() {
                break;
            }
            next.push(Term::List(chunk));
        }
        terms = next;
    }
    Term::List(terms)
}

/// Allocates fresh arity-0/1 Prolog predicate names that never collide with user definitions,
/// dynamic rules, imported Prolog predicates, translator rules, or loaded `user` predicates.
pub(super) struct FreshPredContext<'a> {
    pub defs: &'a HashMap<String, Vec<usize>>,
    pub dynamic: &'a [(String, usize)],
    pub imported: &'a HashSet<String>,
    pub translator_rules: &'a HashSet<String>,
    pub machine: &'a mut Machine,
    pub query: &'a mut QueryEngine,
    pub next_name_id: usize,
    pub used: HashSet<String>,
}

impl FreshPredContext<'_> {
    pub(super) fn alloc_name(&mut self, prefix: &str) -> Result<String, WamError> {
        loop {
            self.next_name_id += 1;
            let cand = format!("{prefix}{}", self.next_name_id);
            if self.is_taken(&cand)? {
                continue;
            }
            self.used.insert(cand.clone());
            return Ok(cand);
        }
    }

    fn is_taken(&mut self, name: &str) -> Result<bool, WamError> {
        if self.used.contains(name)
            || self.defs.contains_key(name)
            || self.dynamic.iter().any(|(n, _)| n == name)
            || self.imported.contains(name)
            || self.translator_rules.contains(name)
        {
            return Ok(true);
        }
        let escaped = name.replace('\\', "\\\\").replace('\'', "''");
        let query = format!(
            "current_predicate(user:'{escaped}'/0) ; current_predicate(user:'{escaped}'/1)."
        );
        for item in self.machine.run_query(&query) {
            match item {
                Ok(LeafAnswer::True | LeafAnswer::LeafAnswer { .. }) => return Ok(true),
                Ok(LeafAnswer::False) => {}
                Ok(LeafAnswer::Exception(e)) => {
                    return Err(WamError(format!("predicate probe failed: {e:?}")));
                }
                Err(e) => return Err(WamError(format!("predicate probe failed: {e:?}"))),
            }
        }
        Ok(false)
    }
}

/// Compiles `goals` under `name` without ever building a conjunction longer than `max_goals`.
///
/// Oversized groups are factored recursively into helper predicates (allocated via `alloc_helper`)
/// that each share at most `MAX_HELPER_SHARED_VARS` variables with the rest of the group (keeping
/// `DebrayAllocator` well below `MAX_ARITY = 255`), while any single goal referencing more than
/// `MAX_HELPER_SHARED_VARS` shared variables stays in the enclosing goal list.
pub(super) fn compile_bounded_chunk_clauses(
    name: &str,
    mut goals: Vec<Term>,
    max_goals: usize,
    alloc_helper: &mut impl FnMut() -> Result<String, WamError>,
) -> Result<Vec<Term>, WamError> {
    let mut clauses = Vec::new();
    while goals.len() > max_goals {
        let prev_len = goals.len();
        let mut goal_vars: Vec<Vec<String>> = Vec::with_capacity(goals.len());
        let mut var_total_goals: HashMap<String, usize> = HashMap::new();
        for goal in &goals {
            let mut vars = Vec::new();
            let mut seen = HashSet::new();
            collect_term_vars_iter(goal, &mut vars, &mut seen);
            for v in &vars {
                *var_total_goals.entry(v.clone()).or_default() += 1;
            }
            goal_vars.push(vars);
        }

        let mut top_goals = Vec::new();
        let mut slice: Vec<Term> = Vec::new();
        let mut slice_var_counts: HashMap<String, usize> = HashMap::new();

        let flush_slice = |slice: &mut Vec<Term>,
                           slice_var_counts: &mut HashMap<String, usize>,
                           clauses: &mut Vec<Term>,
                           top_goals: &mut Vec<Term>,
                           alloc_helper: &mut dyn FnMut() -> Result<String, WamError>|
         -> Result<(), WamError> {
            if slice.is_empty() {
                return Ok(());
            }
            let mut shared: Vec<Term> = slice_var_counts
                .iter()
                .filter_map(|(v, &cnt)| {
                    if var_total_goals.get(v).copied().unwrap_or(0) > cnt {
                        Some(Term::Var(v.clone()))
                    } else {
                        None
                    }
                })
                .collect();
            shared.sort_by(|a, b| match (a, b) {
                (Term::Var(x), Term::Var(y)) => x.cmp(y),
                _ => std::cmp::Ordering::Equal,
            });

            let taken = std::mem::take(slice);
            slice_var_counts.clear();
            if taken.len() == 1 {
                top_goals.extend(taken);
                return Ok(());
            }

            let helper_name = alloc_helper()?;
            let head = if shared.is_empty() {
                Term::Atom(helper_name)
            } else {
                Term::Compound(helper_name, vec![pack_var_tree(shared, max_goals)])
            };
            clauses.push(Term::Compound(
                ":-".into(),
                vec![head.clone(), conjunction(taken)],
            ));
            top_goals.push(head);
            Ok(())
        };

        for (goal, vars) in goals.into_iter().zip(goal_vars) {
            let goal_shared_count = vars
                .iter()
                .filter(|v| var_total_goals.get(*v).copied().unwrap_or(0) > 1)
                .count();

            if goal_shared_count > MAX_HELPER_SHARED_VARS {
                flush_slice(
                    &mut slice,
                    &mut slice_var_counts,
                    &mut clauses,
                    &mut top_goals,
                    alloc_helper,
                )?;
                top_goals.push(goal);
                continue;
            }

            let mut projected_shared = slice_var_counts
                .iter()
                .filter(|(v, cnt)| var_total_goals.get(*v).copied().unwrap_or(0) > **cnt)
                .count();
            for v in &vars {
                let total = var_total_goals.get(v).copied().unwrap_or(0);
                if total > 1 && !slice_var_counts.contains_key(v) {
                    projected_shared += 1;
                }
            }

            if !slice.is_empty()
                && (slice.len() >= max_goals || projected_shared > MAX_HELPER_SHARED_VARS)
            {
                flush_slice(
                    &mut slice,
                    &mut slice_var_counts,
                    &mut clauses,
                    &mut top_goals,
                    alloc_helper,
                )?;
            }

            for v in vars {
                *slice_var_counts.entry(v).or_default() += 1;
            }
            slice.push(goal);
        }

        flush_slice(
            &mut slice,
            &mut slice_var_counts,
            &mut clauses,
            &mut top_goals,
            alloc_helper,
        )?;

        if top_goals.len() >= prev_len {
            return Err(WamError(format!(
                "oversized space assertion requires {} bounded helper goals (limit {max_goals})",
                top_goals.len()
            )));
        }
        goals = top_goals;
    }

    clauses.push(Term::Compound(
        ":-".into(),
        vec![Term::Atom(name.to_owned()), conjunction(goals)],
    ));
    Ok(clauses)
}

/// Executes planned bootstrap steps sequentially against the shared `&self` store and `Machine`.
///
/// Each contiguous `Fallback` step runs as a single `run_query` (factored via bounded helpers when
/// > `FALLBACK_CHUNK_GOALS`), preserving Prolog backtracking across all fallback units while
/// bounding conjunction depth. Must only be called after rule compilation (`add_clauses`) succeeds.
pub(super) fn execute_plan(
    steps: Vec<InstallStep>,
    spaces: &SharedMorkSpaces,
    pred_ctx: &mut FreshPredContext<'_>,
) -> Result<(), WamError> {
    for step in steps {
        match step {
            InstallStep::DirectBatch(atoms) => {
                // On encoding error, `add_atoms_bulk` leaves any already-inserted prefix in `&self`
                // and returns `Err`; propagate immediately without retrying the written prefix.
                spaces.add_atoms_bulk("&self", &atoms).map_err(WamError)?;
            }
            InstallStep::Fallback(goals) => {
                let name = pred_ctx.alloc_name("$wam_boot_q")?;
                let mut alloc_helper = || pred_ctx.alloc_name("$wam_boot_h");
                let clauses = compile_bounded_chunk_clauses(
                    &name,
                    goals,
                    FALLBACK_CHUNK_GOALS,
                    &mut alloc_helper,
                )?;
                if !pred_ctx
                    .query
                    .run_bootstrap_region(pred_ctx.machine, &name, clauses)?
                {
                    return Ok(());
                }
            }
        }
    }
    Ok(())
}
