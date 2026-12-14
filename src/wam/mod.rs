//! MeTTa on the WAM: definitions compile through Scryer Prolog's code generator.
mod lower;

use std::collections::HashMap;
use std::fmt;
use std::mem;

use scryer_prolog::{LeafAnswer, Machine, MachineBuilder, Term};

use crate::atom::Numeric;
use crate::parser::{Expr, TopForm, parse_forms};
use lower::{Lowerer, STR, conjunction};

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

/// A MeTTa program running on an embedded Scryer machine.
pub struct Wam {
    machine: Machine,
    defs: HashMap<String, Vec<usize>>,
    /// Names that run-time `add-atom` defines; top-level queries see them, loaded bodies do not.
    dynamic: Vec<(String, usize)>,
    queries: usize,
    clp: bool,
    sigs: lower::Sigs,
}

impl Wam {
    /// Creates an empty WAM-backed MeTTa machine.
    #[must_use]
    pub fn new() -> Self {
        let mut machine = MachineBuilder::default().build();
        // `append/3` and friends are used by lowered `collapse`.
        for answer in machine.run_query("use_module(library(lists)).") {
            drop(answer);
        }
        machine.consult_module_string("user", include_str!("prelude.pl"));
        Self {
            machine,
            defs: HashMap::new(),
            dynamic: Vec::new(),
            queries: 0,
            clp: false,
            sigs: HashMap::new(),
        }
    }

    /// Parses and compiles MeTTa `(= (f ..) body)` definitions onto the WAM.
    ///
    /// # Errors
    /// Returns a `WamError` if parsing, lowering, or Prolog compilation fails.
    pub fn load(&mut self, src: &str) -> Result<(), WamError> {
        if src.contains("#+") && !self.clp {
            self.clp = true;
            for answer in self.machine.run_query("use_module(library(clpz)).") {
                drop(answer);
            }
        }
        let forms = parse_forms(src)?;
        for form in &forms {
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

        // Names that `add-atom` or `remove-atom` touch on `&self` become dynamic rules.
        let mut dynamic: Vec<(String, usize)> = Vec::new();
        for form in &forms {
            let (TopForm::Runnable(e) | TopForm::Definition(e)) = form;
            collect_dynamic(e, &mut dynamic);
        }
        for k in &dynamic {
            if !self.dynamic.contains(k) {
                self.dynamic.push(k.clone());
            }
        }
        let is_dynamic = |e: &Expr| equation_key(e).is_some_and(|k| dynamic.contains(&k));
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

        // Collect per-fact `(deferred..., insert)` groups into chunked goals (an oversized
        // individual group is not bounded and stays unsplit in its own chunk) before installing
        // rules, then execute them after rule installation so bootstrap keeps its original order
        // without handing a single deeply nested conjunction term downstream.
        let mut fact_groups = Vec::new();
        let mut next_group_id = 0usize;
        let mut push_fact = |expr: &Expr, insert: FactInsert| -> Result<(), WamError> {
            let group = lower_fact_group(&self.defs, &self.sigs, expr, insert, next_group_id)?;
            next_group_id += 1;
            fact_groups.push(group);
            Ok(())
        };

        // Top-level atoms that are not equations are facts of `&self`.
        for form in &forms {
            if let TopForm::Definition(e) = form
                && !is_equation(e)
            {
                push_fact(e, FactInsert::Put)?;
            }
        }

        // A call that passes a symbol for an `Atom`-typed argument specializes the function:
        // `(: f_Spec_[g] sig)` is added for each signature of `f`.
        let mut spec = Vec::new();
        for form in &forms {
            if let TopForm::Runnable(e) = form {
                collect_specializations(e, &self.sigs, &forms, &mut spec);
            }
        }
        for fact in &spec {
            push_fact(fact, FactInsert::Put)?;
        }

        // A `match &self (= ..)` query reads equations as data: expose them as facts.
        let mut wants_eqs = false;
        for form in &forms {
            let (TopForm::Runnable(e) | TopForm::Definition(e)) = form;
            wants_eqs |= matches_equations(e);
        }
        if wants_eqs {
            for def in &defs {
                push_fact(def, FactInsert::Put)?;
            }
        }

        for def in &dyn_defs {
            push_fact(def, FactInsert::Add)?;
        }
        let bootstrap_chunks = batch_fact_groups(fact_groups, BOOTSTRAP_CHUNK_GOALS);

        let mut rules = Vec::with_capacity(defs.len());
        let mut aux: Vec<Term> = Vec::new();
        for def in &defs {
            let mut lowerer = Lowerer::new(&self.defs).with_sigs(&self.sigs);
            rules.push(lowerer.rule(def)?);
            aux.append(&mut lowerer.take_aux());
            let mut num = Lowerer::new(&self.defs).with_sigs(&self.sigs);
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
        self.machine.add_clauses(clauses)?;
        for chunk in bootstrap_chunks {
            self.queries += 1;
            let name = format!("$q{}", self.queries);
            self.machine.add_clauses(vec![Term::Compound(
                ":-".into(),
                vec![Term::Atom(name.clone()), conjunction(chunk)],
            )])?;
            // Preserve pre-chunking bootstrap behavior: `LeafAnswer::Exception` fails `load`,
            // while a chunk with no successful answer (pure `LeafAnswer::False` or iterator
            // `Err`) stops remaining chunks and still returns `Ok(())`. Distinguish final
            // choicepoint-exhaustion `False` after `True` from genuine failure.
            let mut succeeded = false;
            for item in self.machine.run_query(format!("'{name}'.")) {
                match item {
                    Ok(LeafAnswer::True | LeafAnswer::LeafAnswer { .. }) => succeeded = true,
                    Ok(LeafAnswer::Exception(t)) => return Err(WamError(format!("{t:?}"))),
                    Ok(LeafAnswer::False) | Err(_) => {}
                }
            }
            if !succeeded {
                break;
            }
        }
        Ok(())
    }

    /// Evaluates a MeTTa expression on the WAM and returns all solution expressions.
    ///
    /// # Errors
    /// Returns a `WamError` if lowering, compiling, or running the query fails.
    pub fn eval(&mut self, e: &Expr) -> Result<Vec<Expr>, WamError> {
        self.queries += 1;
        let name = format!("$q{}", self.queries);
        let res = Term::Var("Res".into());
        let mut all = self.defs.clone();
        for (name, n) in &self.dynamic {
            let e = all.entry(name.clone()).or_default();
            if !e.contains(n) {
                e.push(*n);
            }
        }
        let mut lowerer = Lowerer::new(&all).with_sigs(&self.sigs);
        let mut goals = Vec::new();
        lowerer.body(e, &res, &mut goals)?;

        let clause = Term::Compound(
            ":-".into(),
            vec![Term::Compound(name.clone(), vec![res]), conjunction(goals)],
        );
        let mut cl = lowerer.take_aux();
        cl.push(clause);
        self.machine.add_clauses(cl)?;

        let query = format!("'{name}'(Res).");
        let mut results = Vec::new();
        for item in self.machine.run_query(&query) {
            match item {
                Ok(LeafAnswer::LeafAnswer { bindings, .. }) => {
                    let term = bindings
                        .get("Res")
                        .ok_or_else(|| WamError("Res unbound".into()))?;
                    results.push(back(term)?);
                }
                Ok(LeafAnswer::True) => return Err(WamError("Res unbound".into())),
                Ok(LeafAnswer::False) => {}
                Ok(LeafAnswer::Exception(t)) => return Err(WamError(format!("{t:?}"))),
                Err(e) => return Err(WamError(format!("{e:?}"))),
            }
        }
        Ok(results)
    }
}

impl Default for Wam {
    fn default() -> Self {
        Self::new()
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
    let forms = crate::parser::parse_forms(src)?;
    let mut wam = Wam::new();
    wam.load(src)?;
    let mut lines = Vec::new();
    for form in &forms {
        if let crate::parser::TopForm::Runnable(e) = form {
            let results = wam.eval(e)?;
            let items: Vec<String> = results.iter().map(show).collect();
            lines.push(format!("[{}]", items.join(", ")));
        }
    }
    Ok(lines)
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

/// Target goal cap per bootstrap clause when packing multiple fact groups; 512 keeps normal
/// conjunction nesting well below the ~19k-goal Rust stack-overflow threshold (iterative
/// `conjunction` does not recurse, so the overflow risk is hypothesized to be downstream recursive
/// handling of deeply nested `','/2` terms) while amortizing `add_clauses` + `run_query` overhead.
/// An oversized individual group is not bounded by this cap and is emitted unsplit in its own
/// chunk.
const BOOTSTRAP_CHUNK_GOALS: usize = 512;

#[derive(Clone, Copy)]
enum FactInsert {
    Put,
    Add,
}

/// Lowers one fact into `[deferred..., insert_goal]` with group-local variable names so
/// distinct facts in the same chunk never collide on `T*` or `$var` names.
fn lower_fact_group(
    defs: &HashMap<String, Vec<usize>>,
    sigs: &lower::Sigs,
    expr: &Expr,
    insert: FactInsert,
    group_idx: usize,
) -> Result<Vec<Term>, WamError> {
    let mut lowerer = Lowerer::new(defs).with_sigs(sigs);
    let term = lowerer.fact(expr)?;
    let mut group = lowerer.take_deferred();
    let goal = match insert {
        FactInsert::Put => {
            Term::Compound("space_put_".into(), vec![Term::Atom("&self".into()), term])
        }
        FactInsert::Add => Term::Compound(
            "space_add_".into(),
            vec![Term::Atom("&self".into()), term, Term::Var("_".into())],
        ),
    };
    group.push(goal);
    scope_term_vars(&mut group, group_idx);
    Ok(group)
}

/// Prefixes named variables in `terms` with `G{group_idx}_`, leaving `_` anonymous.
fn scope_term_vars(terms: &mut [Term], group_idx: usize) {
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

/// Packs complete goal groups into chunks targeting at most `max_goals` goals without ever
/// splitting a group; empty groups are skipped and an oversized individual group is not
/// bounded by `max_goals` (it gets its own chunk).
fn batch_fact_groups(groups: Vec<Vec<Term>>, max_goals: usize) -> Vec<Vec<Term>> {
    let limit = max_goals.max(1);
    let mut chunks = Vec::new();
    let mut current = Vec::new();

    for group in groups {
        if group.is_empty() {
            continue;
        }
        if !current.is_empty() && current.len() + group.len() > limit {
            chunks.push(mem::take(&mut current));
        }
        current.extend(group);
        if current.len() >= limit {
            chunks.push(mem::take(&mut current));
        }
    }
    if !current.is_empty() {
        chunks.push(current);
    }
    chunks
}

#[cfg(test)]
mod tests {
    use super::*;

    fn goal(name: &str) -> Term {
        Term::Atom(name.into())
    }

    #[test]
    fn batch_skips_empty_groups_and_preserves_order() {
        let chunks = batch_fact_groups(
            vec![vec![], vec![goal("a"), goal("b")], vec![], vec![goal("c")]],
            4,
        );
        assert_eq!(chunks, vec![vec![goal("a"), goal("b"), goal("c")]]);
    }

    #[test]
    fn batch_never_splits_group_across_chunk_boundary() {
        let chunks = batch_fact_groups(
            vec![
                vec![goal("g1a"), goal("g1b"), goal("g1c")],
                vec![goal("g2a"), goal("g2b")],
                vec![goal("g3a")],
            ],
            4,
        );
        assert_eq!(
            chunks,
            vec![
                vec![goal("g1a"), goal("g1b"), goal("g1c")],
                vec![goal("g2a"), goal("g2b"), goal("g3a")],
            ]
        );
    }

    #[test]
    fn batch_isolates_oversized_group_in_own_chunk() {
        let chunks = batch_fact_groups(
            vec![
                vec![goal("a")],
                vec![goal("b1"), goal("b2"), goal("b3"), goal("b4"), goal("b5")],
                vec![goal("c")],
            ],
            3,
        );
        assert_eq!(
            chunks,
            vec![
                vec![goal("a")],
                vec![goal("b1"), goal("b2"), goal("b3"), goal("b4"), goal("b5")],
                vec![goal("c")],
            ]
        );
    }

    #[test]
    fn scope_term_vars_isolates_groups_and_keeps_underscore() {
        let mut g0 = vec![
            Term::Compound("number_codes".into(), vec![Term::Var("T1".into())]),
            Term::Compound(
                "space_add_".into(),
                vec![Term::Var("T1".into()), Term::Var("_".into())],
            ),
        ];
        let mut g1 = vec![Term::Compound(
            "number_codes".into(),
            vec![Term::Var("T1".into())],
        )];
        scope_term_vars(&mut g0, 0);
        scope_term_vars(&mut g1, 1);

        assert_eq!(
            g0,
            vec![
                Term::Compound("number_codes".into(), vec![Term::Var("G0_T1".into())]),
                Term::Compound(
                    "space_add_".into(),
                    vec![Term::Var("G0_T1".into()), Term::Var("_".into())],
                ),
            ]
        );
        assert_eq!(
            g1,
            vec![Term::Compound(
                "number_codes".into(),
                vec![Term::Var("G1_T1".into())],
            )]
        );
    }
}
