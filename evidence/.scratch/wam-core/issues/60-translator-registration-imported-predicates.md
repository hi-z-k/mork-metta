# 60: Translator registration and imported-predicate lifecycle/precedence

Status: needs-triage
Type: task
Blocked by: None

## Problem

Both `import_prolog_function/1` and `add-translator-rule!/1` **are implemented** on the parity integration (`cc8207d`) without a WAM-Core `add_callable` API change, via load/eval pre-scanning, lowering, and prelude helpers. However, their **lifecycle and precedence** differ significantly from the VM:

- **Current WAM implementation (`cc8207d`):**
  - `import_prolog_function/1` (`src/wam/lower.rs:198-199, 2161-2185`; `src/wam/mod.rs:122-135, 353-392, 655-689`; `src/wam/prelude.pl:532-555`): pre-scans literal names into `imported_prolog_funcs` and sets `dynamic_prolog_imports` on non-literal calls; at runtime `import_prolog_function_p/2` asserts `'$imported_prolog'(Norm)` and `prolog_call_or_data_` / `prolog_call_if_imported_` dispatches dynamically imported calls. Focused tests pass in `src/wam/lower.rs:3677-3713, 3784-3860`.
  - `add-translator-rule!/1` (`src/wam/lower.rs:201-202, 454-459, 2161-2233`; `src/wam/mod.rs:128, 132, 358`; `src/wam/prelude.pl:538-539`): pre-scans **only literal** `(add-translator-rule! NAME)` forms into `translator_rules`, expanding matching `translator_eqs` during lowering (`try_expand_translator`). At runtime, `add_translator_rule_p/2` only validates the name and returns `'True'` without mutating any runtime table. Focused tests pass in `src/wam/lower.rs:3716-3781`.
- **Observed lifecycle and precedence divergences vs VM (`src/eval/prolog/builtins.rs:51-107`, `src/func.rs:288-307`, `src/eval/machine/vm/compiler.rs:839-843, 1071-1090`, `src/eval/machine/vm/run.rs:3132-3234`):**
  1. **Precedence vs MeTTa `=` definitions:** On VM, `funcs.get(fn_name, arity)` (which checks `funcs.map` native entries registered by `import_prolog_function` and `try_resolve_imported_prolog_function`) runs **before** `lookup_user_clauses` (`run.rs:3132` vs `3233`), so an imported Prolog function shadows a MeTTa `=` definition of the same name/arity. On WAM, `Lowerer::body` checks `self.defs` (`src/wam/lower.rs:506-543`) **before** `self.imported` (`544`) and `self.allow_dynamic_imports` (`554`), so MeTTa `=` definitions shadow imported Prolog predicates.
  2. **Registration timing & already-compiled callers:** On VM, both builtins mutate runtime tables (`imported_prolog_funcs` / `funcs.map` and `translator_rules` + `funcs.invalidate_caches()`), so calling a predicate *before* `import_prolog_function` runs leaves it unreduced while later calls see it dynamically (and `FN_BYTECODE_CACHE` in `run.rs` interacts with runtime `add-translator-rule!` invalidation). On WAM, literal `import_prolog_function` and `add-translator-rule!` are pre-scanned across the `load`/`eval` input before lowering, so calls earlier in the same `load` already compile as imported/expanded; conversely, already-compiled `machine` clauses from an earlier `load` are not recompiled if a later `load`/`eval` adds a literal import or translator rule, and non-literal `(let $n r (add-translator-rule! $n))` validates without registering `r`.
  3. **Macro expansion precedence & interaction:** WAM checks `BUILTINS` -> `try_expand_translator` -> `defs` -> `imported` (`lower.rs:449-546`); VM `VMCompiler::compile` checks inline special forms -> `try_expand_translator_rule` (`compiler.rs:839-843`, backed by `lookup_user_clauses` rather than `translator_eqs`) -> general call.
  4. **Duplicate imports / arity checks / removal:** VM queries `ops::current_arities` and registers `arity - 1` native entries; WAM does not inspect Scryer arities at import time (`'$imported_prolog'` and `self.imported` are name-only). Neither backend supports un-importing/removal.

## Evidence provenance

- Historical pre-implementation audit (preserved for context): `.scratch/wam-core/wam-prolog-bridge-parity-audit.md` sections 1 & 5 and `.scratch/wam-core/vm-feature-inventory.md` sections 2.2, 3.1, 8, which originally concluded `import_prolog_function` lacked a WAM implementation and proposed `Machine::add_callable`; that recommendation was bypassed on the parity stack via lowering + prelude (`cc8207d`).
- Parity checkpoint `cc8207d` / WAM-Core `82d2901`:
  - WAM: `src/wam/lower.rs:198-203, 449-584, 2161-2233, 3677-3860`; `src/wam/mod.rs:122-135, 353-392, 655-689`; `src/wam/prelude.pl:518-555`.
  - VM: `src/eval/prolog/builtins.rs:51-107`; `src/func.rs:189-213, 288-307`; `src/eval/machine/vm/compiler.rs:839-843, 1071-1090`; `src/eval/machine/vm/run.rs:3132-3234`.

## Decision needed

Record the canonical lifecycle and precedence contract between VM and WAM (no WAM-Core `add_callable` API change is needed unless runtime recompilation or removal requires one):
1. Precedence when an imported Prolog predicate shares name/arity with a MeTTa `=` definition (VM native-first vs WAM `defs`-first).
2. Visibility and ordering: pre-scan vs runtime execution order within a file, across separate `load()`/`eval()` calls (already-compiled callers), and whether dynamic `(add-translator-rule! $var)` must be supported or rejected.
3. Translator/cache semantics (`FN_BYTECODE_CACHE` on VM vs static lowering on WAM), duplicate-import idempotence, and whether imported predicates can participate in translator expansion or removal.

## Acceptance checks

- [ ] Record the canonical precedence and lifecycle decisions for `import_prolog_function` and `add-translator-rule!` across VM and WAM.
- [ ] Add VM/WAM parity tests for name/arity collision with `=` definitions, registration before and after caller load/eval, duplicate import idempotence, and dynamic argument handling.
- [ ] Add VM/WAM parity tests for translator-rule expansion order, cache invalidation / re-evaluation, and interaction with imported predicates.
- [ ] Fix any agreed divergences (or reject unsupported dynamic forms such as dynamic `add-translator-rule!` clearly instead of silently returning `True` without registering).
- [ ] No golden regression from 94 PASS / 1 FAIL / 8 TIMEOUT; existing WAM unit tests continue to pass.
