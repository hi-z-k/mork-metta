from difflib import unified_diff
from pathlib import Path

root = Path('/home/hi-z-k/Projects/mork-metta-wam-integration')
hunks = []
def edit(name, rewrite):
    path = root / name
    old = path.read_text() if path.exists() else ''
    new = rewrite(old)
    assert old != new, name
    hunks.extend(unified_diff(old.splitlines(True), new.splitlines(True),
                             f'a/{name}' if old else '/dev/null', f'b/{name}'))

edit('Cargo.toml', lambda s: s.replace(
    '    # Dev: local fork checkout (branch mork-hooks). Switch to git + rev once pushed.\n'
    '    scryer-prolog = { path = "vendor/scryer-prolog", optional = true }',
    '    # Local WAM-Core revision under integration testing.\n'
    '    scryer-prolog = { package = "wam-core", path = "../WAM-Core", optional = true }'))
def lock(s):
    s = s.replace(' "scryer-prolog",', ' "wam-core",')
    a = s.index('[[package]]\nname = "scryer-prolog"')
    b = s.index('[[package]]', a + 11)
    package = s[a:b].replace('name = "scryer-prolog"', 'name = "wam-core"')
    s = s[:a] + s[b:]
    a = s.index('[[package]]\nname = "wasip')
    return s[:a] + package + s[a:]
edit('Cargo.lock', lock)
edit('src/wam/mod.rs', lambda s: s.replace(
    '//! MeTTa on the WAM: definitions compile through Scryer Prolog\'s code generator.\nmod lower;',
    '//! MeTTa on WAM-Core with MORK space storage.\nmod lower;\nmod mork_space;')
    .replace('use lower::{Lowerer, STR, conjunction};',
             'use lower::{Lowerer, STR, conjunction};\nuse mork_space::MorkHooks;')
    .replace('/// A MeTTa program running on an embedded Scryer machine.',
             '/// A MeTTa program running on an embedded WAM-Core machine.')
    .replace('        let mut machine = MachineBuilder::default().build();',
             '        let mut machine = MachineBuilder::default().build();\n        machine.set_space_hooks(MorkHooks::default());', 1))
def prelude(s):
    a = s.index('% Spaces and state.')
    b = s.index('new_space_(S) :-', a)
    return s[:a] + '''% Spaces use the host store. '$bind'(Name, Value) holds bind! tokens.
:- dynamic('$bind'/2).
:- dynamic('$nspaces'/1).

space_resolve_(X, V) :- ( atom(X), '$bind'(X, V0) -> V = V0 ; V = X ).
space_put_(S, A) :- '$sp_hadd'(S, A).
space_add_(S0, A, []) :- space_resolve_(S0, S), rule_add_(S, A), space_put_(S, A).
space_remove_(S0, A, []) :-
    space_resolve_(S0, S), '$sp_hadd'(S, '$host_remove'(A)), rule_remove_(S, A).
space_match_(S0, P) :-
    space_resolve_(S0, S), '$sp_hmatch'(S, P, Atoms), member(P, Atoms).
space_atoms_(S0, A) :-
    space_resolve_(S0, S), '$sp_hmatch'(S, _, Atoms), member(A, Atoms).
''' + s[b:]
edit('src/wam/prelude.pl', prelude)
edit('src/wam/mork_space.rs', lambda _: '''use std::collections::HashMap;

use scryer_prolog::{SpaceHookError, SpaceHooks, Term};

use crate::atom::{Atom, Numeric};
use crate::parser::{Expr, expr_to_atom};
use crate::space::{MorkSpace, Pattern, Space};

use super::{STR, back};

#[derive(Default)]
pub(super) struct MorkHooks {
    spaces: HashMap<String, MorkSpace>,
}

impl SpaceHooks for MorkHooks {
    fn add(&mut self, space: &str, term: &Term) -> Result<(), SpaceHookError> {
        let atom = expr_to_atom(&space_expr(term)?);
        self.spaces
            .entry(space.to_owned())
            .or_insert_with(MorkSpace::new)
            .add_atom(&atom)
            .map_err(SpaceHookError::new)
    }

    fn remove(&mut self, space: &str, term: &Term) -> Result<(), SpaceHookError> {
        if let Some(space) = self.spaces.get(space) {
            let atom = expr_to_atom(&space_expr(term)?);
            space.remove_atom(&atom).map_err(SpaceHookError::new)?;
        }
        Ok(())
    }

    fn matches(&mut self, space: &str, term: &Term) -> Result<Vec<Term>, SpaceHookError> {
        let Some(space) = self.spaces.get(space) else {
            return Ok(Vec::new());
        };
        let pattern = if matches!(term, Term::Var(_)) {
            Pattern::Any
        } else {
            Pattern::from_expr(&space_expr(term)?)
        };
        space
            .match_atoms(&pattern)
            .into_iter()
            .enumerate()
            .map(|(index, found)| space_term(&found.atom, index))
            .collect()
    }
}

fn space_expr(term: &Term) -> Result<Expr, SpaceHookError> {
    match term {
        Term::Var(name) => Ok(Expr::Symbol(format!("${name}"))),
        Term::List(items) => {
            let items = items.iter().map(space_expr).collect::<Result<Vec<_>, _>>()?;
            Ok(Expr::List(items.into()))
        }
        _ => back(term).map_err(|err| SpaceHookError::new(err.0)),
    }
}

fn space_term(atom: &Atom, index: usize) -> Result<Term, SpaceHookError> {
    match atom {
        // A snapshot is written as one Prolog list. Each stored atom has its own variables.
        Atom::Sym(name) if name.starts_with('$') => Ok(Term::Var(format!("A{index}_{name}"))),
        Atom::Sym(name) => Ok(Term::atom(name.as_str())),
        Atom::Str(text) => Ok(Term::compound(STR, [Term::atom(text.as_ref())])),
        Atom::Num(Numeric::Int(value)) => Ok(Term::integer(value.clone())),
        Atom::Num(Numeric::Dec(value)) => {
            let value = value
                .to_string()
                .parse::<f64>()
                .map_err(|err| SpaceHookError::new(err.to_string()))?;
            if !value.is_finite() {
                return Err(SpaceHookError::new("number outside WAM float range"));
            }
            Ok(Term::float(value))
        }
        Atom::Expr(items) => {
            let items = items
                .iter()
                .map(|item| space_term(item, index))
                .collect::<Result<Vec<_>, _>>()?;
            Ok(Term::list(items))
        }
        Atom::Closure(_) | Atom::Gnd(_) => Err(SpaceHookError::new("unsupported WAM space atom")),
    }
}
''')
edit('tests/wam_metta.rs', lambda s: s + '''
#[test]
fn mork_match_keeps_vm_binding_order() {
    let facts = "(fact 2 pear)\\n(fact 1 plum)";
    let query = "(collapse (match &self (fact $n $fruit) ($n $fruit)))";
    let mut vm = mork_metta::Runtime::with_space(Box::new(mork_metta::space::MorkSpace::new()));
    vm.eval_str(facts).unwrap();
    let vm_result = vm.eval_str(&format!("!{query}")).unwrap().unwrap();
    let wam_result = run(facts, query);
    assert_eq!(wam_result, vec![vm_result.to_sexpr_string()]);
    assert!(wam_result[0].contains("(1 plum)"));
    assert!(wam_result[0].contains("(2 pear)"));
}
''')
Path(__file__).with_name('T02c-mork-adapter.patch').write_text(''.join(hunks))
