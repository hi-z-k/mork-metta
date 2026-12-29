# R10b: Entry Point for Compiling AST `Term` Clauses into Module `"user"`

Source inspected (read-only): `/home/hi-z-k/Projects/scryer-prolog`.

---

## 1. Call Trace: `load_module_string` / `consult_module_string` -> `CodeGenerator::compile_predicate`

1. **`Machine::load_module_string`** — `src/machine/lib_machine/mod.rs:542-545`
   ```rust
   pub fn load_module_string(&mut self, module_name: &str, program: impl Into<String>)
   ```
   Wraps `program` in `Stream::from_owned_string(...)` and calls `self.load_file(module_name, stream)`.

   - **Alternative entry `Machine::consult_module_string`** — `src/machine/lib_machine/mod.rs:548-557`
     ```rust
     pub fn consult_module_string(&mut self, module_name: &str, program: impl Into<String>)
     ```
     Places `stream` in `registers[1]` and `module_name` atom in `registers[2]`, then calls `self.run_module_predicate(atom!("loader"), (atom!("consult_stream"), 2))`.

2. **`Machine::load_file`** — `src/machine/mod.rs:294-300`
   ```rust
   fn load_file(&mut self, path: &str, stream: Stream)
   ```
   Places `stream` in `registers[1]` and `path` atom in `registers[2]`, then calls `self.run_module_predicate(atom!("loader"), (atom!("file_load"), 2))`.

3. **`Machine::run_module_predicate`** — `src/machine/mod.rs:245-292`
   ```rust
   pub(crate) fn run_module_predicate(
       &mut self,
       module_name: Atom,
       key: PredicateKey,
   ) -> std::process::ExitCode
   ```
   Looks up `module.code_dir.get(&key)` in module `loader` and enters `self.dispatch_loop()`.

4. **Prolog loader loop** — `src/loader.pl`
   - `consult_stream(Stream, PathFileName)` (`src/loader.pl:672-675`): calls `'$push_load_state_payload'(Evacuable)`, `file_load(Stream, PathFileName, Subevacuable)`, `'$use_module'(Evacuable, Subevacuable, _)`.
   - `file_load(Stream, Path)` (`src/loader.pl:127-130`) -> `file_load(Stream, Path, Evacuable)` (`src/loader.pl:147-156`) -> `file_load_init(Stream, Evacuable)` (`src/loader.pl:132-134`) -> `load_loop(Stream, Evacuable)` (`src/loader.pl:209-222`).
   - `load_loop(Stream, Evacuable)` reads each `Term` via `stream_next_term`, calls `compile_term(Term, Evacuable)` (`src/loader.pl:258-266`) -> `compile_clause(OrigTerm, ..., Evacuable)` (`src/loader.pl:516-548`), which checks `'$is_consistent_with_term_queue'/4`, enqueues via `'$clause_to_evacuable'/2` (or flushes via `'$flush_term_queue'/1`), and at `end_of_file` calls `'$conclude_load'/1` (`src/loader.pl:213`).

5. **Built-in payload & clause queueing** — `src/machine/loader.rs`
   - `Machine::push_load_state_payload` — `src/machine/loader.rs:1817-1827`
     ```rust
     pub(crate) fn push_load_state_payload(&mut self)
     ```
     Allocates `LoadStatePayload::new(self.code.len(), LiveTermStream::new(ListingSource::User))` in `self.machine_st.arena`.
   - `Machine::clause_to_evacuable` — `src/machine/loader.rs:1930-1936`
     ```rust
     pub(crate) fn clause_to_evacuable(&mut self) -> CallResult
     ```
     Calls `loader.read_and_enqueue_term(temp_v!(1), compilation_target)`.
   - `Loader::read_and_enqueue_term` — `src/machine/loader.rs:2571-2592`
     ```rust
     fn read_and_enqueue_term(
         mut self,
         term_reg: RegType,
         compilation_target: CompilationTarget,
     ) -> Result<TypedArenaPtr<LoadStatePayload<LiveTermStream>>, SessionError>
     ```
     Reads the heap value back into an AST `Term` (`self.read_term_from_heap(term_reg)`), pushes it onto `self.payload.term_stream.term_queue.push_back(term)`, and calls `self.load()`.

6. **Loader dispatch & predicate batching** — `src/machine/loader.rs`
   - `Loader::new` — `src/machine/loader.rs:483-491`
     ```rust
     pub(super) fn new(wam: &'a mut Machine, term_stream: <LS as LoadState<'a>>::TS) -> Self
     ```
   - `Loader::load` — `src/machine/loader.rs:500-506`
     ```rust
     pub(crate) fn load(mut self) -> Result<LS::Evacuable, SessionError>
     ```
     Loops `while let Some(decl) = self.dequeue_terms()? { self.load_decl(decl)?; }`, then calls `LS::evacuate(self)`.
   - `Loader::dequeue_terms` — `src/machine/loader.rs:508-531`
     ```rust
     fn dequeue_terms(&mut self) -> Result<Option<Declaration>, SessionError>
     ```
     Reads `term = load_state.term_stream.next(&composite_op_dir)?`, flushes the accumulated same-predicate queue with `self.compile_and_submit()?` when `!term.is_consistent(&load_state.predicates)`, extracts `:-` declarations, and pushes clauses onto `self.payload.predicates`.
   - `Machine::conclude_load` — `src/machine/loader.rs:1938-1952`
     ```rust
     pub(crate) fn conclude_load(&mut self) -> CallResult
     ```
     Flushes the final predicate batch when `!loader.payload.predicates.is_empty()` via `loader.compile_and_submit()?`, calls `loader.remove_module_op_exports()`, and ends with `LiveLoadAndMachineState::evacuate(loader)`.
   - *(Direct pure-Rust text-loading parallel)* `bootstrapping_compile` — `src/machine/compile.rs:27-46`
     ```rust
     pub(super) fn bootstrapping_compile(
         stream: Stream,
         wam: &mut Machine,
         listing_src: ListingSource,
     ) -> Result<(), SessionError>
     ```
     Constructs `BootstrappingTermStream`, wraps `LoadStatePayload` in `BootstrappingLoadState`, and runs `loader.load()?` where `BootstrappingLoadState::evacuate` (`src/machine/loader.rs:376-387`) itself flushes the remaining `predicates` batch.

7. **Preprocessor & WAM CodeGenerator handoff** — `src/machine/compile.rs` & `src/machine/preprocessor.rs`
   - `Loader::compile_and_submit` — `src/machine/compile.rs:2051`
     ```rust
     pub(super) fn compile_and_submit(&mut self) -> Result<(), SessionError>
     ```
     Derives `PredicateKey` from `self.payload.predicates.first()`, gathers `PredicateInfo`/`CodeGenSettings`, and calls `self.compile(...)`.
   - `Loader::compile` — `src/machine/compile.rs:1549-1582`
     ```rust
     fn compile(
         &mut self,
         key: PredicateKey,
         mut predicates: PredicateQueue,
         predicate_info: PredicateInfo,
         settings: CodeGenSettings,
     ) -> Result<CodeIndex, SessionError>
     ```
     Drains `predicates.predicates`, lowers each `Term` via:
   - `Preprocessor::try_term_to_tl` — `src/machine/preprocessor.rs:615-619`
     ```rust
     pub(super) fn try_term_to_tl<'a, LS: LoadState<'a>>(
         &mut self,
         loader: &mut Loader<'a, LS>,
         term: Term,
     ) -> Result<PredicateClause, CompilationError>
     ```
     And hands `Vec<PredicateClause>` to `CodeGenerator::new(..., indexing_specs, predicate_info, settings)` -> `cg.compile_predicate(clauses)?` (`src/machine/compile.rs:1576-1582`), appending the resulting WAM instructions into `self.wam_prelude.code` and registering `CodeIndex`.

---

## 2. `Term` AST Enum and Term Construction

### `Term` Enum (`src/parser/ast.rs:850-865`)

```rust
#[derive(Debug, Clone)]
pub enum Term {
    AnonVar,
    Clause(Cell<RegType>, Atom, Vec<Term>),
    ConsCell(Cell<RegType>, Box<Term>, Box<Term>),
    Literal(Cell<RegType>, Literal),
    PartialString(Cell<RegType>, Rc<String>, Box<Term>),
    CompleteString(Cell<RegType>, Rc<String>),
    Var(Cell<VarReg>, VarPtr),
    Stream(Cell<RegType>, Stream),
    Process(Cell<RegType>, TypedArenaPtr<Child>),
}
```

Supporting AST types in `src/parser/ast.rs`:
- `RegType` (`src/parser/ast.rs:261-271`): `Perm(usize) | Temp(usize)`, `Default` is `RegType::Temp(0)` (`Cell::default()` produces `Cell::new(RegType::Temp(0))`).
- `VarReg` (`src/parser/ast.rs:294-298, 319-323`): `ArgAndNorm(RegType, usize) | Norm(RegType)`, `Default` is `VarReg::Norm(RegType::Temp(0))`.
- `Literal` (`src/parser/ast.rs:735-743`):
  ```rust
  #[derive(Debug, Copy, Clone)]
  pub enum Literal {
      Atom(Atom),
      CodeIndexOffset(CodeIndexOffset),
      Fixnum(Fixnum),
      Integer(TypedArenaPtr<Integer>),
      Rational(TypedArenaPtr<Rational>),
      F64(F64Offset, OrderedFloat<f64>),
  }
  ```
- `VarPtr` (`src/parser/ast.rs:754-755, 811-816`) wraps `Rc<RefCell<Var>>`; `Var` (`src/parser/ast.rs:818-823`) has `Generated(usize) | InSitu(usize) | Named(Rc<String>)`.
- `Fixnum` (`src/parser/ast.rs:652-700`) represents 56-bit signed integers (`-(1 << 55)..=(1 << 55) - 1`).

### Constructing AST `Term`s

Assuming `atom_tbl = &self.machine_st.atom_tbl` and `arena = &mut self.machine_st.arena`:

1. **Atom** (e.g. `foo`):
   Using `AtomTable::build_with` (as in `src/machine/metta_install.rs:16`) or static `atom!("foo")`:
   ```rust
   Term::Literal(Cell::default(), Literal::Atom(AtomTable::build_with(atom_tbl, "foo")))
   ```
2. **Integer** (e.g. `42`):
   - Types guaranteed to fit in 56-bit `Fixnum` (`Fixnum::build_with`, `src/parser/ast.rs:659`):
     ```rust
     Term::Literal(Cell::default(), Literal::Fixnum(Fixnum::build_with(42_i32)))
     ```
   - `i64`/`u64`/`isize`/`usize` checked at runtime (`Fixnum::build_with_checked`, `src/parser/ast.rs:694`), falling back to arena `Integer` (`fixnum!`, `src/parser/ast.rs:147-153`):
     ```rust
     Term::Literal(Cell::default(), fixnum!(Literal, n_i64, arena))
     // expands to Fixnum::build_with_checked(n).map(Literal::Fixnum)
     //   .unwrap_or_else(|_| Literal::Integer(arena_alloc!(Integer::from(n), arena)))
     ```
3. **Variable** (e.g. `X`, or anonymous `_`):
   - Named variable (`VarPtr::from(&str)` at `src/parser/ast.rs:811-816`):
     ```rust
     Term::Var(Cell::default(), VarPtr::from("X"))
     ```
   - Anonymous variable (`src/parser/ast.rs:852`):
     ```rust
     Term::AnonVar
     ```
4. **Compound `f(A, B)`** (`Term::Clause` at `src/parser/ast.rs:853`):
   ```rust
   Term::Clause(
       Cell::default(),
       AtomTable::build_with(atom_tbl, "f"),
       vec![arg_a, arg_b],
   )
   ```
5. **Clause `Head :- Body`** (dispatched by `Preprocessor::try_term_to_tl` at `src/machine/preprocessor.rs:621-629` when functor is `atom!(":-")` and `terms.len() == 2`):
   ```rust
   Term::Clause(Cell::default(), atom!(":-"), vec![head, body])
   ```
6. **Conjunction `(A, B)`** (binary `","` functor, unfolded by `unfold_by_str` at `src/parser/ast.rs:908-918`):
   ```rust
   Term::Clause(Cell::default(), atom!(","), vec![goal_a, goal_b])
   ```

---

## 3. Term Supplier (`TermStream`) and Minimal In-Memory Implementation

Terms are supplied to `Loader` via the `TermStream` trait (`src/machine/term_stream.rs:27-31`):

```rust
pub trait TermStream: Sized {
    fn next(&mut self, op_dir: &CompositeOpDir) -> Result<Term, CompilationError>;
    fn eof(&mut self) -> Result<bool, CompilationError>;
    fn listing_src(&self) -> &ListingSource;
}
```

The codebase already provides the minimal in-memory implementation **`LiveTermStream`** (`src/machine/term_stream.rs:75-88, 110-125`):

```rust
pub struct LiveTermStream {
    pub(super) term_queue: VecDeque<Term>,
    pub(super) listing_src: ListingSource,
}
```

It needs only two fields (`term_queue: VecDeque<Term>` and `listing_src: ListingSource`, initialized via `LiveTermStream::new(ListingSource::User)`) and three methods:
- `next(&mut self, _: &CompositeOpDir) -> Result<Term, CompilationError>`: `Ok(self.term_queue.pop_front().unwrap())`
- `eof(&mut self) -> Result<bool, CompilationError>`: `Ok(self.term_queue.is_empty())`
- `listing_src(&self) -> &ListingSource`: `&self.listing_src`

To drive `Loader<'a, LS>` (`src/machine/loader.rs:476-506`), the loader also requires a `LS: LoadState<'a>` (`src/machine/loader.rs:243-264`) specifying:
- `type Evacuable`
- `type TS: TermStream` (`LiveTermStream`)
- `type LoaderFieldType: DerefMut<Target = LoadStatePayload<Self::TS>>`
- Methods: `new`, `evacuate`, `should_drop_load_state`, `reset_machine`, `machine_st`, `err_on_builtin_overwrite`.

Note that `LoadStatePayload::new` (`src/machine/term_stream.rs:96-108`) defaults `compilation_target` to `CompilationTarget::default()`, which is `CompilationTarget::User` (`src/machine/loader.rs:154-156`, `atom!("user")` at `src/machine/loader.rs:171-173`). Unlike `BootstrappingLoadState::evacuate` (`src/machine/loader.rs:376-387`), `LiveLoadAndMachineState::evacuate` (`src/machine/loader.rs:305-315`) does **not** flush the final `payload.predicates` batch, so an in-memory `LoadState::evacuate` must call `loader.compile_and_submit()?` when `!loader.payload.predicates.is_empty()`.

---

## 4. Code Sketch for `src/machine/metta_install.rs` (`UNTESTED`)

```rust
// UNTESTED
struct ClauseLoadState<'a>(&'a mut MachineState, LoadStatePayload<LiveTermStream>);
impl<'a> std::ops::Deref for ClauseLoadState<'a> {
    type Target = LoadStatePayload<LiveTermStream>;
    fn deref(&self) -> &Self::Target { &self.1 }
}
impl<'a> std::ops::DerefMut for ClauseLoadState<'a> {
    fn deref_mut(&mut self) -> &mut Self::Target { &mut self.1 }
}
impl<'a> LoadState<'a> for ClauseLoadState<'a> {
    type TS = LiveTermStream;
    type LoaderFieldType = Self;
    type Evacuable = ();
    fn new(st: &'a mut MachineState, p: LoadStatePayload<Self::TS>) -> Self { Self(st, p) }
    fn evacuate(mut loader: Loader<'a, Self>) -> Result<(), SessionError> {
        if !loader.payload.predicates.is_empty() {
            loader.compile_and_submit()?;
        }
        Ok(())
    }
    fn should_drop_load_state(_: &Loader<'a, Self>) -> bool { true }
    fn reset_machine(_: &mut Loader<'a, Self>) {}
    fn machine_st(s: &mut Self) -> &mut MachineState { s.0 }
    fn err_on_builtin_overwrite(_: &Loader<'a, Self>, _: PredicateKey) -> Result<(), SessionError> {
        Ok(())
    }
}

impl Machine {
    /// Compiles and installs `clauses` into module `"user"`.
    pub fn add_clauses(&mut self, clauses: Vec<Term>) {
        let mut stream = LiveTermStream::new(ListingSource::User);
        stream.term_queue.extend(clauses);
        Loader::<ClauseLoadState>::new(self, stream)
            .load()
            .expect("clause compilation failed");
    }
}
```

*(Uses `LiveTermStream::new`, `term_queue`, `Loader::new`, `Loader::load`, `Loader::compile_and_submit`, `LoadState`, and `LoadStatePayload` inside `src/machine/metta_install.rs`, which is `pub mod metta_install` under `src/machine/mod.rs:19`.)*

---

## 5. Blockers and Required Visibility Changes

1. **External crates cannot construct or pass `crate::parser::ast::Term`**:
   - `src/lib.rs:16` declares `pub(crate) mod parser;` (and `src/lib.rs:11` `pub(crate) mod atom_table;`, `src/lib.rs:14` `pub(crate) mod arena;`), while `src/lib.rs:47-49` only re-exports `machine::Machine`, `machine::config::*`, and `machine::lib_machine::*`.
   - `crate::parser::ast` is `pub mod ast;` inside `parser` (`src/parser/mod.rs:5`), and `Term` (`src/parser/ast.rs:851`), `Literal` (`736`), `Fixnum` (`576`), `VarPtr` (`755`), `Var` (`819`), `RegType` (`262`), `VarReg` (`295`) are `pub` inside `ast`, so **within `scryer-prolog`** `pub fn add_clauses(&mut self, clauses: Vec<Term>)` compiles once `metta_install.rs` imports them, **but external callers outside the crate cannot name `Term` or build terms** unless `src/lib.rs` re-exports `parser::ast::{Term, Literal, Fixnum, VarPtr, Var, RegType, VarReg}` and `atom_table::{Atom, AtomTable}` (or `add_clauses` takes `lib_machine::Term` and lowers it internally).
2. **Two distinct `Term` types exist**:
   - `crate::machine::lib_machine::Term` (`src/machine/lib_machine/mod.rs:61-80`, publicly exported at `src/lib.rs:49`) vs `crate::parser::ast::Term` (`src/parser/ast.rs:851-865`, consumed by `LiveTermStream` / `Loader` / `Preprocessor::try_term_to_tl`).
3. **`#![deny(missing_docs)]` crate lint** — `src/lib.rs:3`:
   - Any new `pub fn add_clauses` and any newly made-`pub` modules/re-exports/types must have doc comments or compilation will fail.
4. **Why `LiveLoadAndMachineState` cannot be used unmodified with `Loader::load()`**:
   - `LiveLoadAndMachineState::evacuate` (`src/machine/loader.rs:305-315`) does not call `loader.compile_and_submit()` on remaining `payload.predicates` (and `Loader::dequeue_terms` at `src/machine/loader.rs:508` is module-private `fn`, as is `Loader::compile` at `src/machine/compile.rs:1549`). Without defining a `LoadState` like `ClauseLoadState` in `metta_install.rs` (or making `dequeue_terms` `pub(super)`), `Loader::<LiveLoadAndMachineState>::new(self, stream).load()` would leave the final predicate group uncompiled.
5. **Directive/retraction/builtin guards skipped by minimal `ClauseLoadState`**:
   - In the 40-line sketch above, `err_on_builtin_overwrite` returns `Ok(())` (matching `InlineLoadState` at `src/machine/loader.rs:468-473`) rather than duplicating `LiveLoadAndMachineState::err_on_builtin_overwrite` (`src/machine/loader.rs:336-354`), and `add_clauses` assumes error-free `clauses` because the requested signature returns `()` rather than `Result<(), SessionError>` (`src/machine/machine_errors.rs:1209`).

---

STATUS: DONE | FILES CHANGED: plans/wam-core/specs/R10b-term-entry.md | COMMANDS RUN: none | TESTS: none | BLOCKERS: src/lib.rs:16 (`pub(crate) mod parser`), src/lib.rs:11 (`pub(crate) mod atom_table`), src/lib.rs:3 (`#![deny(missing_docs)]`), distinct `lib_machine::Term` (`src/machine/lib_machine/mod.rs:61`) vs `parser::ast::Term` (`src/parser/ast.rs:851`), private `Loader::dequeue_terms` (`src/machine/loader.rs:508`) and non-flushing `LiveLoadAndMachineState::evacuate` (`src/machine/loader.rs:305-315`) | NEXT ACTION: Decide whether to expose `parser::ast::Term` + constructors from `src/lib.rs` or accept `lib_machine::Term` in `Machine::add_clauses` and convert internally.
