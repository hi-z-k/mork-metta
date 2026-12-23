//! MeTTa on the WAM: definitions compile through Scryer Prolog's code generator with MORK space storage.
mod lower;
mod mork_space;
mod python;
mod query;
mod space_bootstrap;
mod space_join;

use std::collections::{HashMap, HashSet};
use std::fmt;
use std::path::{Path, PathBuf};

use scryer_prolog::{LeafAnswer, Machine, MachineBuilder, Term};

use crate::atom::{Atom, Numeric};
use crate::eval::io::resolve_import_path;
use crate::parser::{Expr, TopForm, parse_forms};
use lower::{
    DEC, LowerConfig, Lowerer, MettaImportTarget, STR, canonical_decimal, parse_metta_import_target,
};
use mork_space::SharedMorkSpaces;
use python::{GND, HOST_ERROR, register_python_callbacks};
use query::QueryEngine;
pub use space_bootstrap::BootstrapStats;
use space_bootstrap::{
    FreshPredContext, InstallStep, SpaceAssertOp, execute_plan, plan_install_steps,
};

/// Error from loading or evaluating MeTTa on the WAM.
#[derive(Debug)]
pub struct WamError(pub String);

impl fmt::Display for WamError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for WamError {}

impl From<String> for WamError {
    fn from(s: String) -> Self {
        Self(s)
    }
}

/// Minimal `$toplevel` module for embedded MeTTa execution, omitting REPL/format/files/os.
const EMBEDDED_TOPLEVEL: &str = ":- module('$toplevel', []).\n";

#[derive(Default)]
struct ImportedFile {
    facts: Vec<Expr>,
    runnables: Vec<Expr>,
    facts_installed: bool,
}

/// A MeTTa program running on an embedded Scryer machine with MORK space hooks.
pub struct Wam {
    machine: Machine,
    defs: HashMap<String, Vec<usize>>,
    /// Names that run-time `add-atom` defines; top-level queries see them, loaded bodies do not.
    dynamic: Vec<(String, usize)>,
    clp: bool,
    os: bool,
    sigs: lower::Sigs,
    query: QueryEngine,
    imported_prolog_funcs: HashSet<String>,
    dynamic_prolog_imports: bool,
    translator_rules: HashSet<String>,
    translator_eqs: Vec<Expr>,
    imported_files: HashMap<PathBuf, ImportedFile>,
    source_dir: PathBuf,
    spaces: SharedMorkSpaces,
    direct_ground_facts: bool,
    bootstrap_stats: BootstrapStats,
    prolog_user_module_mutated: bool,
}

impl Wam {
    /// Creates an empty WAM-backed MeTTa machine.
    #[must_use]
    pub fn new() -> Self {
        let mut machine = MachineBuilder::default()
            .with_toplevel(EMBEDDED_TOPLEVEL)
            .build();
        let spaces = SharedMorkSpaces::default();
        spaces.register_add_callback(&mut machine);
        spaces.register_remove_callback(&mut machine);
        spaces.register_match_callback(&mut machine);
        spaces.register_join_callback(&mut machine);
        register_python_callbacks(&mut machine);
        // `append/3` and friends are used by lowered `collapse` and `prelude.pl`.
        let mut lists_loaded = false;
        ensure_prolog_module(
            &mut machine,
            &mut lists_loaded,
            "use_module(library(lists)).",
        )
        .expect("failed to load library(lists)");
        machine.consult_module_string("user", include_str!("prelude.pl"));
        // Reuse consecutive identical queries. Parameterized shape reuse is test-only.
        let query = QueryEngine::new(&machine, false);
        Self {
            machine,
            defs: HashMap::new(),
            dynamic: Vec::new(),
            clp: false,
            os: false,
            sigs: HashMap::new(),
            query,
            imported_prolog_funcs: HashSet::new(),
            dynamic_prolog_imports: false,
            translator_rules: HashSet::new(),
            translator_eqs: Vec::new(),
            imported_files: HashMap::new(),
            source_dir: PathBuf::from("."),
            spaces,
            direct_ground_facts: true,
            bootstrap_stats: BootstrapStats::default(),
            prolog_user_module_mutated: false,
        }
    }

    /// Configures whether eligible ground facts bypass Prolog bootstrap goals and write
    /// directly to the shared `&self` `MorkSpace`.
    #[must_use]
    pub fn with_direct_ground_facts(mut self, enabled: bool) -> Self {
        self.direct_ground_facts = enabled;
        self
    }

    /// Returns cumulative space-bootstrap counters across `load` calls on this instance.
    #[must_use]
    pub fn bootstrap_stats(&self) -> BootstrapStats {
        self.bootstrap_stats
    }

    /// Returns a snapshot of the atoms currently stored in `&self`.
    #[must_use]
    pub fn self_space_atoms(&self) -> Vec<Atom> {
        self.spaces.get_atoms("&self")
    }

    fn space_bootstrap_predicates_shadowed(&self) -> bool {
        let has_any_pred = |name: &str| {
            self.defs.contains_key(name) || self.dynamic.iter().any(|(n, _)| n == name)
        };
        // Any user definition reachable by fallback bootstrap goals makes direct-write diverge.
        // Include transitive helpers used by space_put_/space_add_ error and resolution paths.
        // Check by name (any arity) conservatively: shadowing may use unexpected arities.
        self.prolog_user_module_mutated
            || has_any_pred("space_put_")
            || has_any_pred("space_require_reference_")
            || has_any_pred("space_reference_")
            || has_any_pred("space_add_")
            || has_any_pred("space_resolve_")
            || has_any_pred("rule_add_")
            || has_any_pred("number_codes")
            || has_any_pred("atom")
            || has_any_pred("sub_atom")
            || has_any_pred("repr_cs_")
            || has_any_pred("repr_items_")
    }

    fn ensure_os(&mut self) -> Result<(), WamError> {
        if self.os {
            return Ok(());
        }
        self.query.invalidate(&mut self.machine);
        let result =
            ensure_prolog_module(&mut self.machine, &mut self.os, "use_module(library(os)).");
        self.query.invalidate(&mut self.machine);
        result
    }

    fn ensure_clp(&mut self) -> Result<(), WamError> {
        if self.clp {
            return Ok(());
        }
        self.query.invalidate(&mut self.machine);
        let result = ensure_prolog_module(
            &mut self.machine,
            &mut self.clp,
            "use_module(library(clpz)).",
        );
        self.query.invalidate(&mut self.machine);
        result
    }

    fn lower_config(&self) -> LowerConfig<'_> {
        LowerConfig {
            source_dir: &self.source_dir,
            sigs: &self.sigs,
            imported: &self.imported_prolog_funcs,
            allow_dynamic_imports: self.dynamic_prolog_imports,
            translator_rules: &self.translator_rules,
            translator_eqs: &self.translator_eqs,
        }
    }

    fn lowerer<'a>(&'a self, defs: &'a HashMap<String, Vec<usize>>) -> Lowerer<'a> {
        Lowerer::new(defs).with_config(self.lower_config())
    }

    /// Parses and compiles MeTTa `(= (f ..) body)` definitions onto the WAM.
    ///
    /// # Errors
    /// Returns a `WamError` if parsing, lowering, or Prolog compilation fails.
    pub fn load(&mut self, src: &str) -> Result<(), WamError> {
        self.load_forms(src, &parse_forms(src)?, Path::new("."), None)
    }

    fn load_forms(
        &mut self,
        src: &str,
        forms: &[TopForm],
        current_dir: &Path,
        mut deferred_facts: Option<&mut Vec<Expr>>,
    ) -> Result<(), WamError> {
        // Reclaim query wrappers before the loader appends permanent code.
        self.query.invalidate(&mut self.machine);
        let mut embedded_imports = Vec::new();
        for form in forms {
            let (TopForm::Runnable(e) | TopForm::Definition(e)) = form;
            if matches!(form, TopForm::Runnable(_))
                && let Some(target) = top_level_import(e)
            {
                if let Some(path) = resolve_metta_import(&target, current_dir)? {
                    self.preload_import(&path)?;
                }
            } else {
                collect_metta_imports(e, &mut embedded_imports);
                self.preload_embedded_imports(embedded_imports.drain(..), current_dir)?;
            }
        }
        self.source_dir = current_dir.to_path_buf();
        if src.contains("#+") {
            self.ensure_clp()?;
        }
        if forms.iter().any(|form| {
            let (TopForm::Runnable(e) | TopForm::Definition(e)) = form;
            expr_needs_os(e)
        }) {
            self.ensure_os()?;
        }
        for form in forms {
            match form {
                TopForm::Runnable(e) => {
                    collect_literal_op_names(
                        e,
                        "import_prolog_function",
                        &mut self.imported_prolog_funcs,
                    );
                    self.dynamic_prolog_imports |= has_nonliteral_import_prolog_function(e);
                    collect_literal_op_names(e, "add-translator-rule!", &mut self.translator_rules);
                }
                TopForm::Definition(e) => {
                    self.dynamic_prolog_imports |= has_nonliteral_import_prolog_function(e);
                    collect_literal_op_names(e, "add-translator-rule!", &mut self.translator_rules);
                }
            }
        }
        for form in forms {
            if let TopForm::Definition(Expr::List(p)) = form
                && let [Expr::Symbol(c), Expr::Symbol(name), Expr::List(t)] = &p[..]
                && c == ":"
                && let [Expr::Symbol(arrow), params @ .., _] = &t[..]
                && arrow == "->"
            {
                let q = params
                    .iter()
                    .map(|a| matches!(a, Expr::Symbol(s) if s == "Atom" || s == "Expression"))
                    .collect();
                self.sigs.entry(name.clone()).or_insert(q);
            }
        }
        let defs: Vec<Expr> = forms
            .iter()
            .filter_map(|form| match form {
                TopForm::Definition(e) if is_equation(e) => Some(e.clone()),
                _ => None,
            })
            .collect();
        self.translator_eqs.extend(defs.iter().cloned());

        // Names that `add-atom` or `remove-atom` touch on `&self` become dynamic rules.
        let mut dynamic: Vec<(String, usize)> = Vec::new();
        for form in forms {
            let (TopForm::Runnable(e) | TopForm::Definition(e)) = form;
            collect_dynamic(e, &mut dynamic);
        }
        for k in &dynamic {
            if !self.dynamic.contains(k) {
                self.dynamic.push(k.clone());
            }
        }
        let is_dynamic = |e: &Expr| equation_key(e).is_some_and(|k| self.dynamic.contains(&k));
        let (dyn_defs, defs): (Vec<Expr>, Vec<Expr>) =
            defs.into_iter().partition(|e| is_dynamic(e));

        for def in &dyn_defs {
            if let Some((name, n)) = equation_key(def) {
                let e = self.defs.entry(name).or_default();
                if !e.contains(&n) {
                    e.push(n);
                }
            }
        }
        for def in &defs {
            if let Expr::List(parts) = def
                && let [Expr::Symbol(eq), Expr::List(head), _] = &parts[..]
                && eq == "="
                && let Some(Expr::Symbol(name)) = head.first()
            {
                let n = head.len() - 1;
                let e = self.defs.entry(name.clone()).or_default();
                if !e.contains(&n) {
                    e.push(n);
                }
            }
        }

        // Collect space assertions in prior order, then let `space_bootstrap` plan direct MORK
        // batches vs bounded-helper Prolog fallback goals.
        let mut assert_ops: Vec<(&Expr, SpaceAssertOp)> = Vec::new();
        for form in forms {
            if let TopForm::Definition(e) = form
                && !is_equation(e)
            {
                if let Some(facts) = &mut deferred_facts {
                    facts.push(e.clone());
                } else {
                    assert_ops.push((e, SpaceAssertOp::Put));
                }
            }
        }

        // A call that passes a symbol for an `Atom`-typed argument specializes the function:
        // `(: f_Spec_[g] sig)` is added for each signature of `f`.
        let mut spec = Vec::new();
        for form in forms {
            if let TopForm::Runnable(e) = form {
                collect_specializations(e, &self.sigs, forms, &mut spec);
            }
        }
        for fact in &spec {
            assert_ops.push((fact, SpaceAssertOp::Put));
        }

        // A `match &self (= ..)` query reads equations as data: expose them as facts.
        let mut wants_eqs = false;
        for form in forms {
            let (TopForm::Runnable(e) | TopForm::Definition(e)) = form;
            wants_eqs |= matches_equations(e);
        }
        if wants_eqs {
            for def in &defs {
                assert_ops.push((def, SpaceAssertOp::Put));
            }
        }

        for def in &dyn_defs {
            assert_ops.push((def, SpaceAssertOp::Add));
        }

        let bootstrap_steps = self.plan_space_assertions(assert_ops, current_dir)?;

        let mut rules = Vec::with_capacity(defs.len());
        let mut aux: Vec<Term> = Vec::new();
        for def in &defs {
            let mut lowerer = self.lowerer(&self.defs);
            rules.push(lowerer.rule(def)?);
            aux.append(&mut lowerer.take_aux());
            let mut num = self.lowerer(&self.defs);
            if let Some(r) = num.rule_num(def)? {
                rules.push(r);
                aux.append(&mut num.take_aux());
            }
        }
        // A user `match-types/4` adds to the standard library one: `Atom` matches any type.
        // Pushed into `rules` before the stable sort so it stays next to the user clauses.
        if self.defs.get("match-types").is_some_and(|a| a.contains(&4)) {
            let v = |n: &str| Term::Var(n.into());
            let args = vec![v("A"), v("B"), v("T"), v("E"), v("O")];
            rules.push((
                "match-types".to_string(),
                Term::Compound(
                    ":-".into(),
                    vec![
                        Term::Compound("match-types".into(), args.clone()),
                        Term::Compound("std_match_types_".into(), args),
                    ],
                ),
            ));
        }
        rules.sort_by(|a, b| a.0.cmp(&b.0));

        let mut clauses: Vec<Term> = rules.into_iter().map(|(_, c)| c).collect();
        clauses.append(&mut aux);
        for (name, n) in &dynamic {
            let vars: Vec<Term> = (0..*n).map(|i| Term::Var(format!("A{i}"))).collect();
            let mut head = vars.clone();
            head.push(Term::Var("Out".into()));
            clauses.push(Term::Compound(
                ":-".into(),
                vec![
                    Term::Compound(name.clone(), head),
                    Term::Compound(
                        "dyn_apply_".into(),
                        vec![
                            Term::Atom(name.clone()),
                            Term::List(vars),
                            Term::Var("Out".into()),
                        ],
                    ),
                ],
            ));
        }
        if std::env::var_os("MORK_WAM_DUMP").is_some() {
            for c in &clauses {
                eprintln!("{c:?}");
            }
        }
        let add_res = self.machine.add_clauses(clauses);
        self.query.invalidate(&mut self.machine);
        add_res?;

        self.install_space_assertions(bootstrap_steps)
    }

    /// Evaluates a MeTTa expression on the WAM and returns all solution expressions.
    ///
    /// # Errors
    /// Returns a `WamError` if lowering, compiling, or running the query fails.
    pub fn eval(&mut self, e: &Expr) -> Result<Vec<Expr>, WamError> {
        self.eval_from_dir(e, Path::new("."))
    }

    fn eval_from_dir(&mut self, e: &Expr, current_dir: &Path) -> Result<Vec<Expr>, WamError> {
        if let Some(target) = top_level_import(e)
            && let Some(path) = resolve_metta_import(&target, current_dir)?
        {
            let mut answers = self.replay_import(&path, true)?;
            if answers.is_empty() && matches!(target, MettaImportTarget::Library(_)) {
                // Preserve the existing success result for library imports with no answers.
                answers.push(Expr::Symbol("True".into()));
            }
            return Ok(answers);
        }
        let mut import_targets = Vec::new();
        collect_metta_imports(e, &mut import_targets);
        self.preload_embedded_imports(import_targets, current_dir)?;
        if expr_needs_os(e) {
            self.ensure_os()?;
        }
        if expr_needs_clp(e) {
            self.ensure_clp()?;
        }
        collect_literal_op_names(e, "import_prolog_function", &mut self.imported_prolog_funcs);
        self.dynamic_prolog_imports |= has_nonliteral_import_prolog_function(e);
        collect_literal_op_names(e, "add-translator-rule!", &mut self.translator_rules);
        if !self.prolog_user_module_mutated && expr_may_mutate_prolog_user_module(e) {
            // Conservative: generated eval/parse/call/reduce/succeeds/host-bridge paths may
            // assert/retract or otherwise shadow bootstrap predicates; disable direct bypass.
            self.prolog_user_module_mutated = true;
        }
        let cfg = LowerConfig {
            source_dir: current_dir,
            sigs: &self.sigs,
            imported: &self.imported_prolog_funcs,
            allow_dynamic_imports: self.dynamic_prolog_imports,
            translator_rules: &self.translator_rules,
            translator_eqs: &self.translator_eqs,
        };
        self.query
            .eval(&mut self.machine, &self.defs, &self.dynamic, cfg, e)
    }
}

impl Default for Wam {
    fn default() -> Self {
        Self::new()
    }
}

pub(super) fn unwrap_host_error(name: &str, args: &[Term]) -> WamError {
    if let [Term::Atom(message)] = args {
        WamError(message.clone())
    } else {
        WamError(format!("{name}({args:?})"))
    }
}

/// Runs a Prolog module import query once, setting `loaded` only after it succeeds without error.
fn ensure_prolog_module(
    machine: &mut Machine,
    loaded: &mut bool,
    module_query: &str,
) -> Result<(), WamError> {
    if *loaded {
        return Ok(());
    }
    ensure_prolog_module_answers(machine.run_query(module_query), loaded, module_query)
}

/// Consumes a Prolog module query's answer stream, allowing trailing `False` after a solution
/// while rejecting pure failure, empty streams, exceptions, and iterator errors.
fn ensure_prolog_module_answers<E: std::fmt::Debug>(
    answers: impl IntoIterator<Item = Result<LeafAnswer, E>>,
    loaded: &mut bool,
    module_query: &str,
) -> Result<(), WamError> {
    if *loaded {
        return Ok(());
    }
    let mut succeeded = false;
    for item in answers {
        match item {
            Ok(LeafAnswer::True) | Ok(LeafAnswer::LeafAnswer { .. }) => {
                succeeded = true;
            }
            Ok(LeafAnswer::False) if !succeeded => {
                return Err(WamError(format!("Prolog query failed: {module_query}")));
            }
            Ok(LeafAnswer::False) => {}
            other => {
                run_query_item_to_result(other)?;
            }
        }
    }
    if !succeeded {
        return Err(WamError(format!(
            "Prolog query produced no solution: {module_query}"
        )));
    }
    *loaded = true;
    Ok(())
}

/// Converts a single `run_query` result into a `WamError` when appropriate.
/// Silent successes (`True`, `False`, `LeafAnswer`) return `Ok(())`.
/// `$space_error` and `$host_error` exceptions are unwrapped identically to `Wam::eval`.
/// Other exceptions and `Err` results are reported as `WamError`.
fn run_query_item_to_result<E: std::fmt::Debug>(
    item: Result<LeafAnswer, E>,
) -> Result<(), WamError> {
    match item {
        Ok(LeafAnswer::True) | Ok(LeafAnswer::False) | Ok(LeafAnswer::LeafAnswer { .. }) => Ok(()),
        Ok(LeafAnswer::Exception(Term::Compound(name, args)))
            if name == "$space_error" || name == HOST_ERROR =>
        {
            Err(unwrap_host_error(&name, &args))
        }
        Ok(LeafAnswer::Exception(t)) => Err(WamError(format!("{t:?}"))),
        Err(e) => Err(WamError(format!("{e:?}"))),
    }
}

fn back(t: &Term) -> Result<Expr, WamError> {
    match t {
        Term::Atom(s) if s == "[]" => Ok(Expr::List(Vec::new().into())),
        Term::Atom(s) => Ok(Expr::Symbol(s.clone())),
        Term::Float(f) => {
            let text = format!("{f:?}");
            text.parse::<dashu::Decimal>()
                .map(|d| Expr::Number(Numeric::Dec(d)))
                .map_err(|_| WamError(format!("bad float {text}")))
        }
        Term::Integer(i) => Ok(Expr::Number(Numeric::Int(i.clone()))),
        Term::Compound(h, args) if h == STR => match &args[..] {
            [Term::Atom(s)] => Ok(Expr::Str(s.clone())),
            _ => Err(WamError("malformed string term".into())),
        },
        Term::Compound(h, args) if h == GND => match &args[..] {
            [Term::Integer(id)] => Ok(Expr::Symbol(format!("<PyObject#{id}>"))),
            _ => Err(WamError("malformed grounded handle term".into())),
        },
        Term::Compound(h, args) if h == DEC => match &args[..] {
            [Term::Atom(text)] if !text.contains('_') => text
                .parse::<dashu::Decimal>()
                .map(|d| Expr::Number(Numeric::Dec(d)))
                .map_err(|_| WamError(format!("malformed decimal term: {text}"))),
            _ => Err(WamError("malformed decimal term".into())),
        },
        Term::List(items) => {
            let items = items.iter().map(back).collect::<Result<Vec<_>, _>>()?;
            Ok(Expr::List(items.into()))
        }
        Term::Compound(h, args) => {
            let mut items = Vec::with_capacity(1 + args.len());
            items.push(Expr::Symbol(h.clone()));
            for arg in args {
                items.push(back(arg)?);
            }
            Ok(Expr::List(items.into()))
        }
        // A list of one-character atoms comes back as a Prolog string.
        Term::String(s) => Ok(Expr::List(
            s.chars()
                .map(|c| Expr::Symbol(c.to_string()))
                .collect::<Vec<_>>()
                .into(),
        )),
        Term::Var(_) => Ok(Expr::Symbol("$_".into())),
        other => Err(WamError(format!("unsupported answer term {other:?}"))),
    }
}

/// `(name, arity)` of an equation `(= (name args..) _)` with a symbol head.
fn equation_key(e: &Expr) -> Option<(String, usize)> {
    if let Expr::List(parts) = e
        && let [Expr::Symbol(eq), Expr::List(head), _] = &parts[..]
        && eq == "="
        && let Some(Expr::Symbol(name)) = head.first()
    {
        return Some((name.clone(), head.len() - 1));
    }
    None
}

/// True if `e` contains `(match &self (= ..) ..)`.
fn matches_equations(e: &Expr) -> bool {
    let Expr::List(items) = e else { return false };
    if let [Expr::Symbol(m), Expr::Symbol(sp), Expr::List(pat), ..] = &items[..]
        && m == "match"
        && sp == "&self"
        && matches!(pat.first(), Some(Expr::Symbol(eq)) if eq == "=")
    {
        return true;
    }
    items.iter().any(matches_equations)
}

/// Finds `(add-atom|remove-atom &self (= (f ..) _))` anywhere inside `e`.
fn collect_dynamic(e: &Expr, out: &mut Vec<(String, usize)>) {
    if let Expr::List(items) = e {
        if let [Expr::Symbol(op), Expr::Symbol(sp), eq] = &items[..]
            && (op == "add-atom" || op == "remove-atom")
            && sp == "&self"
            && let Some(k) = equation_key(eq)
            && !out.contains(&k)
        {
            out.push(k);
        }
        for i in items.iter() {
            collect_dynamic(i, out);
        }
    }
}

impl Wam {
    fn plan_space_assertions<'a>(
        &mut self,
        ops: impl IntoIterator<Item = (&'a Expr, SpaceAssertOp)>,
        current_dir: &Path,
    ) -> Result<Vec<InstallStep>, WamError> {
        let cfg = LowerConfig {
            source_dir: current_dir,
            ..self.lower_config()
        };
        let mut lowerer = Lowerer::new(&self.defs).with_config(cfg);
        let direct_enabled =
            self.direct_ground_facts && !self.space_bootstrap_predicates_shadowed();
        let (steps, stats) = plan_install_steps(ops, &mut lowerer, direct_enabled)?;
        self.bootstrap_stats.direct_facts += stats.direct_facts;
        self.bootstrap_stats.direct_batches += stats.direct_batches;
        self.bootstrap_stats.fallback_units += stats.fallback_units;
        self.bootstrap_stats.fallback_chunks += stats.fallback_chunks;
        self.bootstrap_stats.prolog_goals_compiled += stats.prolog_goals_compiled;
        Ok(steps)
    }

    fn install_space_assertions(&mut self, steps: Vec<InstallStep>) -> Result<(), WamError> {
        let mut pred_ctx = FreshPredContext {
            defs: &self.defs,
            dynamic: &self.dynamic,
            imported: &self.imported_prolog_funcs,
            translator_rules: &self.translator_rules,
            machine: &mut self.machine,
            query: &mut self.query,
            next_name_id: 0,
            used: HashSet::new(),
        };
        execute_plan(steps, &self.spaces, &mut pred_ctx)
    }

    // Imports inside a lowered expression still rely on eager fact installation.
    fn preload_embedded_imports(
        &mut self,
        targets: impl IntoIterator<Item = MettaImportTarget>,
        current_dir: &Path,
    ) -> Result<(), WamError> {
        for target in targets {
            if let Some(path) = resolve_metta_import(&target, current_dir)? {
                self.replay_import(&path, false)?;
            }
        }
        Ok(())
    }

    // Rules remain visible before the import and keep the compiled load order. Replaying
    // an import puts its plain facts back in the space, while rule order still follows preload.
    fn preload_import(&mut self, path: &Path) -> Result<PathBuf, WamError> {
        let canonical = std::fs::canonicalize(path)
            .map_err(|e| WamError(format!("import!: cannot find '{}': {e}", path.display())))?;
        if self.imported_files.contains_key(&canonical) {
            return Ok(canonical);
        }
        let src = std::fs::read_to_string(path)
            .map_err(|e| WamError(format!("import!: cannot read '{}': {e}", path.display())))?;
        let forms = parse_forms(&src)?;
        // Insert before compiling dependencies so a cyclic import stops here.
        self.imported_files
            .insert(canonical.clone(), ImportedFile::default());
        let mut facts = Vec::new();
        if let Err(err) = self.load_forms(&src, &forms, source_directory(path), Some(&mut facts)) {
            self.imported_files.remove(&canonical);
            return Err(err);
        }
        let runnables = forms
            .into_iter()
            .filter_map(|form| match form {
                TopForm::Runnable(e) => Some(e),
                TopForm::Definition(_) => None,
            })
            .collect();
        self.imported_files.insert(
            canonical.clone(),
            ImportedFile {
                facts,
                runnables,
                facts_installed: false,
            },
        );
        Ok(canonical)
    }

    fn replay_import(&mut self, path: &Path, run_queries: bool) -> Result<Vec<Expr>, WamError> {
        let canonical = self.preload_import(path)?;
        let cached = self.imported_files.entry(canonical.clone()).or_default();
        if !run_queries && cached.facts_installed {
            return Ok(Vec::new());
        }
        // Leave an empty entry to break cycles and restore the cached forms even on error.
        let mut imported = std::mem::take(cached);
        let current_dir = source_directory(path);
        let result = (|| {
            let facts = imported.facts.iter().map(|fact| (fact, SpaceAssertOp::Put));
            let steps = self.plan_space_assertions(facts, current_dir)?;
            self.install_space_assertions(steps)?;
            imported.facts_installed = true;

            let mut answers = Vec::new();
            if run_queries {
                for e in &imported.runnables {
                    // Run all branches for their effects, returning the first answer per runnable.
                    let results = self.eval_from_dir(e, current_dir)?;
                    answers.extend(results.into_iter().take(1));
                }
            }
            Ok(answers)
        })();
        self.imported_files.insert(canonical, imported);
        result
    }
}

fn source_directory(path: &Path) -> &Path {
    path.parent().unwrap_or(Path::new("."))
}

fn resolve_metta_import(
    target: &MettaImportTarget,
    current_dir: &Path,
) -> Result<Option<PathBuf>, WamError> {
    let path = match target {
        MettaImportTarget::Library(name) => {
            let filename = if name.ends_with(".metta") {
                name.clone()
            } else {
                format!("{name}.metta")
            };
            let library = Path::new("lib").join(filename);
            if library.is_file() {
                library
            } else {
                resolve_metta_file(name, current_dir)?
            }
        }
        MettaImportTarget::File(path) => resolve_metta_file(path, current_dir)?,
        MettaImportTarget::Python(_) => return Ok(None),
    };
    Ok(Some(path))
}

fn resolve_metta_file(path: &str, current_dir: &Path) -> Result<PathBuf, WamError> {
    resolve_import_path(path, current_dir).ok_or_else(|| {
        WamError(format!(
            "import!: cannot find '{path}' (searched from CWD and '{}')",
            current_dir.display()
        ))
    })
}

/// True if `e` references Prolog bridge forms, `library(os)` predicates, or dynamic
/// evaluation/parsing/host-call forms that may invoke `library(os)` at run time.
fn expr_may_mutate_prolog_user_module(e: &Expr) -> bool {
    match e {
        Expr::Symbol(_) | Expr::Str(_) | Expr::Number(_) => false,
        Expr::List(items) => {
            if let Some(Expr::Symbol(head)) = items.first()
                && matches!(
                    head.as_str(),
                    "callPredicate"
                        | "succeedsPredicate"
                        | "assertzPredicate"
                        | "retractPredicate"
                        | "import_prolog_function"
                        | "add-translator-rule!"
                        | "translatePredicate"
                        | "eval"
                        | "parse"
                        | "call"
                        | "reduce"
                        | "py-call"
                        | "py-eval"
                )
            {
                return true;
            }
            items.iter().any(expr_may_mutate_prolog_user_module)
        }
    }
}

fn expr_needs_os(e: &Expr) -> bool {
    match e {
        Expr::Symbol(s) => {
            matches!(
                s.as_str(),
                "callPredicate"
                    | "succeedsPredicate"
                    | "assertzPredicate"
                    | "retractPredicate"
                    | "translatePredicate"
                    | "import_prolog_function"
                    | "eval"
                    | "parse"
                    | "call"
                    | "reduce"
                    | "py-call"
                    | "py-eval"
                    | "os"
                    | "argv"
                    | "raw_argv"
                    | "getenv"
                    | "setenv"
                    | "unsetenv"
                    | "shell"
                    | "pid"
            ) || s.starts_with("os:")
        }
        Expr::Str(s) => s.starts_with("os:"),
        Expr::List(items) => items.iter().any(expr_needs_os),
        Expr::Number(_) => false,
    }
}

/// True if `e` contains `#+` (CLP(Z) operator).
fn expr_needs_clp(e: &Expr) -> bool {
    match e {
        Expr::Symbol(s) => s.contains("#+"),
        Expr::List(items) => items.iter().any(expr_needs_clp),
        Expr::Str(_) | Expr::Number(_) => false,
    }
}

fn self_import_arg(e: &Expr) -> Option<&Expr> {
    if let Expr::List(items) = e
        && let [Expr::Symbol(op), Expr::Symbol(space), target] = &items[..]
        && op == "import!"
        && space == "&self"
    {
        return Some(target);
    }
    None
}

fn top_level_import(e: &Expr) -> Option<MettaImportTarget> {
    let target = self_import_arg(e)?;
    parse_metta_import_target(target).or_else(|| {
        let path = match target {
            Expr::Symbol(path) if !path.starts_with('$') => path,
            Expr::Str(path) => path,
            _ => return None,
        };
        (!path.is_empty() && Path::new(path).extension().is_none())
            .then(|| MettaImportTarget::File(path.clone()))
    })
}

/// Finds literal `(import! &self Target)` MeTTa file/library targets inside `e`.
fn collect_metta_imports(e: &Expr, out: &mut Vec<MettaImportTarget>) {
    if let Some(target) = self_import_arg(e).and_then(parse_metta_import_target) {
        out.push(target);
    }
    if let Expr::List(items) = e {
        for item in items.iter() {
            collect_metta_imports(item, out);
        }
    }
}

/// Finds literal `(op_name NAME)` requests anywhere inside `e`.
fn collect_literal_op_names(e: &Expr, op_name: &str, out: &mut HashSet<String>) {
    if let Expr::List(items) = e {
        if let [Expr::Symbol(op), arg] = &items[..]
            && op == op_name
        {
            match arg {
                Expr::Symbol(name) if !name.starts_with('$') => {
                    out.insert(name.clone());
                }
                Expr::Str(name) => {
                    out.insert(name.clone());
                }
                _ => {}
            }
        }
        for item in items.iter() {
            collect_literal_op_names(item, op_name, out);
        }
    }
}

/// True if `e` contains `(import_prolog_function arg)` with a nonliteral `$var` or expr arg.
fn has_nonliteral_import_prolog_function(e: &Expr) -> bool {
    let Expr::List(items) = e else {
        return false;
    };
    if let [Expr::Symbol(op), arg] = &items[..]
        && op == "import_prolog_function"
        && !matches!(arg, Expr::Symbol(name) if !name.starts_with('$'))
        && !matches!(arg, Expr::Str(_))
    {
        return true;
    }
    items.iter().any(has_nonliteral_import_prolog_function)
}

/// True for `(= ..)` forms. Other top-level forms (types, facts) are handled by later tickets.
fn is_equation(e: &Expr) -> bool {
    matches!(e, Expr::List(p) if matches!(p.first(), Some(Expr::Symbol(s)) if s == "="))
}

/// Prints an expression the way the VM backend does (`True` prints as `true`).
#[must_use]
pub fn show(e: &Expr) -> String {
    match e {
        Expr::Symbol(s) => s.as_str().into(),
        Expr::Number(n) => n.to_string(),
        Expr::Str(s) => format!("\"{s}\""),
        Expr::List(items) => {
            let inner: Vec<String> = items.iter().map(show).collect();
            format!("({})", inner.join(" "))
        }
    }
}

/// Loads all definitions of `src`, runs each `!` form, returns one printed line per runnable: `[r1, r2]`.
///
/// # Errors
/// Returns the first parse, lowering or evaluation error.
pub fn run_source(src: &str) -> Result<Vec<String>, WamError> {
    Ok(format_all_answers(run_source_results(src, None)?))
}

/// Runs MeTTa source and formats the first answer per runnable like the VM CLI.
pub fn run_source_cli(src: &str) -> Result<Vec<String>, WamError> {
    Ok(cli_lines(run_source_results(src, None)?))
}

/// Runs a file with relative imports resolved against its directory and formats CLI output.
///
/// # Errors
/// Returns a `WamError` on read, parse, lowering, or evaluation failure.
pub fn run_file_cli(path: &Path) -> Result<Vec<String>, WamError> {
    Ok(cli_lines(run_file_results(path)?))
}

/// Runs a file and formats the complete answer list for each runnable.
///
/// # Errors
/// Returns a `WamError` on read, parse, lowering, or evaluation failure.
pub fn run_file_all(path: &Path) -> Result<Vec<String>, WamError> {
    Ok(format_all_answers(run_file_results(path)?))
}

fn run_file_results(path: &Path) -> Result<Vec<Vec<Expr>>, WamError> {
    let src = std::fs::read_to_string(path)
        .map_err(|e| WamError(format!("cannot read '{}': {e}", path.display())))?;
    run_source_results(&src, Some(path))
}

fn format_all_answers(results: Vec<Vec<Expr>>) -> Vec<String> {
    results
        .into_iter()
        .map(|items| format!("[{}]", items.iter().map(show).collect::<Vec<_>>().join(", ")))
        .collect()
}

fn cli_lines(results: Vec<Vec<Expr>>) -> Vec<String> {
    results
        .into_iter()
        .filter_map(|items| items.first().map(show))
        .collect()
}

fn run_source_results(src: &str, path: Option<&Path>) -> Result<Vec<Vec<Expr>>, WamError> {
    let forms = parse_forms(src)?;
    if forms.is_empty() {
        return Ok(Vec::new());
    }
    let mut wam = Wam::new();
    if let Some(path) = path {
        let canonical = std::fs::canonicalize(path)
            .map_err(|e| WamError(format!("cannot resolve '{}': {e}", path.display())))?;
        // A nested import back to the CLI entry file must not re-enter its runnables.
        wam.imported_files
            .insert(canonical, ImportedFile::default());
    }
    let current_dir = path.map_or(Path::new("."), source_directory);
    wam.load_forms(src, &forms, current_dir, None)?;
    let mut results = Vec::new();
    for form in &forms {
        if let TopForm::Runnable(e) = form {
            results.push(wam.eval_from_dir(e, current_dir)?);
        }
    }
    Ok(results)
}

/// Finds calls `(f .. sym ..)` where `sym` fills an `Atom`-typed slot of `f`, and builds the
/// `(: f_Spec_[sym] sig)` facts for every declared signature of `f`.
fn collect_specializations(e: &Expr, sigs: &lower::Sigs, forms: &[TopForm], out: &mut Vec<Expr>) {
    let Expr::List(items) = e else { return };
    if let Some((Expr::Symbol(f), args)) = items.split_first()
        && let Some(q) = sigs.get(f)
    {
        for (a, &quoted) in args.iter().zip(q) {
            if let (true, Expr::Symbol(sym)) = (quoted, a) {
                for form in forms {
                    if let TopForm::Definition(Expr::List(p)) = form
                        && let [Expr::Symbol(c), Expr::Symbol(n), sig] = &p[..]
                        && c == ":"
                        && n == f
                    {
                        let name = Expr::Symbol(format!("{f}_Spec_[{sym}]"));
                        let fact =
                            Expr::List(vec![Expr::Symbol(":".into()), name, sig.clone()].into());
                        if !out.contains(&fact) {
                            out.push(fact);
                        }
                    }
                }
            }
        }
    }
    for i in items.iter() {
        collect_specializations(i, sigs, forms, out);
    }
}

/// Counts compound and list nodes in `term` (used to avoid blowing Scryer's `MAX_ARITY`
/// temporary register budget on single facts with hundreds of `$dec`/`$str`/nested elements).
fn count_complex_nodes(term: &Term) -> usize {
    let mut count = 0usize;
    let mut stack = vec![term];
    while let Some(node) = stack.pop() {
        match node {
            Term::List(items) | Term::Compound(_, items) => {
                count += 1;
                stack.extend(items.iter());
            }
            _ => {}
        }
    }
    count
}

/// Hoists small compound/list subterms out of large fact terms into `H_i = Subterm` goals so each
/// `QueryLine` stays well below Scryer's temporary register limit (`MAX_ARITY`).
///
/// Deep subtrees (more than 64 complex nodes) are left intact to preserve prior load behavior for
/// cases like binary-tree bigint facts that must still hit the register/arity limit.
pub(super) fn hoist_large_subterms(term: &mut Term, goals: &mut Vec<Term>) {
    if count_complex_nodes(term) <= 64 {
        return;
    }
    let mut next_id = 0usize;
    hoist_children(term, goals, &mut next_id);
}

fn hoist_children(term: &mut Term, goals: &mut Vec<Term>, next_id: &mut usize) {
    let children = match term {
        Term::List(items) | Term::Compound(_, items) => items,
        _ => return,
    };
    for child in children.iter_mut() {
        if matches!(child, Term::List(_) | Term::Compound(_, _)) {
            if count_complex_nodes(child) > 64 {
                // Leave deep/big subtrees intact: flattening them can turn a previously
                // rejected oversized term into an accepted one (e.g. binary-tree bigint facts).
                continue;
            }
            let id = *next_id;
            *next_id += 1;
            let var = Term::Var(format!("H{id}"));
            let sub = std::mem::replace(child, var.clone());
            goals.push(Term::Compound("=".into(), vec![var, sub]));
        }
    }
}

/// Prefixes named variables in `terms` with `G{group_idx}_`, leaving `_` anonymous.
pub(super) fn scope_term_vars(terms: &mut [Term], group_idx: usize) {
    let mut stack: Vec<&mut Term> = terms.iter_mut().collect();
    while let Some(term) = stack.pop() {
        match term {
            Term::Var(name) if name != "_" => {
                *name = format!("G{group_idx}_{name}");
            }
            Term::List(items) | Term::Compound(_, items) => {
                stack.extend(items.iter_mut());
            }
            _ => {}
        }
    }
}
