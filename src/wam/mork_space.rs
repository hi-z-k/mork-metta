use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Mutex};

use scryer_prolog::{ExtensionError, Term};

use crate::atom::{Atom, Numeric};
use crate::parser::{Expr, expr_to_atom};
use crate::space::{MorkSpace, Pattern, Space};

use super::{DEC, STR, back, canonical_decimal};

/// Thread-safe handle to the `MorkSpace` registry shared between `Wam` and `MorkHooks`.
#[derive(Clone, Default)]
pub(super) struct SharedMorkSpaces(Arc<Mutex<HashMap<String, MorkSpace>>>);

impl SharedMorkSpaces {
    pub(super) fn register_add_callback(&self, machine: &mut scryer_prolog::Machine) {
        let spaces = self.clone();
        machine.register_foreign_call_with_bindings_typed("mork_space_put", 2, move |args| {
            let (Term::Atom(space), atom) = (&args[0], &args[1]) else {
                return Err(ExtensionError::Exception(Term::compound(
                    "$space_error",
                    [Term::atom("invalid space add arguments")],
                )));
            };
            let mut hooks = MorkHooks::with_shared(spaces.clone());
            hooks.add(space, atom).map_err(|e| {
                ExtensionError::Exception(Term::compound(
                    "$space_error",
                    [Term::atom(e.to_string())],
                ))
            })?;
            Ok((Term::List(vec![]), vec![]))
        });
    }

    pub(super) fn register_remove_callback(&self, machine: &mut scryer_prolog::Machine) {
        let spaces = self.clone();
        machine.register_foreign_call_with_bindings_typed("mork_space_remove", 2, move |args| {
            let (Term::Atom(space), atom) = (&args[0], &args[1]) else {
                return Err(ExtensionError::Exception(Term::compound(
                    "$space_error",
                    [Term::atom("invalid space remove arguments")],
                )));
            };
            let mut hooks = MorkHooks::with_shared(spaces.clone());
            hooks.remove(space, atom).map_err(|e| {
                ExtensionError::Exception(Term::compound(
                    "$space_error",
                    [Term::atom(e.to_string())],
                ))
            })?;
            Ok((Term::List(vec![]), vec![]))
        });
    }

    pub(super) fn register_match_callback(&self, machine: &mut scryer_prolog::Machine) {
        let spaces = self.clone();
        machine.register_foreign_call_with_bindings_typed("mork_space_match", 2, move |args| {
            let (Term::Atom(space), pattern) = (&args[0], &args[1]) else {
                return Err(ExtensionError::Exception(Term::compound(
                    "$space_error",
                    [Term::atom("invalid space match arguments")],
                )));
            };
            let mut rows = spaces.matches(space, pattern).map_err(|e| {
                ExtensionError::Exception(Term::compound("$space_error", [Term::atom(e)]))
            })?;
            // A miss has no row variables to rename or protect from capture.
            if rows.is_empty() {
                return Ok((Term::List(rows), Vec::new()));
            }
            let mut used = HashSet::new();
            let mut pending: Vec<&Term> = args.iter().collect();
            while let Some(term) = pending.pop() {
                match term {
                    Term::Var(name) => { used.insert(name.clone()); }
                    Term::List(items) | Term::Compound(_, items) => pending.extend(items),
                    _ => {}
                }
            }
            let mut renamed = HashMap::new();
            let mut next = 0usize;
            let mut pending: Vec<&mut Term> = rows.iter_mut().collect();
            while let Some(term) = pending.pop() {
                match term {
                    Term::Var(name) => {
                        let replacement = renamed.entry(name.clone()).or_insert_with(|| loop {
                            let candidate = format!("_mork_match_{next}");
                            next += 1;
                            if used.insert(candidate.clone()) { break candidate; }
                        });
                        *name = replacement.clone();
                    }
                    Term::List(items) | Term::Compound(_, items) => pending.extend(items),
                    _ => {}
                }
            }
            Ok((Term::List(rows), vec![]))
        });
    }

    pub(super) fn register_join_callback(&self, machine: &mut scryer_prolog::Machine) {
        let spaces = self.clone();
        machine.register_foreign_call_with_bindings_typed("mork_space_join", 4, move |args| {
            let [
                Term::Atom(outer_space),
                outer,
                Term::Atom(inner_space),
                inner,
            ] = args
            else {
                return Ok((Term::atom("$match_sequentially"), Vec::new()));
            };
            let spaces = spaces.0.lock().unwrap();
            let rows = match (spaces.get(outer_space), spaces.get(inner_space)) {
                (Some(outer_store), Some(inner_store)) => {
                    super::space_join::try_join(outer_store, outer, inner_store, inner)
                }
                // A missing space can be handled by the ordinary match path.
                _ => None,
            };
            Ok((
                rows.map_or_else(|| Term::atom("$match_sequentially"), Term::List),
                Vec::new(),
            ))
        });
    }

    pub(super) fn add_atoms_bulk(&self, space: &str, atoms: &[Atom]) -> Result<(), String> {
        if atoms.is_empty() {
            return Ok(());
        }
        let mut spaces = self.0.lock().unwrap();
        spaces
            .entry(space.to_owned())
            .or_insert_with(MorkSpace::new)
            .add_atoms_bulk(atoms)
    }

    pub(super) fn get_atoms(&self, space: &str) -> Vec<Atom> {
        let spaces = self.0.lock().unwrap();
        spaces.get(space).map(Space::get_atoms).unwrap_or_default()
    }

    fn matches(&self, space: &str, term: &Term) -> Result<Vec<Term>, String> {
        let spaces = self.0.lock().unwrap();
        let Some(space) = spaces.get(space) else {
            return Ok(Vec::new());
        };
        let pattern = if matches!(term, Term::Var(_)) {
            Pattern::Any
        } else {
            space_pattern(term)?
        };
        space
            .match_atoms(&pattern)
            .into_iter()
            .enumerate()
            .map(|(index, found)| space_term(&found.atom, index))
            .collect()
    }
}

#[derive(Default)]
pub(super) struct MorkHooks {
    spaces: SharedMorkSpaces,
}

impl MorkHooks {
    pub(super) fn with_shared(spaces: SharedMorkSpaces) -> Self {
        Self { spaces }
    }
}

impl MorkHooks {
    fn add(&mut self, space: &str, term: &Term) -> Result<(), String> {
        let atom = expr_to_atom(&space_expr(term)?);
        let mut spaces = self.spaces.0.lock().unwrap();
        spaces
            .entry(space.to_owned())
            .or_insert_with(MorkSpace::new)
            .add_atom(&atom)
    }

    fn remove(&mut self, space: &str, term: &Term) -> Result<(), String> {
        let spaces = self.spaces.0.lock().unwrap();
        if let Some(space) = spaces.get(space) {
            let atom = expr_to_atom(&space_expr(term)?);
            space.remove_atom(&atom)?;
        }
        Ok(())
    }
}

fn space_pattern(term: &Term) -> Result<Pattern, String> {
    fn symbol(name: &str) -> Pattern {
        if name.starts_with('$') {
            Pattern::Var(name.to_owned())
        } else {
            Pattern::Exact(Atom::sym(name))
        }
    }

    match term {
        Term::Var(name) => Ok(Pattern::Var(format!("${name}"))),
        Term::Atom(name) if name == "[]" => Ok(Pattern::Expr(Vec::new())),
        Term::Atom(name) => Ok(symbol(name)),
        Term::Integer(value) => Ok(Pattern::Exact(Atom::Num(Numeric::Int(value.clone())))),
        Term::List(items) => items
            .iter()
            .map(space_pattern)
            .collect::<Result<Vec<_>, _>>()
            .map(Pattern::Expr),
        Term::Compound(head, args) if head != STR && head != DEC => {
            let mut parts = Vec::with_capacity(1 + args.len());
            parts.push(symbol(head));
            for arg in args {
                parts.push(space_pattern(arg)?);
            }
            Ok(Pattern::Expr(parts))
        }
        _ => back(term)
            .map(|expr| Pattern::from_expr(&expr))
            .map_err(|err| err.0),
    }
}

fn space_expr(term: &Term) -> Result<Expr, String> {
    match term {
        Term::Var(name) => Ok(Expr::Symbol(format!("${name}"))),
        Term::List(items) => {
            let items = items.iter().map(space_expr).collect::<Result<Vec<_>, _>>()?;
            Ok(Expr::List(items.into()))
        }
        // DEC and STR keep their special host-term representation via back().
        Term::Compound(h, _) if h == STR || h == DEC => {
            back(term).map_err(|err| err.0)
        }
        // Generic compounds round-trip as Expr::List with the head first and each
        // argument recursively converted, so distinct variable names survive.
        Term::Compound(h, args) => {
            let mut items = Vec::with_capacity(1 + args.len());
            items.push(Expr::Symbol(h.clone()));
            for arg in args {
                items.push(space_expr(arg)?);
            }
            Ok(Expr::List(items.into()))
        }
        _ => back(term).map_err(|err| err.0),
    }
}

fn decimal_term(value: &dashu::Decimal) -> Term {
    Term::compound(DEC, [Term::atom(canonical_decimal(value))])
}

fn parse_decimal_sym(s: &str) -> Option<dashu::Decimal> {
    if s.contains('_') {
        return None;
    }
    let unsigned = s.strip_prefix('-').unwrap_or(s);
    let first = *unsigned.as_bytes().first()?;
    if !(first.is_ascii_digit() || first == b'.') {
        return None;
    }
    if !(s.contains('.') || s.contains('e') || s.contains('E')) {
        return None;
    }
    s.parse::<dashu::Decimal>().ok()
}

fn space_term(atom: &Atom, index: usize) -> Result<Term, String> {
    match atom {
        // A snapshot is written as one Prolog list. Each stored atom has its own variables.
        Atom::Sym(name) if name.starts_with('$') => Ok(Term::Var(format!("A{index}_{name}"))),
        Atom::Sym(name) => match parse_decimal_sym(name.as_str()) {
            Some(ref value) => Ok(decimal_term(value)),
            None => Ok(Term::atom(name.as_str())),
        },
        Atom::Str(text) => Ok(Term::compound(STR, [Term::atom(text.as_ref())])),
        Atom::Num(Numeric::Int(value)) => Ok(Term::integer(value.clone())),
        Atom::Num(Numeric::Dec(value)) => Ok(decimal_term(value)),
        Atom::Expr(items) => {
            let items = items
                .iter()
                .map(|item| space_term(item, index))
                .collect::<Result<Vec<_>, _>>()?;
            Ok(Term::list(items))
        }
        Atom::Closure(_) | Atom::Gnd(_) => Err("unsupported WAM space atom".to_owned()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use dashu::Decimal;

    #[test]
    fn space_expr_compound_preserves_distinct_variables() {
        let term = Term::Compound(
            "pair".into(),
            vec![Term::Var("X".into()), Term::Var("Y".into())],
        );
        let expr = space_expr(&term).unwrap();
        assert_eq!(
            expr,
            Expr::List(
                vec![
                    Expr::Symbol("pair".into()),
                    Expr::Symbol("$X".into()),
                    Expr::Symbol("$Y".into()),
                ]
                .into()
            )
        );
    }

    #[test]
    fn space_expr_compound_preserves_repeated_variable() {
        let term = Term::Compound(
            "dup".into(),
            vec![Term::Var("X".into()), Term::Var("X".into())],
        );
        let expr = space_expr(&term).unwrap();
        assert_eq!(
            expr,
            Expr::List(
                vec![
                    Expr::Symbol("dup".into()),
                    Expr::Symbol("$X".into()),
                    Expr::Symbol("$X".into()),
                ]
                .into()
            )
        );
    }

    #[test]
    fn space_expr_string_via_back() {
        let term = Term::Compound(STR.to_string(), vec![Term::atom("hello")]);
        let expr = space_expr(&term).unwrap();
        assert_eq!(expr, Expr::Str("hello".into()));
    }

    #[test]
    fn space_expr_decimal_via_back() {
        let value: Decimal = "1.234567890123456789".parse().unwrap();
        let term = Term::Compound(DEC.to_string(), vec![Term::atom(canonical_decimal(&value))]);
        let expr = space_expr(&term).unwrap();
        assert_eq!(expr, Expr::Number(Numeric::Dec(value)));
    }

    #[test]
    fn ground_match_preserves_exact_hits_and_misses() {
        let spaces = SharedMorkSpaces::default();
        let mut hooks = MorkHooks::with_shared(spaces.clone());
        let key = |n| {
            Term::list([
                Term::atom("record"),
                Term::list([Term::integer(n), Term::atom("[]")]),
                Term::compound(STR, [Term::atom("é")]),
                Term::compound(DEC, [Term::atom("1.25")]),
            ])
        };
        let record = key(1);
        hooks.add("&self", &record).unwrap();
        hooks.add("&self", &record).unwrap();
        hooks
            .add(
                "&self",
                &Term::list([
                    Term::atom("record"),
                    Term::Var("Key".into()),
                    Term::Var("Text".into()),
                    Term::Var("Decimal".into()),
                ]),
            )
            .unwrap();
        let rows = spaces.matches("&self", &record).unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(space_expr(&rows[0]).unwrap(), space_expr(&record).unwrap());
        assert!(spaces.matches("&self", &key(2)).unwrap().is_empty());

        let invalid = Term::compound(DEC, [Term::integer(1)]);
        assert_eq!(
            spaces.matches("&self", &invalid).unwrap_err(),
            "malformed decimal term"
        );
    }
}
