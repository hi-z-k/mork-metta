# T40r: MORK-hooks Research Facts

Fork: `/home/hi-z-k/Projects/scryer-prolog` (branch `mork-hooks`)
Host: `/home/hi-z-k/Projects/mork-metta` (branch `feat/wam-core`)

## 1. Building `LeafAnswer` / `Term` from a heap cell

- [x] Answered

`Term::from_heapcell` in `/home/hi-z-k/Projects/scryer-prolog/src/machine/lib_machine/mod.rs:192-196` converts a `HeapCellValue` into `scryer_prolog::Term` (which `LeafAnswer::Exception(Term)` and `LeafAnswer::LeafAnswer { bindings: BTreeMap<String, Term> }` wrap at `src/machine/lib_machine/mod.rs:31-47`).

Full signature (`src/machine/lib_machine/mod.rs:192-196`):
```rust
pub(crate) fn from_heapcell(
    machine: &mut Machine,
    heap_cell: HeapCellValue,
    var_names: &mut IndexMap<HeapCellValue, VarPtr>,
) -> Self
```

3-line excerpt (`src/machine/lib_machine/mod.rs:192-194`, `200-202`):
```rust
    pub(crate) fn from_heapcell(
        machine: &mut Machine,
        heap_cell: HeapCellValue,
```
It writes `heap_cell` into `machine.machine_st.heap[0]` (`:200`), walks it post-order with `stackful_post_order_iter::<NonListElider>` (`:202-206`), and folds heap tags (`Lis`, `Var`/`AttrVar`/`StackVar`, `F64Offset`, `Fixnum`, `Cons`, `Atom`, `PStrLoc`) onto `term_stack: Vec<Term>`.

## 2. Existing fork function building a heap term from `scryer_prolog::Term`

- [x] Answered

**none.**

`rg -n 'fn .*Term'` in `src/machine/lib_machine/` and `src/machine/mod.rs` matched only `LeafAnswer`/`Term` constructors in `src/machine/lib_machine/mod.rs` (`from_bindings` at `:51`, `list` at `:111`, `compound` at `:116`, `conjunction` at `:126`, `try_conjunction` at `:131`, `disjunction` at `:143`, `try_disjunction` at `:148`) and had 0 matches in `src/machine/mod.rs` and `src/machine/lib_machine/tests.rs`.

3-line excerpt (`src/machine/lib_machine/mod.rs:51-53`):
```rust
    pub fn from_bindings<S: Into<String>>(bindings: impl IntoIterator<Item = (S, Term)>) -> Self {
        LeafAnswer::LeafAnswer {
            bindings: bindings.into_iter().map(|(k, v)| (k.into(), v)).collect(),
```
(Note: `src/machine/metta_install.rs:66` converts `&lib_machine::Term` into `parser::ast::Term` via `fn to_ast` for clause compilation, not directly onto the WAM heap.)

## 3. Builtin registration (`sp_add`)

- [x] Answered

Grep `sp_add` over `src/` (excluding `target`) hits two files, and extending to `SpAdd` / `$sp_add` across `build/` and `src/` gives the full wiring:

- `src/machine/system_calls.rs:7337-7363` — implementation `pub(crate) fn sp_add(&mut self)`
- `src/machine/dispatch.rs:4446-4453` — dispatch table arms `Instruction::CallSpAdd` (`:4446`) and `Instruction::ExecuteSpAdd` (`:4450`)
- `src/instructions.rs:1039` and `src/instructions.rs:1304` — `Instruction::to_functor` arms `&Instruction::CallSpAdd` and `&Instruction::ExecuteSpAdd` (the `Instruction` enum itself is generated into `OUT_DIR/instructions.rs` and included at `src/instructions.rs:22`)
- `build/instructions_template.rs:404-405` — `SystemClauseType::SpAdd` with `#[strum_discriminants(strum(props(Arity = "3", Name = "$sp_add")))]` (codegen emits `Instruction::CallSpAdd`, `Instruction::ExecuteSpAdd`, and compiler `ClauseType::System` mapping)
- Prolog-side declaration `.pl` in fork `src/`: **none** (`rg -n '\$sp_' src/lib/` returned no matches; `SystemClauseType` builtins are recognized directly by the compiler and called from host `src/wam/prelude.pl:106`).

3-line excerpts:
`build/instructions_template.rs:403-405`:
```rust
    StoreGlobalVar,
    #[strum_discriminants(strum(props(Arity = "3", Name = "$sp_add")))]
    SpAdd,
```
`src/machine/dispatch.rs:4446-4448`:
```rust
                    Instruction::CallSpAdd => {
                        self.sp_add();
                        step_or_fail!(self.machine_st, self.machine_st.p += 1);
```
`src/machine/system_calls.rs:7337-7339`:
```rust
    /// '$sp_add'(+Space, +Key, +Atom): copy Atom into the native store under Key.
    pub(crate) fn sp_add(&mut self) {
        let space = cell_as_atom!(self.deref_register(1));
```

## 4. `MachineBuilder`, `build()`, and `Machine` fields

- [x] Answered

`MachineBuilder` (`src/machine/config.rs:232-235`):
- `pub(crate) streams: StreamConfig` (`src/machine/config.rs:233`)
- `pub(crate) toplevel: Cow<'static, str>` (`src/machine/config.rs:234`)
- Options methods: `with_streams` (`:254`), `with_toplevel` (`:260`)

3-line excerpt (`src/machine/config.rs:232-234`):
```rust
pub struct MachineBuilder {
    pub(crate) streams: StreamConfig,
    pub(crate) toplevel: Cow<'static, str>,
```

`MachineBuilder::build` (`src/machine/config.rs:266-285`) initializes `Machine` (`:274-285`) with:
- `machine_st` (`:275`)
- `indices: IndexStore::new()` (`:276`)
- `code: vec![]` (`:277`)
- `user_input` (`:278`), `user_output` (`:279`), `user_error` (`:280`)
- `load_contexts: vec![]` (`:281`)
- `#[cfg(feature = "ffi")] foreign_function_table: Default::default()` (`:282-283`)
- `rng: StdRng::from_entropy()` (`:284`)

3-line excerpt (`src/machine/config.rs:274-276`):
```rust
        let mut wam = Machine {
            machine_st,
            indices: IndexStore::new(),
```

`Machine` struct fields (`src/machine/mod.rs:77-88`):
- `pub(super) machine_st: MachineState` (`:78`)
- `pub(super) indices: IndexStore` (`:79`)
- `pub(super) code: Code` (`:80`)
- `pub(super) user_input: Stream` (`:81`)
- `pub(super) user_output: Stream` (`:82`)
- `pub(super) user_error: Stream` (`:83`)
- `pub(super) load_contexts: Vec<LoadContext>` (`:84`)
- `#[cfg(feature = "ffi")] pub(super) foreign_function_table: ForeignFunctionTable` (`:85-86`)
- `pub(super) rng: StdRng` (`:87`)

3-line excerpt (`src/machine/mod.rs:77-79`):
```rust
pub struct Machine {
    pub(super) machine_st: MachineState,
    pub(super) indices: IndexStore,
```

## 5. Host-side `$sp_` predicate uses in `src/wam/mod.rs` and `src/wam/prelude.pl`

- [x] Answered

- `src/wam/mod.rs`: none (no `$sp_` predicates; calls `space_put_` at `:142`, `:158`, `:172` and `space_add_` at `:181`).
- `src/wam/prelude.pl:102`: `% Atoms live in the native store ('$sp_*' builtins), bucketed by head-symbol key.` (comment)
- `src/wam/prelude.pl:104`: `sp_bucket_(S, K, A) :- '$sp_nb'(S, K, N), N > 0, N1 is N - 1, between(0, N1, I), '$sp_bget'(S, K, I, A).` (`$sp_nb`, `$sp_bget`)
- `src/wam/prelude.pl:105`: `sp_all_(S, A) :- '$sp_nall'(S, N), N > 0, N1 is N - 1, between(0, N1, I), '$sp_aget'(S, I, A).` (`$sp_nall`, `$sp_aget`)
- `src/wam/prelude.pl:106`: `space_put_(S, A) :- sp_key_(A, K), '$sp_add'(S, K, A).` (`$sp_add`)
- `src/wam/prelude.pl:110`: `    sp_key_(A, K), '$sp_nb'(S, K, N), N1 is N - 1,` (`$sp_nb`)
- `src/wam/prelude.pl:111`: `    (   N > 0, between(0, N1, I), '$sp_bget'(S, K, I, A0), A0 = A` (`$sp_bget`)
- `src/wam/prelude.pl:112`: `    ->  '$sp_bdel'(S, K, I)` (`$sp_bdel`)

3-line excerpt (`src/wam/prelude.pl:104-106`):
```prolog
sp_bucket_(S, K, A) :- '$sp_nb'(S, K, N), N > 0, N1 is N - 1, between(0, N1, I), '$sp_bget'(S, K, I, A).
sp_all_(S, A) :- '$sp_nall'(S, N), N > 0, N1 is N - 1, between(0, N1, I), '$sp_aget'(S, I, A).
space_put_(S, A) :- sp_key_(A, K), '$sp_add'(S, K, A).
```

## 6. Host-side `Space::add`-like, `stream_match_atoms`, and `Atom` -> MORK expression

- [x] Answered

Signatures in `src/space/core.rs`:
- `Space::add_atom(&self, atom: &Atom) -> Result<(), String>` (`src/space/core.rs:73`)
- `Space::add_atoms_bulk(&self, atoms: &[Atom]) -> Result<(), String>` (`src/space/core.rs:82`)
- `MorkSpace::stream_match_atoms(&self, pattern: &Pattern) -> std::sync::mpsc::Receiver<MatchResult>` (`src/space/core.rs:121`)
- `MorkSpace::add_atom(&self, atom: &Atom) -> Result<(), String>` (`src/space/core.rs:378`)
- `MorkSpace::add_atoms_bulk(&self, atoms: &[Atom]) -> Result<(), String>` (`src/space/core.rs:391`)

`src/space/store.rs`:
- Contains no `add*` or `stream_match_atoms`; only `pub fn get_atoms(funcs: &FnTable, space_ref: &Atom) -> Result<Vec<Atom>, String>` (`src/space/store.rs:7`).

3-line excerpts:
`src/space/core.rs:72-74`:
```rust
pub trait Space: Send + Sync {
    fn add_atom(&self, atom: &Atom) -> Result<(), String>;
    fn remove_atom(&self, atom: &Atom) -> Result<bool, String>;
```
`src/space/core.rs:121-123`:
```rust
    pub fn stream_match_atoms(&self, pattern: &Pattern) -> std::sync::mpsc::Receiver<MatchResult> {
        use rayon::prelude::*;
        use std::sync::mpsc::sync_channel;
```
`src/space/store.rs:7-9`:
```rust
pub fn get_atoms(funcs: &FnTable, space_ref: &Atom) -> Result<Vec<Atom>, String> {
    funcs.with_resolved_space(space_ref, |space| Ok(space.get_atoms()))
}
```

How `Atom` converts to a MORK expression:
- `Pattern::from_atom(atom: &Atom) -> Self` (`src/space/core.rs:46-53`) converts `$`-prefixed symbols to `Pattern::Var`, `Atom::Expr` recursively to `Pattern::Expr`, and ground atoms to `Pattern::Exact`.
- `MorkSpace::encode_atom_direct(atom: &Atom, inner: &mork::space::Space, buf: &mut Vec<u8>) -> Result<usize, String>` (`src/space/core.rs:230-247`) delegates to `encode_atom_inner` (`src/space/core.rs:288-347`), which encodes `Atom` into MORK expression bytes inside `buf` using `mork::space::ParDataParser::tokenizer` and `mork_expr::ExprZipper` (`write_new_var`/`write_var_ref` for `$`-vars, `write_symbol` for symbols/quoted strings/numbers/`Gnd`, `write_arity` + recursive children for `Atom::Expr`).
- `MorkSpace::encode_pattern_direct` (`src/space/core.rs:249-266`) + `encode_pattern_inner` (`src/space/core.rs:349-375`) perform the analogous encoding for `Pattern`.

3-line excerpt (`src/space/core.rs:46-48`):
```rust
    pub fn from_atom(atom: &Atom) -> Self {
        match atom {
            Atom::Sym(s) if s.starts_with('$') => Pattern::Var(s.to_string()),
```

## 7. `Cargo.toml` feature `wam` dependency on fork

- [x] Answered

Yes — `mork-metta/Cargo.toml:14` enables `dep:scryer-prolog`, which is declared by path at `Cargo.toml:23-24`.

3-line excerpt (`Cargo.toml:22-24` and `Cargo.toml:14`):
```toml
    wam = ["dep:scryer-prolog"]
```
```toml
    dlopen2 = { version = "0.8", optional = true }
    # Dev: local fork checkout (branch mork-hooks). Switch to git + rev once pushed.
    scryer-prolog = { path = "../scryer-prolog", optional = true }
```

## Historical note (2026-12-08)

These are pre-MORK-cutover research facts for the fork's space hooks. The current integration uses published WAM-Core with `src/wam/mork_space.rs`; see [40](40-mork-hooks-add-match-ground.md) and [wam-golden-parity/02](../../wam-golden-parity/issues/02-matespace.md). File references to the local Scryer fork are historical.
