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
#[cfg(test)]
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
    reuse_identical: bool,
    previous_query: Option<Expr>,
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
            reuse_identical: !cache_enabled,
            previous_query: None,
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

    #[cfg(test)]
    pub(super) fn query_code_base(&self) -> usize {
        self.query_code_base
    }

    #[cfg(test)]
    pub(super) fn set_cache_enabled(&mut self, machine: &mut Machine, enabled: bool) {
        if !enabled {
            self.invalidate(machine);
        }
        self.cache_enabled = enabled;
        self.reuse_identical = false;
        self.previous_query = None;
    }

    /// Invalidates and reclaims all cached query wrappers (e.g. after `Wam::load`).
    pub(super) fn invalidate(&mut self, machine: &mut Machine) {
        self.previous_query = None;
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

    /// Compiles and executes one bootstrap chunk at zero arity, then reclaims its code.
    #[cfg(test)]
    pub(super) fn run_bootstrap_chunk(
        &mut self,
        machine: &mut Machine,
        chunk: Vec<Term>,
    ) -> Result<bool, WamError> {
        let clause = Term::Compound(
            ":-".into(),
            vec![Term::Atom(BOOTSTRAP_PRED.into()), conjunction(chunk)],
        );
        self.compile_and_run_transient(machine, vec![clause], |m| {
            m.run_predicate(BOOTSTRAP_PRED, &[])
                .map_err(WamError)
                .and_then(consume_bootstrap)
        })
    }

    /// Compiles and executes a named zero-arity bootstrap region, then reclaims its code.
    ///
    /// Used by space bootstrap bounded-helper fallback chunks so transient helper clauses do not
    /// leak into the permanent code area.
    pub(super) fn run_bootstrap_region(
        &mut self,
        machine: &mut Machine,
        pred_name: &str,
        clauses: Vec<Term>,
    ) -> Result<bool, WamError> {
        self.compile_and_run_transient(machine, clauses, |m| {
            m.run_predicate(pred_name, &[])
                .map_err(WamError)
                .and_then(consume_bootstrap)
        })
    }

    /// Evaluates a MeTTa expression `e` against `machine` and returns all solutions.
    pub(super) fn eval(
        &mut self,
        machine: &mut Machine,
        defs: &HashMap<String, Vec<usize>>,
        dynamic: &[(String, usize)],
        cfg: LowerConfig<'_>,
        e: &Expr,
    ) -> Result<Vec<Expr>, WamError> {
        let defs_view = DefsView::new(defs, dynamic);

        if let Some((pred, args)) = try_direct_call(defs_view, cfg, e) {
            self.previous_query = None;
            self.metrics.direct_calls += 1;
            return self.run_for_var_and_sync(machine, pred, &args);
        }

        if self.cache_enabled && is_cache_eligible(e, dynamic, cfg) {
            let h = compute_shape_hash(e, cfg.sigs);
            if let Some(res) = self.try_hit_by_shape(machine, cfg.sigs, e, h)? {
                return Ok(res);
            }
            if self.should_admit_shape(h)
                && let Some(extracted) = extract_query_shape(e, cfg.sigs)
            {
                return self.eval_cached(machine, defs, dynamic, cfg, h, extracted);
            }
        }

        if self.reuse_identical && is_cache_eligible(e, dynamic, cfg) {
            if self.previous_query.as_ref() == Some(e) {
                // Zero is reserved for exact queries. Keep the original
                // expression so quoted terms retain their compile-time meaning.
                let extracted = ExtractedShape {
                    shape: e.clone(),
                    args: Vec::new(),
                    param_count: 0,
                };
                return self.eval_cached(machine, defs, dynamic, cfg, 0, extracted);
            }
            self.previous_query = Some(e.clone());
        } else {
            self.previous_query = None;
        }

        self.eval_transient(machine, defs, dynamic, cfg, e)
    }

    fn eval_transient(
        &mut self,
        machine: &mut Machine,
        defs: &HashMap<String, Vec<usize>>,
        dynamic: &[(String, usize)],
        cfg: LowerConfig<'_>,
        e: &Expr,
    ) -> Result<Vec<Expr>, WamError> {
        let res_var = Term::Var("Res".into());
        let mut lowerer = Lowerer::with_dynamic(defs, dynamic)
            .with_config(cfg)
            .with_aux_prefix(TRANSIENT_AUX_PREFIX);
        let mut goals = Vec::new();
        lowerer.body(e, &res_var, &mut goals)?;

        let clause = Term::Compound(
            ":-".into(),
            vec![
                Term::Compound(TRANSIENT_PRED.into(), vec![res_var]),
                conjunction(goals),
            ],
        );
        let mut clauses = lowerer.take_aux();
        clauses.push(clause);

        self.compile_and_run_transient(machine, clauses, |m| {
            m.run_predicate_for_var(TRANSIENT_PRED, &[Term::Var("Res".into())], "Res")
                .map_err(WamError)
                .and_then(collect_eval_results)
        })
    }

    fn compile_and_run_transient<T>(
        &mut self,
        machine: &mut Machine,
        clauses: Vec<Term>,
        run: impl FnOnce(&mut Machine) -> Result<T, WamError>,
    ) -> Result<T, WamError> {
        let pre_len = machine.code_len();
        let region = match machine.compile_query_region(clauses) {
            Ok(region) => region,
            Err(err) => {
                self.sync_code_base_after_run(machine, pre_len);
                return Err(WamError(err));
            }
        };
        self.metrics.compiles += 1;

        let res = run(machine);
        self.reclaim_transient(machine, &region);
        res
    }

    fn run_for_var_and_sync(
        &mut self,
        machine: &mut Machine,
        pred: &str,
        args: &[Term],
    ) -> Result<Vec<Expr>, WamError> {
        let pre_len = machine.code_len();
        let res = machine
            .run_predicate_for_var(pred, args, "Res")
            .map_err(WamError)
            .and_then(collect_eval_results);
        self.sync_code_base_after_run(machine, pre_len);
        res
    }

    fn try_hit_by_shape(
        &mut self,
        machine: &mut Machine,
        sigs: &Sigs,
        e: &Expr,
        shape_hash: u64,
    ) -> Result<Option<Vec<Expr>>, WamError> {
        // Fast check: only extract shape + args if any cached entry has matching hash or structure.
        // Note: `CachedQuery` stores `shape_hash` to reject non-matching entries in O(1) without allocating.
        let mut matched_pos = None;
        for (idx, entry) in self.cache.iter().enumerate() {
            if entry.shape_hash == shape_hash {
                matched_pos = Some(idx);
                break;
            }
        }
        let Some(pos) = matched_pos else {
            return Ok(None);
        };
        let Some(extracted) = extract_query_shape(e, sigs) else {
            return Ok(None);
        };
        if self.cache[pos].shape != extracted.shape {
            // Hash collision fallback: linear scan by full structural equality.
            let Some(exact_pos) = self
                .cache
                .iter()
                .position(|entry| entry.shape_hash == shape_hash && entry.shape == extracted.shape)
            else {
                return Ok(None);
            };
            return self
                .run_cache_hit(machine, exact_pos, extracted.args)
                .map(Some);
        }
        self.run_cache_hit(machine, pos, extracted.args).map(Some)
    }

    fn run_cache_hit(
        &mut self,
        machine: &mut Machine,
        pos: usize,
        mut call_args: Vec<Term>,
    ) -> Result<Vec<Expr>, WamError> {
        self.use_counter += 1;
        self.cache[pos].last_used = self.use_counter;
        self.misses_since_hit = 0;
        self.admit_cooldown = 0;
        let pred_name = self.cache[pos].pred_name.clone();
        self.metrics.cache_hits += 1;

        call_args.push(Term::Var("Res".into()));
        self.run_for_var_and_sync(machine, &pred_name, &call_args)
    }

    fn should_admit_shape(&mut self, shape_hash: u64) -> bool {
        if self.admit_cooldown > 0 {
            self.admit_cooldown -= 1;
            return false;
        }
        if !self.seen_hashes.contains(&shape_hash) {
            self.seen_hashes[self.seen_pos] = shape_hash;
            self.seen_pos = (self.seen_pos + 1) % SEEN_RING_LEN;
            return false;
        }
        if self.cache.len() >= MAX_CACHED_SHAPES {
            self.misses_since_hit += 1;
            if self.misses_since_hit >= THRASH_MISS_LIMIT {
                self.admit_cooldown = THRASH_COOLDOWN_QUERIES;
                self.misses_since_hit = 0;
                return false;
            }
        }
        true
    }

    fn eval_cached(
        &mut self,
        machine: &mut Machine,
        defs: &HashMap<String, Vec<usize>>,
        dynamic: &[(String, usize)],
        cfg: LowerConfig<'_>,
        shape_hash: u64,
        extracted: ExtractedShape,
    ) -> Result<Vec<Expr>, WamError> {
        self.use_counter += 1;
        let stamp = self.use_counter;

        if let Some(pos) = self
            .cache
            .iter()
            .position(|entry| entry.shape_hash == shape_hash && entry.shape == extracted.shape)
        {
            return self.run_cache_hit(machine, pos, extracted.args);
        }

        if self.cache.len() >= MAX_CACHED_SHAPES {
            self.evict_lru(machine);
        }

        let slot_id = self
            .free_slots
            .pop()
            .expect("free slot available after eviction");
        let pred_name = format!("$qc_{slot_id}");
        let aux_prefix = format!("$qc_{slot_id}_a");

        let mut head_args: Vec<Term> = (0..extracted.param_count)
            .map(|i| Term::Var(format!("V___qp{i}")))
            .collect();
        let res_var = Term::Var("Res".into());
        head_args.push(res_var.clone());

        let mut lowerer = Lowerer::with_dynamic(defs, dynamic)
            .with_config(cfg)
            .with_aux_prefix(&aux_prefix);
        let mut goals = Vec::new();
        if let Err(err) = lowerer.body(&extracted.shape, &res_var, &mut goals) {
            self.free_slots.push(slot_id);
            return Err(WamError(err));
        }

        let clause = Term::Compound(
            ":-".into(),
            vec![
                Term::Compound(pred_name.clone(), head_args),
                conjunction(goals),
            ],
        );
        let mut clauses = lowerer.take_aux();
        clauses.push(clause);

        let pre_compile_len = machine.code_len();
        let region = match machine.compile_query_region(clauses) {
            Ok(r) => r,
            Err(err) => {
                self.sync_code_base_after_run(machine, pre_compile_len);
                self.free_slots.push(slot_id);
                return Err(WamError(err));
            }
        };
        self.metrics.compiles += 1;

        self.cache.push(CachedQuery {
            shape_hash,
            shape: extracted.shape,
            slot_id,
            pred_name: pred_name.clone(),
            region,
            last_used: stamp,
        });

        let mut call_args = extracted.args;
        call_args.push(Term::Var("Res".into()));
        self.run_for_var_and_sync(machine, &pred_name, &call_args)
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

    fn reclaim_transient(&mut self, machine: &mut Machine, region: &CompiledQueryRegion) {
        if machine.reclaim_query_region(region, &mut [], self.query_code_base) {
            self.metrics.reclaimed_regions += 1;
        } else {
            self.query_code_base = self.query_code_base.max(machine.code_len());
        }
    }

    fn sync_code_base_after_run(&mut self, machine: &Machine, pre_len: usize) {
        let post_len = machine.code_len();
        if post_len > pre_len {
            // An `assertz` / dynamic mutation appended instructions during query execution;
            // protect everything up to `post_len` from future query-code compaction.
            self.query_code_base = self.query_code_base.max(post_len);
        }
    }
}

fn consume_bootstrap(state: QueryState<'_>) -> Result<bool, WamError> {
    let mut succeeded = false;
    for item in state {
        match item {
            Ok(LeafAnswer::True | LeafAnswer::LeafAnswer { .. }) => succeeded = true,
            Ok(LeafAnswer::Exception(Term::Compound(name, args)))
                if name == "$space_error" || name == HOST_ERROR =>
            {
                return Err(unwrap_host_error(&name, &args));
            }
            Ok(LeafAnswer::Exception(t)) => return Err(WamError(format!("{t:?}"))),
            Ok(LeafAnswer::False) | Err(_) => {}
        }
    }
    Ok(succeeded)
}

fn collect_eval_results(state: QueryState<'_>) -> Result<Vec<Expr>, WamError> {
    let mut results = Vec::new();
    for item in state {
        match item {
            Ok(LeafAnswer::LeafAnswer { bindings, .. }) => {
                let term = bindings
                    .get("Res")
                    .ok_or_else(|| WamError("Res unbound".into()))?;
                results.push(back(term)?);
            }
            Ok(LeafAnswer::True) => return Err(WamError("Res unbound".into())),
            Ok(LeafAnswer::False) => {}
            Ok(LeafAnswer::Exception(Term::Compound(name, args)))
                if name == "$space_error" || name == HOST_ERROR =>
            {
                return Err(unwrap_host_error(&name, &args));
            }
            Ok(LeafAnswer::Exception(t)) => return Err(WamError(format!("{t:?}"))),
            Err(e) => return Err(WamError(format!("{e:?}"))),
        }
    }
    Ok(results)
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

struct ExtractedShape {
    shape: Expr,
    args: Vec<Term>,
    param_count: usize,
}

fn extract_query_shape(e: &Expr, sigs: &Sigs) -> Option<ExtractedShape> {
    let mut args = Vec::new();
    let shape = extract_expr(e, sigs, &mut args, false)?;
    let param_count = args.len();
    Some(ExtractedShape {
        shape,
        args,
        param_count,
    })
}

fn compute_shape_hash(e: &Expr, sigs: &Sigs) -> u64 {
    let mut h = FxHasher::default();
    let mut count = 0usize;
    hash_expr(e, sigs, &mut h, false, &mut count);
    let val = h.finish();
    if val == 0 { 1 } else { val }
}

fn hash_expr(
    e: &Expr,
    sigs: &Sigs,
    h: &mut impl Hasher,
    in_arg_pos: bool,
    param_count: &mut usize,
) {
    match e {
        Expr::Number(Numeric::Int(i)) if in_arg_pos && i64::try_from(i).is_ok() => {
            if *param_count < MAX_SHAPE_PARAMS {
                *param_count += 1;
                0xA1u8.hash(h);
            } else {
                0x11u8.hash(h);
                i.hash(h);
            }
        }
        Expr::Str(_) if in_arg_pos => {
            if *param_count < MAX_SHAPE_PARAMS {
                *param_count += 1;
                0xA1u8.hash(h);
            } else {
                0x12u8.hash(h);
                e.hash(h);
            }
        }
        Expr::Symbol(s)
            if in_arg_pos
                && s != "Empty"
                && s != "true"
                && s != "false"
                && !s.starts_with('$')
                && !s.starts_with('&') =>
        {
            if *param_count < MAX_SHAPE_PARAMS {
                *param_count += 1;
                0xA1u8.hash(h);
            } else {
                0x13u8.hash(h);
                s.hash(h);
            }
        }
        Expr::List(items) => {
            0x20u8.hash(h);
            items.len().hash(h);
            let Some((head, rest)) = items.split_first() else {
                return;
            };
            if let Expr::Symbol(sym) = head {
                match sym.as_str() {
                    "quote" | "|->" => {
                        e.hash(h);
                        return;
                    }
                    "let" if rest.len() == 3 => {
                        head.hash(h);
                        rest[0].hash(h);
                        hash_expr(&rest[1], sigs, h, true, param_count);
                        hash_expr(&rest[2], sigs, h, true, param_count);
                        return;
                    }
                    "let*" if rest.len() == 2 => {
                        head.hash(h);
                        if let Expr::List(bindings) = &rest[0] {
                            bindings.len().hash(h);
                            for b in bindings.iter() {
                                if let Expr::List(pair) = b
                                    && pair.len() == 2
                                {
                                    pair[0].hash(h);
                                    hash_expr(&pair[1], sigs, h, true, param_count);
                                } else {
                                    b.hash(h);
                                }
                            }
                        } else {
                            rest[0].hash(h);
                        }
                        hash_expr(&rest[1], sigs, h, true, param_count);
                        return;
                    }
                    "case" if rest.len() == 2 => {
                        head.hash(h);
                        hash_expr(&rest[0], sigs, h, true, param_count);
                        if let Expr::List(arms) = &rest[1] {
                            arms.len().hash(h);
                            for arm in arms.iter() {
                                if let Expr::List(pair) = arm
                                    && pair.len() == 2
                                {
                                    pair[0].hash(h);
                                    hash_expr(&pair[1], sigs, h, true, param_count);
                                } else {
                                    arm.hash(h);
                                }
                            }
                        } else {
                            rest[1].hash(h);
                        }
                        return;
                    }
                    "if" if rest.len() == 2 || rest.len() == 3 => {
                        head.hash(h);
                        if is_zero_mod_cond(&rest[0]) {
                            rest[0].hash(h);
                        } else {
                            hash_expr(&rest[0], sigs, h, true, param_count);
                        }
                        for branch in &rest[1..] {
                            hash_expr(branch, sigs, h, true, param_count);
                        }
                        return;
                    }
                    "match" if rest.len() == 3 => {
                        head.hash(h);
                        if matches!(&rest[0], Expr::Symbol(s) if s.starts_with('&')) {
                            rest[0].hash(h);
                        } else {
                            hash_expr(&rest[0], sigs, h, true, param_count);
                        }
                        hash_expr(&rest[1], sigs, h, true, param_count);
                        hash_expr(&rest[2], sigs, h, true, param_count);
                        return;
                    }
                    _ => {}
                }
            }
            head.hash(h);
            let sig = match head {
                Expr::Symbol(sym) => sigs.get(sym.as_str()),
                _ => None,
            };
            for (idx, item) in rest.iter().enumerate() {
                let is_quoted_slot = sig.and_then(|q| q.get(idx).copied()).unwrap_or(false);
                if is_quoted_slot
                    && !matches!(item, Expr::Number(_) | Expr::Str(_) | Expr::Symbol(_))
                {
                    item.hash(h);
                } else {
                    hash_expr(item, sigs, h, true, param_count);
                }
            }
        }
        _ => e.hash(h),
    }
}

fn is_cache_eligible(e: &Expr, dynamic: &[(String, usize)], cfg: LowerConfig<'_>) -> bool {
    if cfg.allow_dynamic_imports {
        return false;
    }
    match e {
        Expr::Symbol(s) => !dynamic.iter().any(|(d, _)| d == s),
        Expr::List(items) => {
            if let Some(Expr::Symbol(h)) = items.first()
                && (UNCACHEABLE_HEADS.contains(&h.as_str())
                    || dynamic.iter().any(|(d, _)| d == h)
                    || cfg.imported.contains(h)
                    || cfg.translator_rules.contains(h))
            {
                return false;
            }
            items
                .iter()
                .all(|item| is_cache_eligible(item, dynamic, cfg))
        }
        Expr::Str(_) | Expr::Number(_) => true,
    }
}

fn extract_expr(e: &Expr, sigs: &Sigs, args: &mut Vec<Term>, in_arg_pos: bool) -> Option<Expr> {
    match e {
        Expr::Number(Numeric::Int(i)) if in_arg_pos && i64::try_from(i).is_ok() => {
            push_param(Term::Integer(i.clone()), args)
        }
        Expr::Str(s) if in_arg_pos => push_param(
            Term::Compound(STR.into(), vec![Term::Atom(s.clone())]),
            args,
        ),
        Expr::Symbol(s)
            if in_arg_pos
                && s != "Empty"
                && s != "true"
                && s != "false"
                && !s.starts_with('$')
                && !s.starts_with('&') =>
        {
            push_param(Term::Atom(s.clone()), args)
        }
        Expr::List(items) => {
            if items.is_empty() {
                return Some(e.clone());
            }
            let Some((head, rest)) = items.split_first() else {
                return Some(e.clone());
            };
            if let Expr::Symbol(h) = head {
                match h.as_str() {
                    // Keep quoted bodies and lambda bodies literal to avoid altering data structure.
                    "quote" | "|->" => return Some(e.clone()),
                    // Keep `let`/`let*` binding patterns literal; parameterize values and body.
                    "let" if rest.len() == 3 => {
                        let pat = rest[0].clone();
                        let val = extract_expr(&rest[1], sigs, args, true)?;
                        let body = extract_expr(&rest[2], sigs, args, true)?;
                        return Some(Expr::List(Arc::from([head.clone(), pat, val, body])));
                    }
                    "let*" if rest.len() == 2 => {
                        let Expr::List(bindings) = &rest[0] else {
                            return None;
                        };
                        let mut new_bindings = Vec::with_capacity(bindings.len());
                        for b in bindings.iter() {
                            let Expr::List(pair) = b else {
                                return None;
                            };
                            if pair.len() != 2 {
                                return None;
                            }
                            let val = extract_expr(&pair[1], sigs, args, true)?;
                            new_bindings.push(Expr::List(Arc::from([pair[0].clone(), val])));
                        }
                        let body = extract_expr(&rest[1], sigs, args, true)?;
                        return Some(Expr::List(Arc::from([
                            head.clone(),
                            Expr::List(new_bindings.into()),
                            body,
                        ])));
                    }
                    // Keep `case` arm patterns literal; parameterize scrutinee and arm results.
                    "case" if rest.len() == 2 => {
                        let scrut = extract_expr(&rest[0], sigs, args, true)?;
                        let Expr::List(arms) = &rest[1] else {
                            return None;
                        };
                        let mut new_arms = Vec::with_capacity(arms.len());
                        for arm in arms.iter() {
                            let Expr::List(pair) = arm else {
                                return None;
                            };
                            if pair.len() != 2 {
                                return None;
                            }
                            let res_expr = extract_expr(&pair[1], sigs, args, true)?;
                            new_arms.push(Expr::List(Arc::from([pair[0].clone(), res_expr])));
                        }
                        return Some(Expr::List(Arc::from([
                            head.clone(),
                            scrut,
                            Expr::List(new_arms.into()),
                        ])));
                    }
                    // Keep `if` condition literal when it is `(== 0 (% ...))` so the =:= opt stays intact;
                    // otherwise parameterize condition, then, and else normally.
                    "if" if rest.len() == 2 || rest.len() == 3 => {
                        let cond = if is_zero_mod_cond(&rest[0]) {
                            rest[0].clone()
                        } else {
                            extract_expr(&rest[0], sigs, args, true)?
                        };
                        let then_e = extract_expr(&rest[1], sigs, args, true)?;
                        let mut new_items = Vec::with_capacity(1 + rest.len());
                        new_items.push(head.clone());
                        new_items.push(cond);
                        new_items.push(then_e);
                        if rest.len() == 3 {
                            new_items.push(extract_expr(&rest[2], sigs, args, true)?);
                        }
                        return Some(Expr::List(new_items.into()));
                    }
                    // For `match`, keep space literal if `&...`, parameterize pattern/template.
                    "match" if rest.len() == 3 => {
                        let space = if matches!(&rest[0], Expr::Symbol(s) if s.starts_with('&')) {
                            rest[0].clone()
                        } else {
                            extract_expr(&rest[0], sigs, args, true)?
                        };
                        let pat = extract_expr(&rest[1], sigs, args, true)?;
                        let tmpl = extract_expr(&rest[2], sigs, args, true)?;
                        return Some(Expr::List(Arc::from([head.clone(), space, pat, tmpl])));
                    }
                    _ => {}
                }
            }

            let mut new_items = Vec::with_capacity(items.len());
            // Keep list heads un-parameterized (they select callees, builtins, or data tags).
            new_items.push(head.clone());
            let sig = match head {
                Expr::Symbol(h) => sigs.get(h.as_str()),
                _ => None,
            };
            for (idx, item) in rest.iter().enumerate() {
                let is_quoted_slot = sig.and_then(|q| q.get(idx).copied()).unwrap_or(false);
                // If an `Atom`/`Expression` slot holds a non-scalar expression, keep it literal so
                // `Lowerer::quoted` preserves unevaluated structure.
                if is_quoted_slot
                    && !matches!(item, Expr::Number(_) | Expr::Str(_) | Expr::Symbol(_))
                {
                    new_items.push(item.clone());
                } else {
                    new_items.push(extract_expr(item, sigs, args, true)?);
                }
            }
            Some(Expr::List(new_items.into()))
        }
        _ => Some(e.clone()),
    }
}

fn is_zero_mod_cond(e: &Expr) -> bool {
    if let Expr::List(items) = e
        && let [Expr::Symbol(eq), a, b] = &items[..]
        && eq == "=="
    {
        let is_zero = |x: &Expr| matches!(x, Expr::Number(Numeric::Int(i)) if i.to_string() == "0");
        let is_mod = |x: &Expr| matches!(x, Expr::List(ri) if matches!(ri.first(), Some(Expr::Symbol(s)) if s == "%"));
        return (is_zero(a) && is_mod(b)) || (is_mod(a) && is_zero(b));
    }
    false
}

fn push_param(term: Term, args: &mut Vec<Term>) -> Option<Expr> {
    if args.len() >= MAX_SHAPE_PARAMS {
        return None;
    }
    let idx = args.len();
    args.push(term);
    Some(Expr::Symbol(format!("$__qp{idx}")))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parser::{TopForm, parse_forms};
    use crate::wam::{Wam, show};

    fn parse_runnable(src: &str) -> Expr {
        let forms = parse_forms(src).expect("valid runnable");
        let TopForm::Runnable(e) = &forms[0] else {
            panic!("expected runnable in {src:?}");
        };
        e.clone()
    }

    fn eval_str(wam: &mut Wam, q: &str) -> Vec<String> {
        let e = parse_runnable(q);
        wam.eval(&e)
            .expect("eval succeeds")
            .iter()
            .map(show)
            .collect()
    }

    #[test]
    fn consecutive_identical_queries_reuse_code_and_reload_invalidates_it() {
        let mut wam = Wam::new();
        wam.load("(item 1 42)").unwrap();
        for _ in 0..4 {
            assert_eq!(
                eval_str(&mut wam, "!(collapse (match &self (item 1 $x) $x))"),
                ["(42)"]
            );
        }
        assert_eq!(wam.query_cached_len(), 1);
        assert_eq!(wam.query_metrics().compiles, 2);
        wam.load("(item 1 43)").unwrap();
        assert_eq!(wam.query_cached_len(), 0);
        let rows = eval_str(&mut wam, "!(collapse (match &self (item 1 $x) $x))");
        assert!(rows == ["(42 43)"] || rows == ["(43 42)"]);
    }

    #[test]
    fn rule_load_reclaims_identical_query_code_before_installing_rules() {
        let mut wam = Wam::new();
        let mut control = Wam::new();
        for n in 0..3 {
            let rule = format!("(= (retain-{n}) {n})");
            wam.load(&rule).unwrap();
            control.load(&rule).unwrap();
            assert_eq!(wam.code_len(), control.code_len());
            for _ in 0..2 {
                assert_eq!(
                    eval_str(&mut wam, "!(collapse (match &self (missing $x) $x))"),
                    ["()"]
                );
            }
            assert_eq!(wam.query_cached_len(), 1);
        }
    }

    #[test]
    fn direct_invocation_runs_1_100_and_20k_inc_in_order() {
        for cache in [false, true] {
            let mut wam = Wam::new();
            wam.set_query_cache_enabled(cache);
            wam.load("(= (inc $x) (+ $x 1))").unwrap();
            let base_code = wam.code_len();

            for n in [1usize, 100, 20_000] {
                let q = parse_runnable(&format!("!(inc {n})"));
                let got = wam.eval(&q).unwrap();
                assert_eq!(
                    got.iter().map(show).collect::<Vec<_>>(),
                    vec![(n + 1).to_string()]
                );
            }

            let m = wam.query_metrics();
            assert_eq!(m.direct_calls, 3);
            assert_eq!(m.compiles, 0);
            assert_eq!(wam.code_len(), base_code);
        }
    }

    #[test]
    fn alternating_constants_and_repeated_variables_preserve_semantics() {
        for cache in [false, true] {
            let mut wam = Wam::new();
            wam.set_query_cache_enabled(cache);
            wam.load(
                "\
(= (pick a) 1)
(= (pick b) 2)
(= (eqpair $x $x) same)
(= (pair $x $y) (p $x $y))
(= (id $x) $x)
",
            )
            .unwrap();

            for i in 0..100 {
                let k = if i % 2 == 0 { "a" } else { "b" };
                let want = if i % 2 == 0 { "1" } else { "2" };
                assert_eq!(eval_str(&mut wam, &format!("!(pick {k})")), vec![want]);
            }

            assert_eq!(eval_str(&mut wam, "!(eqpair $x $x)"), vec!["same"]);
            assert!(eval_str(&mut wam, "!(eqpair 1 2)").is_empty());
            assert_eq!(eval_str(&mut wam, "!(id 42)"), vec!["42"]);
            assert_eq!(eval_str(&mut wam, "!(pair $x $x)"), vec!["(p $_ $_)"]);
            assert_eq!(eval_str(&mut wam, "!(+ $x $y)"), vec!["(+ $_ $_)"]);
            assert!(wam.eval(&parse_runnable("!(id $x)")).is_err());
        }
    }

    #[test]
    fn zero_one_many_cut_error_and_next_query() {
        for cache in [false, true] {
            let mut wam = Wam::new();
            wam.set_query_cache_enabled(cache);
            wam.load(
                "\
(= (inc $x) (+ $x 1))
(= (c) (superpose (1 2)))
(= (c_cut) (let $_ (cut) ok))
",
            )
            .unwrap();

            assert!(eval_str(&mut wam, "!(Empty)").is_empty());
            assert_eq!(eval_str(&mut wam, "!(inc 1)"), vec!["2"]);
            assert_eq!(eval_str(&mut wam, "!(c)"), vec!["1", "2"]);
            assert_eq!(eval_str(&mut wam, "!(c_cut)"), vec!["ok"]);
            assert_eq!(eval_str(&mut wam, "!(let $_ (cut) 99)"), vec!["99"]);

            // Division by zero throws an error in Scryer; the next query must still succeed cleanly.
            let err = wam.eval(&parse_runnable("!(+ 1 (/ 1 0))"));
            assert!(
                err.is_err(),
                "expected error on division by zero, got {err:?}"
            );
            assert_eq!(eval_str(&mut wam, "!(inc 41)"), vec!["42"]);
        }
    }

    #[test]
    fn rule_change_and_space_mutation_between_identical_calls() {
        for cache in [false, true] {
            let mut wam = Wam::new();
            wam.set_query_cache_enabled(cache);
            wam.load("(= (f $x) (+ $x 1))\n(= (d 1) 10)\n!(add-atom &self (= (d 2) 20))\n")
                .unwrap();

            assert_eq!(eval_str(&mut wam, "!(+ (f 10) 0)"), vec!["11"]);
            assert_eq!(eval_str(&mut wam, "!(+ (f 10) 0)"), vec!["11"]);
            // Redefining `f` via `load` must invalidate any cached query wrapper.
            wam.load("(= (f $x) (+ $x 100))").unwrap();
            assert_eq!(eval_str(&mut wam, "!(+ (f 10) 0)"), vec!["110"]);

            // Mutating `&self` between identical queries must keep effects live.
            assert_eq!(eval_str(&mut wam, "!(add-atom &self (fact a))"), vec!["()"]);
            assert_eq!(eval_str(&mut wam, "!(match &self (fact $x) $x)"), vec!["a"]);
            assert_eq!(eval_str(&mut wam, "!(add-atom &self (fact b))"), vec!["()"]);
            assert_eq!(
                eval_str(&mut wam, "!(match &self (fact $x) $x)"),
                vec!["a", "b"]
            );

            // Dynamic definitions skip caching and see runtime add/remove-atom.
            assert_eq!(eval_str(&mut wam, "!(d 1)"), vec!["10"]);
            assert_eq!(
                eval_str(&mut wam, "!(add-atom &self (= (d 2) 20))"),
                vec!["()"]
            );
            assert_eq!(eval_str(&mut wam, "!(d 2)"), vec!["20"]);
            assert_eq!(
                eval_str(&mut wam, "!(remove-atom &self (= (d 1) 10))"),
                vec!["()"]
            );
            assert_eq!(eval_str(&mut wam, "!(d 1)"), vec!["(d 1)"]);
        }
    }

    #[test]
    fn cache_reuse_and_eviction_reclaim_code_bounds() {
        let mut wam = Wam::new();
        wam.set_query_cache_enabled(true);
        wam.load("(= (id $x) $x)").unwrap();
        let base_code = wam.code_len();

        // Same-shape distinct arithmetic queries admit on 2nd occurrence and hit thereafter.
        for i in 1..=50 {
            assert_eq!(
                eval_str(&mut wam, &format!("!(+ {i} 1000)")),
                vec![(i + 1000).to_string()]
            );
        }
        assert_eq!(wam.query_cached_len(), 1);
        assert_eq!(wam.query_metrics().compiles, 2);
        assert_eq!(wam.query_metrics().cache_hits, 48);

        // Exceed MAX_CACHED_SHAPES by repeating distinct structural shapes across batches of 200
        // (< SEEN_RING_LEN) and verify bounded code, eviction, and batch compaction.
        let mut max_code_seen = base_code;
        for batch_start in [0usize, 200] {
            for s in batch_start..batch_start + 200 {
                let mut expr = format!("{}", s + 1);
                let mut want = s + 1;
                for b in 0..9 {
                    if (s >> b) & 1 == 1 {
                        expr = format!("(+ {expr} 1)");
                        want += 1;
                    } else {
                        expr = format!("(id {expr})");
                    }
                }
                // Run twice so 2-hit admission admits the shape.
                assert_eq!(
                    eval_str(&mut wam, &format!("!{expr}")),
                    vec![want.to_string()]
                );
                assert_eq!(
                    eval_str(&mut wam, &format!("!{expr}")),
                    vec![want.to_string()]
                );
                max_code_seen = max_code_seen.max(wam.code_len());
            }
        }

        let m = wam.query_metrics();
        assert_eq!(wam.query_cached_len(), MAX_CACHED_SHAPES);
        assert!(m.evictions > 0);
        assert!(m.reclaimed_regions > 0);
        assert!(
            wam.code_len() <= base_code + 25_000,
            "code_len exceeded expected bounded budget: base={base_code}, now={}, max={max_code_seen}",
            wam.code_len()
        );
    }

    #[test]
    fn uncacheable_forms_skip_reuse_and_reclaim_transient_code() {
        let mut wam = Wam::new();
        wam.set_query_cache_enabled(true);
        wam.load("(= (id $x) $x)").unwrap();
        // Startup loads OS lazily; eval/parse may trigger it. Snapshot after explicit load.
        wam.ensure_os().unwrap();
        let before_code = wam.code_len();

        assert_eq!(eval_str(&mut wam, "!(eval (id 7))"), vec!["7"]);
        assert_eq!(eval_str(&mut wam, "!(parse \"(a 1)\")"), vec!["(a 1)"]);
        assert_eq!(wam.query_cached_len(), 0);
        assert_eq!(wam.code_len(), before_code);
    }

    #[test]
    fn diagnostic_counts_step2_vs_step3() {
        for cache in [false, true] {
            let mut wam = Wam::new();
            let mut defs_src = String::from("(= (inc $x) (+ $x 1))\n(= (id $x) $x)\n");
            for i in 0..200 {
                defs_src.push_str(&format!("(= (f_{i} $x) (+ $x {i}))\n"));
            }
            wam.load(&defs_src).unwrap();
            wam.set_query_cache_enabled(cache);
            let base_insns = wam.code_len();
            let base_bytes = wam.machine.instruction_bytes();

            // 1. Identical rule calls (200x !(inc 1))
            for _ in 0..200 {
                assert_eq!(eval_str(&mut wam, "!(inc 1)"), vec!["2"]);
            }
            let after_id_rule = (wam.code_len() - base_insns, wam.query_metrics());

            // 2. Same-shape distinct rule calls (200x !(inc i))
            for i in 1..=200 {
                assert_eq!(
                    eval_str(&mut wam, &format!("!(inc {i})")),
                    vec![(i + 1).to_string()]
                );
            }
            let after_dist_rule = (wam.code_len() - base_insns, wam.query_metrics());

            // 3. Same-shape distinct builtin arithmetic (200x !( + i 1000 ))
            for i in 1..=200 {
                assert_eq!(
                    eval_str(&mut wam, &format!("!(+ {i} 1000)")),
                    vec![(i + 1000).to_string()]
                );
            }
            let after_dist_arith = (wam.code_len() - base_insns, wam.query_metrics());

            // 4. Unrelated rule calls (200x !(f_i i))
            for i in 0..200 {
                assert_eq!(
                    eval_str(&mut wam, &format!("!(f_{i} {i})")),
                    vec![(2 * i).to_string()]
                );
            }
            let after_unrel_rules = (wam.code_len() - base_insns, wam.query_metrics());

            // 5. Unrelated compound shapes repeated (2 rounds of 200 shapes > 128)
            for _ in 0..2 {
                for s in 0..200usize {
                    let mut expr = format!("{}", s + 1);
                    let mut want = s + 1;
                    for b in 0..9 {
                        if (s >> b) & 1 == 1 {
                            expr = format!("(+ {expr} 1)");
                            want += 1;
                        } else {
                            expr = format!("(id {expr})");
                        }
                    }
                    assert_eq!(
                        eval_str(&mut wam, &format!("!{expr}")),
                        vec![want.to_string()]
                    );
                }
            }
            let final_insns = wam.code_len() - base_insns;
            let final_bytes = wam.machine.instruction_bytes() - base_bytes;
            let m = wam.query_metrics();
            eprintln!(
                "DIAG cache={cache}: base_bytes={base_bytes} id_rule={after_id_rule:?} dist_rule={after_dist_rule:?} dist_arith={after_dist_arith:?} unrel_rules={after_unrel_rules:?} final_retained_insns={final_insns} final_retained_bytes={final_bytes} final_metrics={m:?}"
            );
            assert!(
                final_insns <= 20_000,
                "retained insns bounded: {final_insns}"
            );
        }
    }

    #[test]
    fn default_wam_disables_shape_cache_until_opted_in() {
        let mut wam = Wam::new();
        wam.load("(= (id $x) $x)").unwrap();
        let base_code = wam.code_len();

        for i in 1..=10 {
            assert_eq!(
                eval_str(&mut wam, &format!("!(+ {i} 100)")),
                vec![(i + 100).to_string()]
            );
        }
        assert_eq!(wam.query_cached_len(), 0);
        assert_eq!(wam.query_metrics().cache_hits, 0);
        assert_eq!(wam.code_len(), base_code);
    }

    #[test]
    fn transient_region_reclaims_when_run_predicate_errors() {
        let mut wam = Wam::new();
        wam.load("(= (inc $x) (+ $x 1))").unwrap();
        let base_code = wam.code_len();

        let clause = Term::Compound(
            ":-".into(),
            vec![
                Term::Compound(TRANSIENT_PRED.into(), vec![Term::Var("Res".into())]),
                Term::Compound("=".into(), vec![Term::Var("Res".into()), Term::integer(7)]),
            ],
        );

        let err = wam
            .query
            .compile_and_run_transient(&mut wam.machine, vec![clause], |m| {
                // Force `run_predicate_for_var` to return `Err` after `compile_query_region` succeeded.
                m.run_predicate_for_var("$missing_pred", &[Term::Var("Res".into())], "Res")
                    .map_err(WamError)
                    .and_then(collect_eval_results)
            });
        assert!(err.is_err());
        assert_eq!(wam.code_len(), base_code);
        assert!(
            wam.machine
                .run_predicate_for_var(TRANSIENT_PRED, &[Term::Var("Res".into())], "Res")
                .is_err(),
            "transient predicate must be unregistered after run_predicate error"
        );
        assert_eq!(eval_str(&mut wam, "!(+ 40 2)"), vec!["42"]);
        assert_eq!(wam.code_len(), base_code);
    }

    #[test]
    fn dynamic_code_sync_runs_when_query_errors_after_assertz() {
        // 1. Direct call error after `add-atom` (`assertz`): `query_code_base` must advance.
        {
            let mut wam = Wam::new();
            wam.load(
                "(= (assert_then_boom $x) (progn (add-atom &self (= (dyn-direct) $x)) (/ 1 0)))",
            )
            .unwrap();
            let pre_len = wam.code_len();
            let err = wam.eval(&parse_runnable("!(assert_then_boom 77)"));
            assert!(err.is_err(), "expected error from division by zero");
            assert!(
                wam.code_len() > pre_len,
                "expected assertz to append dynamic code before throwing"
            );
            assert!(
                wam.query_code_base() >= wam.code_len(),
                "query_code_base ({}) must cover dynamic code ({}) after direct-call error",
                wam.query_code_base(),
                wam.code_len()
            );
            assert_eq!(eval_str(&mut wam, "!(dyn-direct)"), vec!["77"]);
        }

        // 2. Cached query error after `add-atom` (`assertz`) inside callee: `query_code_base` must
        // advance so later cache eviction/compaction does not corrupt dynamic code.
        {
            let mut wam = Wam::new();
            wam.set_query_cache_enabled(true);
            wam.load(
                "(= (id $x) $x)\n(= (mutate_and_fail $x) (progn (add-atom &self (= (dyn-cached) $x)) (/ 1 0)))",
            )
            .unwrap();

            // Populate one cached shape before the failing dynamic mutation.
            assert_eq!(eval_str(&mut wam, "!(+ 1 10)"), vec!["11"]);
            assert_eq!(eval_str(&mut wam, "!(+ 2 10)"), vec!["12"]);
            assert_eq!(wam.query_cached_len(), 1);

            // Admit and execute `(id (mutate_and_fail <arg>))`: 1st is transient, 2nd compiles cached,
            // 3rd hits cache; all mutate `&self` via `assertz` and then throw `(/ 1 0)`.
            for v in [11, 22, 33] {
                let pre_len = wam.code_len();
                let err = wam.eval(&parse_runnable(&format!("!(id (mutate_and_fail {v}))")));
                assert!(err.is_err());
                assert!(wam.code_len() > pre_len);
                assert!(
                    wam.query_code_base() >= wam.code_len(),
                    "query_code_base ({}) must cover dynamic code ({}) after query error",
                    wam.query_code_base(),
                    wam.code_len()
                );
            }

            // Trigger cache invalidation/compaction and verify asserted dynamic rules stay intact.
            wam.set_query_cache_enabled(false);
            assert_eq!(eval_str(&mut wam, "!(dyn-cached)"), vec!["11", "22", "33"]);
        }
    }

    #[test]
    fn eval_rolls_back_lifted_aux_when_query_compilation_fails() {
        let mut wam = Wam::new();
        wam.load("(= (id $x) $x)").unwrap();
        let base_code = wam.code_len();
        let base_qcb = wam.query_code_base();

        // `(collapse 7)` lowers via `Lowerer::lift` into `$qt_a0/1` before `$qt/1`, while
        // referencing > `MAX_ARITY` (255) distinct variables in a second lifted `collapse` forces
        // `ExceededMaxArity` inside `add_clauses` after `$qt_a0/1` has already been submitted.
        let vars = (0..260)
            .map(|i| format!("$x{i}"))
            .collect::<Vec<_>>()
            .join(" ");
        let query = format!("!(progn (collapse 7) (collapse ({vars})))");
        let err = wam.eval(&parse_runnable(&query)).unwrap_err();
        assert!(!err.0.is_empty());
        assert_eq!(wam.code_len(), base_code);
        assert_eq!(wam.query_code_base(), base_qcb);
        assert!(
            wam.machine
                .run_predicate_for_var("$qt_a0", &[Term::Var("Res".into())], "Res")
                .is_err(),
            "lifted auxiliary predicate must not remain installed after compile failure"
        );
        assert!(
            wam.machine
                .run_predicate_for_var("$qt", &[Term::Var("Res".into())], "Res")
                .is_err(),
            "failed transient wrapper must not remain installed"
        );
        assert_eq!(eval_str(&mut wam, "!(+ 40 2)"), vec!["42"]);
        assert_eq!(wam.code_len(), base_code);
    }
}
