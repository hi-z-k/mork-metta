# Separate Design Note: Prepared Library Image for Embedded WAM Startup

Status: **design note only** (not implemented in Ticket 16, per [16-embedded-startup.md](../issues/16-embedded-startup.md)).

## Why boot compilation still dominates after Step 2

After disabling the default `$toplevel` (`with_toplevel(":- module('$toplevel', []).\n")`), removing unused `charsio`/`between` imports from `src/wam/prelude.pl`, and deferring `library(os)` to Prolog-bridge/`os:` usage:

- Cold empty `mork-metta --wam` dropped from **381.48 ms** to **202.51 ms** (and `startup_probe` dropped from **351.15 ms** to **188.55 ms**), versus **8.47 ms** on the VM.
- Inside `startup_probe` (`probe-step1-step2`):
  - `empty_main`: **6.55 ms**
  - `notop_build` (`ops_and_meta_predicates.pl` + `builtins.pl` + `loader.pl` + `attributed_variables.pl` + `project_attributes.pl` + minimal `$toplevel`): **116.25 ms** (+109.7 ms)
  - `notop_lists_minprelude_no_os` (adds `use_module(library(lists))` + `consult_module_string("user", prelude.pl)` with `iso_ext`): **188.55 ms** (+72.3 ms for consulting `prelude.pl` and `iso_ext`)

Almost all remaining ~182 ms above `empty_main` is Prolog parsing/expansion/compilation and module-loading during `MachineBuilder::build()` and `consult_module_string("user", prelude.pl)`.

## Proposed Prepared Boot Representation (WAM-Core `82d2901`)

Inspecting `WAM-Core 82d2901` (`src/machine/mod.rs`, `src/machine/machine_state.rs`, `src/machine/machine_indices.rs`, `src/arena/alloc.rs`):

### Immutable / shareable artifacts (candidate for `Arc` / `OnceLock` template)
1. **Compiled instruction stream prefix (`Machine.code: Code`)**:
   - All compiled instructions up through `load_special_forms()` + minimal `$toplevel` + `lists` + `prelude.pl` (`user` + `builtins` + `loader` + `$atts` + `$project_atts` + `lists` + `iso_ext` + `dcgs` + `error` + `lambda` + `pairs`).
   - Note: Scryer instructions use PC-relative offsets for intra-predicate control flow and indirect `CodeIndex(CodeIndexOffset)` / `Atom` handles for cross-predicate calls and literals.
2. **Atom table base (`MachineState.atom_tbl: Arc<AtomTable>`)**:
   - Static atoms are compile-time constants (`atom!(...)`), whereas dynamically interned atoms from `prelude.pl` / stdlib live in `atom_tbl`.
   - Caution: `AtomTable` in `WAM-Core` is shared/mutable across queries (`AtomTable::build_with` inserts new atoms), OR a fresh `AtomTable` seeded with the prepared snapshot must be created per `Machine` if cross-machine atom isolation or deterministic `Atom` IDs are required (or `AtomTable` must stay thread-safe and never leak predicate definitions/global vars because `Atom` is just a symbol ID, NOT a predicate table!). Wait: if `AtomTable` is shared globally (`OnceLock`), `CodeIndex` and `IndexStore` are per-machine — **verify** `AtomTable` thread-safety (`Sync` + interior locking) and that `repeated_loader_probe_atom_count`-style diagnostics or atom GC assumptions aren't violated. Cloning a seeded `AtomTable` per `Machine` avoids cross-machine atom-table growth entirely.
3. **Static predicate/operator/module metadata (`IndexStore` template)**:
   - `code_dir`, `op_dir`, `meta_predicates`, `modules`, `indexing_specs`, `extensible_predicates`, `local_extensible_predicates`.

### Mutable / per-machine state that MUST be rebuilt or rebound per `Machine`
Reject sharing a single image directly unless every one of the following is isolated/rebound per `Machine` instance:

1. **`MachineState.arena` (`Arena`)**:
   - `arena.code_index_tbl: OffsetTable<IndexPtr>`: **MUST be cloned fresh per `Machine`**, because `CodeIndex(CodeIndexOffset)` values embedded in `Machine.code` index into `arena.code_index_tbl`, and later `Machine::add_clauses` / `assertz` / `consult` mutate `IndexPtr` entries in `code_index_tbl` (e.g., forwarding or updating predicate entry PCs). Sharing `code_index_tbl` across machines would corrupt call targets!
   - `arena.f64_tbl`: float table referenced by heap/code literals; must be seeded/cloned per `Machine` so later `F64` allocations do not race or alias.
   - `arena` slabs (`LiveLoadState`, `InactiveLoadState`, `Integer`, `Rational`, `Stream` slabs): **MUST NOT** share live `Stream` slabs, `LiveLoadState`, or `ChildProcess` handles across machines.
2. **Streams (`user_input`, `user_output`, `user_error`, `IndexStore.streams`, `IndexStore.stream_aliases`)**:
   - Built per `Machine` from `self.streams` (`StreamConfig`); cannot be shared across machines.
3. **Mutable execution state (`MachineState`)**:
   - `heap`, `stack`, `trail`, `registers`, `pdl`, `unify_tabu_list`, `ball`, `fail`, `p`, `cp`, `b`, `b0`, `e`, `attr_var_init` (must rebind `verify_attrs_loc` from `$atts:driver/2`!), `load_contexts`.
4. **Dynamic predicates & mutable globals (`IndexStore`)**:
   - `dynamic_clause_map`, `extensible_predicates`, `local_extensible_predicates` (e.g. `'$bind'/2`, `'$nspaces'/1`, `'$rule'/3`, `'$imported_prolog'/1` in `prelude.pl`), `global_variables` (`bb_put`/`bb_get` store). Cloning the template `IndexStore` ensures `m1` and `m2` start with empty dynamic tables and never share assertions or `bind!` state.
5. **RNG (`Machine.rng: StdRng::from_entropy()`)**:
   - Must be seeded freshly per `Machine` (`StdRng::from_entropy()`).
6. **Host hooks (`space_hooks`, `host_call_hooks`)**:
   - Attached per `Machine` after construction in `Wam::new()` (`MorkHooks::default()`, `PyHostHooks::default()`), so `&self` MORK spaces and Python object tables are strictly per-`Wam`.
7. **Heap/code cross-references**:
   - Verify whether `bootstrapping_compile` or `file_load` leaves any non-empty `heap` cells, `global_variables`, or `Arena` `Integer`/`Rational` slab pointers embedded directly inside compiled `Machine.code` `Instruction`s (e.g., `Literal::Integer` / `TypedArenaPtr`). Any raw `TypedArenaPtr` inside `Machine.code` pointing into `Arena` memory **cannot** be trivially `memcpy`-shared across two `Arena`s without deep-copying and remapping those arena pointers! If compiled stdlib instructions contain `TypedArenaPtr` (`Integer`/`Rational`/`F64` table indices), rejecting unsafe pointer sharing or converting `Literal`s to arena-independent/remapped representations is mandatory before implementing any snapshot cache.

## Verdict on Prepared Image
Do not implement a prepared image without auditing `Instruction` / `CodeIndex` / `TypedArenaPtr` ownership across `Machine.code` and `MachineState.arena`. First evaluate whether the ~189 ms remaining startup (down from ~381 ms) is already acceptable or if an explicit prepared-image ADR and `WAM-Core` snapshot prototype are needed.
