# WAM VM Feature Parity Inventory

**Source of truth:** `fix/wam-golden-parity` @ `0d57d9f` ("Integrate WAM-Core with MORK space storage")
**Repository:** `/home/hi-z-k/Projects/mork-metta-wam-integration`
**Research ticket:** `/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/55-vm-feature-parity.md`
**Related tickets:** 31 (Prolog bridge), 33 (Prolog bridge ops on WAM), 32 (Python bridge), 38 (cut/once/translatePredicate golden), 05 (Python/torch on WAM)

---

## 1. Cargo Feature Gates

Defined in `/home/hi-z-k/Projects/mork-metta-wam-integration/Cargo.toml`:

| Feature | Gate | Purpose |
|---------|------|---------|
| `default` | `[]` | No optional deps |
| `profile` | `[]` | Profiling |
| `python-bridge` | `dep:pyo3` | PyO3 0.23 with `auto-initialize`; enables `py-call`, `py-eval` |
| `plugins` | `dep:libloading` | Dynamic plugin loading (`libloading` 0.8) |
| `prolog-bridge` | `dep:dlopen2` | SWI-Prolog bridge via `dlopen2` 0.8; enables `Predicate`, `callPredicate`, etc. |
| `wam` | `dep:wam-core` | WAM-Core backend pinned at `36974932...` |

**Key observation:** The `wam` feature does NOT enable `python-bridge` or `prolog-bridge`. WAM-Core is independent of both bridges.

---

## 2. VM Builtins vs WAM Lowering

### 2.1 WAM Builtin Table (implemented)

File: `src/wam/lower.rs`, lines 68-169

The WAM `BUILTINS` array contains 111 entries. Every entry maps a MeTTa symbol to a `Builtin` closure that lowers to Prolog goals in `src/wam/prelude.pl`. All are **implemented** on WAM:

| Category | Builtins | WAM lowering target |
|----------|----------|-------------------|
| Control | `if`, `progn`, `prog1`, `let`, `let*`, `chain`, `case`, `collapse`, `superpose`, `hyperpose`, `once`, `cut`, `quote`, `call`, `reduce` | Prolog `eval_p`/`apply_p`/`findall`/`member`/`;`/`!` |
| Comparison | `<`, `>`, `<=`, `>=`, `==`, `is-var` | `metta_eq_`, `=<`, `<`, `>`, `>=`, `metta_unify_` |
| Arithmetic | `+`, `-`, `*`, `/`, `%`, `min`, `max` | Prolog `is`/`rem` via `num_val_` |
| Math | `pow-math`, `sqrt-math`, `abs-math`, `log-math`, `trunc-math`, `ceil-math`, `floor-math`, `round-math`, `sin-math`, `asin-math`, `cos-math`, `acos-math`, `tan-math`, `atan-math`, `isnan-math`, `isinf-math` | Prolog `is` with `^`, `sqrt`, `abs`, etc. |
| Booleans | `and`, `or`, `not` | Prolog `,`/`;`/`rt_bool_` |
| Types | `get-type`, `get-metatype`, `is-expr`, `is-member` | Prolog `gt_`/`get_type_p`/`get_metatype_p` |
| Space | `match`, `add-atom`, `remove-atom`, `get-atoms`, `new-space`, `bind!`, `get-state`, `change-state!`, `empty`, `Empty` | `$sp_hmatch`/`$sp_hadd`/`rule_add_`/`rule_remove_` via MorkHooks (`src/wam/mork_space.rs`) |
| Lists/sets | `append`, `msort`, `size-atom`, `length`, `member`, `unique-atom`, `alpha-unique-atom`, `union-atom`, `intersection-atom`, `subtraction-atom`, `unique`, `union`, `intersection`, `subtraction`, `cons-atom`, `car-atom`, `cdr-atom`, `index-atom`, `id`, `=alpha`, `xor`, `first-from-pair`, `second-from-pair` | Prolog `append`/`msort_`/`uniq_`/`del_eq_` etc. |
| Higher-order | `eval`, `repr`, `parse`, `map-atom`, `maplist`, `min-atom`, `max-atom`, `foldall`, `forall` | Prolog `eval_p`/`apply_p`/`findall`/`foldall_`/`forall_` |
| translatePredicate | `translatePredicate` | Limited arithmetic-only (`b_translate_predicate`, lower.rs:1311) |
| CLP | `#+` | Prolog `#=` via `library(clpz)` |
| test | `test` | Prolog `findall`/`list_to_set`/`metta_eq_` |

### 2.2 VM Builtins NOT in WAM BUILTINS Table

The following VM builtins have **no WAM lowering entry** in `src/wam/lower.rs` lines 68-169:

- `Predicate` — VM prolog-bridge builtin (`src/eval/prolog/builtins.rs:15`)
- `callPredicate` — VM prolog-bridge builtin (`src/eval/prolog/builtins.rs:19`)
- `succeedsPredicate` — VM prolog-bridge builtin (`src/eval/prolog/builtins.rs:31`)
- `assertzPredicate` — VM prolog-bridge builtin (`src/eval/prolog/builtins.rs:39`)
- `retractPredicate` — VM prolog-bridge builtin (`src/eval/prolog/builtins.rs:43`)
- `import_prolog_function` — VM prolog-bridge builtin (`src/eval/prolog/builtins.rs:51`)
- `add-translator-rule!` — VM prolog-bridge builtin (`src/eval/prolog/builtins.rs:65`)
- `py-call` — VM python-bridge builtin (`src/eval/python.rs:18`)
- `py-eval` — VM python-bridge builtin (`src/eval/python.rs:47`)
- `import!` — mentioned in `func.rs:601` as `SpaceMutate` effect but no WAM lowering entry

**Unverified hypothesis:** These are not lowered because WAM-Core exposes only space callbacks (`$sp_hadd`, `$sp_hmatch`, etc.), not a general host-call API. The Python bridge review (`../../wam-golden-parity/issues/05-python-bridge.md`) explicitly warns against overloading space callbacks as a general-purpose foreign-call API without design review.

---

## 3. Prolog Bridge: VM vs WAM

### 3.1 VM Implementation (feature-gated)

**Feature:** `prolog-bridge` (enables `dep:dlopen2`)

**Registration:** `src/builtins/mod.rs:20-21` — `register_prolog_builtins` called only when feature enabled.

**Builtins** (`src/eval/prolog/builtins.rs`):

| Builtin | Line | Behavior |
|---------|------|----------|
| `Predicate` | 15-18 | Wraps an atom as `Predicate(atom)` data; no execution |
| `callPredicate` | 19-30 | Calls a Prolog goal; returns `True` per solution (nondeterministic stream), empty on failure |
| `succeedsPredicate` | 31-38 | Returns `True` if goal has ≥1 solution, `False` otherwise |
| `assertzPredicate` | 39-42 | Asserts a clause; returns `True` |
| `retractPredicate` | 43-50 | Retracts a clause; returns `True`/`False` |
| `import_prolog_function` | 51-64 | Registers a Prolog predicate as a callable MeTTa native function (arity-1 shifted) |
| `add-translator-rule!` | 65-73 | Registers a translator rule name; invalidates caches |

**VM `translatePredicate`** (`src/eval/machine/vm/compiler.rs:812-834`, `src/eval/machine/vm/run.rs:2343-2383`):
- Compiled to `Opcode::TranslatePredicate` with head, nargs, free_vars_map
- Executes via `eval_translate_predicate_atom` from `crate::eval::prolog::ops` (SWI-Prolog via dlopen2)
- Supports `(is X E)` and `(+ A B C)` arithmetic patterns
- Variable binding: free variables in the goal are marshaled in/out of the VM environment
- Failed goals: produce no solutions (empty NDet)
- Errors: propagate as Prolog exceptions

### 3.2 WAM Implementation

**WAM lowering:** `src/wam/lower.rs:121` — `("translatePredicate", ... l.b_translate_predicate(...))`

**Implementation:** `src/wam/lower.rs:1311-1344` (`b_translate_predicate`):
- Only supports `(is X E)` and `(+ A B C)` patterns
- For `(is X E)`: emits `unify(x, e)` — plain Prolog unification, no external Prolog
- For `(+ A B C)`: emits `is(c, +(a, b))` via `num_operand` — Prolog arithmetic only
- Any other pattern returns `Ok(false)` → falls through to generic call path (likely fails)
- Returns `()` (empty list) as output — no variable binding beyond unification
- **Does NOT** use SWI-Prolog, `dlopen2`, or the `prolog-bridge` feature
- **Does NOT** support `Predicate`, `callPredicate`, `succeedsPredicate`, `assertzPredicate`, `retractPredicate`, `import_prolog_function`, `add-translator-rule!`

### 3.3 WAM space-based dynamic rules (partial equivalent)

`src/wam/prelude.pl:314-324` implements `$rule`/`dyn_apply_`:
- `rule_add_('&self', ['=',[N|Ps],B])` — asserts a rule (line 316)
- `rule_remove_('&self', ['=',[N|Ps],B])` — retracts a rule (line 318)
- `dyn_apply_(N, As, O)` — tries every stored rule; falls back to `[N|As]` if none match (line 321-324)

This is a **partial equivalent** of `assertzPredicate`/`retractPredicate`/`callPredicate` but:
- Only works on `&self` space
- Uses `metta_unify_` for matching, not Prolog unification
- Returns the expression itself (not `True`) when no rule matches — different semantics

**Unverified hypothesis:** `$rule`/`dyn_apply_` could serve as the WAM-side storage for `assertzPredicate`/`retractPredicate`/`callPredicate`, but would need a Prolog-compatible unification layer and solution enumeration to match VM behavior.

---

## 4. Python Bridge: VM vs WAM

### 4.1 VM Implementation (feature-gated)

**Feature:** `python-bridge` (enables `dep:pyo3` 0.23 with `auto-initialize`)

**Implementation:** `src/eval/python.rs`:
- `eval_py_call` (line 18): evaluates `(py-call expr)` via PyO3, returns `NDet::single(atom_from_py(...))`
- `eval_py_eval` (line 47): evaluates `(py-eval "code")` via `py.eval()`
- Opaque Python values stored as `Atom::Gnd(PyObjectGrounded)` — no conversion cost
- `init_venv_path` (line 80): initializes venv site-packages in `sys.path`
- `func.rs:601`: `"py-call" | "py-eval" | "import-rs!"` classified as `Effect::SpaceMutate`

**Feature-off behavior:** `src/eval/python.rs:37-43`, `58-76` — returns `"py-call: python-bridge feature not enabled..."` error

### 4.2 WAM Implementation

**WAM lowering:** No `py-call` or `py-eval` entry in `src/wam/lower.rs` BUILTINS table (lines 68-169).

**WAM prelude:** No Python-related predicates in `src/wam/prelude.pl`.

**WAM-Core:** Exposes only space callbacks (`MorkHooks::add`/`remove`/`matches` in `src/wam/mork_space.rs`), not a general host-call API.

**Status:** Completely missing on WAM. No `py-call`/`py-eval` lowering exists.

### 4.3 Current Golden Status (from `tests/golden/STATUS-wam.md`)

| Case | WAM status | VM status |
|------|-----------|-----------|
| `python` | FAIL (got `[false]`, expected `[true]`) | CRASH ("python-bridge feature not enabled") |
| `torch` | FAIL (got `[false]`, expected `[true]`) | CRASH ("python-bridge feature not enabled") |

---

## 5. translatePredicate: VM vs WAM Comparison

| Aspect | VM (`prolog-bridge` feature) | WAM (always compiled) |
|--------|------------------------------|----------------------|
| Backend | SWI-Prolog via `dlopen2` | Prolog arithmetic only (`is`, `rem`) |
| Supported patterns | `(is X E)`, `(+ A B C)`, arbitrary Prolog goals | `(is X E)`, `(+ A B C)` only |
| Variable binding | Free vars marshaled in/out | Unification only |
| Failed goals | Empty NDet (no solutions) | Falls through to generic call (likely error) |
| Errors | Prolog exceptions propagate | WamError |
| Feature gate | `prolog-bridge` | None (always available) |

**Golden status:** `translatepredicate` PASS on both WAM (92/103) and VM. But WAM's implementation only handles arithmetic patterns used in the golden example (`examples/translatepredicate.metta` line 1-2).

**Ticket 38 decision:** `cut`/`once` golden conflict resolved (option A: line 1 changed to `[()]`). `translatePredicate` is no longer part of that ticket.

---

## 6. Effect System Classification (`src/func.rs:590-601`)

| Builtin | Effect | WAM equivalent |
|---------|--------|---------------|
| `py-call`, `py-eval`, `import-rs!` | `SpaceMutate` | None |
| `eval`, `call`, `reduce` | `SpaceMutate` | `eval_p`/`apply_p` via prelude.pl |
| `assert`, `transform-check` | `SpaceMutate` | None |
| `foldall`, `map-atom`, `forall`, `within` | `SpaceMutate` | `foldall_`/`forall_` via prelude.pl |
| `match`, `case`, `add-atom`, `remove-atom` | `SpaceRead` | `$sp_hmatch`/`$sp_hadd`/`rule_add_` via MorkHooks |

**Unverified hypothesis:** `py-call`/`py-eval` classified as `SpaceMutate` suggests they may have side effects on the space/evaluation environment. A WAM implementation would need to model these effects through Prolog side terms or host callbacks.

---

## 7. Current WAM Golden Baseline (`tests/golden/STATUS-wam.md`)

**Total: 103 | PASS: 92 | FAIL: 3 | TIMEOUT: 8 | CRASH: 0**

### FAIL cases (3):
| Case | Expected | Actual | Root cause |
|------|----------|--------|------------|
| `matespace_small` | `[true]` | `[false]` | WAM space matching returns wrong result |
| `python` | `[true]` | `[false]` | No `py-call` lowering on WAM |
| `torch` | `[true]` | `[false]` | No `py-call` lowering on WAM |

### TIMEOUT cases (8):
`holbenchmark`, `hyperpose_primes`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `scale`

### PASS cases relevant to prolog bridge (92):
- `translatepredicate`: PASS (WAM arithmetic-only implementation)
- `logicprog`, `logicprogset`: PASS (these use WAM-native constructs, not Prolog bridge builtins)
- `smartdispatch`, `parse`: PASS

---

## 8. Gap Inventory with Minimal Reproducers

### Gap 1: Prolog bridge operations (`Predicate`, `callPredicate`, `succeedsPredicate`, `assertzPredicate`, `retractPredicate`, `import_prolog_function`, `add-translator-rule!`)

**Status:** Missing on WAM (feature-gated on VM under `prolog-bridge`)

**Minimal reproducer:**
```metta
!(test (callPredicate (Predicate (successor a b))) true)
```

**Expected VM behavior:** Returns `True` if the Prolog goal succeeds; `False` otherwise; multiple solutions stream `True`.

**Observed WAM behavior:** No lowering exists → compilation error or falls through to generic call.

**Likely boundary:** `src/wam/lower.rs` BUILTINS table + `src/wam/prelude.pl` space rule storage (`$rule`/`dyn_apply_`). Would need Prolog-compatible unification and solution enumeration.

**Compatibility decision needed:** Whether `callPredicate` should stream all solutions (Prolog order) or return first match only.

**Linked tickets:** 31, 33

---

### Gap 2: Python bridge (`py-call`, `py-eval`)

**Status:** Missing on WAM (feature-gated on VM under `python-bridge`)

**Minimal reproducer (from `examples/python.metta`):**
```metta
!(test (let* (($obj (make-object))
              ($temp (set-attribute $obj foo (math.pi))))
             (get-attribute $obj foo))
       3.141592653589793)
```

**Expected VM behavior:** Returns `3.141592653589793` (Python `math.pi`).

**Observed WAM behavior:** Returns `[false]` — no `py-call` lowering exists; the call likely falls through to generic handling that fails silently or returns false.

**Likely boundary:** Requires a general host-call API in WAM-Core (not just space callbacks). The Python bridge review (`../../wam-golden-parity/issues/05-python-bridge.md`) proposes host seams but states "their suitability has not been verified" and warns against overloading space callbacks.

**Compatibility decision needed:** Object identity preservation, mutation semantics, exception propagation, `.tolist` conversion behavior.

**Linked tickets:** 32, 05 (wam-golden-parity), 45 (python-torch-goldens)

---

### Gap 3: `translatePredicate` full Prolog goal support

**Status:** Partially implemented on WAM (arithmetic only)

**Minimal reproducer (from `examples/translatepredicate.metta`):**
```metta
!(test (progn (translatePredicate (is $x 2))
              (translatePredicate (+ $x 40 $z)) $z)
       42)
```

**Expected VM behavior:** Runs arbitrary Prolog goals via SWI-Prolog; binds free variables.

**Observed WAM behavior:** Only handles `(is X E)` and `(+ A B C)`; returns `()` as output.

**Likely boundary:** `src/wam/lower.rs:1311-1344` (`b_translate_predicate`). Would need SWI-Prolog integration or Prolog-compatible goal execution in WAM-Core.

**Compatibility decision needed:** Whether to add SWI-Prolog dependency to WAM-Core or implement a Prolog subset in pure Prolog (prelude.pl).

**Linked tickets:** 31, 38

---

### Gap 4: `import!` builtin

**Status:** Missing on WAM (mentioned in `func.rs:601` as `SpaceMutate` effect but no lowering)

**Minimal reproducer:** None found in examples/tests.

**Expected VM behavior:** Unknown — not documented in tickets reviewed.

**Likely boundary:** `src/wam/lower.rs` BUILTINS table — no entry exists.

**Compatibility decision needed:** What `import!` should do on WAM (module loading? plugin loading?).

---

## 9. Feature-Off Behavior

| Feature | VM behavior when disabled | WAM behavior |
|---------|--------------------------|-------------|
| `prolog-bridge` | `"prolog-bridge feature not enabled"` error (`src/eval/machine/vm/run.rs:131-133`) | N/A — WAM never uses SWI-Prolog; `translatePredicate` uses arithmetic-only path |
| `python-bridge` | `"py-call: python-bridge feature not enabled..."` error (`src/eval/python.rs:39-43`, `70-76`) | N/A — WAM never has `py-call` lowering |
| `wam` | N/A (VM is default) | WAM backend unavailable; VM used instead |

**Verification:** `STATUS-vm.md` shows `python: CRASH` and `torch: CRASH` on VM without `python-bridge`. `STATUS-wam.md` shows `python: FAIL`, `torch: FAIL` — WAM returns `[false]` rather than crashing, because there's no lowering at all (not even a feature-not-enabled error path).

---

## 10. Implementation Boundaries and Checklist

| Gap | File(s) to touch | Lines | Parity tests needed |
|-----|-----------------|-------|-------------------|
| Prolog bridge ops | `src/wam/lower.rs`, `src/wam/prelude.pl`, possibly `src/wam/mork_space.rs` | BUILTINS table (~line 68), `$rule`/`dyn_apply_` (prelude.pl:314-324) | `translatepredicate`, `logicprog`, `logicprogset`, `smartdispatch`, `parse` golden files |
| Python bridge | `src/wam/lower.rs`, WAM-Core host API (new file), `src/wam/prelude.pl` | BUILTINS table, new `py_call_`/`py_eval_` Prolog predicates | `python`, `torch` golden files; `examples/python.metta`, `examples/torch.metta` |
| translatePredicate full | `src/wam/lower.rs:1311-1344` | `b_translate_predicate` | `translatepredicate` golden; arbitrary Prolog goal examples |
| `import!` | `src/wam/lower.rs` | BUILTINS table | None found in examples |

**Preservation constraint:** The existing WAM golden baseline (92 PASS / 103 total) must not regress. The 10-second per-case limit applies.

---

## 11. Unverified Hypotheses (require testing)

1. **H1:** `$rule`/`dyn_apply_` in `prelude.pl` can serve as WAM-side storage for `assertzPredicate`/`retractPredicate`/`callPredicate`, but needs Prolog-compatible unification (`metta_unify_` is not full Prolog unification).
2. **H2:** `py-call`/`py-eval` cannot be implemented by overloading MorkHooks space callbacks; a separate host-call API in WAM-Core is required.
3. **H3:** `translatePredicate` arbitrary Prolog goals cannot be supported without SWI-Prolog or a Prolog interpreter embedded in WAM-Core.
4. **H4:** The `import!` builtin has no defined VM behavior in reviewed sources — needs specification.

---

## 12. Links

- Ticket 55: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/55-vm-feature-parity.md`
- Ticket 31: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/31-prolog-bridge.md`
- Ticket 33: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/33-prolog-bridge-ops.md`
- Ticket 32: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/32-python-bridge.md`
- Ticket 38: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/issues/38-cut-once-translatepredicate.md`
- Python bridge (WAM): `/home/hi-z-k/Projects/mork-metta-wam-integration/.scratch/wam-golden-parity/issues/05-python-bridge.md`
- WAM source: `src/wam/mod.rs`, `src/wam/lower.rs`, `src/wam/prelude.pl`, `src/wam/mork_space.rs`
- VM prolog bridge: `src/eval/prolog/builtins.rs`, `src/builtins/mod.rs:20-21`
- VM python bridge: `src/eval/python.rs`, `src/func.rs:601`
- Golden status: `tests/golden/STATUS-wam.md`, `tests/golden/STATUS-vm.md`
