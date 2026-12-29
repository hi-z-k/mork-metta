# Ticket 21 Independent Read-Only Semantic Review (Stage A + Stage B)

- **Targets reviewed (read-only; zero source modifications)**:
  - Core candidate: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/peano-core` vs pinned baseline `/home/hi-z-k/.cargo/git/checkouts/wam-core-03516ece8f005bd6/82d2901` (`82d2901fbfd72a4cdb905237edfa822bfff82127`).
  - App candidate: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/peano-integration` vs pinned app baseline `cc8207d99963e7df27ca7601e67c9ee8a59efa97`.
  - Patches reviewed in full:
    - `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket21/benchmark/patches/a_plus_b-core-vs-82d2901.patch` (1,507 lines)
    - `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket21/benchmark/patches/a_plus_b-app-vs-cc8207d.patch` (1,091 lines)
    - `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket21/benchmark/patches/baseline-app-vs-cc8207d.patch` (23 lines)
    - `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket21/peano-core-combined-a-plus-b.patch`, `peano-core-stage-a-only.patch`, `stage-b-writer-peano-core.patch`, `peano-integration-stage-a.patch`.
- **Binaries & test artifacts exercised**:
  - Benchmark binaries under `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket21/benchmark/bin/`: `mork-metta-baseline`, `mork-metta-a_only`, `mork-metta-b_only`, `mork-metta-a_plus_b`.
  - Prebuilt release test binaries under `peano-core/target/release/deps/space_hooks-0102f50e501d5431` and `peano-integration/target/release/deps/{mork_metta-a364ced4a8e50333,peano_core_space_hooks-4cd95e01061e58ab,wam_metta-0c2575170661b37b}`.
  - Differential repro runner and output log saved in this directory: `run_diff_repros.py` and `diff_repros.log`.

---

## 1. Executive Verdict

- **No semantic divergence observed between `mork-metta-baseline` and `mork-metta-a_plus_b` (or `a_only` / `b_only`) across 13 multi-probe differential `.metta` suites** (`diff_repros.log`). Every probe that exited `0` or threw a `$space_error` / Prolog error produced identical exit codes, `stdout`, and `stderr` across all four binaries.
- **Concrete semantic & safety concerns identified by code inspection (with differential confirmation where reproducible)**:
  1. **Empty symbol `Term::Atom("")` accepted by `exact_ground_symbol` (`peano-integration/src/wam/mork_space.rs:76-90`)**: `exact_ground_symbol("")` does not reject empty strings, so `Term::Atom("")` enters `MorkSpace::contains_exact_atom` (`peano-integration/src/space/core.rs:272-279`). In `mork-expr` (`/home/hi-z-k/.cargo/git/checkouts/mork-167f07d1dd6a17d8/47694d1/expr/src/lib.rs:121-122, 132`), `Tag::SymbolSize(0)` encodes to `0b1100_0000` (`0xC0`), which **has a `debug_assert!(s > 0 && s < 64)` panic in debug builds** and **aliases `Tag::NewVar` (`$`) in release builds** (`diff_repros.log` Case 04: querying `once(match &self $e $e)` with empty Prolog atom `''` hits a stored variable `$stored_var`). Although `baseline` shares this underlying MORK encoding defect on `match_atoms`, Stage A extends the fast path into `contains_exact` without filtering `s.is_empty()`.
  2. **Cyclic terms panic in `Term::from_heapcell` before hook dispatch (`peano-core/src/machine/lib_machine/mod.rs:202-226`)**: Both `baseline` (`sp_hmatch` -> `space_hook_input`) and `a_plus_b` (`sp_hexists` -> `space_hook_input`) pass cyclic terms such as `X = [a|X]` through `stackful_post_order_iter` -> `Term::from_heapcell`, panicking at `lib_machine/mod.rs:226:49` (`called Option::unwrap() on a None value`; `diff_repros.log` Case 12).
  3. **Latent pre-existing defects preserved in the `TermWriter::write_nodes` refactor (`peano-core/src/read.rs:292-401`)**: Not triggered by `write_host_match_list`, but affects `write_term_to_heap` (`peano-core/src/read.rs:83-92`):
     - `WriteNode::External(value)` (`read.rs:343`) does not call `self.push_cell(value)` when `root == true` (pre-existing omission for root `Stream`/`Process`).
     - `WriteNode::Anonymous` (`read.rs:362`) inserts `VarKey::AnonVar(h)` keyed by `h = self.heap.cell_len()`, which does not advance between sibling anonymous variables inside a compound term, overwriting earlier entries in `var_dict` (pre-existing from `82d2901` `read.rs:230-232`).
  4. **Explicit verification limitations**: Several Stage A / Stage B error and corner paths could not be triggered via `--wam` CLI binaries alone (e.g., `FiniteMemoryInHeap` OOM, `ExceededMaxArity` and `HostTerm::Rational`/`HostTerm::String` fallback inside `sp_hmatch`, and debug-mode `Tag::SymbolSize(0)` panics); see Section 5.

---

## 2. Substantive Diff Summary

### 2.1 `peano-core` (`82d2901` -> `peano-core`)
- **Stage A (`SpHExists` / `$sp_hexists/3`)**:
  - `build/instructions_template.rs:420-421`, `src/instructions.rs:1047, 1317`, `src/machine/mod.rs:202, 490`, `src/machine/dispatch.rs:4510-4517`: registers `CallSpHExists` / `ExecuteSpHExists` (`$sp_hexists/3`).
  - `src/machine/space_hooks.rs:46-58`: adds `SpaceHooks::contains_exact(&mut self, _space: &str, _pattern: &Term) -> Result<Option<bool>, SpaceHookError>` with default `Ok(None)`.
  - `src/machine/system_calls.rs:7597-7620`: `Machine::sp_hexists` reads `(space, pattern)` via `space_hook_input()`, sets `fail = true` if input invalid or `space_hooks` unset, maps `Ok(Some(true))` -> `yes`, `Ok(Some(false))` -> `no`, `Ok(None)` -> `fallback`, and `Err(err)` -> `throw_space_error(&err.to_string())`, then unifies `registers[3]`.
  - `src/machine/metta_install.rs:168`: doc comment update; `tests/space_hooks.rs:1139-1507`: Stage A unit tests.
- **Stage B (Direct Heap Writer for `sp_hmatch`)**:
  - `src/read.rs:83-401`: extracts shared `TermWriter<'a, D>` + `WriteNode<K>` + `VarSlotMap<K>` used by both `write_term_to_heap` and new `write_host_match_list(rows, atom_tbl, arena, heap)`.
  - `src/machine/system_calls.rs:1200-1206, 7539-7593`: `Machine::sp_hmatch` calls `write_host_match_list`; falls back to `space_term_to_ast` + `write_term_to_heap` on `HostMatchWriteError::UnsupportedTerm`; throws resource error on `CompilationError::FiniteMemoryInHeap` or `$space_error` on other `CompilationError`s; drops `Vec<Term>` iteratively via `drain_host_terms_iterative`.
  - `tests/space_hooks.rs:887-1129`: Stage B unit tests.

### 2.2 `peano-integration` (`cc8207d` -> `peano-integration`)
- `Cargo.toml:20`, `Cargo.lock`: switches `wam-core` dependency to `{ path = "../peano-core", optional = true }`.
- `src/space/core.rs:36-43, 51`: adds `MorkSpace::contains_exact_atom(&self, atom: &Atom) -> Result<bool, String>` using `MORK_SPACE_ENCODE_BUF` and a single read lock (`inner.btm.get_val_at(&buf[..len]).is_some()`); bumps `approx_size(Atom::Num(_))` from `32` to `65` to fit 63-byte integers + tag byte.
- `src/wam/mork_space.rs:51-154`: implements `MorkHooks::contains_exact`, restricting to `Term::Atom`, `Term::Integer`, nested `Term::List`, and non-empty `Term::String`, bounded by `MAX_EXACT_SYMBOL_BYTES = 63`, `MAX_EXACT_LIST_ARITY = 16_383`, `MAX_EXACT_DEPTH = 256`, and verified with a round-trip check `space_term(&atom, 0) == Ok(expected)`.
- `src/wam/prelude.pl:286-291`: adds `space_match_exact_/3` (`space_resolve_`, `space_reference_`, `'$sp_hexists'`, branching on `Status == yes`, `Status == no`, or fallback `'$sp_hmatch'`).
- `src/wam/lower.rs:1792-1828`: `b_once` calls `try_lower_once_exact_match`, lowering only direct `(once (match SPACE $Var $Var))` where pattern and template are identical `$`-variables.
- `src/wam/mork_space.rs:282-698`, `src/wam/lower.rs:2758-2893`, `src/wam/mod.rs:815-1089`: Stage A unit and instrumented end-to-end tests. (Note: `tests/peano_core_space_hooks.rs` also exists in `peano-integration` outside `cc8207d`.)

---

## 3. Stage A Semantic Audit (`contains_exact` / `space_match_exact_`)

| Dimension | Mechanism & Code Reference | Finding / Parity Assessment | Differential Repro |
|---|---|---|---|
| **Character lists vs `Term::String`** | `Term::from_heapcell` (`lib_machine/mod.rs:224-267, 349-368`) folds proper lists of 1-char atoms into `Term::String`, while MeTTa `"..."` strings lower to `Term::Compound("$str", [Term::Atom(...)])` (`lower.rs:339`). `exact_ground_atom_inner` (`mork_space.rs:132-151`) splits non-empty `Term::String` into 1-char `Atom::Sym` items validated by `exact_ground_symbol` and checks `space_term(&atom, 0) == Ok(expected)`; `$str(...)` and `""` return `None`. | **Sound parity** for all tested Peano, ASCII, Unicode, digit-containing, `$`-containing, and NUL-containing char lists vs genuine strings. | Cases `01`, `02` (`MATCH` across all 4 bins). |
| **Atoms symbol encoding** | `exact_ground_symbol` (`mork_space.rs:76-90`) rejects `"[]"`, `$`-prefix, `len > 63`, `parse_decimal_sym`, `is_mork_integer_sym`, and `Atom::sym(s)` canonicalizations (`"True"` -> `"true"`, `"False"` -> `"false"`). | **Concern (empty atom `""`)**: `exact_ground_symbol("")` accepts `""`, which `encode_atom_inner` writes via `write_symbol(b"")` as `0xC0` (`Tag::NewVar` in release; `debug_assert!(s > 0)` panic in debug). Baseline `match_atoms` has the same `0xC0` bug, so release binaries agree (`Case 04`), but Stage A exposes `contains_exact` to it too. Other special symbols (`+42`, `1_000`, `007`, `-0`, `True`, `true`, `[]`, `"hello"`, 63/64-byte symbols) match baseline. | Cases `03`, `04` (`MATCH` in release; Case `04` exposes `''` matching stored `$stored_var`). |
| **Numeric equivalence** | `Term::Integer` checked for `to_string().len() <= 63` (`mork_space.rs:107-115`); `Term::Float`, `Term::Rational`, `Term::Compound("$dec", _)`, and numeric-looking `Term::Atom` fall back (`Ok(None)`). `canonical_decimal(1.0) == "1"` (`lower.rs:21-36`) causes `(n 1.0)` in MeTTa to match `(n 1)` in MORK in baseline; `a_plus_b` falls back for `Term::Compound("$dec", _)` and `Term::Float` and preserves parity. | **Sound parity** for `i64`, bigints (`2^100`, `-2^100`, 63-byte, 64-byte), floats, and canonical decimals (`1.5`, `1.50`, `0.0`, `-0.0`, `1.0`). | Case `05` (`MATCH`). |
| **Variables** | `Term::Var(_)` at root or nested returns `Ok(None)` (`mork_space.rs:151`). Stored open atoms (`(open_fact $v)`, `(dup_fact $x $x)`) are not matched by ground `MorkSpace::match_atoms` (`core.rs:434-457`) either; both baseline and `a_plus_b` return `[]` for ground queries against stored variables and fall back for open queries. | **Sound parity**. | Case `06` (`MATCH`). |
| **Compound terms & 0-arity** | `Term::Compound(_, _)` unconditionally returns `Ok(None)` (`mork_space.rs:151`), separating `$str`, `$dec`, `$gnd`, `[|]`, `.`, and arbitrary compounds. MeTTa `()` is `Term::List([])` (`lib_machine/mod.rs:336-337`) -> `Atom::Expr([])`. | **Sound parity**. | Cases `01`, `03`, `06` (`MATCH`). |
| **Missing spaces** | `contains_exact` (`mork_space.rs:52-57`) checks `exact_ground_atom(pattern)` before `self.spaces.get(space)`: ineligible terms return `Ok(None)` (falling back to `sp_hmatch`, which returns `[]` on missing spaces before calling `space_expr`); eligible terms return `Ok(Some(false))` -> `fail`. | **Sound parity**; missing space never errors even on malformed `$dec`/`$str`/`$gnd` patterns. | Cases `07`, `08` (`MATCH`). |
| **Aliases & mutations** | `space_match_exact_` (`prelude.pl:287`) runs `space_resolve_(S0, S), space_reference_(S)` before `'$sp_hexists'`, handling `bind!` aliases, non-space rejection, `superpose` over spaces, and live `add-atom`/`remove-atom` mutations under `RwLock::read()`. | **Sound parity**. | Case `07` (`MATCH`). |
| **Output bound/unbound** | `try_lower_once_exact_match` (`lower.rs:1802-1828`) lowers only `(once (match SPACE $Var $Var))` (`pat_sym == tmpl_sym`). `space_match_exact_` (`prelude.pl:288-290`) unifies `Out = P` in both `yes` and `fallback` paths, matching `Lowerer::body(tmpl, out)` (`lower.rs:527-528`). | **Sound parity** for unbound `Out`, matching bound `Out`, failing bound `Out`, and cross-representation `Float` vs `$dec` bindings (`let`). | Case `07` (`MATCH`). |
| **Cycles & depth** | Depth > `MAX_EXACT_DEPTH` (256) or list arity > `MAX_EXACT_LIST_ARITY` (16,383) returns `Ok(None)` -> fallback. `Term::String` checks `depth + 1 > MAX_EXACT_DEPTH`, matching a 1-level `Term::List` of atoms. | **Shared pre-existing cyclic-term panic**: `X = [a|X]` panics in `Term::from_heapcell` (`lib_machine/mod.rs:226:49`) in both `baseline` and `a_plus_b`. Depth 255/256/257 and arity 255/256 match baseline. | Cases `11`, `12` (both panic at `lib_machine/mod.rs:226:49`). |
| **Fallback error ordering** | Invalid space reference fails at `space_reference_` before `$sp_hexists` (`prelude.pl:287`). Missing space + malformed compound returns `Ok(None)` -> `sp_hmatch` sees missing space -> fails (`[]`). Existing space + malformed compound returns `Ok(None)` -> `sp_hmatch` -> `space_expr` throws `malformed decimal term: bogus` / `malformed string term`. | **Sound parity**. | Cases `08`, `09`, `10` (`MATCH`). |

---

## 4. Stage B Semantic Audit (`write_host_match_list` / `TermWriter::write_nodes`)

| Dimension | Mechanism & Code Reference | Finding / Parity Assessment | Verification Source |
|---|---|---|---|
| **Direct writer heap allocation** | `write_host_match_list` (`read.rs:166-244`) streams `HostNode` BFS nodes into `TermWriter::write_nodes` (`read.rs:292-401`), pushing directly to `MachineState.heap` without intermediate `ast::Term` allocation (`space_term_to_ast`) or `breadth_first_iter`. `drain_host_terms_iterative` (`system_calls.rs:1200-1206`) avoids recursive drop overflow. | **Sound**: Queue ordering (`VecDeque` FIFO for both `HostNode` and `SubtermDeque` with front-push on `arity > 1`) matches BFS parent-slot layout. | `space_hooks` (`14/14`), `peano_core_space_hooks` (`7/7`), `diff_repros` Case `13`. |
| **Failure rollback** | Pre-validation (`read.rs:173-185`) checks `HostTerm::Rational | HostTerm::String` iteratively before mutating `heap`, `arena`, or `atom_tbl`. On `CompilationError` inside `write_nodes`, `heap.truncate(start)` (`read.rs:240`) resets `heap.inner.byte_len` (`heap.rs:995-998`). Backtracking after failed `unify!` restores `H` via WAM trail/choicepoint rollback. | **Note**: On post-validation `CompilationError` (`ExceededMaxArity` / `FiniteMemoryInHeap`), `heap` is rolled back cleanly (improving on baseline `write_term_to_heap`), while `arena` (`f64_tbl` / bigints) and `atom_tbl` entries from earlier rows remain allocated (unreachable; identical to baseline `space_term_to_ast`). | `space_hook_snapshot_unsupported_fallback_and_max_arity_error` (`tests/space_hooks.rs:1066-1128`), Case `13`. |
| **Variable identity across rows** | `MorkHooks::matches` tags each row's variables as `A{index}_{name}` (`mork_space.rs:203`) where `name` starts with `$`, preventing cross-row collision while preserving intra-row identity. `TermWriter::new(heap, FxHashMap::default())` scopes `var_dict` per `sp_hmatch` call (`read.rs:237`). | **Sound parity** with `space_term_to_ast` (`VarPtr::from(name.as_str())`), including generic hooks intentionally sharing `Term::Var(name)` across rows. | `space_hook_snapshot_preserves_order_and_variable_identity`, Case `13`. |
| **Compound / list identity** | `HostTerm::List` normalizes to `HostNode::List` (`read.rs:190-199`); `HostTerm::Compound("[|]", [h, t])` maps to `WriteNode::Pair` (`read.rs:201-203`); other non-empty compounds map to `WriteNode::Compound`. | **Sound parity** for proper lists, empty lists, `[|]` improper lists, and `.` compounds. | `space_hook_snapshot_preserves_improper_list_and_numeric_cells`, Case `06`. |
| **List / string representation** | `HostTerm::String` triggers `UnsupportedTerm` in pre-validation (`read.rs:176`), falling back to `space_term_to_ast` -> `Err("unsupported term kind")` -> `$space_error('unsupported term kind')`. | **Sound parity**. | `space_hooks_invalid_input_and_snapshot_errors` (`peano_core_space_hooks.rs:210-237`). |
| **Memory errors** | `CompilationError::FiniteMemoryInHeap(err)` triggers `heap.truncate(start)` (`read.rs:240`) and `self.machine_st.throw_resource_error(err)` (`system_calls.rs:7582-7585`). | **Unreproduced at runtime** (see Section 5); verified by code inspection only. | Code inspection (`read.rs:239-242`, `system_calls.rs:7582-7585`). |
| **0-arity terms** | `HostTerm::Compound(name, [])` emits `WriteNode::Literal(Atom)` directly in the slot (`read.rs:204-205`), avoiding baseline's 1-cell `heap_loc -> Atom` indirection. `WriteNode::Compound(name, 0)` (used by `write_term_to_heap`) fixes baseline's redundant `(0, h+2)` queue push (`read.rs:328`). | **Sound**: `Atom` cell and dereferenced `HeapLoc -> Atom` are indistinguishable in WAM deref/unification/inspection. | `space_hook_snapshot_handles_zero_arity_compound_and_nested_terms`, Case `06`. |
| **Snapshot semantics** | `hooks.matches` returns the full `Vec<Term>` snapshot before `write_host_match_list` writes it; mutations during `member/2` backtracking do not alter the returned list (`Case 13`). | **Sound parity**. | `space_hook_snapshot_preserves_duplicates_and_isolation_across_mutations`, Case `13`. |

---

## 5. Verification Executed & Explicit Limitations

### 5.1 Commands Run and Observed Results
1. **Differential repros (`baseline` vs `a_only`, `b_only`, `a_plus_b`)**:
   - Command: `python3 /home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket21/review/run_diff_repros.py`
   - Observed: 12/13 suites (`01`..`11`, `13`) matched byte-for-byte on `rc`, `stdout`, and `stderr` across all 4 binaries; suite `12` (`12_cyclic_term_shared_panic`) panicked identically (`rc=101`) at `peano-core/src/machine/lib_machine/mod.rs:226:49` across all 4 binaries (diff only in temp build path / thread ID).
2. **Prebuilt Rust test binaries (run from `peano-integration` root)**:
   - `peano-core/target/release/deps/space_hooks-0102f50e501d5431`: `14 passed; 0 failed` (`0.90s`).
   - `peano-integration/target/release/deps/mork_metta-a364ced4a8e50333 wam`: `42 passed; 0 failed` (`9.63s`).
   - `peano-integration/target/release/deps/peano_core_space_hooks-4cd95e01061e58ab`: `7 passed; 0 failed` (`0.50s`).
   - `peano-integration/target/release/deps/wam_metta-0c2575170661b37b`: `31 passed; 0 failed` (`3.93s`).

### 5.2 Concrete Verification Limitations (Not Reproducible via CLI Binaries)
- **`FiniteMemoryInHeap` in `write_host_match_list` (`peano-core/src/read.rs:239-242`, `system_calls.rs:7582-7585`)**: Triggering `AllocError` in `InnerHeap::grow()` (`peano-core/src/machine/heap.rs:62-95`) requires `alloc::realloc` to return null (process OOM). This path was reviewed by code inspection rather than reproduced live.
- **`ExceededMaxArity` and `HostTerm::Rational` / `HostTerm::String` fallback inside `sp_hmatch` via `--wam` CLI**: `MorkHooks::matches` (`peano-integration/src/wam/mork_space.rs:34-49, 200-220`) always emits `Term::List` for expressions and never constructs `Term::Compound` of arity > 1, `Term::Rational`, or `Term::String`. Consequently, these `sp_hmatch` fallback/error paths are only exercised by the custom-hook Rust tests in `peano-core/tests/space_hooks.rs` (`space_hook_snapshot_unsupported_fallback_and_max_arity_error`), not by `--wam` MeTTa inputs.
- **Debug-mode panic on `Term::Atom("")` (`mork-expr` `Tag::SymbolSize(0)`)**: The prebuilt benchmark and test binaries are `--release` builds (where `debug_assert!(s > 0 && s < 64)` in `mork_expr::item_byte` is disabled). The debug-build panic on `contains_exact` with `Term::Atom("")` is inferred from reading `/home/hi-z-k/.cargo/git/checkouts/mork-167f07d1dd6a17d8/47694d1/expr/src/lib.rs:122` and was not executed on a debug binary.
- **`WriteNode::External` at root & `WriteNode::Anonymous` `var_dict` collision (`peano-core/src/read.rs:343, 362`)**: Identified by reading `TermWriter::write_nodes`; unreachable from `write_host_match_list` and not tested against `write_term_to_heap` callers.
