from difflib import unified_diff
from pathlib import Path

root = Path('/home/hi-z-k/Projects/mork-metta-wam-integration')
hunks = []
def edit(name, rewrite):
    old = (root / name).read_text()
    new = rewrite(old)
    assert new != old, name
    hunks.extend(unified_diff(old.splitlines(True), new.splitlines(True), f'a/{name}', f'b/{name}'))

def lower(s):
    a = s.index('        let pats: Vec<&Expr> = match pat {', s.index('    fn b_match('))
    b = s.index('        self.body(tmpl, out, goals)?;', a)
    return s[:a] + '''        if let Expr::List(items) = pat
            && let Some(Expr::Symbol(head)) = items.first()
            && head == ","
        {
            let mut patterns = Vec::with_capacity(items.len() - 1);
            for part in &items[1..] {
                patterns.push(self.quoted(part)?);
                goals.append(&mut self.deferred);
            }
            goals.push(Term::compound(
                "space_match_all_",
                [sv, Term::List(patterns)],
            ));
        } else {
            let pattern = self.quoted(pat)?;
            goals.append(&mut self.deferred);
            goals.push(Term::compound("space_match_", [sv, pattern]));
        }
''' + s[b:]
edit('src/wam/lower.rs', lower)
def prelude(s):
    a = s.index('space_put_(S, A) :-')
    b = s.index('new_space_(S) :-', a)
    return s[:a] + '''space_reference_(S) :- atom(S), sub_atom(S, 0, 1, _, '&').
space_require_reference_(S) :- space_reference_(S), !.
space_require_reference_(S) :-
    repr_cs_(S, Value), append("expected space reference, got ", Value, Chars),
    atom_chars(Message, Chars), throw('$space_error'(Message)).
space_put_(S, A) :- space_require_reference_(S), '$sp_hadd'(S, A).
space_add_(S0, A, []) :- space_resolve_(S0, S), space_put_(S, A), rule_add_(S, A).
space_remove_(S0, A, []) :-
    space_resolve_(S0, S), space_require_reference_(S),
    '$sp_hadd'(S, '$host_remove'(A)), rule_remove_(S, A).
space_match_(S0, P) :-
    space_resolve_(S0, S), space_reference_(S), '$sp_hmatch'(S, P, Atoms), member(P, Atoms).
% Compute all conjunction results before the template can change any space.
space_match_all_(S, Patterns) :-
    findall(Patterns, space_match_each_(S, Patterns), Matches), member(Patterns, Matches).
space_match_each_(_, []).
space_match_each_(S, [P|Ps]) :- space_match_(S, P), space_match_each_(S, Ps).
space_atoms_(S0, A) :-
    space_resolve_(S0, S), space_require_reference_(S),
    '$sp_hmatch'(S, _, Atoms), member(A, Atoms).
''' + s[b:]
edit('src/wam/prelude.pl', prelude)
edit('src/wam/mod.rs', lambda s: s.replace(
    '                Ok(LeafAnswer::Exception(t)) => return Err(WamError(format!("{t:?}"))),',
    '''                Ok(LeafAnswer::Exception(Term::Compound(name, args)))
                    if name == "$space_error" =>
                {
                    if let [Term::Atom(message)] = args.as_slice() {
                        return Err(WamError(message.clone()));
                    }
                    return Err(WamError(format!("{name}({args:?})")));
                }
                Ok(LeafAnswer::Exception(t)) => return Err(WamError(format!("{t:?}"))),'''))
Path(__file__).with_name('T03-snapshot-error.patch').write_text(''.join(hunks))
