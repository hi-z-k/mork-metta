from difflib import unified_diff
from pathlib import Path
root = Path('/home/hi-z-k/Projects/WAM-Core')
out = []
def edit(name, rewrite):
    old = (root / name).read_text()
    new = rewrite(old)
    assert old != new, name
    out.extend(unified_diff(old.splitlines(True), new.splitlines(True), f'a/{name}', f'b/{name}'))
edit('src/lib.rs', lambda s: s.replace('pub use machine::space_hooks::SpaceHooks;', 'pub use machine::space_hooks::{SpaceHookError, SpaceHooks};'))
edit('src/machine/space_hooks.rs', lambda _: '''//! Host callbacks for space storage and matching.

use std::{error::Error, fmt};

use crate::Term;

/// An error from a host space operation.
#[derive(Debug)]
pub struct SpaceHookError(String);

impl SpaceHookError {
    /// Creates a space error with the host's diagnostic message.
    pub fn new(message: impl Into<String>) -> Self {
        Self(message.into())
    }
}

impl fmt::Display for SpaceHookError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl Error for SpaceHookError {}

/// Host callbacks that the machine uses to store and match terms.
pub trait SpaceHooks: Send {
    /// Adds a term to the selected space.
    ///
    /// # Errors
    /// Returns a host error if the term cannot be stored.
    fn add(&mut self, space: &str, term: &Term) -> Result<(), SpaceHookError>;

    /// Removes a term from the selected space. An absent term is a success.
    ///
    /// # Errors
    /// Returns a host error if the term cannot be removed.
    fn remove(&mut self, space: &str, term: &Term) -> Result<(), SpaceHookError>;

    /// Takes a snapshot of matching terms in host result order.
    ///
    /// # Errors
    /// Returns a host error if the lookup cannot be performed.
    fn matches(&mut self, space: &str, pattern: &Term) -> Result<Vec<Term>, SpaceHookError>;
}

impl fmt::Debug for dyn SpaceHooks {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("SpaceHooks")
    }
}
''')
def edit_install(s):
    s = s.replace('use crate::parser::ast', 'use crate::offset_table::OffsetTable;\nuse crate::parser::ast')
    s = s.replace('fn to_ast(atom_tbl: &AtomTable, arena: &mut Arena, t: &lib_machine::Term) -> Result<ast::Term, String> {', '''pub(super) fn space_term_to_ast(
    atom_tbl: &AtomTable,
    arena: &mut Arena,
    term: &lib_machine::Term,
) -> Result<ast::Term, String> {
    to_ast(atom_tbl, arena, term, true)
}

fn to_ast(
    atom_tbl: &AtomTable,
    arena: &mut Arena,
    t: &lib_machine::Term,
    allow_float: bool,
) -> Result<ast::Term, String> {''')
    for expr in ('&args[0]', '&args[1]', 'arg', 'item'):
        s = s.replace(f'to_ast(atom_tbl, arena, {expr})?', f'to_ast(atom_tbl, arena, {expr}, allow_float)?')
    s = s.replace('        lib_machine::Term::Float(_)\n', '''        lib_machine::Term::Float(value) if allow_float => {
            let value = ordered_float::OrderedFloat(*value);
            let offset = arena.f64_tbl.build_with(value);
            Ok(ast::Term::Literal(c, Literal::F64(offset, value)))
        }
        lib_machine::Term::Float(_)
''')
    s = s.replace('                c,\n            )?', '                c,\n                false,\n            )?')
    s = s.replace('pub fn set_space_hooks(&mut self, h: Box<dyn crate::machine::space_hooks::SpaceHooks>) {\n        self.indices.space_hooks = Some(h);', 'pub fn set_space_hooks(&mut self, hooks: impl crate::SpaceHooks + \'static) {\n        self.indices.space_hooks = Some(Box::new(hooks));')
    return s
edit('src/machine/metta_install.rs', edit_install)
def edit_calls(s):
    a = s.index("    /// '$sp_hadd'(+Space")
    b = s.index('    #[inline(always)]', a)
    return s[:a]+'''    fn space_hook_input(&mut self) -> Option<(String, crate::Term)> {
        let space = self.deref_register(1);
        if space.get_tag() != HeapCellValueTag::Atom {
            return None;
        }
        let name = cell_as_atom!(space).as_str().to_string();
        let input = self.deref_register(2);
        let term = crate::Term::from_heapcell(self, input, &mut indexmap::IndexMap::new());
        Some((name, term))
    }

    /// Invoke the host add or remove callback for a term.
    pub(crate) fn sp_hadd(&mut self) {
        let Some((space, term)) = self.space_hook_input() else {
            self.machine_st.fail = true;
            return;
        };
        let Some(hooks) = self.indices.space_hooks.as_mut() else {
            self.machine_st.fail = true;
            return;
        };
        let result = match &term {
            crate::Term::Compound(name, fields) if name == "$host_remove" => match fields.as_slice() {
                [atom] => hooks.remove(&space, atom),
                _ => Err(crate::SpaceHookError::new("invalid host remove request")),
            },
            _ => hooks.add(&space, &term),
        };
        self.machine_st.fail = result.is_err();
    }

    /// Unify the output with the host's ordered snapshot of matching terms.
    pub(crate) fn sp_hmatch(&mut self) {
        let Some((space, pattern)) = self.space_hook_input() else {
            self.machine_st.fail = true;
            return;
        };
        let Some(hooks) = self.indices.space_hooks.as_mut() else {
            self.machine_st.fail = true;
            return;
        };
        let Ok(matches) = hooks.matches(&space, &pattern) else {
            self.machine_st.fail = true;
            return;
        };
        let term = crate::Term::List(matches);
        let ast = super::metta_install::space_term_to_ast(
            &self.machine_st.atom_tbl,
            &mut self.machine_st.arena,
            &term,
        );
        let Ok(value) = ast.and_then(|ast| {
            write_term_to_heap(&ast, &mut self.machine_st.heap).map_err(|err| format!("{err:?}"))
        }) else {
            self.machine_st.fail = true;
            return;
        };
        let value = self.machine_st.heap[value.heap_loc];
        unify!(self.machine_st, self.machine_st.registers[3], value);
    }

'''+s[b:]
edit('src/machine/system_calls.rs', edit_calls)
def edit_test(s):
    a = s.index('struct Mem')
    b = s.index('#[test]', a)
    s = s[:a]+'''struct Mem(Vec<Term>);

impl SpaceHooks for Mem {
    fn add(&mut self, _space: &str, term: &Term) -> Result<(), SpaceHookError> {
        self.0.push(term.clone());
        Ok(())
    }

    fn remove(&mut self, _space: &str, term: &Term) -> Result<(), SpaceHookError> {
        self.0.retain(|stored| stored != term);
        Ok(())
    }

    fn matches(&mut self, _space: &str, _pattern: &Term) -> Result<Vec<Term>, SpaceHookError> {
        Ok(self.0.clone())
    }
}

'''+s[b:]
    return (s.replace('SpaceHooks, Term', 'SpaceHookError, SpaceHooks, Term')
        .replace('Box::new(Mem(Vec::new()))', 'Mem(Vec::new())')
        .replace(r'\"foo(1)\"', 'foo(1)')
        .replace(r'\"foo(X)\"', 'foo(X)')
        .replace('Term::atom("[foo(1)]")', 'Term::list([Term::compound("foo", [Term::integer(1)])])'))
edit('tests/space_hooks.rs', edit_test)
Path(__file__).with_name('T02b-typed-hooks.patch').write_text(''.join(out))
