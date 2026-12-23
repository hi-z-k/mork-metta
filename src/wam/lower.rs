//! Lowers MeTTa expressions to Prolog clause terms.
//!
//! A MeTTa function `(= (f p1 .. pn) body)` becomes the clause `f(P1, .., Pn, Out) :- Goals`.

use std::collections::{HashMap, HashSet};
use std::sync::atomic::{AtomicUsize, Ordering};

use scryer_prolog::Term;

use super::python::{HOST_ERROR, PY_EMPTY_TUPLE, PY_RESOLVE, PY_VAL};
use crate::atom::Numeric;
use crate::parser::Expr;

/// Functor encoding a MeTTa string literal: `'$str'(Atom)`.
pub(super) const STR: &str = "$str";

/// Functor encoding a quoted MeTTa decimal literal: `'$dec'(CanonicalTextAtom)`.
pub(super) const DEC: &str = "$dec";

/// Read-only view of static definitions overlaid with dynamic definitions.
#[derive(Clone, Copy)]
pub(super) struct DefsView<'d> {
    static_defs: &'d HashMap<String, Vec<usize>>,
    dynamic: &'d [(String, usize)],
}

impl<'d> DefsView<'d> {
    pub(super) fn new(
        static_defs: &'d HashMap<String, Vec<usize>>,
        dynamic: &'d [(String, usize)],
    ) -> Self {
        Self {
            static_defs,
            dynamic,
        }
    }

    pub(super) fn contains(&self, name: &str) -> bool {
        self.static_defs.contains_key(name) || self.dynamic.iter().any(|(n, _)| n == name)
    }

    pub(super) fn min_arity(&self, name: &str) -> Option<usize> {
        let s = self
            .static_defs
            .get(name)
            .and_then(|v| v.iter().copied().min());
        let d = self
            .dynamic
            .iter()
            .filter_map(|(n, a)| (n == name).then_some(*a))
            .min();
        match (s, d) {
            (Some(a), Some(b)) => Some(a.min(b)),
            (Some(a), None) | (None, Some(a)) => Some(a),
            (None, None) => None,
        }
    }

    pub(super) fn max_arity(&self, name: &str) -> Option<usize> {
        let s = self
            .static_defs
            .get(name)
            .and_then(|v| v.iter().copied().max());
        let d = self
            .dynamic
            .iter()
            .filter_map(|(n, a)| (n == name).then_some(*a))
            .max();
        match (s, d) {
            (Some(a), Some(b)) => Some(a.max(b)),
            (Some(a), None) | (None, Some(a)) => Some(a),
            (None, None) => None,
        }
    }

    pub(super) fn has_arity(&self, name: &str, arity: usize) -> bool {
        self.static_defs
            .get(name)
            .is_some_and(|v| v.contains(&arity))
            || self.dynamic.iter().any(|(n, a)| n == name && *a == arity)
    }
}

/// Canonical decimal text matching `dashu::Decimal` numeric equality.
pub(super) fn canonical_decimal(d: &dashu::Decimal) -> String {
    if *d == dashu::Decimal::ZERO {
        return "0".to_string();
    }
    let s = d.to_string();
    if let Some((int_part, frac_part)) = s.split_once('.') {
        let trimmed = frac_part.trim_end_matches('0');
        if trimmed.is_empty() {
            int_part.to_string()
        } else {
            format!("{int_part}.{trimmed}")
        }
    } else {
        s
    }
}

/// Lowers expressions given the set of user-defined function names.
pub struct Lowerer<'d> {
    defs: DefsView<'d>,
    next: usize,
    /// Goals for calls found inside patterns; run after the pattern is unified.
    deferred: Vec<Term>,
    /// Goals binding numeric literals found inside patterns; run before pattern unification.
    deferred_nums: Vec<Term>,
    /// Auxiliary clauses made by `lift`.
    aux: Vec<Term>,
    /// Optional per-query prefix for `lift` auxiliary predicates (`{prefix}{i}`).
    aux_prefix: Option<&'d str>,
    aux_next: usize,
    /// True while lowering quoted data: patterns are not evaluated.
    quoting: bool,
    literal_cons: bool,
    /// Per function, which argument positions are typed `Atom` or `Expression` (passed unevaluated).
    sigs: Option<&'d Sigs>,
    /// Parameters of the rule being lowered that hold unevaluated atoms.
    atom_vars: Vec<String>,
    /// Variable names known to hold numbers at this point (proved by a comparison).
    num_vars: Vec<String>,
    /// True when lowering the numeric fast copy `f$num` whose `num_vars` are guaranteed Prolog numbers.
    in_num_copy: bool,
    /// Arithmetic temp var name -> the `V_` vars whose number/1 check guards it.
    temp_src: Vec<(String, Vec<String>)>,
    /// The rule being lowered: (name, arity without Out). Self-calls whose args are all numbers go to `num_name(name)`.
    cur: Option<(String, usize)>,
    /// Literal Prolog predicate names imported via `(import_prolog_function NAME)`.
    imported: Option<&'d HashSet<String>>,
    /// Enables runtime `$imported_prolog` fallback for unknown heads when nonliteral imports exist.
    allow_dynamic_imports: bool,
    /// Literal translator rule heads registered via `(add-translator-rule! NAME)`.
    translator_rules: Option<&'d HashSet<String>>,
    /// Source `(= (head pats...) body)` equations available for translator expansion.
    translator_eqs: Option<&'d [Expr]>,
    /// Active recursive translator expansion depth.
    source_dir: Option<&'d std::path::Path>,
    expand_depth: usize,
}

const MAX_TRANSLATOR_EXPAND_DEPTH: usize = 64;

/// Argument positions typed `Atom` or `Expression`, per function name.
pub type Sigs = HashMap<String, Vec<bool>>;

/// Shared lowering configuration owned by `Wam` and passed to `Lowerer`.
#[derive(Clone, Copy)]
pub(super) struct LowerConfig<'d> {
    pub(super) source_dir: &'d std::path::Path,
    pub(super) sigs: &'d Sigs,
    pub(super) imported: &'d HashSet<String>,
    pub(super) allow_dynamic_imports: bool,
    pub(super) translator_rules: &'d HashSet<String>,
    pub(super) translator_eqs: &'d [Expr],
}

/// Lowers one builtin form. `Ok(true)`: handled. `Ok(false)`: shape does not match; use the generic call path.
type Builtin = fn(&mut Lowerer<'_>, &str, &[Expr], &Term, &mut Vec<Term>) -> Result<bool, String>;

/// One row per builtin head name.
const BUILTINS: &[(&str, Builtin)] = &[
    ("if", |l, h, r, o, g| l.b_if(h, r, o, g)),
    ("pow-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("sqrt-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("abs-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("log-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("trunc-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("ceil-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("floor-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("round-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("sin-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("asin-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("cos-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("acos-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("tan-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("atan-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("isnan-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("isinf-math", |l, h, r, o, g| l.b_math(h, r, o, g)),
    ("|->", |l, h, r, o, g| l.b_lambda(h, r, o, g)),
    ("chain", |l, h, r, o, g| l.b_chain(h, r, o, g)),
    ("eval", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("repr", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("parse", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("map-atom", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("maplist", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("min-atom", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("max-atom", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("min", |l, h, r, o, g| l.b_arith(h, r, o, g)),
    ("max", |l, h, r, o, g| l.b_arith(h, r, o, g)),
    ("/", |l, h, r, o, g| l.b_arith(h, r, o, g)),
    ("+", |l, h, r, o, g| l.b_arith(h, r, o, g)),
    ("-", |l, h, r, o, g| l.b_arith(h, r, o, g)),
    ("*", |l, h, r, o, g| l.b_arith(h, r, o, g)),
    ("%", |l, h, r, o, g| l.b_arith(h, r, o, g)),
    ("test", |l, h, r, o, g| l.b_test(h, r, o, g)),
    ("<", |l, h, r, o, g| l.b_cmp(h, r, o, g)),
    (">", |l, h, r, o, g| l.b_cmp(h, r, o, g)),
    ("<=", |l, h, r, o, g| l.b_cmp(h, r, o, g)),
    (">=", |l, h, r, o, g| l.b_cmp(h, r, o, g)),
    ("==", |l, h, r, o, g| l.b_cmp(h, r, o, g)),
    ("is-var", |l, h, r, o, g| l.b_is_var(h, r, o, g)),
    ("and", |l, h, r, o, g| l.b_and_or(h, r, o, g)),
    ("or", |l, h, r, o, g| l.b_and_or(h, r, o, g)),
    ("not", |l, h, r, o, g| l.b_not(h, r, o, g)),
    ("let", |l, h, r, o, g| l.b_let(h, r, o, g)),
    ("let*", |l, h, r, o, g| l.b_let_star(h, r, o, g)),
    ("case", |l, h, r, o, g| l.b_case(h, r, o, g)),
    ("superpose", |l, h, r, o, g| l.b_superpose(h, r, o, g)),
    ("collapse", |l, h, r, o, g| l.b_collapse(h, r, o, g)),
    ("hyperpose", |l, h, r, o, g| l.b_hyperpose(h, r, o, g)),
    ("once", |l, h, r, o, g| l.b_once(h, r, o, g)),
    ("=", |l, h, r, o, g| l.b_eq(h, r, o, g)),
    ("progn", |l, h, r, o, g| l.b_progn(h, r, o, g)),
    ("translatePredicate", |l, h, r, o, g| {
        l.b_translate_predicate(h, r, o, g)
    }),
    ("Predicate", |l, h, r, o, g| l.b_predicate(h, r, o, g)),
    ("callPredicate", |l, _h, r, o, g| {
        l.b_predicate_bridge("call_predicate_p", r, o, g)
    }),
    ("succeedsPredicate", |l, _h, r, o, g| {
        l.b_predicate_bridge("succeeds_predicate_p", r, o, g)
    }),
    ("assertzPredicate", |l, _h, r, o, g| {
        l.b_predicate_bridge("assertz_predicate_p", r, o, g)
    }),
    ("retractPredicate", |l, _h, r, o, g| {
        l.b_predicate_bridge("retract_predicate_p", r, o, g)
    }),
    ("import_prolog_function", |l, _h, r, o, g| {
        l.b_register_name_builtin("import_prolog_function_p", r, o, g, true)
    }),
    ("add-translator-rule!", |l, _h, r, o, g| {
        l.b_register_name_builtin("add_translator_rule_p", r, o, g, false)
    }),
    ("py-call", |l, h, r, o, g| l.b_py_call(h, r, o, g)),
    ("py-eval", |l, h, r, o, g| l.b_py_eval(h, r, o, g)),
    ("prog1", |l, h, r, o, g| l.b_progn(h, r, o, g)),
    ("#+", |l, h, r, o, g| l.b_clp(h, r, o, g)),
    ("foldall", |l, h, r, o, g| l.b_foldall(h, r, o, g)),
    ("forall", |l, h, r, o, g| l.b_foldall(h, r, o, g)),
    ("cons-atom", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("car-atom", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("cdr-atom", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("index-atom", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("id", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("=alpha", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("xor", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("first-from-pair", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("second-from-pair", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("cut", |l, h, r, o, g| l.b_cut(h, r, o, g)),
    ("quote", |l, h, r, o, g| l.b_quote(h, r, o, g)),
    ("call", |l, h, r, o, g| l.b_same(h, r, o, g)),
    ("reduce", |l, h, r, o, g| l.b_same(h, r, o, g)),
    ("append", |l, h, r, o, g| l.b_append(h, r, o, g)),
    ("msort", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("size-atom", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("length", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("member", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("get-type", |l, h, r, o, g| l.b_prelude_q(h, r, o, g)),
    ("get-metatype", |l, h, r, o, g| l.b_prelude_q(h, r, o, g)),
    ("is-expr", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("is-member", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("unique-atom", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("alpha-unique-atom", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("union-atom", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("intersection-atom", |l, h, r, o, g| {
        l.b_prelude2(h, r, o, g)
    }),
    ("subtraction-atom", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("unique", |l, h, r, o, g| l.b_stream(h, r, o, g)),
    ("union", |l, h, r, o, g| l.b_stream(h, r, o, g)),
    ("intersection", |l, h, r, o, g| l.b_stream(h, r, o, g)),
    ("subtraction", |l, h, r, o, g| l.b_stream(h, r, o, g)),
    ("match", |l, h, r, o, g| l.b_match(h, r, o, g)),
    ("add-atom", |l, h, r, o, g| l.b_space_pat(h, r, o, g)),
    ("remove-atom", |l, h, r, o, g| l.b_space_pat(h, r, o, g)),
    ("get-atoms", |l, h, r, o, g| l.b_space_atoms(h, r, o, g)),
    ("new-space", |l, h, r, o, g| l.b_new_space(h, r, o, g)),
    ("bind!", |l, h, r, o, g| l.b_bind(h, r, o, g)),
    ("get-state", |l, h, r, o, g| l.b_prelude(h, r, o, g)),
    ("change-state!", |l, h, r, o, g| l.b_prelude2(h, r, o, g)),
    ("empty", |l, h, r, o, g| l.b_empty(h, r, o, g)),
    ("Empty", |l, h, r, o, g| l.b_empty(h, r, o, g)),
    ("import!", |l, h, r, o, g| l.b_import(h, r, o, g)),
];

/// True when `name` is handled by a built-in lowering form.
pub(super) fn is_builtin(name: &str) -> bool {
    BUILTINS.iter().any(|(n, _)| *n == name)
}

/// Literal MeTTa `import!` targets handled during `Wam::load`.
pub(super) enum MettaImportTarget {
    Library(String),
    File(String),
    Python(String),
}

pub(super) fn parse_metta_import_target(target: &Expr) -> Option<MettaImportTarget> {
    match target {
        Expr::List(items) => match &items[..] {
            [Expr::Symbol(h), Expr::Symbol(name)] if h == "library" && !name.starts_with('$') => {
                Some(MettaImportTarget::Library(name.clone()))
            }
            [Expr::Symbol(h), Expr::Str(name)] if h == "library" => {
                Some(MettaImportTarget::Library(name.clone()))
            }
            _ => None,
        },
        Expr::Symbol(path) if !path.starts_with('$') && path.ends_with(".py") => {
            Some(MettaImportTarget::Python(path.clone()))
        }
        Expr::Str(path) if path.ends_with(".py") => Some(MettaImportTarget::Python(path.clone())),
        Expr::Symbol(path) if !path.starts_with('$') && path.ends_with(".metta") => {
            Some(MettaImportTarget::File(path.clone()))
        }
        Expr::Str(path) if path.ends_with(".metta") => Some(MettaImportTarget::File(path.clone())),
        _ => None,
    }
}

impl<'d> Lowerer<'d> {
    /// Creates a lowerer that treats names in `defs` as function calls.
    #[must_use]
    pub fn new(defs: &'d HashMap<String, Vec<usize>>) -> Self {
        Self::with_dynamic(defs, &[])
    }

    /// Creates a lowerer over static `defs` overlaid with `dynamic` definitions without cloning.
    #[must_use]
    pub(super) fn with_dynamic(
        defs: &'d HashMap<String, Vec<usize>>,
        dynamic: &'d [(String, usize)],
    ) -> Self {
        Self {
            defs: DefsView::new(defs, dynamic),
            next: 0,
            deferred: Vec::new(),
            deferred_nums: Vec::new(),
            aux: Vec::new(),
            aux_prefix: None,
            aux_next: 0,
            quoting: false,
            literal_cons: false,
            sigs: None,
            atom_vars: Vec::new(),
            num_vars: Vec::new(),
            in_num_copy: false,
            temp_src: Vec::new(),
            cur: None,
            imported: None,
            allow_dynamic_imports: false,
            translator_rules: None,
            translator_eqs: None,
            source_dir: None,
            expand_depth: 0,
        }
    }

    /// Uses a caller-scoped prefix for `lift` auxiliary predicates instead of the global counter.
    #[must_use]
    pub(super) fn with_aux_prefix(mut self, prefix: &'d str) -> Self {
        self.aux_prefix = Some(prefix);
        self
    }

    /// Applies `Wam`'s shared signatures, Prolog imports, and translator rules.
    #[must_use]
    pub(super) fn with_config(mut self, cfg: LowerConfig<'d>) -> Self {
        self.source_dir = Some(cfg.source_dir);
        self.sigs = Some(cfg.sigs);
        self.imported = Some(cfg.imported);
        self.allow_dynamic_imports = cfg.allow_dynamic_imports;
        self.translator_rules = Some(cfg.translator_rules);
        self.translator_eqs = Some(cfg.translator_eqs);
        self
    }

    /// Makes calls respect `(: f (-> ..))` signatures.
    #[must_use]
    #[allow(dead_code)]
    pub fn with_sigs(mut self, sigs: &'d Sigs) -> Self {
        self.sigs = Some(sigs);
        self
    }

    /// Lowers calls whose head is in `imported` directly to Prolog predicates with trailing output.
    #[must_use]
    #[allow(dead_code)]
    pub fn with_imported(mut self, imported: &'d HashSet<String>) -> Self {
        self.imported = Some(imported);
        self
    }

    /// Enables runtime dynamic import fallback on unknown-head calls.
    #[must_use]
    #[allow(dead_code)]
    pub fn with_dynamic_imports(mut self, enabled: bool) -> Self {
        self.allow_dynamic_imports = enabled;
        self
    }

    /// Enables compile-time macro expansion for registered `(add-translator-rule! NAME)` heads.
    #[must_use]
    #[allow(dead_code)]
    pub fn with_translator_rules(mut self, rules: &'d HashSet<String>, eqs: &'d [Expr]) -> Self {
        self.translator_rules = Some(rules);
        self.translator_eqs = Some(eqs);
        self
    }

    /// Moves `body` into an auxiliary predicate and returns the call to it.
    fn lift(&mut self, body: Term) -> Term {
        let mut vars = Vec::new();
        collect_vars(&body, &mut vars);
        let name = if let Some(prefix) = self.aux_prefix {
            let n = self.aux_next;
            self.aux_next += 1;
            format!("{prefix}{n}")
        } else {
            let n = AUX_COUNTER.fetch_add(1, Ordering::Relaxed);
            format!("$aux{n}")
        };
        let args: Vec<Term> = vars.into_iter().map(Term::Var).collect();
        let head = if args.is_empty() {
            Term::Atom(name)
        } else {
            Term::Compound(name, args)
        };
        self.aux
            .push(Term::Compound(":-".into(), vec![head.clone(), body]));
        head
    }

    /// Auxiliary clauses made since the last call.
    pub fn take_aux(&mut self) -> Vec<Term> {
        std::mem::take(&mut self.aux)
    }

    fn fresh(&mut self) -> Term {
        self.next += 1;
        Term::Var(format!("T{}", self.next))
    }

    /// Lowers a pattern or data expression (no function calls).
    ///
    /// # Errors
    /// Returns a message for strings, decimals and non-symbol heads.
    pub fn pattern(&mut self, e: &Expr) -> Result<Term, String> {
        match e {
            Expr::Symbol(s) => match s.strip_prefix('$') {
                Some(name) => Ok(Term::Var(format!("V_{name}"))),
                None => Ok(Term::Atom(match s.as_str() {
                    "true" => "True".into(),
                    "false" => "False".into(),
                    _ => s.clone(),
                })),
            },
            Expr::Number(Numeric::Int(i)) if i64::try_from(i).is_ok() => {
                Ok(Term::Integer(i.clone()))
            }
            Expr::Number(Numeric::Dec(d)) if self.quoting => {
                Ok(Term::compound(DEC, [Term::atom(canonical_decimal(d))]))
            }
            Expr::Number(n) => {
                let v = self.fresh();
                let goal = number_goal(&v, n);
                self.deferred_nums.push(goal);
                Ok(v)
            }
            Expr::Str(s) => Ok(Term::Compound(STR.into(), vec![Term::Atom(s.clone())])),
            Expr::List(items) => {
                if !self.quoting
                    && let Some(Expr::Symbol(h)) = items.first()
                    && !h.starts_with('$')
                    && (self.defs.contains(h)
                        || (h != "quote"
                            && h != "empty"
                            && h != "Empty"
                            && BUILTINS.iter().any(|(n, _)| *n == h.as_str())))
                {
                    let v = self.fresh();
                    let mut local = Vec::new();
                    self.body(e, &v, &mut local)?;
                    self.deferred.append(&mut local);
                    return Ok(v);
                }
                if let [Expr::Symbol(c), h, t] = &items[..]
                    && !self.literal_cons
                    && c == "cons"
                {
                    return Ok(Term::Compound(
                        "[|]".into(),
                        vec![self.pattern(h)?, self.pattern(t)?],
                    ));
                }
                let args = items
                    .iter()
                    .map(|a| self.pattern(a))
                    .collect::<Result<Vec<_>, _>>()?;
                Ok(Term::List(args))
            }
        }
    }

    /// Lowers `e` so that evaluating it binds `out`; appends goals to `goals`.
    ///
    /// # Errors
    /// Returns a message when a sub-expression cannot be lowered.
    pub fn body(&mut self, e: &Expr, out: &Term, goals: &mut Vec<Term>) -> Result<(), String> {
        if let Expr::List(items) = e
            && let Some((Expr::Symbol(h), rest)) = items.split_first()
            && !h.starts_with('$')
        {
            if let Some((_, f)) = BUILTINS.iter().find(|(n, _)| *n == h.as_str())
                && f(self, h, rest, out, goals)?
            {
                return Ok(());
            }
            if let Some(expanded) = self.try_expand_translator(h, rest)? {
                self.expand_depth += 1;
                let res = self.body(&expanded, out, goals);
                self.expand_depth -= 1;
                return res;
            }
            let args_start = goals.len();
            let mut args = Vec::with_capacity(rest.len() + 1);
            let quoted_pos = self.sigs.and_then(|s| s.get(h.as_str())).cloned();
            let mut known_all = true;
            for (i, a) in rest.iter().enumerate() {
                if quoted_pos
                    .as_ref()
                    .is_some_and(|q| q.get(i).copied().unwrap_or(false))
                {
                    known_all = false;
                    let v = self.fresh();
                    let t = self.literal_data(a)?;
                    self.drain_deferred(goals);
                    goals.push(unify(v.clone(), t));
                    args.push(v);
                } else {
                    let (v, k) = self.operand(a, goals)?;
                    known_all &= k;
                    args.push(v);
                }
            }
            if self.defs.min_arity(h).is_some_and(|n| args.len() < n) {
                // Under-saturated call: a partial application value.
                goals.push(unify(
                    out.clone(),
                    Term::List(vec![
                        Term::Atom("partial".into()),
                        Term::Atom(h.clone()),
                        Term::List(args),
                    ]),
                ));
            } else if let Some(max) = self.defs.max_arity(h)
                && args.len() > max
            {
                // Over-saturated call: call with `max` args, then apply the result to the rest.
                let extra = args.split_off(max);
                let v = self.fresh();
                args.push(v.clone());
                goals.push(Term::Compound(h.clone(), args));
                let mut call = vec![v];
                call.extend(extra);
                goals.push(Term::Compound(
                    "apply_p".into(),
                    vec![Term::List(call), out.clone()],
                ));
            } else if self.defs.contains(h) {
                let to_num = known_all
                    && self
                        .cur
                        .as_ref()
                        .is_some_and(|(n, a)| n == h && *a == args.len());
                if to_num && !self.in_num_copy {
                    let guards: Vec<Term> = args
                        .iter()
                        .filter(|t| !matches!(t, Term::Integer(_)))
                        .map(|t| Term::Compound("prolog_num_".into(), vec![t.clone()]))
                        .collect();
                    if guards.is_empty() {
                        args.push(out.clone());
                        goals.push(Term::Compound(num_name(h), args));
                    } else {
                        let mut num_args = args.clone();
                        num_args.push(out.clone());
                        args.push(out.clone());
                        goals.push(if_then_else(
                            conjunction(guards),
                            Term::Compound(num_name(h), num_args),
                            Term::Compound(h.clone(), args),
                        ));
                    }
                } else {
                    let callee = if to_num { num_name(h) } else { h.clone() };
                    args.push(out.clone());
                    goals.push(Term::Compound(callee, args));
                }
            } else if self.imported.is_some_and(|set| set.contains(h)) {
                args.push(out.clone());
                goals.push(Term::Compound(h.clone(), args));
            } else if h == "cons" && args.len() == 2 {
                let t = args.pop().expect("two args");
                let hd = args.pop().expect("two args");
                goals.push(unify(
                    out.clone(),
                    Term::Compound("[|]".into(), vec![hd, t]),
                ));
            } else if self.allow_dynamic_imports {
                let had_arg_goals = goals.len() > args_start;
                if had_arg_goals {
                    // Unify the constructor before arg evaluation unless dynamically imported,
                    // preserving recursion pruning (e.g. inverted `plus`).
                    goals.insert(
                        args_start,
                        Term::Compound(
                            "prolog_unify_if_data_".into(),
                            vec![Term::Atom(h.clone()), Term::List(args.clone()), out.clone()],
                        ),
                    );
                    goals.push(Term::Compound(
                        "prolog_call_if_imported_".into(),
                        vec![Term::Atom(h.clone()), Term::List(args), out.clone()],
                    ));
                } else {
                    goals.push(Term::Compound(
                        "prolog_call_or_data_".into(),
                        vec![Term::Atom(h.clone()), Term::List(args), out.clone()],
                    ));
                }
            } else {
                let mut items = Vec::with_capacity(args.len() + 1);
                items.push(Term::Atom(h.clone()));
                items.append(&mut args);
                // Unify the constructor with the expected result BEFORE the argument
                // calls run, so a known result prunes recursion (inverted `plus`).
                goals.insert(args_start, unify(out.clone(), Term::List(items)));
            }
            return Ok(());
        }
        if let Expr::List(items) = e
            && !items.is_empty()
        {
            let mut args = Vec::with_capacity(items.len());
            for a in items.iter() {
                let (v, _) = self.operand(a, goals)?;
                args.push(v);
            }
            if matches!(items.first(), Some(Expr::Symbol(v)) if self.atom_vars.contains(v)) {
                goals.push(unify(out.clone(), Term::List(args)));
            } else if items.len() > 1
                && matches!(items.first(), Some(Expr::Symbol(_) | Expr::List(_)))
            {
                // A variable or lambda in head position is called at run time.
                goals.push(Term::Compound(
                    "apply_p".into(),
                    vec![Term::List(args), out.clone()],
                ));
            } else {
                goals.push(unify(out.clone(), Term::List(args)));
            }
            return Ok(());
        }
        if matches!(e, Expr::Symbol(s) if s == "Empty") {
            goals.push(atom("fail"));
            return Ok(());
        }
        if let Expr::Number(n) = e
            && !matches!(n, Numeric::Int(i) if i64::try_from(i).is_ok())
        {
            goals.push(number_goal(out, n));
            return Ok(());
        }
        let p = self.pattern(e)?;
        goals.push(unify(out.clone(), p));
        Ok(())
    }

    /// Lowers one `(= (f p..) body)` definition to a clause term.
    ///
    /// # Errors
    /// Returns a message when `def` is not a well-formed definition.
    pub fn rule(&mut self, def: &Expr) -> Result<(String, Term), String> {
        Ok(self
            .rule_impl(def, false)?
            .expect("non-num rule always lowers"))
    }

    /// Lowers the numeric fast copy `f$num` of a definition: plain `$param`s are assumed numbers.
    /// `None` for arity 0. Use a fresh `Lowerer`.
    ///
    /// # Errors
    /// Same as [`Self::rule`].
    pub fn rule_num(&mut self, def: &Expr) -> Result<Option<(String, Term)>, String> {
        self.rule_impl(def, true)
    }

    fn rule_impl(&mut self, def: &Expr, num: bool) -> Result<Option<(String, Term)>, String> {
        let Expr::List(parts) = def else {
            return Err("definition must be a list".into());
        };
        let [Expr::Symbol(eq), Expr::List(head), body] = &parts[..] else {
            return Err(format!(
                "definition must be (= (f ..) body): {}",
                super::show(def)
            ));
        };
        if eq != "=" {
            return Err(format!(
                "definition must start with =: {}",
                super::show(def)
            ));
        }
        let Some((Expr::Symbol(name), pats)) = head.split_first() else {
            return Err(format!(
                "definition head must start with a symbol: {}",
                super::show(def)
            ));
        };
        if num && pats.is_empty() {
            return Ok(None);
        }
        self.in_num_copy = num;
        self.cur = (!pats.is_empty()).then(|| (name.clone(), pats.len()));
        if num {
            for p in pats {
                if let Expr::Symbol(s) = p
                    && let Some(v) = s.strip_prefix('$')
                {
                    self.num_vars.push(format!("V_{v}"));
                }
            }
        }
        self.atom_vars = self
            .sigs
            .and_then(|s| s.get(name.as_str()))
            .map(|q| {
                pats.iter()
                    .zip(q)
                    .filter_map(|(p, &quoted)| match p {
                        Expr::Symbol(v) if quoted && v.starts_with('$') => Some(v.clone()),
                        _ => None,
                    })
                    .collect()
            })
            .unwrap_or_default();
        let mut args = pats
            .iter()
            .map(|p| self.pattern(p))
            .collect::<Result<Vec<_>, _>>()?;
        let out = Term::Var("Out".into());
        args.push(out.clone());
        let mut goals = Vec::new();
        self.drain_deferred(&mut goals);
        self.body(body, &out, &mut goals)?;
        let head_name = if num { num_name(name) } else { name.clone() };
        let clause = Term::Compound(
            ":-".into(),
            vec![Term::Compound(head_name.clone(), args), conjunction(goals)],
        );
        Ok(Some((head_name, clause)))
    }

    /// `(call e)` and `(reduce e)` evaluate `e` and return its value.
    fn b_same(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [e] => {
                if let Expr::List(items) = e
                    && let Some(Expr::Symbol(f)) = items.first()
                    && !self.defs.contains(f)
                    && !BUILTINS.iter().any(|(n, _)| n == f)
                {
                    // Unknown head: it may be added at run time, so look it up then.
                    let q = self.quoted(e)?;
                    goals.push(Term::Compound("eval_p".into(), vec![q, out.clone()]));
                } else {
                    self.body(e, out, goals)?;
                }
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn if_cond(&mut self, c: &Expr, goals: &mut Vec<Term>) -> Result<(Term, Vec<String>), String> {
        if let Expr::List(items) = c
            && let [Expr::Symbol(eq), x, y] = &items[..]
            && eq == "=="
            && !self.defs.contains("==")
            && !self.defs.contains("%")
        {
            let (zero_side, rem_side) = match (x, y) {
                (Expr::Number(Numeric::Int(i)), r) if i.to_string() == "0" => (true, r),
                (r, Expr::Number(Numeric::Int(i))) if i.to_string() == "0" => (true, r),
                (_, r) => (false, r),
            };
            if zero_side
                && let Expr::List(ri) = rem_side
                && let [Expr::Symbol(pc), a, b] = &ri[..]
                && pc == "%"
                && self.is_known_num(a)
                && self.is_known_num(b)
            {
                let (av, _) = self.operand(a, goals)?;
                let (bv, _) = self.operand(b, goals)?;
                if self.in_num_copy {
                    return Ok((
                        Term::Compound(
                            "=:=".into(),
                            vec![
                                Term::Integer(0.into()),
                                Term::Compound("rem".into(), vec![av, bv]),
                            ],
                        ),
                        Vec::new(),
                    ));
                }
                let mut cond_goals = Vec::new();
                let an = self.num_operand(av, &mut cond_goals);
                let bn = self.num_operand(bv, &mut cond_goals);
                cond_goals.push(Term::Compound(
                    "=:=".into(),
                    vec![
                        Term::Integer(0.into()),
                        Term::Compound("rem".into(), vec![an, bn]),
                    ],
                ));
                return Ok((conjunction(cond_goals), Vec::new()));
            }
        }
        if let Expr::List(items) = c
            && let [Expr::Symbol(sym), a, b] = &items[..]
            && matches!(sym.as_str(), "<" | ">" | "<=" | ">=" | "==")
            && !self.defs.contains(sym)
        {
            let (av, ak) = self.operand(a, goals)?;
            let (bv, bk) = self.operand(b, goals)?;
            let mut proved = Vec::new();
            if sym != "==" {
                for t in [&av, &bv] {
                    if let Term::Var(n) = t {
                        if n.starts_with("V_") && !self.in_num_copy {
                            proved.push(n.clone());
                        } else if let Some((_, srcs)) = self.temp_src.iter().find(|(k, _)| k == n) {
                            proved.extend(srcs.iter().cloned());
                        }
                    }
                }
            }
            let op = if sym == "<=" { "=<" } else { sym.as_str() };
            if sym == "==" {
                return Ok((Term::Compound("metta_eq_".into(), vec![av, bv]), proved));
            }
            if self.in_num_copy && ak && bk {
                return Ok((Term::Compound(op.into(), vec![av, bv]), proved));
            }
            let mut cond_goals = Vec::new();
            let an = self.num_operand(av, &mut cond_goals);
            let bn = self.num_operand(bv, &mut cond_goals);
            cond_goals.push(Term::Compound(op.into(), vec![an, bn]));
            return Ok((conjunction(cond_goals), proved));
        }
        let cv = self.fresh();
        self.body(c, &cv, goals)?;
        Ok((
            Term::Compound("==".into(), vec![cv, atom("True")]),
            Vec::new(),
        ))
    }

    fn b_if(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [c, t, f] => {
                let (cond, proved) = self.if_cond(c, goals)?;
                let mark = self.num_vars.len();
                self.num_vars.extend(proved);
                let mut then_goals = Vec::new();
                self.body(t, out, &mut then_goals)?;
                let mut else_goals = Vec::new();
                self.body(f, out, &mut else_goals)?;
                self.num_vars.truncate(mark);
                goals.push(if_then_else(
                    cond,
                    conjunction(then_goals),
                    conjunction(else_goals),
                ));
                Ok(true)
            }
            [c, t] => {
                let (cond, proved) = self.if_cond(c, goals)?;
                let mark = self.num_vars.len();
                self.num_vars.extend(proved);
                let mut then_goals = Vec::new();
                self.body(t, out, &mut then_goals)?;
                self.num_vars.truncate(mark);
                goals.push(if_then_else(cond, conjunction(then_goals), atom("fail")));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    /// `*-math` builtins: evaluate the arguments, then run one Prolog arithmetic function.
    fn b_math(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let func = match (h, rest.len()) {
            ("pow-math", 2) => "^",
            ("sqrt-math", 1) => "sqrt",
            ("abs-math", 1) => "abs",
            ("trunc-math", 1) => "truncate",
            ("ceil-math", 1) => "ceiling",
            ("floor-math", 1) => "floor",
            ("round-math", 1) => "round",
            ("sin-math", 1) => "sin",
            ("asin-math", 1) => "asin",
            ("cos-math", 1) => "cos",
            ("acos-math", 1) => "acos",
            ("tan-math", 1) => "tan",
            ("atan-math", 1) => "atan",
            ("log-math", 2) | ("isnan-math", 1) | ("isinf-math", 1) => h,
            _ => return Ok(false),
        };
        let mut vs = Vec::with_capacity(rest.len());
        for a in rest {
            let (v, _) = self.operand(a, goals)?;
            vs.push(self.num_operand(v, goals));
        }
        let expr = match (func, &vs[..]) {
            ("log-math", [base, x]) => Term::Compound(
                "/".into(),
                vec![
                    Term::Compound("log".into(), vec![x.clone()]),
                    Term::Compound("log".into(), vec![base.clone()]),
                ],
            ),
            ("isnan-math", [x]) | ("isinf-math", [x]) => {
                let test = if func == "isnan-math" {
                    Term::Compound("=\\=".into(), vec![x.clone(), x.clone()])
                } else {
                    let big = self.fresh();
                    let codes = "1.7976931348623157e308"
                        .chars()
                        .map(|c| Term::Integer(u32::from(c).into()))
                        .collect();
                    goals.push(Term::Compound(
                        "number_codes".into(),
                        vec![big.clone(), Term::List(codes)],
                    ));
                    Term::Compound(
                        ">".into(),
                        vec![Term::Compound("abs".into(), vec![x.clone()]), big],
                    )
                };
                goals.push(if_then_else(
                    test,
                    unify(out.clone(), atom("True")),
                    unify(out.clone(), atom("False")),
                ));
                return Ok(true);
            }
            _ => Term::Compound(func.to_string(), vs),
        };
        goals.push(Term::Compound("is".into(), vec![out.clone(), expr]));
        Ok(true)
    }

    /// One-argument builtin implemented in `prelude.pl` as `<name>_p(Arg, Out)`.
    fn b_prelude(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [a] = rest else { return Ok(false) };
        let av = self.fresh();
        self.body(a, &av, goals)?;
        let name = format!("{}_p", h.replace('-', "_").replace('!', ""));
        goals.push(Term::Compound(name, vec![av, out.clone()]));
        Ok(true)
    }

    /// Like `b_prelude`, but the argument is data and stays unevaluated.
    fn b_prelude_q(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [a] = rest else { return Ok(false) };
        let t = self.quoted(a)?;
        self.drain_deferred(goals);
        let name = format!("{}_p", h.replace('-', "_"));
        goals.push(Term::Compound(name, vec![t, out.clone()]));
        Ok(true)
    }

    /// Stream set operations: collect each nondeterministic argument, apply the atom op, enumerate.
    fn b_stream(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        if rest.is_empty() || rest.len() > 2 {
            return Ok(false);
        }
        if (h == "unique") != (rest.len() == 1) {
            return Ok(false);
        }
        let mut lists = Vec::new();
        for e in rest {
            let (tv, lv) = (self.fresh(), self.fresh());
            let mut inner = Vec::new();
            self.body(e, &tv, &mut inner)?;
            goals.push(Term::Compound(
                "findall".into(),
                vec![tv, conjunction(inner), lv.clone()],
            ));
            lists.push(lv);
        }
        let res = self.fresh();
        let name = format!("{h}_atom_p");
        lists.push(res.clone());
        goals.push(Term::Compound(name, lists));
        goals.push(Term::Compound("member".into(), vec![out.clone(), res]));
        Ok(true)
    }

    /// Two evaluated arguments passed to the prelude predicate `<name>_p/3`.
    fn b_prelude2(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [a, b] = rest else { return Ok(false) };
        let (av, bv) = (self.fresh(), self.fresh());
        self.body(a, &av, goals)?;
        self.body(b, &bv, goals)?;
        let name = format!("{}_p", h.replace('-', "_").replace('!', ""));
        goals.push(Term::Compound(name, vec![av, bv, out.clone()]));
        Ok(true)
    }

    /// `(chain e $v body)` is `(let $v e body)`.
    fn b_chain(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [value, var, body] = rest else {
            return Ok(false);
        };
        let swapped = [var.clone(), value.clone(), body.clone()];
        self.b_let("let", &swapped, out, goals)
    }

    /// True when `e` is an i64 int literal or a `$var` already proved numeric.
    fn is_known_num(&self, e: &Expr) -> bool {
        match e {
            Expr::Number(Numeric::Int(i)) => i64::try_from(i).is_ok(),
            Expr::Symbol(s) => s
                .strip_prefix('$')
                .is_some_and(|n| self.num_vars.contains(&format!("V_{n}"))),
            _ => false,
        }
    }

    /// True when `e` always evaluates to a number: a known number, or built-in
    /// `+ - * % min max` (not redefined by the user) on such operands.
    fn is_num_expr(&self, e: &Expr) -> bool {
        if self.is_known_num(e) {
            return true;
        }
        if let Expr::List(items) = e
            && let [Expr::Symbol(op), a, b] = &items[..]
            && matches!(op.as_str(), "+" | "-" | "*" | "%" | "min" | "max")
            && !self.defs.contains(op)
        {
            return self.is_num_expr(a) && self.is_num_expr(b);
        }
        false
    }

    /// Lower an operand. Returns (term, known_number). A small int literal needs no goal and no number/1 check.
    fn operand(&mut self, e: &Expr, goals: &mut Vec<Term>) -> Result<(Term, bool), String> {
        if let Expr::Number(Numeric::Int(i)) = e
            && i64::try_from(i).is_ok()
        {
            return Ok((Term::Integer(i.clone()), true));
        }
        if let Expr::Symbol(s) = e
            && let Some(name) = s.strip_prefix('$')
        {
            let vn = format!("V_{name}");
            let known = self.num_vars.contains(&vn);
            return Ok((Term::Var(vn), known));
        }
        let known = self.is_num_expr(e);
        let v = self.fresh();
        self.body(e, &v, goals)?;
        Ok((v, known))
    }

    /// Converts an operand that might hold `'$dec'(Text)` into a Prolog number when not a small int literal.
    fn num_operand(&mut self, term: Term, goals: &mut Vec<Term>) -> Term {
        if matches!(term, Term::Integer(_)) {
            return term;
        }
        let num = self.fresh();
        goals.push(Term::compound("num_val_", [term, num.clone()]));
        num
    }

    fn b_arith(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [a, b] => {
                let (av, ak) = self.operand(a, goals)?;
                let (bv, bk) = self.operand(b, goals)?;
                let op_name = if h == "%" { "rem" } else { h };
                let eval = Term::Compound(
                    "is".into(),
                    vec![
                        out.clone(),
                        Term::Compound(op_name.to_string(), vec![av.clone(), bv.clone()]),
                    ],
                );
                if ak && bk {
                    if self.in_num_copy
                        || (matches!(av, Term::Integer(_)) && matches!(bv, Term::Integer(_)))
                    {
                        goals.push(eval);
                    } else {
                        let an = self.num_operand(av.clone(), goals);
                        let bn = if bv == av {
                            an.clone()
                        } else {
                            self.num_operand(bv, goals)
                        };
                        goals.push(Term::Compound(
                            "is".into(),
                            vec![
                                out.clone(),
                                Term::Compound(op_name.to_string(), vec![an, bn]),
                            ],
                        ));
                    }
                    return Ok(true);
                }
                // Non-numeric operands (e.g. unbound variables) leave the expression unreduced.
                let mut checks = Vec::new();
                if !ak {
                    checks.push(Term::Compound("number".into(), vec![av.clone()]));
                }
                if !bk && !(!ak && av == bv) {
                    checks.push(Term::Compound("number".into(), vec![bv.clone()]));
                }
                let guarded: Vec<String> = [&av, &bv]
                    .iter()
                    .filter_map(|t| match t {
                        Term::Var(n) if n.starts_with("V_") && !self.num_vars.contains(n) => {
                            Some(n.clone())
                        }
                        _ => None,
                    })
                    .collect();
                let both_numbers = conjunction(checks);
                let fallback = Term::Compound(
                    "dec_arith_".into(),
                    vec![
                        Term::Atom(op_name.to_string()),
                        Term::Atom(h.to_string()),
                        av,
                        bv,
                        out.clone(),
                    ],
                );
                if let Term::Var(on) = out
                    && !guarded.is_empty()
                {
                    self.temp_src.push((on.clone(), guarded));
                }
                goals.push(if_then_else(both_numbers, eval, fallback));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_test(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [a, b] => {
                let (tv, lv, av, bv) = (self.fresh(), self.fresh(), self.fresh(), self.fresh());
                let mut inner = Vec::new();
                self.body(a, &tv, &mut inner)?;
                // A nondeterministic left side is compared as the list of all its results.
                goals.push(Term::Compound(
                    "findall".into(),
                    vec![tv, conjunction(inner), lv.clone()],
                ));
                goals.push(if_then_else(
                    unify(lv.clone(), Term::List(vec![av.clone()])),
                    atom("true"),
                    if_then_else(
                        Term::Compound(
                            "list_to_set".into(),
                            vec![lv.clone(), Term::List(vec![av.clone()])],
                        ),
                        atom("true"),
                        unify(av.clone(), lv),
                    ),
                ));
                self.body(b, &bv, goals)?;
                goals.push(if_then_else(
                    Term::Compound("metta_eq_".into(), vec![av, bv]),
                    unify(out.clone(), atom("true")),
                    unify(out.clone(), atom("false")),
                ));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_cmp(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [a, b] => {
                let (av, _) = self.operand(a, goals)?;
                let (bv, _) = self.operand(b, goals)?;
                if h == "==" {
                    goals.push(if_then_else(
                        Term::Compound("metta_eq_".into(), vec![av, bv]),
                        unify(out.clone(), atom("True")),
                        unify(out.clone(), atom("False")),
                    ));
                    return Ok(true);
                }
                let op = match h {
                    "<=" => "=<",
                    other => other,
                };
                let mut cond_goals = Vec::new();
                let an = self.num_operand(av, &mut cond_goals);
                let bn = self.num_operand(bv, &mut cond_goals);
                cond_goals.push(Term::Compound(op.into(), vec![an, bn]));
                goals.push(if_then_else(
                    conjunction(cond_goals),
                    unify(out.clone(), atom("True")),
                    unify(out.clone(), atom("False")),
                ));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_is_var(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [a] => {
                let av = self.fresh();
                self.body(a, &av, goals)?;
                goals.push(if_then_else(
                    Term::Compound("var".into(), vec![av]),
                    unify(out.clone(), atom("True")),
                    unify(out.clone(), atom("False")),
                ));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_and_or(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [a, b] => {
                let (av, bv) = (self.fresh(), self.fresh());
                self.body(a, &av, goals)?;
                goals.push(Term::Compound("bool_enum_".into(), vec![av.clone()]));
                self.body(b, &bv, goals)?;
                goals.push(Term::Compound("bool_enum_".into(), vec![bv.clone()]));
                let joiner = if h == "and" { "," } else { ";" };
                goals.push(if_then_else(
                    Term::Compound(joiner.into(), vec![truthy(&av), truthy(&bv)]),
                    unify(out.clone(), atom("True")),
                    unify(out.clone(), atom("False")),
                ));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_not(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [a] => {
                let av = self.fresh();
                self.body(a, &av, goals)?;
                goals.push(if_then_else(
                    truthy(&av),
                    unify(out.clone(), atom("False")),
                    unify(out.clone(), atom("True")),
                ));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_let(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [pat, val, body] => {
                let vv = self.fresh();
                self.body(val, &vv, goals)?;
                let p = self.pattern(pat)?;
                goals.append(&mut self.deferred_nums);
                goals.push(pattern_unify(pat, vv, p));
                goals.append(&mut self.deferred);
                self.body(body, out, goals)?;
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_let_star(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [Expr::List(bindings), body] => {
                for b in bindings.iter() {
                    let Expr::List(pair) = b else {
                        return Err(format!("let* binding must be a pair: {}", super::show(b)));
                    };
                    let [pat, val] = &pair[..] else {
                        return Err(format!("let* binding must be a pair: {}", super::show(b)));
                    };
                    let vv = self.fresh();
                    self.body(val, &vv, goals)?;
                    let p = self.pattern(pat)?;
                    goals.append(&mut self.deferred_nums);
                    goals.push(pattern_unify(pat, vv, p));
                    goals.append(&mut self.deferred);
                }
                self.body(body, out, goals)?;
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_case(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [scrut, Expr::List(arms)] => {
                let (sv, tv, all, cands) = (self.fresh(), self.fresh(), self.fresh(), self.fresh());
                let mut inner = Vec::new();
                self.body(scrut, &tv, &mut inner)?;
                let call = self.lift(conjunction(inner));
                goals.push(Term::Compound(
                    "findall".into(),
                    vec![tv, call, all.clone()],
                ));
                goals.push(if_then_else(
                    Term::Compound("==".into(), vec![all.clone(), Term::List(vec![])]),
                    unify(cands.clone(), Term::List(vec![atom("Empty")])),
                    unify(cands.clone(), all),
                ));
                goals.push(Term::Compound("member".into(), vec![sv.clone(), cands]));
                let mut acc = atom("fail");
                for arm in arms.iter().rev() {
                    let Expr::List(pair) = arm else {
                        return Err(format!("case arm must be a pair: {}", super::show(arm)));
                    };
                    let [pat, res] = &pair[..] else {
                        return Err(format!("case arm must be a pair: {}", super::show(arm)));
                    };
                    let p = self.quoted(pat)?;
                    let mut cond_goals = Vec::new();
                    self.drain_deferred(&mut cond_goals);
                    cond_goals.push(pattern_unify(pat, sv.clone(), p));
                    let mut arm_goals = Vec::new();
                    self.body(res, out, &mut arm_goals)?;
                    acc = if_then_else(conjunction(cond_goals), conjunction(arm_goals), acc);
                }
                goals.push(acc);
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_superpose(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [Expr::List(alts)] => {
                let mut acc: Option<Term> = None;
                for alt in alts.iter().rev() {
                    let mut alt_goals = Vec::new();
                    self.body(alt, out, &mut alt_goals)?;
                    let g = conjunction(alt_goals);
                    acc = Some(match acc {
                        None => g,
                        Some(rest_goal) => Term::Compound(";".into(), vec![g, rest_goal]),
                    });
                }
                goals.push(acc.unwrap_or_else(|| atom("fail")));
                Ok(true)
            }
            [e] => {
                let lv = self.fresh();
                self.body(e, &lv, goals)?;
                goals.push(Term::Compound("member".into(), vec![out.clone(), lv]));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    /// `(hyperpose (a b ..))`: like `superpose`, but branches run in rotation under growing
    /// inference budgets, so a cheap branch answers even when an earlier one is very expensive.
    fn b_hyperpose(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [Expr::List(alts)] if !alts.is_empty() => {
                let mut branches = Vec::new();
                for alt in alts.iter() {
                    let tv = self.fresh();
                    let mut alt_goals = Vec::new();
                    self.body(alt, &tv, &mut alt_goals)?;
                    let call = self.lift(conjunction(alt_goals));
                    branches.push(Term::Compound("p".into(), vec![tv, call]));
                }
                goals.push(Term::Compound(
                    "hyperpose_".into(),
                    vec![Term::List(branches), out.clone()],
                ));
                Ok(true)
            }
            _ => self.b_superpose(h, rest, out, goals),
        }
    }

    fn b_collapse(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [e] => {
                let tv = self.fresh();
                let mut inner = Vec::new();
                if !self.try_collapse_join(e, &tv, &mut inner)? {
                    self.body_for_aggregation(e, &tv, &mut inner)?;
                }
                let call = self.lift(conjunction(inner));
                goals.push(Term::Compound(
                    "findall".into(),
                    vec![tv, call, out.clone()],
                ));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn try_collapse_join(
        &mut self,
        e: &Expr,
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        fn flat_pattern(e: &Expr) -> bool {
            matches!(e, Expr::List(items)
                if matches!(items.first(), Some(Expr::Symbol(head)) if head != ",")
                    && items.iter().all(|item|
                        matches!(item, Expr::Symbol(_) | Expr::Number(Numeric::Int(_)))))
        }

        let Expr::List(outer) = e else {
            return Ok(false);
        };
        let [
            Expr::Symbol(outer_op),
            Expr::Symbol(s),
            p,
            Expr::List(inner),
        ] = outer.as_ref()
        else {
            return Ok(false);
        };
        let [Expr::Symbol(inner_op), Expr::Symbol(t), q, template] = inner.as_ref() else {
            return Ok(false);
        };
        if outer_op != "match"
            || inner_op != "match"
            || !s.starts_with('&')
            || !t.starts_with('&')
            || !flat_pattern(p)
            || !flat_pattern(q)
            || !is_simple_template_atom(template)
        {
            return Ok(false);
        }

        let p = self.literal_data(p)?;
        self.drain_deferred(goals);
        let q = self.literal_data(q)?;
        self.drain_deferred(goals);
        goals.push(Term::compound("space_join_", [atom(s), p, atom(t), q]));
        self.body(template, out, goals)?;
        Ok(true)
    }

    /// `(= a b)` as an expression: unify the evaluated sides, answer `True` or `False`.
    fn b_eq(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [a, b] = rest else {
            return Ok(false);
        };
        let (av, bv) = (self.fresh(), self.fresh());
        self.body(a, &av, goals)?;
        self.body(b, &bv, goals)?;
        goals.push(if_then_else(
            Term::Compound("metta_unify_".into(), vec![av, bv]),
            unify(out.clone(), atom("True")),
            unify(out.clone(), atom("False")),
        ));
        Ok(true)
    }

    /// `(#+ a b)`: relational addition through library(clpz).
    fn b_clp(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [a, b] = rest else {
            return Ok(false);
        };
        let (av, bv) = (self.fresh(), self.fresh());
        self.body(a, &av, goals)?;
        self.body(b, &bv, goals)?;
        goals.push(Term::Compound(
            "#=".into(),
            vec![out.clone(), Term::Compound("+".into(), vec![av, bv])],
        ));
        Ok(true)
    }

    /// `(translatePredicate (is X E))` / `(translatePredicate (+ A B C))` or generic callable goals.
    fn b_translate_predicate(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [goal_expr @ Expr::List(items)] = rest else {
            return Ok(false);
        };
        let Some(Expr::Symbol(op)) = items.first() else {
            return Ok(false);
        };
        if op.starts_with('$') {
            return Ok(false);
        }
        let is_arith = matches!(
            (op.as_str(), items.len() - 1),
            ("is", 2) | ("+" | "-" | "*", 3)
        );
        if is_arith {
            let mut vals = Vec::new();
            for a in &items[1..] {
                let t = self.fresh();
                self.body(a, &t, goals)?;
                vals.push(t);
            }
            let bin =
                |o: &str, a: &Term, b: &Term| Term::Compound(o.into(), vec![a.clone(), b.clone()]);
            let goal = match (op.as_str(), vals.as_slice()) {
                ("is", [x, e]) => unify(x.clone(), e.clone()),
                ("+" | "-" | "*", [a, b, c]) => {
                    let an = self.num_operand(a.clone(), goals);
                    let bn = self.num_operand(b.clone(), goals);
                    Term::Compound("is".into(), vec![c.clone(), bin(op, &an, &bn)])
                }
                _ => unreachable!("guarded by is_arith"),
            };
            goals.push(goal);
            goals.push(unify(out.clone(), Term::List(Vec::new())));
            return Ok(true);
        }
        let quoted_goal = self.quoted(goal_expr)?;
        self.drain_deferred(goals);
        goals.push(Term::Compound(
            "translate_predicate_p".into(),
            vec![quoted_goal, out.clone()],
        ));
        Ok(true)
    }

    /// `(import_prolog_function NAME)` / `(add-translator-rule! NAME)`: validates `NAME` and returns `True`.
    fn b_register_name_builtin(
        &mut self,
        pred_name: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
        eval_arg: bool,
    ) -> Result<bool, String> {
        let [arg] = rest else {
            return Ok(false);
        };
        let name_term = if eval_arg {
            self.operand(arg, goals)?.0
        } else {
            let quoted = self.quoted(arg)?;
            self.drain_deferred(goals);
            quoted
        };
        goals.push(Term::Compound(
            pred_name.to_string(),
            vec![name_term, out.clone()],
        ));
        Ok(true)
    }

    fn try_expand_translator(&self, head: &str, rest: &[Expr]) -> Result<Option<Expr>, String> {
        let Some(rules) = self.translator_rules else {
            return Ok(None);
        };
        if !rules.contains(head) {
            return Ok(None);
        }
        let Some(eqs) = self.translator_eqs else {
            return Ok(None);
        };
        for eq in eqs {
            let Expr::List(parts) = eq else { continue };
            let [Expr::Symbol(eq_sym), Expr::List(head_pats), body] = &parts[..] else {
                continue;
            };
            if eq_sym != "=" {
                continue;
            }
            let Some((Expr::Symbol(pat_head), pats)) = head_pats.split_first() else {
                continue;
            };
            if pat_head != head || pats.len() != rest.len() {
                continue;
            }
            let mut bindings = HashMap::new();
            if pats
                .iter()
                .zip(rest.iter())
                .all(|(pat, arg)| match_translator_expr(pat, arg, &mut bindings))
            {
                if self.expand_depth >= MAX_TRANSLATOR_EXPAND_DEPTH {
                    return Err(format!(
                        "translator rule '{head}' exceeded maximum expansion depth ({MAX_TRANSLATOR_EXPAND_DEPTH})"
                    ));
                }
                let template = match body {
                    Expr::List(qparts) => match &qparts[..] {
                        [Expr::Symbol(q), inner] if q == "quote" => inner,
                        _ => body,
                    },
                    _ => body,
                };
                return Ok(Some(subst_translator_expr(template, &bindings)));
            }
        }
        Ok(None)
    }

    /// `(Predicate goal)` preserves its goal argument unevaluated while keeping `$var` bindings.
    fn b_predicate(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [arg] = rest else {
            return Ok(false);
        };
        let inner = self.literal_data(arg)?;
        self.drain_deferred(goals);
        goals.push(unify(
            out.clone(),
            Term::List(vec![atom("Predicate"), inner]),
        ));
        Ok(true)
    }

    /// Lowers `(callPredicate pred)` / `(succeedsPredicate pred)` to the prelude Prolog bridge.
    fn b_predicate_bridge(
        &mut self,
        pred_name: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [arg] = rest else {
            return Ok(false);
        };
        let gv = match arg {
            Expr::Symbol(s) if !s.starts_with('$') => atom(s),
            _ => {
                let gv = self.fresh();
                let eval_arg = match arg {
                    Expr::List(items) => matches!(
                        items.first(),
                        Some(Expr::Symbol(h))
                            if matches!(
                                h.as_str(),
                                "Predicate"
                                    | "quote"
                                    | "if"
                                    | "let"
                                    | "let*"
                                    | "case"
                                    | "progn"
                                    | "prog1"
                                    | "superpose"
                                    | "hyperpose"
                                    | "once"
                                    | "collapse"
                                    | "eval"
                                    | "call"
                                    | "reduce"
                                    | "chain"
                            ) || self.defs.contains(h)
                    ),
                    _ => true,
                };
                if eval_arg {
                    self.body(arg, &gv, goals)?;
                } else {
                    let q = self.quoted(arg)?;
                    self.drain_deferred(goals);
                    goals.push(unify(gv.clone(), q));
                }
                gv
            }
        };
        goals.push(Term::Compound(pred_name.to_string(), vec![gv, out.clone()]));
        Ok(true)
    }

    /// `(py-eval code)`: evaluates a Python expression string on the host Python interpreter.
    fn b_py_eval(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [code] = rest else {
            goals.push(throw_host_error(format!(
                "py-eval: expected 1 arg (a string of Python code), got {}",
                rest.len()
            )));
            return Ok(true);
        };
        let (cv, _) = self.operand(code, goals)?;
        goals.push(Term::Compound("py_eval_p".into(), vec![cv, out.clone()]));
        Ok(true)
    }

    /// `(py-call expr)`: resolves/calls Python objects or leading-dot methods on the host.
    fn b_py_call(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [arg] = rest else {
            goals.push(throw_host_error(format!(
                "py-call: expected 1 arg (a Python expression), got {}",
                rest.len()
            )));
            return Ok(true);
        };
        match arg {
            Expr::List(items) if items.is_empty() => {
                goals.push(Term::Compound(
                    "$py_host_call".into(),
                    vec![
                        atom("&self"),
                        atom(PY_EMPTY_TUPLE),
                        Term::List(Vec::new()),
                        out.clone(),
                    ],
                ));
                Ok(true)
            }
            Expr::List(items) => match &items[0] {
                Expr::Symbol(head) if head == "py-call" => {
                    if items.len() < 2 {
                        goals.push(throw_host_error(
                            "py-call: nested py-call needs an argument",
                        ));
                        Ok(true)
                    } else if items.len() == 2 {
                        self.b_py_call("py-call", &items[1..2], out, goals)
                    } else {
                        let inner = Expr::List(items[1..].to_vec().into());
                        self.b_py_call("py-call", &[inner], out, goals)
                    }
                }
                Expr::Symbol(head) if head == "py-eval" => {
                    if items.len() < 2 {
                        goals.push(throw_host_error(
                            "py-call: nested py-eval needs an argument",
                        ));
                        Ok(true)
                    } else {
                        self.b_py_eval("py-eval", &items[1..2], out, goals)
                    }
                }
                _ => {
                    let func_term = match &items[0] {
                        Expr::Symbol(s) if !s.starts_with('$') => atom(s),
                        Expr::Str(s) => Term::Compound(STR.into(), vec![atom(s)]),
                        other => self.operand(other, goals)?.0,
                    };
                    let mut arg_terms = Vec::with_capacity(items.len() - 1);
                    for a in &items[1..] {
                        let (av, _) = self.operand(a, goals)?;
                        arg_terms.push(av);
                    }
                    goals.push(Term::Compound(
                        "$py_host_call".into(),
                        vec![atom("&self"), func_term, Term::List(arg_terms), out.clone()],
                    ));
                    Ok(true)
                }
            },
            Expr::Symbol(s) if !s.starts_with('$') => {
                goals.push(Term::Compound(
                    "$py_host_call".into(),
                    vec![
                        atom("&self"),
                        Term::Compound(PY_RESOLVE.into(), vec![atom(s)]),
                        Term::List(Vec::new()),
                        out.clone(),
                    ],
                ));
                Ok(true)
            }
            other => {
                let (val, _) = self.operand(other, goals)?;
                goals.push(Term::Compound(
                    "$py_host_call".into(),
                    vec![
                        atom("&self"),
                        Term::Compound(PY_VAL.into(), vec![val]),
                        Term::List(Vec::new()),
                        out.clone(),
                    ],
                ));
                Ok(true)
            }
        }
    }

    /// `(progn a b ..)` returns the last result, `(prog1 a b ..)` the first; all run in order.
    fn b_progn(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        if rest.is_empty() {
            return Ok(false);
        }
        let keep = if h == "prog1" { 0 } else { rest.len() - 1 };
        for (i, e) in rest.iter().enumerate() {
            if i == keep {
                self.body(e, out, goals)?;
            } else {
                let tmp = self.fresh();
                self.body(e, &tmp, goals)?;
            }
        }
        Ok(true)
    }

    fn b_once(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [e] => {
                let mut inner = Vec::new();
                self.body_for_aggregation(e, out, &mut inner)?;
                goals.push(Term::Compound("once".into(), vec![conjunction(inner)]));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    /// `(foldall f gen init)` and `(forall gen pred)`: collect every result of `gen`, then fold or test.
    fn b_foldall(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let (generator, other, init) = match (h, rest) {
            ("foldall", [f, generator, init]) => (generator, f, Some(init)),
            ("forall", [generator, p]) => (generator, p, None),
            _ => return Ok(false),
        };
        let (tv, all, fv) = (self.fresh(), self.fresh(), self.fresh());
        let mut inner = Vec::new();
        self.body(generator, &tv, &mut inner)?;
        goals.push(Term::Compound(
            "findall".into(),
            vec![tv, conjunction(inner), all.clone()],
        ));
        self.body(other, &fv, goals)?;
        if let Some(init) = init {
            let iv = self.fresh();
            self.body(init, &iv, goals)?;
            goals.push(Term::Compound(
                "foldall_".into(),
                vec![fv, all, iv, out.clone()],
            ));
        } else {
            goals.push(Term::Compound("forall_".into(), vec![fv, all, out.clone()]));
        }
        Ok(true)
    }

    /// `(cut)` prunes the choice points of the enclosing clause and returns `()`.
    fn b_cut(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        if !rest.is_empty() {
            return Ok(false);
        }
        goals.push(Term::Atom("!".into()));
        goals.push(unify(out.clone(), Term::List(Vec::new())));
        Ok(true)
    }

    /// `(|-> (params) body)` is data: the body keeps its calls until the lambda is applied.
    fn b_lambda(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [params, body] = rest else {
            return Ok(false);
        };
        let was = std::mem::replace(&mut self.quoting, true);
        let lowered = self
            .pattern(params)
            .and_then(|p| self.pattern(body).map(|b| (p, b)));
        self.quoting = was;
        let (p, b) = lowered?;
        goals.push(unify(
            out.clone(),
            Term::List(vec![Term::Atom(h.to_string()), p, b]),
        ));
        Ok(true)
    }

    fn b_quote(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [x] => {
                let p = self.literal_data(x)?;
                goals.push(unify(out.clone(), p));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    /// Lowers `e` as quoted data: calls inside it stay data.
    fn quoted(&mut self, e: &Expr) -> Result<Term, String> {
        let was = std::mem::replace(&mut self.quoting, true);
        let p = self.pattern(e);
        self.quoting = was;
        p
    }

    fn literal_data(&mut self, e: &Expr) -> Result<Term, String> {
        let was = std::mem::replace(&mut self.literal_cons, true);
        let result = self.quoted(e);
        self.literal_cons = was;
        result
    }

    /// Lowers a top-level fact to a data term.
    ///
    /// # Errors
    /// Returns a message when the fact cannot be lowered.
    pub fn fact(&mut self, e: &Expr) -> Result<Term, String> {
        self.literal_data(e)
    }

    /// Goals that bind the numbers of the last `fact` (floats cannot be written as terms).
    pub fn take_deferred(&mut self) -> Vec<Term> {
        let mut out = Vec::new();
        self.drain_deferred(&mut out);
        out
    }

    fn drain_deferred(&mut self, goals: &mut Vec<Term>) {
        goals.append(&mut self.deferred_nums);
        goals.append(&mut self.deferred);
    }

    /// Lowers direct `(match space (, pat...) tmpl)` children of `collapse`/`once` cleanly,
    /// streaming pure multi-matches while falling back to standard lowering elsewhere.
    fn body_for_aggregation(
        &mut self,
        e: &Expr,
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<(), String> {
        if let Expr::List(items) = e
            && let Some((Expr::Symbol(h), rest)) = items.split_first()
            && h == "match"
            && self.b_match_mode(rest, out, goals, true)?
        {
            return Ok(());
        }
        self.body(e, out, goals)
    }

    fn is_simple_data_template(&self, tmpl: &Expr) -> bool {
        match tmpl {
            Expr::Symbol(_) | Expr::Number(_) | Expr::Str(_) => true,
            Expr::List(items) => match items.split_first() {
                None => true,
                Some((Expr::Symbol(h), args)) => {
                    !h.starts_with('$')
                        && !self.defs.contains(h)
                        && !self.imported.is_some_and(|set| set.contains(h))
                        && !self.translator_rules.is_some_and(|set| set.contains(h))
                        && !BUILTINS.iter().any(|(n, _)| *n == h.as_str())
                        && args.iter().all(is_simple_template_atom)
                }
                Some(_) => false,
            },
        }
    }

    /// `(match space pattern template)`: every stored atom unifying with `pattern`.
    fn b_match(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        self.b_match_mode(rest, out, goals, false)
    }

    fn b_match_mode(
        &mut self,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
        stream_multi: bool,
    ) -> Result<bool, String> {
        let [space, pat, tmpl] = rest else {
            return Ok(false);
        };
        let sv = self.fresh();
        self.body(space, &sv, goals)?;
        if let Expr::List(items) = pat
            && let Some(Expr::Symbol(head)) = items.first()
            && head == ","
        {
            let mut patterns = Vec::with_capacity(items.len() - 1);
            for part in &items[1..] {
                patterns.push(self.literal_data(part)?);
                self.drain_deferred(goals);
            }
            let pred = if stream_multi && self.is_simple_data_template(tmpl) {
                "space_match_each_"
            } else {
                "space_match_all_"
            };
            goals.push(Term::compound(pred, [sv, Term::List(patterns)]));
        } else {
            let pattern = self.literal_data(pat)?;
            self.drain_deferred(goals);
            goals.push(Term::compound("space_match_", [sv, pattern]));
        }
        self.body(tmpl, out, goals)?;
        Ok(true)
    }

    /// `(add-atom space atom)` and `(remove-atom space atom)`: the atom is data.
    fn b_space_pat(
        &mut self,
        h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [space, atom_e] = rest else {
            return Ok(false);
        };
        let sv = self.fresh();
        self.body(space, &sv, goals)?;
        let a = self.literal_data(atom_e)?;
        self.drain_deferred(goals);
        let name = format!("space_{}_", h.trim_end_matches("-atom"));
        goals.push(Term::Compound(name, vec![sv, a, out.clone()]));
        Ok(true)
    }

    /// `(get-atoms space)`: each stored atom.
    fn b_space_atoms(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [space] = rest else { return Ok(false) };
        let sv = self.fresh();
        self.body(space, &sv, goals)?;
        goals.push(Term::Compound("space_atoms_".into(), vec![sv, out.clone()]));
        Ok(true)
    }

    /// `(new-space)`: a fresh space name.
    fn b_new_space(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        if !rest.is_empty() {
            return Ok(false);
        }
        goals.push(Term::Compound("new_space_".into(), vec![out.clone()]));
        Ok(true)
    }

    /// `(bind! name value)`: the name is not evaluated.
    fn b_bind(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [name, value] = rest else {
            return Ok(false);
        };
        let n = self.quoted(name)?;
        let v = self.fresh();
        self.body(value, &v, goals)?;
        goals.push(Term::Compound("bind_".into(), vec![n, v, out.clone()]));
        Ok(true)
    }

    fn b_append(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [a, b] => {
                let (av, bv) = (self.fresh(), self.fresh());
                self.body(a, &av, goals)?;
                self.body(b, &bv, goals)?;
                goals.push(Term::Compound("append".into(), vec![av, bv, out.clone()]));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    fn b_empty(
        &mut self,
        _h: &str,
        rest: &[Expr],
        _out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        match rest {
            [] => {
                goals.push(atom("fail"));
                Ok(true)
            }
            _ => Ok(false),
        }
    }

    /// `(import! &self (library NAME))` / `(import! &self "path.metta")`: file loading happens
    /// in `Wam::load`; literal MeTTa imports evaluate to `True`.
    fn b_import(
        &mut self,
        _h: &str,
        rest: &[Expr],
        out: &Term,
        goals: &mut Vec<Term>,
    ) -> Result<bool, String> {
        let [space, target] = rest else {
            return Ok(false);
        };
        if !matches!(space, Expr::Symbol(s) if s == "&self") {
            return Ok(false);
        }
        if let Some(MettaImportTarget::Python(path)) = parse_metta_import_target(target) {
            let base = self.source_dir.unwrap_or_else(|| std::path::Path::new("."));
            let base = base.to_string_lossy().into_owned();
            goals.push(Term::Compound(
                "$py_host_call".into(),
                vec![
                    atom("&self"),
                    Term::Compound("$py_import".into(), vec![atom(&path), atom(&base)]),
                    Term::List(Vec::new()),
                    out.clone(),
                ],
            ));
            return Ok(true);
        }
        if parse_metta_import_target(target).is_some() {
            goals.push(unify(out.clone(), atom("True")));
            return Ok(true);
        }
        Ok(false)
    }
}

fn unify(a: Term, b: Term) -> Term {
    Term::Compound("=".into(), vec![a, b])
}

fn atom(s: &str) -> Term {
    Term::Atom(s.into())
}

/// `( X == 'True' ; X == true )` — MeTTa booleans may be written either way.
fn truthy(x: &Term) -> Term {
    Term::Compound(
        ";".into(),
        vec![
            Term::Compound("==".into(), vec![x.clone(), atom("True")]),
            Term::Compound("==".into(), vec![x.clone(), atom("true")]),
        ],
    )
}

/// Name of the numeric fast copy of function `name`.
pub(super) fn num_name(name: &str) -> String {
    format!("{name}$num")
}

/// `( Cond -> Then ; Else )`
fn if_then_else(cond: Term, then: Term, els: Term) -> Term {
    Term::Compound(
        ";".into(),
        vec![Term::Compound("->".into(), vec![cond, then]), els],
    )
}

static AUX_COUNTER: AtomicUsize = AtomicUsize::new(0);

fn collect_vars(t: &Term, out: &mut Vec<String>) {
    match t {
        Term::Var(v) => {
            if !out.contains(v) {
                out.push(v.clone());
            }
        }
        Term::List(xs) | Term::Compound(_, xs) => xs.iter().for_each(|x| collect_vars(x, out)),
        _ => {}
    }
}

pub(super) fn conjunction(mut goals: Vec<Term>) -> Term {
    let mut acc = goals.pop().unwrap_or_else(|| Term::Atom("true".into()));
    while let Some(g) = goals.pop() {
        acc = Term::Compound(",".into(), vec![g, acc]);
    }
    acc
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parser::{TopForm, parse_forms};

    #[test]
    fn lowers_identity_rule() {
        let forms = parse_forms("(= (id $x) $x)").unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs = HashMap::new();
        let mut lowerer = Lowerer::new(&defs);
        let (name, clause) = lowerer.rule(def).unwrap();
        assert_eq!(name, "id");
        let expected = Term::compound(
            ":-",
            [
                Term::compound("id", [Term::Var("V_x".into()), Term::Var("Out".into())]),
                Term::compound("=", [Term::Var("Out".into()), Term::Var("V_x".into())]),
            ],
        );
        assert_eq!(clause, expected);
    }

    #[test]
    fn lowers_call_rule() {
        let forms = parse_forms("(= (g $x) (h $x))").unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs = HashMap::from([("h".to_string(), vec![1usize])]);
        let mut lowerer = Lowerer::new(&defs);
        let (name, clause) = lowerer.rule(def).unwrap();
        assert_eq!(name, "g");
        let expected = Term::compound(
            ":-",
            [
                Term::compound("g", [Term::Var("V_x".into()), Term::Var("Out".into())]),
                Term::compound("h", [Term::Var("V_x".into()), Term::Var("Out".into())]),
            ],
        );
        assert_eq!(clause, expected);
    }

    #[test]
    fn lowers_if_to_if_then_else() {
        let forms = parse_forms("(= (p $x) (if (< $x 2) $x 0))").unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs = HashMap::new();
        let (_, clause) = Lowerer::new(&defs).rule(def).unwrap();
        let text = format!("{clause:?}");
        assert!(text.contains("\"->\""), "{text}");
        assert!(text.contains("\"<\""), "{text}");
    }

    #[test]
    fn lowers_addition_to_is() {
        let forms = parse_forms("(= (p $x) (+ $x 1))").unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs = HashMap::new();
        let (_, clause) = Lowerer::new(&defs).rule(def).unwrap();
        assert!(format!("{clause:?}").contains("\"is\""));
    }

    #[test]
    fn comparison_on_temp_proves_source_numeric() {
        let src = "(= (f $n $t) (if (> (* $t $t) $n) $n (+ $t 1)))";
        let forms = parse_forms(src).unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs = HashMap::new();
        let (_, clause) = Lowerer::new(&defs).rule(def).unwrap();
        let text = format!("{clause:?}");
        // one number check (for `* t t`), none for `+ t 1`
        assert_eq!(text.matches("\"number\"").count(), 1, "{text}");
    }

    #[test]
    fn fuses_zero_rem_test() {
        let src = "(= (f $n $t) (if (> (* $t $t) $n) $n (if (== 0 (% $n $t)) $t (f $n (+ $t 1)))))";
        let forms = parse_forms(src).unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs: HashMap<String, Vec<usize>> = HashMap::from([("f".to_string(), vec![2])]);
        let (_, clause) = Lowerer::new(&defs).rule(def).unwrap();
        let text = format!("{clause:?}");
        assert!(text.contains("\"=:=\""), "{text}");
        assert_eq!(text.matches("\"number\"").count(), 1, "{text}");
    }

    #[test]
    fn keeps_zero_rem_test_when_operand_unknown() {
        let src = "(= (g $n $t) (if (== 0 (% $n $t)) 1 2))";
        let forms = parse_forms(src).unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs = HashMap::new();
        let (_, clause) = Lowerer::new(&defs).rule(def).unwrap();
        let text = format!("{clause:?}");
        assert!(!text.contains("\"=:=\""), "{text}");
    }

    const FD: &str =
        "(= (fd $n $t) (if (> (* $t $t) $n) $n (if (== 0 (% $n $t)) $t (fd $n (+ $t 1)))))";

    fn first_def(src: &str) -> Expr {
        let forms = parse_forms(src).unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        def.clone()
    }

    #[test]
    fn num_copy_has_no_guards_and_recurses_to_itself() {
        let defs = HashMap::from([("fd".to_string(), vec![2usize])]);
        let (name, clause) = Lowerer::new(&defs)
            .rule_num(&first_def(FD))
            .unwrap()
            .unwrap();
        assert_eq!(name, "fd$num");
        let text = format!("{clause:?}");
        assert!(!text.contains("\"number\""), "{text}");
        assert_eq!(text.matches("\"fd$num\"").count(), 2, "{text}");
    }

    #[test]
    fn guarded_rule_calls_num_copy_after_proof() {
        let defs = HashMap::from([("fd".to_string(), vec![2usize])]);
        let (name, clause) = Lowerer::new(&defs).rule(&first_def(FD)).unwrap();
        assert_eq!(name, "fd");
        let text = format!("{clause:?}");
        assert!(text.contains("\"number\""), "{text}");
        assert!(text.contains("\"fd$num\""), "{text}");
    }

    #[test]
    fn num_copy_none_for_arity_zero() {
        let defs = HashMap::from([("k".to_string(), vec![0usize])]);
        assert!(
            Lowerer::new(&defs)
                .rule_num(&first_def("(= (k) 1)"))
                .unwrap()
                .is_none()
        );
    }

    #[test]
    fn self_call_with_unknown_arg_stays_on_f() {
        let defs = HashMap::from([
            ("g".to_string(), vec![2usize]),
            ("h".to_string(), vec![1usize]),
        ]);
        let (_, clause) = Lowerer::new(&defs)
            .rule_num(&first_def("(= (g $x $y) (g $y (h $x)))"))
            .unwrap()
            .unwrap();
        let text = format!("{clause:?}");
        assert_eq!(text.matches("\"g$num\"").count(), 1, "{text}");
        assert!(text.contains("\"g\""), "{text}");
    }

    #[test]
    fn call_and_succeeds_predicate_parity_with_bindings_and_all_solutions() {
        let cases = [
            (
                "!(callPredicate (Predicate (member $x (1 2 3))))",
                "[True, True, True]",
            ),
            ("!(callPredicate (member $x (1 2 3)))", "[True, True, True]"),
            (
                "!(callPredicate (quote (member $x (1 2 3))))",
                "[True, True, True]",
            ),
            (
                "!(collapse (let $_ (callPredicate (Predicate (member $x (1 2 3)))) $x))",
                "[(1 2 3)]",
            ),
            (
                "!(collapse (let $_ (callPredicate (member $x (1 2 3))) $x))",
                "[(1 2 3)]",
            ),
            ("!(callPredicate true)", "[True]"),
            ("!(callPredicate fail)", "[]"),
            (
                "!(collapse (let $_ (callPredicate (Predicate (quote (append $a $b (1 2))))) ($a $b)))",
                "[((() (1 2)) ((1) (2)) ((1 2) ()))]",
            ),
            (
                "!(collapse (let $_ (callPredicate (Predicate (, (member $x (1 2 3)) (is $y (* $x 10)) (> $y 15)))) ($x $y)))",
                "[((2 20) (3 30))]",
            ),
            (
                "!(collapse (let $_ (callPredicate (Predicate (-> (member $x (1 2)) (is $y (* $x 10))))) ($x $y)))",
                "[((1 10))]",
            ),
            (
                "!(let $_ (callPredicate (Predicate (is $z (+ 1.5 2)))) $z)",
                "[3.5]",
            ),
            (
                "!(let $_ (callPredicate (Predicate (findall $x (member $x (a b c)) $xs))) $xs)",
                "[(a b c)]",
            ),
            (
                "!(let $p (Predicate (member $x (10 20))) (collapse (let $_ (callPredicate $p) $x)))",
                "[(10 20)]",
            ),
            (
                "!(succeedsPredicate (Predicate (member 2 (1 2 3))))",
                "[True]",
            ),
            ("!(succeedsPredicate (member 2 (1 2 3)))", "[True]"),
            ("!(succeedsPredicate (member 9 (1 2 3)))", "[False]"),
            (
                "!(succeedsPredicate (Predicate (member 9 (1 2 3))))",
                "[False]",
            ),
            ("!(succeedsPredicate true)", "[True]"),
            ("!(succeedsPredicate fail)", "[False]"),
            (
                "!(collapse (succeedsPredicate (Predicate (member $x (1 2 3)))))",
                "[(True)]",
            ),
            (
                "!(if (succeedsPredicate (Predicate (member $x (a b)))) $x none)",
                "[a]",
            ),
            (
                "!(if (succeedsPredicate (Predicate (not (member 9 (1 2))))) ok fail)",
                "[ok]",
            ),
        ];
        for (src, expected) in cases {
            assert_eq!(
                crate::wam::run_source(src).unwrap(),
                vec![expected],
                "{src}"
            );
        }
        let call_unknown =
            crate::wam::run_source("!(callPredicate unknown_bare_goal)").unwrap_err();
        assert!(call_unknown.0.contains("existence_error"), "{call_unknown}");
        let succ_unknown =
            crate::wam::run_source("!(succeedsPredicate unknown_bare_goal)").unwrap_err();
        assert!(succ_unknown.0.contains("existence_error"), "{succ_unknown}");
        let non_callable = crate::wam::run_source("!(callPredicate 123)").unwrap_err();
        assert!(non_callable.0.contains("type_error"), "{non_callable}");
    }

    #[cfg(feature = "python-bridge")]
    #[test]
    fn wam_py_bridge_and_examples() {
        let cases = [
            ("!(py-eval \"1 + 2\")", "[3]"),
            ("!(py-call (operator.add 2 3))", "[5]"),
            ("!(py-call (py-eval \"10 + 5\"))", "[15]"),
            ("!(py-call (py-call operator.mul 3 4))", "[12]"),
            ("!(py-call (.upper \"hello\"))", "[\"HELLO\"]"),
            (
                "!(py-call (.replace \"hello world\" \"world\" \"metta\"))",
                "[\"hello metta\"]",
            ),
            (
                "!(py-call (.upper (py-call (.strip \"  hi  \"))))",
                "[\"HI\"]",
            ),
            (
                "!(py-call (.imag.is_integer (py-call (builtins.complex 1 2.0))))",
                "[true]",
            ),
            ("!(py-call ())", "[()]"),
            (
                "!(let* (($o (py-call (types.SimpleNamespace))) ($t (py-call (setattr $o k 42)))) (py-call (getattr $o k)))",
                "[42]",
            ),
        ];
        for (src, expected) in cases {
            assert_eq!(
                crate::wam::run_source(src).unwrap(),
                vec![expected],
                "{src}"
            );
        }

        let py_example = include_str!("../../examples/python.metta");
        assert_eq!(
            crate::wam::run_source(py_example).unwrap(),
            vec!["[true]"],
            "examples/python.metta"
        );

        let torch_example = include_str!("../../examples/torch.metta");
        assert_eq!(
            crate::wam::run_source(torch_example).unwrap(),
            vec!["[true]"],
            "examples/torch.metta"
        );

        let missing_recv = crate::wam::run_source("!(py-call (.tolist))").unwrap_err();
        assert!(
            missing_recv.0.contains("requires a receiver"),
            "{missing_recv}"
        );
        let empty_method = crate::wam::run_source("!(py-call (. \"x\"))").unwrap_err();
        assert!(empty_method.0.contains("invalid method"), "{empty_method}");
        let py_exc = crate::wam::run_source("!(py-call (builtins.int \"nope\"))").unwrap_err();
        assert!(py_exc.0.contains("ValueError"), "{py_exc}");
        let bad_eval = crate::wam::run_source("!(py-eval 123)").unwrap_err();
        assert!(bad_eval.0.contains("expected a string"), "{bad_eval}");
    }

    #[cfg(not(feature = "python-bridge"))]
    #[test]
    fn wam_py_disabled_returns_feature_error() {
        let call_err = crate::wam::run_source("!(py-call (operator.add 1 2))").unwrap_err();
        assert!(
            call_err.0.contains("python-bridge feature not enabled"),
            "{call_err}"
        );
        let eval_err = crate::wam::run_source("!(py-eval \"1 + 2\")").unwrap_err();
        assert!(
            eval_err.0.contains("python-bridge feature not enabled"),
            "{eval_err}"
        );
    }

    #[test]
    fn prolog_assert_retract_lifecycle() {
        let src = "\
            !(assertzPredicate (dyn_color red))
            !(assertzPredicate (Predicate (dyn_tag 7)))
            !(assertzPredicate dyn_flag)
            !(assertzPredicate (:- (dyn_has_tag $x) (dyn_tag $x)))
            !(let $_ (callPredicate (dyn_color $c)) $c)
            !(let $_ (callPredicate (dyn_has_tag $t)) $t)
            !(succeedsPredicate dyn_flag)
            !(retractPredicate (dyn_color red))
            !(retractPredicate (Predicate (dyn_tag 7)))
            !(retractPredicate dyn_flag)
            !(callPredicate (dyn_color $c))
            !(succeedsPredicate (dyn_color $c))
            !(succeedsPredicate (dyn_has_tag $t))
            !(succeedsPredicate dyn_flag)";
        assert_eq!(
            crate::wam::run_source(src).unwrap(),
            vec![
                "[True]", "[True]", "[True]", "[True]", "[red]", "[7]", "[True]", "[True]",
                "[True]", "[True]", "[]", "[False]", "[False]", "[False]",
            ]
        );
    }

    #[test]
    fn prolog_assert_retract_missing() {
        let src = "\
            !(retractPredicate (never_asserted_pred 1))
            !(retractPredicate never_asserted_bare)
            !(retractPredicate (Predicate (never_asserted_pred $x)))
            !(assertzPredicate (dyn_once 10))
            !(retractPredicate (dyn_once 10))
            !(retractPredicate (dyn_once 10))";
        assert_eq!(
            crate::wam::run_source(src).unwrap(),
            vec![
                "[False]", "[False]", "[False]", "[True]", "[True]", "[False]",
            ]
        );
    }

    #[test]
    fn prolog_assert_retract_multi_clause() {
        let src = "\
            !(assertzPredicate (dyn_multi a))
            !(assertzPredicate (dyn_multi b))
            !(assertzPredicate (dyn_multi c))
            !(collapse (let $_ (callPredicate (dyn_multi $x)) $x))
            !(collapse (succeedsPredicate (dyn_multi $x)))
            !(retractPredicate (dyn_multi b))
            !(collapse (let $_ (callPredicate (dyn_multi $x)) $x))
            !(let $removed (retractPredicate (dyn_multi $y)) ($removed $y))
            !(collapse (let $_ (callPredicate (dyn_multi $x)) $x))
            !(retractPredicate (dyn_multi c))
            !(callPredicate (dyn_multi $x))
            !(succeedsPredicate (dyn_multi $x))";
        assert_eq!(
            crate::wam::run_source(src).unwrap(),
            vec![
                "[True]",
                "[True]",
                "[True]",
                "[(a b c)]",
                "[(True)]",
                "[True]",
                "[(a c)]",
                "[(True a)]",
                "[(c)]",
                "[True]",
                "[]",
                "[False]",
            ]
        );
    }

    fn term_has_functor(t: &Term, target: &str) -> bool {
        match t {
            Term::Atom(name) => name == target,
            Term::Compound(name, args) => {
                name == target || args.iter().any(|arg| term_has_functor(arg, target))
            }
            Term::List(items) => items.iter().any(|item| term_has_functor(item, target)),
            _ => false,
        }
    }

    fn lower_rule_and_aux(defs: &HashMap<String, Vec<usize>>, src: &str) -> (Term, Vec<Term>) {
        let forms = parse_forms(src).unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let mut lowerer = Lowerer::new(defs);
        let (_, clause) = lowerer.rule(def).unwrap();
        let aux = lowerer.take_aux();
        (clause, aux)
    }

    #[test]
    fn batched_join_ignores_cyclic_inner_pattern_after_outer_miss() {
        let source = "!(let $x (quote (cycle $x)) (collapse (match &self (left $y) (match &self (right $x) $y))))";
        assert_eq!(crate::wam::run_source(source).unwrap(), ["[()]"]);
    }

    #[test]
    fn multi_match_pure_direct_collapse_and_once_stream() {
        let defs = HashMap::new();
        let (collapse_clause, collapse_aux) = lower_rule_and_aux(
            &defs,
            "(= (q) (collapse (match &self (, (p $x $y) (r $y $z)) (pair $x $z))))",
        );
        assert!(
            collapse_aux
                .iter()
                .any(|t| term_has_functor(t, "space_match_each_"))
        );
        assert!(!term_has_functor(&collapse_clause, "space_match_all_"));
        assert!(
            !collapse_aux
                .iter()
                .any(|t| term_has_functor(t, "space_match_all_"))
        );

        let (once_clause, once_aux) = lower_rule_and_aux(
            &defs,
            "(= (q1) (once (match &self (, (p $x $y) (r $y $z)) (pair $x $z))))",
        );
        assert!(term_has_functor(&once_clause, "space_match_each_"));
        assert!(!term_has_functor(&once_clause, "space_match_all_"));
        assert!(once_aux.is_empty());

        let runtime_src = "\
            (p 1 k1)
            (p 1 k2)
            (p 2 m)
            (r k1 z1)
            (r k2 z1)
            (r m z2)
            !(collapse (match &self (, (p $x $y) (r $y $z)) (pair $x $z)))
            !(once (match &self (, (p $x $y) (r $y $z)) (pair $x $z)))";
        assert_eq!(
            crate::wam::run_source(runtime_src).unwrap(),
            vec!["[((pair 1 z1) (pair 1 z1) (pair 2 z2))]", "[(pair 1 z1)]",]
        );
    }

    #[test]
    fn multi_match_effectful_or_unknown_direct_collapse_retains_snapshot() {
        let mut defs = HashMap::new();
        defs.insert("helper".to_string(), vec![1]);

        for src in [
            "(= (f) (collapse (match &self (, (a $x) (b $x $y)) (add-atom &self (c $y)))))",
            "(= (f) (collapse (match &self (, (a $x) (b $x $y)) (helper $y))))",
            "(= (f) (collapse (match &self (, (a $x) (b $x $y)) (pair (sub $x) $y))))",
            "(= (f) (collapse (match &self (, (a $x) (b $x $y)) ($fn $y))))",
        ] {
            let (clause, aux) = lower_rule_and_aux(&defs, src);
            let uses_all = term_has_functor(&clause, "space_match_all_")
                || aux.iter().any(|t| term_has_functor(t, "space_match_all_"));
            let uses_each = term_has_functor(&clause, "space_match_each_")
                || aux.iter().any(|t| term_has_functor(t, "space_match_each_"));
            assert!(uses_all, "expected space_match_all_ for {src}");
            assert!(!uses_each, "unexpected space_match_each_ for {src}");
        }

        let snapshot_runtime = "\
            (a 1)
            (b 1 2)
            (b 2 3)
            !(collapse (match &self (, (a $x) (b $x $y)) (add-atom &self (a $y))))
            !(collapse (match &self (a $z) $z))";
        assert_eq!(
            crate::wam::run_source(snapshot_runtime).unwrap(),
            vec!["[(())]", "[(1 2)]"]
        );
    }

    #[test]
    fn multi_match_ordinary_remains_snapshot_backed() {
        let defs = HashMap::new();
        let (ord_clause, ord_aux) = lower_rule_and_aux(
            &defs,
            "(= (ord) (match &self (, (a $x) (b $x $y)) (pair $x $y)))",
        );
        assert!(term_has_functor(&ord_clause, "space_match_all_"));
        assert!(!term_has_functor(&ord_clause, "space_match_each_"));
        assert!(ord_aux.is_empty());

        let (indirect_clause, indirect_aux) = lower_rule_and_aux(
            &defs,
            "(= (ind) (collapse (let $r (match &self (, (a $x) (b $x $y)) (pair $x $y)) $r)))",
        );
        let uses_all = term_has_functor(&indirect_clause, "space_match_all_")
            || indirect_aux
                .iter()
                .any(|t| term_has_functor(t, "space_match_all_"));
        let uses_each = term_has_functor(&indirect_clause, "space_match_each_")
            || indirect_aux
                .iter()
                .any(|t| term_has_functor(t, "space_match_each_"));
        assert!(uses_all);
        assert!(!uses_each);

        let runtime_src = "\
            (a 1)
            (b 1 2)
            !(match &self (, (a $x) (b $x $y)) (pair $x $y))";
        assert_eq!(
            crate::wam::run_source(runtime_src).unwrap(),
            vec!["[(pair 1 2)]"]
        );
    }

    #[test]
    fn translate_predicate_generic_member_and_arithmetic() {
        let cases = [
            (
                "!(collapse (let $_ (translatePredicate (member $x (1 2 3))) $x))",
                "[(1 2 3)]",
            ),
            (
                "!(collapse (translatePredicate (member $x (1 2 3))))",
                "[(() () ())]",
            ),
            (
                "!(collapse (let $_ (translatePredicate (append $a $b (1 2))) ($a $b)))",
                "[((() (1 2)) ((1) (2)) ((1 2) ()))]",
            ),
            ("!(translatePredicate (member 9 (1 2 3)))", "[]"),
            ("!(let $_ (translatePredicate (member 9 (1 2 3))) ok)", "[]"),
            (
                "!(test (progn (translatePredicate (is $x 2)) (translatePredicate (+ $x 40 $z)) $z) 42)",
                "[true]",
            ),
            ("!(progn (translatePredicate (is $x (+ 1 2))) $x)", "[3]"),
            ("!(translatePredicate 123)", "[(translatePredicate 123)]"),
            ("!(translatePredicate ())", "[(translatePredicate ())]"),
        ];
        for (src, expected) in cases {
            assert_eq!(
                crate::wam::run_source(src).unwrap(),
                vec![expected],
                "{src}"
            );
        }
    }

    #[test]
    fn import_prolog_function_runtime_predicate() {
        let src = "\
            !(assertzPredicate (imported_fun a 1))
            !(assertzPredicate (imported_fun a 2))
            !(import_prolog_function imported_fun)
            !(imported_fun a)
            !(collapse (imported_fun a))
            !(imported_fun missing)";
        assert_eq!(
            crate::wam::run_source(src).unwrap(),
            vec!["[True]", "[True]", "[True]", "[1, 2]", "[(1 2)]", "[]"]
        );

        let str_src = "\
            !(assertzPredicate (imported_str_fun k 42))
            !(import_prolog_function \"imported_str_fun\")
            !(imported_str_fun k)";
        assert_eq!(
            crate::wam::run_source(str_src).unwrap(),
            vec!["[True]", "[True]", "[42]"]
        );

        let bad_num = crate::wam::run_source("!(import_prolog_function 123)").unwrap_err();
        assert!(
            bad_num
                .0
                .contains("import_prolog_function expects symbol or string"),
            "{bad_num}"
        );
        let bad_empty = crate::wam::run_source("!(import_prolog_function ())").unwrap_err();
        assert!(
            bad_empty
                .0
                .contains("import_prolog_function expects symbol or string"),
            "{bad_empty}"
        );
    }

    #[test]
    fn add_translator_rule_expands_registered_calls() {
        let for_rule = "\
            (= (for $var $list $body)
               (quote (let $var (superpose $list) $body)))";

        let registered = format!(
            "{for_rule}\n\
            !(add-translator-rule! for)\n\
            !(collapse (for $x (1 2) (for $y (10 20) (+ $x $y))))"
        );
        assert_eq!(
            crate::wam::run_source(&registered).unwrap(),
            vec!["[True]", "[(11 21 12 22)]"]
        );

        let unregistered = format!(
            "{for_rule}\n\
            !(collapse (for $x (1 2) (+ $x 1)))"
        );
        assert_eq!(
            crate::wam::run_source(&unregistered).unwrap(),
            vec!["[((let $_ (superpose (1 2)) (+ $_ 1)))]"]
        );
        assert_eq!(
            crate::wam::run_source("!(for $x (1 2) (+ $x 1))").unwrap(),
            vec!["[(for $_ (1 2) (+ $_ 1))]"]
        );

        let pattern_cases = "\
            (= (dup $x $x (tag \"ok\" 7)) (quote (+ $x 100)))
            !(add-translator-rule! dup)
            !(dup 5 5 (tag \"ok\" 7))
            !(dup 5 6 (tag \"ok\" 7))
            !(dup 5 5 (tag \"no\" 7))
            !(dup 5)";
        assert_eq!(
            crate::wam::run_source(pattern_cases).unwrap(),
            vec!["[True]", "[105]", "[]", "[]", "[(partial dup (5))]"]
        );

        let recursive = "\
            (= (spin $x) (quote (spin $x)))
            !(add-translator-rule! spin)
            !(spin 1)";
        let rec_err = crate::wam::run_source(recursive).unwrap_err();
        assert!(rec_err.0.contains("expansion depth"), "{rec_err}");

        assert_eq!(
            crate::wam::run_source("!(add-translator-rule! \"my_rule\")").unwrap(),
            vec!["[True]"]
        );
        let bad_num = crate::wam::run_source("!(add-translator-rule! 123)").unwrap_err();
        assert!(
            bad_num
                .0
                .contains("add-translator-rule! expects symbol or string"),
            "{bad_num}"
        );
        let bad_empty = crate::wam::run_source("!(add-translator-rule! ())").unwrap_err();
        assert!(
            bad_empty
                .0
                .contains("add-translator-rule! expects symbol or string"),
            "{bad_empty}"
        );
    }

    #[test]
    fn dynamic_import_prolog_function() {
        let sym_src = "\
            !(assertzPredicate (dyn_sym_fn a 1))
            !(assertzPredicate (dyn_sym_fn a 2))
            !(let $name dyn_sym_fn (import_prolog_function $name))
            !(dyn_sym_fn a)
            !(collapse (dyn_sym_fn a))
            !(unknown_sym 1 (+ 2 3))";
        assert_eq!(
            crate::wam::run_source(sym_src).unwrap(),
            vec![
                "[True]",
                "[True]",
                "[True]",
                "[1, 2]",
                "[(1 2)]",
                "[(unknown_sym 1 5)]",
            ]
        );

        let str_src = "\
            !(assertzPredicate (dyn_str_fn 3 30))
            !(let $name \"dyn_str_fn\" (import_prolog_function $name))
            !(dyn_str_fn (+ 1 2))
            !(unregistered_call x y)";
        assert_eq!(
            crate::wam::run_source(str_src).unwrap(),
            vec!["[True]", "[True]", "[30]", "[(unregistered_call x y)]"]
        );

        // Verify static literal imports keep direct Prolog compound lowering.
        let forms = parse_forms("(= (wrap $x) (static_fn $x))").unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected def");
        };
        let defs = HashMap::new();
        let imported = HashSet::from(["static_fn".to_string()]);
        let (_, static_clause) = Lowerer::new(&defs)
            .with_imported(&imported)
            .rule(def)
            .unwrap();
        assert!(term_has_functor(&static_clause, "static_fn"));
        assert!(!term_has_functor(&static_clause, "prolog_call_or_data_"));

        // Verify default lowering keeps ordinary data constructors without dynamic helper.
        let data_forms = parse_forms("(= (wrap $x) (plain_data $x))").unwrap();
        let TopForm::Definition(data_def) = &data_forms[0] else {
            panic!("expected def");
        };
        let (_, plain_clause) = Lowerer::new(&defs).rule(data_def).unwrap();
        assert!(!term_has_functor(&plain_clause, "prolog_call_or_data_"));
        assert!(!term_has_functor(&plain_clause, "prolog_unify_if_data_"));

        // Verify lib_zar-style list iteration import (`superpose` + `$function` variable).
        let list_import_src = "\
            !(assertzPredicate (zar_arg_count 0))
            !(assertzPredicate (zar_has_args false))
            (= (import_prolog_functions_from_list $fns)
               (let $function (superpose $fns)
                    (import_prolog_function $function)))
            !(collapse (import_prolog_functions_from_list (zar_has_args zar_arg_count)))
            !(zar_arg_count)
            !(zar_has_args)";
        assert_eq!(
            crate::wam::run_source(list_import_src).unwrap(),
            vec!["[True]", "[True]", "[(True True)]", "[0]", "[False]"]
        );

        let bad_dyn =
            crate::wam::run_source("!(let $name 123 (import_prolog_function $name))").unwrap_err();
        assert!(
            bad_dyn
                .0
                .contains("import_prolog_function expects symbol or string"),
            "{bad_dyn}"
        );
    }
}

fn match_translator_expr(pat: &Expr, arg: &Expr, bindings: &mut HashMap<String, Expr>) -> bool {
    match pat {
        Expr::Symbol(p) if p.starts_with('$') => match bindings.get(p) {
            Some(prev) => prev == arg,
            None => {
                bindings.insert(p.clone(), arg.clone());
                true
            }
        },
        Expr::List(pats) => {
            matches!(arg, Expr::List(args) if pats.len() == args.len() && pats.iter().zip(args.iter()).all(|(p, a)| match_translator_expr(p, a, bindings)))
        }
        _ => pat == arg,
    }
}

fn subst_translator_expr(expr: &Expr, bindings: &HashMap<String, Expr>) -> Expr {
    match expr {
        Expr::Symbol(s) if s.starts_with('$') => {
            bindings.get(s).cloned().unwrap_or_else(|| expr.clone())
        }
        Expr::List(items) => {
            let mapped: Vec<Expr> = items
                .iter()
                .map(|item| subst_translator_expr(item, bindings))
                .collect();
            Expr::List(mapped.into())
        }
        _ => expr.clone(),
    }
}

fn is_simple_template_atom(e: &Expr) -> bool {
    matches!(e, Expr::Symbol(_) | Expr::Number(_) | Expr::Str(_))
}

fn throw_host_error(msg: impl Into<String>) -> Term {
    Term::Compound(
        "throw".into(),
        vec![Term::Compound(HOST_ERROR.into(), vec![atom(&msg.into())])],
    )
}

/// Goal that binds `v` to the number `n` by parsing its text (floats and big integers
/// cannot cross the fork's term bridge directly).
fn number_goal(v: &Term, n: &Numeric) -> Term {
    let mut text = n.to_string();
    if matches!(n, Numeric::Dec(_)) && !text.contains('.') {
        // Prolog reads `3` as an integer; a decimal must stay a float.
        match text.find(['e', 'E']) {
            Some(at) => text.insert_str(at, ".0"),
            None => text.push_str(".0"),
        }
    }
    let codes = text
        .chars()
        .map(|c| Term::Integer(u32::from(c).into()))
        .collect();
    Term::Compound("number_codes".into(), vec![v.clone(), Term::List(codes)])
}

/// Unifies a runtime value with a lowered pattern, normalizing `'$dec'(Text)` against floats.
fn pattern_unify(pat: &Expr, val: Term, compiled: Term) -> Term {
    if matches!(pat, Expr::Symbol(_))
        || (matches!(pat, Expr::List(_)) && matches!(compiled, Term::Var(_)))
    {
        unify(val, compiled)
    } else {
        Term::Compound("metta_unify_".into(), vec![val, compiled])
    }
}
