use std::collections::HashMap;

use scryer_prolog::Term;

use crate::atom::{Atom, Numeric};
use crate::space::{Pattern, Space};

enum InnerSlot {
    Constant(Atom),
    OuterColumn(usize),
}

/// Batches a flat scalar join and returns `[outer, inner]` candidate pairs in match order.
///
/// `None` asks the caller to use the ordinary Prolog match path. The caller must keep
/// the stores stable during the join and replay both unifications in Prolog.
pub(super) fn try_join(
    outer_store: &dyn Space,
    outer: &Term,
    inner_store: &dyn Space,
    inner: &Term,
) -> Option<Vec<Term>> {
    let (Term::List(outer), Term::List(inner)) = (outer, inner) else {
        return None;
    };
    if outer.is_empty() || inner.is_empty() {
        return None;
    }

    let mut columns = HashMap::new();
    let outer_pattern = outer
        .iter()
        .enumerate()
        .map(|(column, term)| match term {
            Term::Var(name) if !name.is_empty() && name != "_" => {
                if columns.insert(name.as_str(), column).is_some() {
                    return None;
                }
                Some(Pattern::Var(format!("${name}")))
            }
            term => Some(Pattern::Exact(scalar_atom(term)?)),
        })
        .collect::<Option<Vec<_>>>()?;
    let inner_slots = inner
        .iter()
        .map(|term| match term {
            Term::Var(name) => columns
                .get(name.as_str())
                .copied()
                .map(InnerSlot::OuterColumn),
            term => scalar_atom(term).map(InnerSlot::Constant),
        })
        .collect::<Option<Vec<_>>>()?;

    let mut rows = Vec::new();
    for outer_match in outer_store.match_atoms(&Pattern::Expr(outer_pattern)) {
        // Use the candidate returned by the matcher. Stored-variable substitutions
        // in that candidate are also what Prolog would see.
        let outer_items = scalar_items(&outer_match.atom, outer.len())?;
        let probe = Pattern::Expr(
            inner_slots
                .iter()
                .map(|slot| {
                    Pattern::Exact(match slot {
                        InnerSlot::Constant(atom) => atom.clone(),
                        InnerSlot::OuterColumn(column) => outer_items[*column].clone(),
                    })
                })
                .collect(),
        );

        // Keep MORK's exact ground lookup semantics, including what it does with
        // stored variables and numeric encodings. Convert only successful probes.
        for inner_match in inner_store.match_atoms(&probe) {
            let inner_items = scalar_items(&inner_match.atom, inner.len())?;
            rows.push(Term::list([
                candidate_term(outer_items)?,
                candidate_term(inner_items)?,
            ]));
        }
    }
    Some(rows)
}

fn scalar_atom(term: &Term) -> Option<Atom> {
    match term {
        Term::Atom(name) if ordinary_symbol(name) => Some(Atom::sym(name)),
        Term::Integer(value) => Some(Atom::Num(Numeric::Int(value.clone()))),
        _ => None,
    }
}

fn ordinary_symbol(name: &str) -> bool {
    // MORK decodes integer spellings, and the WAM converts decimal spellings
    // in returned candidates. Keep quoted encodings and foreign handles out too.
    !name.is_empty()
        && name.len() <= 63
        && name != "[]"
        && !name.starts_with(['$', '"', '\'', '`'])
        && !name.starts_with("<PyObject#")
        && !matches!(
            name.strip_prefix(['-', '+'])
                .unwrap_or(name)
                .as_bytes()
                .first(),
            Some(b'0'..=b'9' | b'.')
        )
}

fn scalar_items(atom: &Atom, arity: usize) -> Option<&[Atom]> {
    let Atom::Expr(items) = atom else {
        return None;
    };
    (items.len() == arity
        && items.iter().all(|item| match item {
            Atom::Sym(name) => ordinary_symbol(name.as_str()),
            Atom::Num(Numeric::Int(_)) => true,
            _ => false,
        }))
    .then_some(items)
}

fn candidate_term(items: &[Atom]) -> Option<Term> {
    items
        .iter()
        .map(|item| match item {
            Atom::Sym(name) => Some(Term::atom(name.as_str())),
            Atom::Num(Numeric::Int(value)) => Some(Term::integer(value.clone())),
            _ => None,
        })
        .collect::<Option<Vec<_>>>()
        .map(Term::List)
}

#[cfg(test)]
mod tests {
    use super::try_join;
    use crate::atom::{Atom, Numeric};
    use crate::space::{MorkSpace, Pattern, Space};
    use scryer_prolog::Term;

    fn fact(head: &str, fields: impl IntoIterator<Item = Atom>) -> Atom {
        Atom::expr(
            std::iter::once(Atom::sym(head))
                .chain(fields)
                .collect::<Vec<_>>(),
        )
    }

    fn term(head: &str, fields: impl IntoIterator<Item = Term>) -> Term {
        Term::list(std::iter::once(Term::atom(head)).chain(fields))
    }

    fn integer(value: i32) -> Atom {
        Atom::Num(Numeric::Int(value.into()))
    }

    #[test]
    fn keeps_outer_match_order_and_omits_misses() {
        let outer_store = MorkSpace::new();
        let inner_store = MorkSpace::new();
        for value in [7, 31, -2] {
            outer_store
                .add_atom(&fact("left", [integer(value), Atom::sym("tag")]))
                .unwrap();
        }
        for value in [-2, 7] {
            inner_store
                .add_atom(&fact(
                    "right",
                    [Atom::sym("tag"), integer(value), integer(value)],
                ))
                .unwrap();
        }
        let outer = term("left", [Term::variable("X"), Term::variable("Tag")]);
        let inner = term(
            "right",
            [
                Term::variable("Tag"),
                Term::variable("X"),
                Term::variable("X"),
            ],
        );
        let expected = outer_store
            .match_atoms(&Pattern::Expr(vec![
                Pattern::Exact(Atom::sym("left")),
                Pattern::Var("$X".into()),
                Pattern::Var("$Tag".into()),
            ]))
            .into_iter()
            .filter_map(|matched| {
                let Atom::Expr(items) = matched.atom else {
                    panic!("expected a flat stored expression")
                };
                let Atom::Num(Numeric::Int(value)) = &items[1] else {
                    panic!("expected an integer key")
                };
                let value = i32::try_from(value).unwrap();
                (value != 31).then(|| {
                    Term::list([
                        term("left", [Term::integer(value), Term::atom("tag")]),
                        term(
                            "right",
                            [
                                Term::atom("tag"),
                                Term::integer(value),
                                Term::integer(value),
                            ],
                        ),
                    ])
                })
            })
            .collect::<Vec<_>>();
        assert_eq!(expected.len(), 2);
        assert_eq!(
            try_join(&outer_store, &outer, &inner_store, &inner),
            Some(expected)
        );
    }

    #[test]
    fn ground_probes_do_not_match_variable_stored_keys() {
        let store = MorkSpace::new();
        store.add_atom(&fact("left", [integer(7)])).unwrap();
        store.add_atom(&fact("right", [Atom::sym("$key")])).unwrap();
        let outer = term("left", [Term::variable("X")]);
        let inner = term("right", [Term::variable("X")]);
        assert_eq!(try_join(&store, &outer, &store, &inner), Some(vec![]));
    }

    #[test]
    fn declines_unsupported_patterns_even_when_no_outer_rows_exist() {
        let store = MorkSpace::new();
        let x = Term::variable("X");
        let outer = term("left", [x.clone()]);
        let inner = term("right", [x.clone()]);
        let aliases = term("left", [x.clone(), x]);
        assert!(try_join(&store, &aliases, &store, &inner).is_none());
        for slot in [
            Term::variable("Unbound"),
            Term::list([Term::integer(7)]),
            Term::compound("$str", [Term::atom("text")]),
            Term::compound("$gnd", [Term::integer(7)]),
            Term::atom("$literal"),
            Term::atom("1.25"),
        ] {
            assert!(try_join(&store, &outer, &store, &term("right", [slot])).is_none());
        }
    }

    #[test]
    fn declines_unsupported_outer_candidates() {
        let outer = term("left", [Term::variable("X")]);
        let inner = term("right", [Term::variable("X")]);
        for atom in [
            Atom::sym("$stored"),
            Atom::str_val("text"),
            Atom::sym("1.25"),
            Atom::expr(vec![integer(7)]),
        ] {
            let store = MorkSpace::new();
            store.add_atom(&fact("left", [atom])).unwrap();
            assert!(try_join(&store, &outer, &store, &inner).is_none());
        }
    }
}
