# WAM Prolog Bridge Parity Audit — Ticket 055

**Repository:** `/home/hi-z-k/Projects/mork-metta-wam-integration`
**Scope:** Read-only comparison of VM Prolog bridge vs WAM Prolog bridge coverage
**Ticket:** 055 — Define WAM parity for the Prolog bridge and other VM features

---

## 1. Can `import_prolog_function/1` be implemented without WAM-Core API changes?

**No.** Here is why:

### VM implementation (`src/eval/prolog/builtins.rs:51-64`)

`import_prolog_function/1` takes a predicate name, queries `ops::current_arities(&name_str)` from Scryer Prolog to discover all arities, then registers each arity (minus 1) as a native MeTTa function via `register_imported_prolog_function`. The registered function calls `ops::call_function(&functor_name, call_args)` at runtime to invoke the Prolog predicate. This **mutates `FnTable.imported_prolog_funcs` and `FnTable` function table at runtime**.

### WAM architecture (why it cannot be replicated without WAM-Core changes)

| Aspect | VM | WAM |
|--------|-----|-----|
| Function registration | Runtime, via `FnTable.imported_prolog_funcs` | Compile-time only, via `Wam::load` → `self.machine.add_clauses` |
| Function storage | `FnTable` with dynamic insertion | `defs: HashMap<String, Vec<usize>>` + Prolog clauses compiled at load time |
| Runtime function addition | Supported | Not supported |
| Callable symbol resolution | `FnTable` lookup at call time | Lowered to Prolog clauses at load time |

WAM compiles all MeTTa functions to Prolog clauses during `Wam::load()` (`src/wam/mod.rs:69-270`). There is no runtime mechanism to register a new callable function after `load()` completes. The `defs` map and `dynamic` vec are populated only during `load()`. There is no `FnTable` equivalent in WAM, and no mechanism to insert a new callable predicate into the running machine after construction.

The `HostCallHooks` trait (`src/machine/host_call_hooks.rs` in WAM-Core, exposed via `Machine::set_host_call_hooks` at `src/wam/mod.rs:52`) is already used by `PyHostHooks` for Python bridging (`src/wam/python.rs`). It is a **host-to-WAM** callback mechanism (WAM calls out to Python), not a **WAM-to-Prolog** function registration mechanism. It cannot be repurposed to register a Prolog predicate as a callable MeTTa function because WAM has no runtime function table to insert into.

**Conclusion:** `import_prolog_function/1` cannot be implemented in MORK without a WAM-Core API change that adds runtime function registration (e.g., a `Machine::add_callable` method or equivalent).

---

## 2. Complete Builtin Comparison

| Builtin | VM | WAM | Status |
|---------|-----|-----|--------|
| `Predicate/1` | `src/eval/prolog/builtins.rs:15-18` | `src/wam/lower.rs:125`, `src/wam/lower.rs:1375-1392` | Complete |
| `callPredicate/1` | `src/eval/prolog/builtins.rs:19-30` | `src/wam/lower.rs:126-128`, `src/wam/prelude.pl:463-465` | Complete |
| `succeedsPredicate/1` | `src/eval/prolog/builtins.rs:31-38` | `src/wam/lower.rs:129-131`, `src/wam/prelude.pl:467-469` | Complete |
| `assertzPredicate/1` | `src/eval/prolog/builtins.rs:39-42` | `src/wam/lower.rs:132-134`, `src/wam/prelude.pl:471-473` | Complete |
| `retractPredicate/1` | `src/eval/prolog/builtins.rs:43-50` | `src/wam/lower.rs:135-137`, `src/wam/prelude.pl:475-477` | Complete |
| `import_prolog_function/1` | `src/eval/prolog/builtins.rs:51-64` | **NOT IMPLEMENTED** | GAP |
| `add-translator-rule!/1` | `src/eval/prolog/builtins.rs:65-73` | **NOT IMPLEMENTED** | GAP |
| `translatePredicate` | `src/eval/machine/vm/compiler.rs:812-834` + `run.rs:2343-2385` | `src/wam/lower.rs:122-124`, `src/wam/lower.rs:1338-1372` | Partial (arithmetic only) |

### Feature gating

| Feature | VM | WAM |
|---------|-----|-----|
| `prolog-bridge` | `dep:dlopen2` (SWI-Prolog), `cargo.toml:38` | Not present |
| Feature-gated builtins | All 7 prolog bridge builtins | None — all always compiled |
| `prolog_available()` | `src/lib.rs:22-36`, feature-gated | N/A |

---

## 3. `translatePredicate` Gap Detail

| Aspect | VM | WAM |
|--------|-----|-----|
| **Supported goals** | Arbitrary Prolog goals via `eval_translate_predicate_atom` (SWI-Prolog) | Only `(is X E)` and `(+|-|* A B C)` |
| **Variable binding** | Free variables marshaled in/out via `free_vars_map` | Variables bound via Prolog unification goals |
| **Multiple solutions** | `threaded_combinations` over argument sets | Only one result per call (`unify(out, [])`) |
| **Exceptions** | Prolog exceptions propagate | Unsupported goals return `Ok(false)` → fall through to generic call → likely error |
| **Feature-gated** | Yes (`prolog-bridge`) | No |
| **Parity** | Full | **Partial** |

**WAM lowering** (`src/wam/lower.rs:1338-1372`): Only handles `(is X E)` and `(+|-|* A B C)`. Any other goal returns `Ok(false)`, which causes the lowering to fall through to generic application — likely producing an "unknown procedure" error rather than a clean Prolog exception.

---

## 4. Recommended Next Feature: Extend `translatePredicate` to Support `member/2`

### Why this feature

`translatePredicate` is the one remaining bridge builtin that can be extended **without WAM-Core API changes**, because WAM **is** Scryer Prolog — any Prolog builtin can be lowered to a Prolog term. `member/2` is one of the most commonly used Prolog predicates and is trivially supported by Scryer.

### Affected files and symbols

| File | Symbol | Change |
|------|--------|--------|
| `src/wam/lower.rs` | `b_translate_predicate` (line 1339) | Add `("member", [x, list]) => Term::Compound("member".into(), vec![x, list])` to the goal match |
| `tests/wam_metta.rs` | New test function | Add tests for `translatePredicate` with `member/2` |

### Data flow

1. User writes `(translatePredicate (member $x (1 2 3)))` in MeTTa
2. `lower.rs` `b_translate_predicate` matches `op == "member"`, `vals == [x, list]`
3. Lowers `$x` and `(1 2 3)` to Prolog terms `x_var` and `list_term`
4. Generates goal `Term::Compound("member".into(), vec![x_var, list_term])`
5. WAM (Scryer Prolog) executes `member(X, [1,2,3])`, binding `X` to `1`, `2`, `3` on backtracking
6. Results are collected via the existing `run_query` mechanism and returned as `Expr` values

### Acceptance tests

Add to `tests/wam_metta.rs` (or existing WAM test module):

```rust
#[test]
fn translate_predicate_member() {
    // member/2 with ground list — single solution
    let result = run_src("!(translatePredicate (member 1 (1 2 3)))");
    assert_eq!(result, vec!["[]"]);

    // member/2 with variable — multiple solutions
    let result = run_src("!(translatePredicate (member $x (1 2 3)))");
    assert_eq!(result, vec!["1", "2", "3"]);

    // member/2 with non-member — no solutions
    let result = run_src("!(translatePredicate (member 4 (1 2 3)))");
    assert_eq!(result, vec![]);

    // member/2 nested in compound — should still fail gracefully
    let result = run_src("!(translatePredicate (foo $x))");
    assert_eq!(result, vec![]); // unsupported goal → no results
}
```

Where `run_src` is a helper that runs a WAM source string and returns the collected result expressions as strings.

### Verification command

```bash
CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --release --locked --offline --features wam --test wam_metta translate_predicate_member
```

Expected: all `translate_predicate_*` tests pass; no regressions in existing `translatepredicate` golden tests.

---

## 5. Why NOT `import_prolog_function` next

| Reason | Detail |
|--------|---------|
| No runtime function table | WAM compiles all functions to Prolog clauses at `Wam::load()`; no runtime insertion mechanism |
| No `FnTable` equivalent | VM's `FnTable.imported_prolog_funcs` has no WAM counterpart |
| `defs` map is load-time only | `Wam::defs: HashMap<String, Vec<usize>>` is populated only during `load()` |
| `HostCallHooks` is host→WAM, not WAM→Prolog | Already used by `PyHostHooks` for Python; cannot be repurposed for Prolog predicate registration |

### What WOULD be needed for `import_prolog_function`

A WAM-Core API change adding something like:

```rust
pub fn add_callable(&mut self, name: &str, arity: usize, hooks: Box<dyn CallableHooks>) -> Result<(), String>;
```

Where `CallableHooks::call(&mut self, args: &[Term]) -> Result<Vec<Term>, String>` would invoke a Prolog predicate by name with given arguments. This is a significant API addition beyond the scope of a single incremental ticket.

---

## 6. Files Referenced

| File | Purpose |
|------|---------|
| `src/wam/lower.rs` | WAM lowering: BUILTINS table (lines 68-187), `b_translate_predicate` (1338-1372), `b_predicate` (1375-1392), `b_predicate_bridge` (1395+) |
| `src/wam/prelude.pl` | WAM Prolog prelude: `call_predicate_p` (463), `succeeds_predicate_p` (467), `assertz_predicate_p` (471), `retract_predicate_p` (475), `prolog_goal_term_` (484+) |
| `src/eval/prolog/builtins.rs` | VM Prolog bridge builtins: all 7 functions (lines 7-74) |
| `src/eval/machine/vm/compiler.rs:812-834` | VM `translatePredicate` compilation |
| `src/eval/machine/vm/run.rs:2343-2385` | VM `TranslatePredicate` opcode execution |
| `Cargo.toml` | Feature flags: `prolog-bridge = ["dep:dlopen2"]` (line 38) |
| `src/lib.rs:22-36` | `prolog_available()` feature-gated check |
| `src/builtins/mod.rs:20` | `register_prolog_builtins` feature-gated |
| `src/wam/mod.rs:49-52` | `Wam::new()` registers `MorkHooks` and `PyHostHooks` via `set_space_hooks` / `set_host_call_hooks` |
| `src/wam/python.rs` | `PyHostHooks` implementation of `HostCallHooks` for Python |
| `/home/hi-z-k/Projects/WAM-Core/src/machine/host_call_hooks.rs` | WAM-Core `HostCallHooks` trait definition |
| `.scratch/wam-core/issues/55-vm-feature-parity.md` | Ticket 55 specification |

## 6. Implementation update (2026-12-04)

The recommended generic `translatePredicate` slice is now implemented in the integration worktree. `b_translate_predicate` retains the existing arithmetic lowering and routes other callable literal-head goals through `translate_predicate_p/2`; the prelude converts goals with `prolog_goal_term_` and calls them nondeterministically. The focused unit test covers ordered `member/2` bindings, no-solution behavior, `append/3`, and arithmetic compatibility. Command `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta-wam-integration/target herdr-heavy cargo test --release --locked --offline --features wam wam::lower::tests::translate_predicate_generic --lib` passed (1/1), and `rustfmt --edition 2024 --check src/wam/lower.rs` passed. The full Docker golden remains 94/103 PASS, 1 FAIL, 8 TIMEOUT, 0 CRASH.

The VM-only `import_prolog_function/1` and `add-translator-rule!/1` gaps remain open. The earlier recommendation to implement only `member/2` is superseded by this generic goal path. A separate audit is checking whether WAM's existing `apply_p` dynamic predicate fallback can support imported predicate calls without a Core API change.
