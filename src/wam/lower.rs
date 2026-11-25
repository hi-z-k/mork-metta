//! Lowers MeTTa expressions to Prolog clause terms.
//!
//! A MeTTa function `(= (f p1 .. pn) body)` becomes the clause `f(P1, .., Pn, Out) :- Goals`.

use std::collections::HashSet;

use scryer_prolog::Term;

use crate::atom::Numeric;
use crate::parser::Expr;

/// Lowers expressions given the set of user-defined function names.
pub struct Lowerer<'d> {
    defs: &'d HashSet<String>,
    next: usize,
}

impl<'d> Lowerer<'d> {
    /// Creates a lowerer that treats names in `defs` as function calls.
    #[must_use]
    pub fn new(defs: &'d HashSet<String>) -> Self {
        Self { defs, next: 0 }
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
                None => Ok(Term::Atom(s.clone())),
            },
            Expr::Number(Numeric::Int(i)) => Ok(Term::Integer(i.clone())),
            Expr::Number(_) => Err("decimal numbers are not supported yet".into()),
            Expr::Str(_) => Err("strings are not supported yet".into()),
            Expr::List(items) => match items.split_first() {
                None => Ok(Term::Atom("()".into())),
                Some((Expr::Symbol(h), rest)) if !h.starts_with('$') => {
                    let args = rest
                        .iter()
                        .map(|a| self.pattern(a))
                        .collect::<Result<Vec<_>, _>>()?;
                    Ok(Term::Compound(h.clone(), args))
                }
                Some(_) => Err("expression head must be a plain symbol".into()),
            },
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
            let mut args = Vec::with_capacity(rest.len() + 1);
            for a in rest {
                let v = self.fresh();
                self.body(a, &v, goals)?;
                args.push(v);
            }
            if self.defs.contains(h) {
                args.push(out.clone());
                goals.push(Term::Compound(h.clone(), args));
            } else {
                goals.push(unify(out.clone(), Term::Compound(h.clone(), args)));
            }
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
        let Expr::List(parts) = def else {
            return Err("definition must be a list".into());
        };
        let [Expr::Symbol(eq), Expr::List(head), body] = &parts[..] else {
            return Err("definition must be (= (f ..) body)".into());
        };
        if eq != "=" {
            return Err("definition must start with =".into());
        }
        let Some((Expr::Symbol(name), pats)) = head.split_first() else {
            return Err("definition head must start with a symbol".into());
        };
        let mut args = pats
            .iter()
            .map(|p| self.pattern(p))
            .collect::<Result<Vec<_>, _>>()?;
        let out = Term::Var("Out".into());
        args.push(out.clone());
        let mut goals = Vec::new();
        self.body(body, &out, &mut goals)?;
        let clause = Term::Compound(
            ":-".into(),
            vec![Term::Compound(name.clone(), args), conjunction(goals)],
        );
        Ok((name.clone(), clause))
    }
}

fn unify(a: Term, b: Term) -> Term {
    Term::Compound("=".into(), vec![a, b])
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
        let defs = HashSet::new();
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
        let defs = HashSet::from(["h".to_string()]);
        let mut lowerer = Lowerer::new(&defs);
        let (name, clause) = lowerer.rule(def).unwrap();
        assert_eq!(name, "g");
        let expected = Term::compound(
            ":-",
            [
                Term::compound("g", [Term::Var("V_x".into()), Term::Var("Out".into())]),
                Term::compound(
                    ",",
                    [
                        Term::compound("=", [Term::Var("T1".into()), Term::Var("V_x".into())]),
                        Term::compound("h", [Term::Var("T1".into()), Term::Var("Out".into())]),
                    ],
                ),
            ],
        );
        assert_eq!(clause, expected);
    }
}
