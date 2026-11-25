//! Lowers MeTTa expressions to Prolog clause terms.
//!
//! A MeTTa function `(= (f p1 .. pn) body)` becomes the clause `f(P1, .., Pn, Out) :- Goals`.

use std::collections::HashSet;

use scryer_prolog::Term;

use crate::atom::Numeric;
use crate::parser::Expr;

/// Functor encoding a MeTTa list whose head is not a plain symbol, e.g. `(1 2 3)` or `($f $x)`.
pub(super) const TUPLE: &str = "$tuple";
/// Functor encoding a MeTTa string literal: `'$str'(Atom)`.
pub(super) const STR: &str = "$str";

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
            Expr::Str(s) => Ok(Term::Compound(STR.into(), vec![Term::Atom(s.clone())])),
            Expr::List(items) => match items.split_first() {
                None => Ok(Term::Atom("()".into())),
                Some((Expr::Symbol(h), rest)) if !h.starts_with('$') => {
                    let args = rest
                        .iter()
                        .map(|a| self.pattern(a))
                        .collect::<Result<Vec<_>, _>>()?;
                    Ok(Term::Compound(h.clone(), args))
                }
                Some(_) => {
                    let args = items
                        .iter()
                        .map(|a| self.pattern(a))
                        .collect::<Result<Vec<_>, _>>()?;
                    Ok(Term::Compound(TUPLE.into(), args))
                }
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
            match (h.as_str(), rest) {
                ("if", [c, t, f]) => {
                    let cv = self.fresh();
                    self.body(c, &cv, goals)?;
                    let mut then_goals = Vec::new();
                    self.body(t, out, &mut then_goals)?;
                    let mut else_goals = Vec::new();
                    self.body(f, out, &mut else_goals)?;
                    goals.push(if_then_else(
                        Term::Compound("==".into(), vec![cv, atom("True")]),
                        conjunction(then_goals),
                        conjunction(else_goals),
                    ));
                    return Ok(());
                }
                ("+" | "-" | "*", [a, b]) => {
                    let (av, bv) = (self.fresh(), self.fresh());
                    self.body(a, &av, goals)?;
                    self.body(b, &bv, goals)?;
                    goals.push(Term::Compound(
                        "is".into(),
                        vec![out.clone(), Term::Compound(h.clone(), vec![av, bv])],
                    ));
                    return Ok(());
                }
                ("test", [a, b]) => {
                    let (av, bv) = (self.fresh(), self.fresh());
                    self.body(a, &av, goals)?;
                    self.body(b, &bv, goals)?;
                    goals.push(if_then_else(
                        Term::Compound("==".into(), vec![av, bv]),
                        unify(out.clone(), atom("True")),
                        unify(out.clone(), atom("False")),
                    ));
                    return Ok(());
                }
                ("<" | ">" | "<=" | ">=" | "==", [a, b]) => {
                    let (av, bv) = (self.fresh(), self.fresh());
                    self.body(a, &av, goals)?;
                    self.body(b, &bv, goals)?;
                    let op = match h.as_str() {
                        "<=" => "=<",
                        other => other,
                    };
                    goals.push(if_then_else(
                        Term::Compound(op.into(), vec![av, bv]),
                        unify(out.clone(), atom("True")),
                        unify(out.clone(), atom("False")),
                    ));
                    return Ok(());
                }
                _ => {}
            }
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
        if let Expr::List(items) = e
            && !items.is_empty()
        {
            let mut args = Vec::with_capacity(items.len());
            for a in items.iter() {
                let v = self.fresh();
                self.body(a, &v, goals)?;
                args.push(v);
            }
            goals.push(unify(out.clone(), Term::Compound(TUPLE.into(), args)));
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
            return Err(format!("definition must be (= (f ..) body): {}", super::show(def)));
        };
        if eq != "=" {
            return Err(format!("definition must start with =: {}", super::show(def)));
        }
        let Some((Expr::Symbol(name), pats)) = head.split_first() else {
            return Err(format!("definition head must start with a symbol: {}", super::show(def)));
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

fn atom(s: &str) -> Term {
    Term::Atom(s.into())
}

/// `( Cond -> Then ; Else )`
fn if_then_else(cond: Term, then: Term, els: Term) -> Term {
    Term::Compound(
        ";".into(),
        vec![Term::Compound("->".into(), vec![cond, then]), els],
    )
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

    #[test]
    fn lowers_if_to_if_then_else() {
        let forms = parse_forms("(= (p $x) (if (< $x 2) $x 0))").unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs = HashSet::new();
        let (_, clause) = Lowerer::new(&defs).rule(def).unwrap();
        let text = format!("{clause:?}");
        assert!(text.contains("\"->\""), "{text}");
        assert!(text.contains("\"==\""), "{text}");
    }

    #[test]
    fn lowers_addition_to_is() {
        let forms = parse_forms("(= (p $x) (+ $x 1))").unwrap();
        let TopForm::Definition(def) = &forms[0] else {
            panic!("expected definition");
        };
        let defs = HashSet::new();
        let (_, clause) = Lowerer::new(&defs).rule(def).unwrap();
        assert!(format!("{clause:?}").contains("\"is\""));
    }
}
