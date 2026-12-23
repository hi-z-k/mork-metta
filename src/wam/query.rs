//! Query preparation, direct predicate invocation, bounded shape reuse, and code reclamation.
//!
//! Owns executable lifetime, argument binding, and invalidation at the Core query seam so callers
//! (`Wam::eval`, bootstrap chunk runner) never duplicate stub cleanup, variable naming, or
//! stale-code checks.

use std::collections::HashMap;
use std::hash::{Hash, Hasher};
use std::sync::Arc;

use rustc_hash::FxHasher;
use scryer_prolog::{CompiledQueryRegion, LeafAnswer, Machine, QueryState, Term};

use crate::atom::Numeric;
use crate::parser::Expr;

use super::lower::{DefsView, LowerConfig, Lowerer, STR, Sigs, conjunction, is_builtin};
use super::python::HOST_ERROR;
use super::{WamError, back, unwrap_host_error};

/// Maximum number of compiled query shapes retained at once.
const MAX_CACHED_SHAPES: usize = 128;

/// Ring capacity for 2-hit admission filter so one-off queries bypass parameterization.
const SEEN_RING_LEN: usize = 256;

/// Compact dead evicted code ranges in one linear pass once dead instructions reach this threshold.
const COMPACT_DEAD_INSNS: usize = 2048;

/// Enter admission cooldown after this many consecutive misses on a full cache without a hit.
const THRASH_MISS_LIMIT: usize = 64;

/// Number of cache-miss queries to bypass admission during thrash cooldown.
const THRASH_COOLDOWN_QUERIES: usize = 256;

/// Maximum number of extracted parameter slots for a single cached query shape.
const MAX_SHAPE_PARAMS: usize = 64;

/// Transient predicate name for one-shot queries and bootstrap chunks.
const TRANSIENT_PRED: &str = "$qt";
const TRANSIENT_AUX_PREFIX: &str = "$qt_a";
const BOOTSTRAP_PRED: &str = "$qb";

/// Non-cacheable forms: runtime evaluation/parsing, imports, dynamic space/rule/state mutations,
/// or CLP constraints.
const UNCACHEABLE_HEADS: &[&str] = &[
    "eval",
    "parse",
    "import!",
    "translatePredicate",
    "callPredicate",
    "succeedsPredicate",
    "assertzPredicate",
    "retractPredicate",
    "import_prolog_function",
    "add-translator-rule!",
    "py-call",
    "py-eval",
    "bind!",
    "add-atom",
    "remove-atom",
    "new-space",
    "change-state!",
    "get-state",
    "#+",
];

/// Counters exposing query preparation and code-reuse behavior for tests and diagnostics.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub(super) struct QueryMetrics {
    pub(super) direct_calls: usize,
    pub(super) cache_hits: usize,
    pub(super) compiles: usize,
    pub(super) evictions: usize,
    pub(super) reclaimed_regions: usize,
    pub(super) invalidations: usize,
}

#[derive(Debug)]
struct CachedQuery {
    shape_hash: u64,
    shape: Expr,
    slot_id: usize,
    pred_name: String,
    region: CompiledQueryRegion,
    last_used: u64,
}

/// Manages compiled query wrappers, direct predicate invocation, and cache invalidation.
pub(super) struct QueryEngine {
    cache_enabled: bool,
    query_code_base: usize,
    epoch: u64,
    use_counter: u64,
    free_slots: Vec<usize>,
    cache: Vec<CachedQuery>,
    dead_ranges: Vec<(usize, usize)>,
    dead_insns: usize,
    seen_hashes: [u64; SEEN_RING_LEN],
    seen_pos: usize,
    misses_since_hit: usize,
    admit_cooldown: usize,
    metrics: QueryMetrics,
}

impl QueryEngine {
    #[must_use]
    pub(super) fn new(machine: &Machine, cache_enabled: bool) -> Self {
        let mut free_slots: Vec<usize> = (0..MAX_CACHED_SHAPES).rev().collect();
        // Keep order 0..MAX_CACHED_SHAPES when popping.
        free_slots.shrink_to_fit();
        Self {
            cache_enabled,
            query_code_base: machine.code_len(),
            epoch: 0,
            use_counter: 0,
            free_slots,
            cache: Vec::with_capacity(MAX_CACHED_SHAPES),
            dead_ranges: Vec::new(),
            dead_insns: 0,
            seen_hashes: [0; SEEN_RING_LEN],
            seen_pos: 0,
            misses_since_hit: 0,
            admit_cooldown: 0,
            metrics: QueryMetrics::default(),
        }
    }

    #[must_use]
    #[allow(dead_code)]
    pub(super) fn metrics(&self) -> QueryMetrics {
        self.metrics
    }

    #[must_use]
    #[allow(dead_code)]
    pub(super) fn cached_len(&self) -> usize {
        self.cache.len()
    }

    /// Invalidates and reclaims all cached query wrappers (e.g. after `Wam::load`).
    pub(super) fn invalidate(&mut self, machine: &mut Machine) {
        self.epoch += 1;
        self.metrics.invalidations += 1;

        while let Some(entry) = self.cache.pop() {
            machine.unregister_query_region(&entry.region);
            self.dead_insns += entry.region.end.saturating_sub(entry.region.start);
            self.dead_ranges
                .push((entry.region.start, entry.region.end));
            self.free_slots.push(entry.slot_id);
        }
        self.compact_dead(machine);
        self.seen_hashes = [0; SEEN_RING_LEN];
        self.seen_pos = 0;
        self.misses_since_hit = 0;
        self.admit_cooldown = 0;
        self.query_code_base = machine.code_len();
    }

    fn evict_lru(&mut self, machine: &mut Machine) {
        let Some((victim_idx, _)) = self
            .cache
            .iter()
            .enumerate()
            .min_by_key(|(_, entry)| entry.last_used)
        else {
            return;
        };

        let victim = self.cache.swap_remove(victim_idx);
        self.metrics.evictions += 1;
        machine.unregister_query_region(&victim.region);
        self.dead_insns += victim.region.end.saturating_sub(victim.region.start);
        self.dead_ranges
            .push((victim.region.start, victim.region.end));
        self.free_slots.push(victim.slot_id);

        if self.dead_insns >= COMPACT_DEAD_INSNS {
            self.compact_dead(machine);
        }
    }

    fn compact_dead(&mut self, machine: &mut Machine) {
        if self.dead_ranges.is_empty() {
            return;
        }
        let mut survivor_regions: Vec<CompiledQueryRegion> =
            self.cache.iter().map(|e| e.region.clone()).collect();
        if machine.compact_query_regions(
            &self.dead_ranges,
            &mut survivor_regions,
            self.query_code_base,
        ) {
            self.metrics.reclaimed_regions += self.dead_ranges.len();
            for (entry, updated) in self.cache.iter_mut().zip(survivor_regions) {
                entry.region = updated;
            }
        } else {
            self.query_code_base = self.query_code_base.max(machine.code_len());
        }
        self.dead_ranges.clear();
        self.dead_insns = 0;
    }

}

/// Checks if `e` is a direct call `(h arg1 .. argN)` to an installed user predicate `h/(N+1)`
/// whose arguments are simple scalar values/variables (no nested calls, no deferred goals).
fn try_direct_call<'a>(
    defs: DefsView<'_>,
    cfg: LowerConfig<'_>,
    e: &'a Expr,
) -> Option<(&'a str, Vec<Term>)> {
    let Expr::List(items) = e else {
        return None;
    };
    let (Expr::Symbol(h), rest) = items.split_first()? else {
        return None;
    };
    if h.starts_with('$')
        || is_builtin(h)
        || cfg.translator_rules.contains(h)
        || !defs.has_arity(h, rest.len())
    {
        return None;
    }

    // Check `rest.len() + 1` fits within Scryer's register file.
    if rest.len() >= 1023 {
        return None;
    }

    let mut args = Vec::with_capacity(rest.len() + 1);
    for a in rest {
        let term = scalar_arg_to_term(a)?;
        args.push(term);
    }
    args.push(Term::Var("Res".into()));
    Some((h.as_str(), args))
}

/// Converts a scalar/variable MeTTa argument to a Prolog `Term` if it behaves identically
/// under both quoted (`Atom`/`Expression` sig) and evaluated (`operand`) lowering.
fn scalar_arg_to_term(e: &Expr) -> Option<Term> {
    match e {
        Expr::Number(Numeric::Int(i)) if i64::try_from(i).is_ok() => Some(Term::Integer(i.clone())),
        Expr::Str(s) => Some(Term::Compound(STR.into(), vec![Term::Atom(s.clone())])),
        Expr::Symbol(s) => {
            if let Some(name) = s.strip_prefix('$') {
                Some(Term::Var(format!("V_{name}")))
            } else if s == "Empty" {
                None
            } else {
                let atom = match s.as_str() {
                    "true" => "True",
                    "false" => "False",
                    other => other,
                };
                Some(Term::Atom(atom.to_string()))
            }
        }
        _ => None,
    }
}

