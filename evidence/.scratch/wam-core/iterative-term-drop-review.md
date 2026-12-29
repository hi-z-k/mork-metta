# WAM-Core Iterative Term Drop Review

**Repository:** `/home/hi-z-k/Projects/WAM-Core` (revision `5a87a5c5` "Add host call hooks and update WAM-Core documentation")
**Pinned by mork-metta:** `36974932a0918a55357917d7b70326918d509667`
**Scope:** Read-only review of stack-overflow fix for `drop_term_iterative` and `sp_hmatch` error handling.
**Files inspected:**
- `src/machine/metta_install.rs` (WAM-Core)
- `src/machine/system_calls.rs` (WAM-Core)
- `src/parser/ast.rs` (WAM-Core, for `ast::Term` enum definition)
- `.scratch/wam-golden-parity/diagnostics/scale-stack/gdb-abort.txt`
- `.scratch/wam-golden-parity/diagnostics/scale-stack/gdb-abort-deep.txt`
- `.scratch/wam-golden-parity/diagnostics/scale-stack/gdb-sample.txt`

---

## 1. `ast::Term` enum variants (complete inventory)

Source: `/home/hi-z-k/Projects/WAM-Core/src/parser/ast.rs`, lines 850-865

| Variant | Fields | Child terms? | Handled in `drop_term_iterative`? |
|---------|--------|--------------|-----------------------------------|
| `AnonVar` | none | No | Yes (leaf arm) |
| `Clause(Cell<RegType>, Atom, Vec<Term>)` | Vec<Term> | Yes | Yes |
| `ConsCell(Cell<RegType>, Box<Term>, Box<Term>)` | 2x Box<Term> | Yes | Yes |
| `Literal(Cell<RegType>, Literal)` | none | No | Yes (leaf arm) |
| `PartialString(Cell<RegType>, Rc<String>, Box<Term>)` | Box<Term> | Yes | Yes |
| `CompleteString(Cell<RegType>, Rc<String>)` | none | No | Yes (leaf arm) |
| `Var(Cell<VarReg>, VarPtr)` | none | No | Yes (leaf arm) |
| `Stream(Cell<RegType>, Stream)` | none | No | Yes (leaf arm) |
| `Process(Cell<RegType>, TypedArenaPtr<Child>)` | none | No | Yes (leaf arm) |

**All 9 variants are covered.** No variant is missing from `drop_term_iterative`.

---

## 2. `drop_term_iterative` — `src/machine/metta_install.rs`, lines 204-232

### Recursive AST child drainage (verified)

| Match arm | Child handling | Mechanism |
|-----------|---------------|-----------|
| `ConsCell(_, head, tail)` | `head` and `tail` are `Box<Term>` | `std::mem::replace` extracts each child into a local, pushes both onto stack |
| `Clause(_, _, children)` | `children` is `Vec<Term>` | `stack.append(children)` moves all children onto stack |
| `PartialString(_, _, tail)` | `tail` is `Box<Term>` | `std::mem::replace` extracts child, pushes onto stack |
| Leaf variants (`AnonVar`, `Literal`, `CompleteString`, `Var`, `Stream`, `Process`) | none | No-op |

### Child placeholder retention (verified)

- **`ConsCell`:** `std::mem::replace(tail.as_mut(), ast::Term::AnonVar)` replaces the `Box<Term>` tail with `AnonVar` before pushing the original onto the stack. When the parent `ConsCell` node is dropped, its `tail` field is `AnonVar` (leaf), not the original child. Same for `head`. **No child placeholder retains recursion.** ✓
- **`Clause`:** `stack.append(children)` moves all `Box<Term>` out of the vector. When the parent `Clause` node is dropped, its `children` field is now empty. **No child placeholder retains recursion.** ✓
- **`PartialString`:** `std::mem::replace(tail.as_mut(), ast::Term::AnonVar)` replaces the `Box<Term>` tail with `AnonVar`. Parent dropped with leaf tail. **No child placeholder retains recursion.** ✓

### Iterative vs recursive (verified)

The function uses an explicit `Vec<ast::Term>` as a work stack (`let mut stack = vec![root]`), pushing children and popping nodes iteratively. No recursive `drop_glue` is triggered for the tree structure itself. The only recursion possible is in `Vec::append` (which moves elements without dropping them) and in `std::mem::replace` (which does not drop the replaced value, it moves it). **Iterative, no recursive drop.** ✓

---

## 3. `sp_hmatch` — `src/machine/system_calls.rs`, lines 7515-7558

### Temporary AST lifecycle

| Step | Code | AST disposition |
|------|------|-----------------|
| `space_term_to_ast(...)` | Line 7532-7541 | On `Ok`, binds `ast`. On `Err`, returns early — no `ast` exists to drop. ✓ |
| `write_term_to_heap(&ast, ...)` | Line 7543 | Immutable borrow of `ast`. No drop. |
| `drop_term_iterative(ast)` | Line 7544 | **Consumes `ast` and drops it iteratively.** Runs before `write_result` match. ✓ |
| `match write_result` | Line 7545-7554 | `ast` already dropped. Both `Ok` and `Err` arms return after drop. ✓ |

### Error path coverage

| Error condition | Code location | AST dropped? |
|-----------------|---------------|--------------|
| `space_hook_input()` returns None | Line 7516-7518 | No AST created. N/A. |
| `space_hooks` is None | Line 7520-7522 | No AST created. N/A. |
| `hooks.matches()` returns Err | Line 7526-7529 | No AST created (error before `space_term_to_ast`). N/A. |
| `space_term_to_ast()` returns Err | Line 7537-7541 | No `ast` bound yet. N/A. |
| `write_term_to_heap()` returns Err (FiniteMemoryInHeap) | Line 7547-7549 | **AST already dropped at line 7544.** ✓ |
| `write_term_to_heap()` returns Err (other) | Line 7551-7554 | **AST already dropped at line 7544.** ✓ |

**AST is dropped exactly once, on both success and error paths.** ✓

---

## 4. GDB evidence (scale-stack diagnostics)

### `gdb-abort.txt`
SIGSEGV in `malloc_mutex_trylock_final` → `tcache_dalloc_small` → `isdalloct` → `isfree` → `je_sdallocx_default` → `alloc::alloc::dealloc_nonnull` → recursive `drop_glue<alloc::boxed::Box<wam_core::parser::ast::Term>>` → recursive `drop_glue<wam_core::parser::ast::Term>` (16+ frames at lines 34-49). **Confirms recursive `Drop` of deep `ast::Term` trees causes stack corruption/crash.**

### `gdb-abort-deep.txt`
SIGSEGV in `arena_bin_slabs_nonfull_insert` → ... → `je_sdallocx_default` → recursive `drop_glue<alloc::boxed::Box<wam_core::parser::ast::Term>>` → recursive `drop_glue<wam_core::parser::ast::Term>` (160+ frames at lines 32-179). **Confirms deep term trees cause deep recursive drop, leading to stack exhaustion.**

### `gdb-sample.txt`
ptrace permission denied — no additional data.

---

## 5. Findings

| # | Finding | File:Line | Status |
|---|---------|-----------|--------|
| F1 | All 9 `ast::Term` variants are handled in `drop_term_iterative`. No variant is missing. | `metta_install.rs:206-232`, `ast.rs:850-865` | CONFIRMED |
| F2 | `ConsCell` children are moved to stack via `std::mem::replace` with `AnonVar` placeholder; parent drops leaf. | `metta_install.rs:210-215` | CONFIRMED |
| F3 | `Clause` children are moved to stack via `stack.append(children)`; parent drops with empty vec. | `metta_install.rs:217-219` | CONFIRMED |
| F4 | `PartialString` tail is moved to stack via `std::mem::replace` with `AnonVar`; parent drops leaf. | `metta_install.rs:220-222` | CONFIRMED |
| F5 | No child placeholder retains recursion — all children are either moved to stack or replaced with `AnonVar` before parent drop. | `metta_install.rs:208-231` | CONFIRMED |
| F6 | `sp_hmatch` calls `drop_term_iterative(ast)` at line 7544, before `write_result` match at line 7545. AST is dropped on both `Ok` and `Err` write results. | `system_calls.rs:7544-7554` | CONFIRMED |
| F7 | `sp_hmatch` does not drop `ast` on `space_term_to_ast` error because `ast` is never bound on that path. | `system_calls.rs:7537-7541` | CONFIRMED |
| F8 | GDB traces confirm recursive `drop_glue<wam_core::parser::ast::Term>` (16+ and 160+ frames) causing SIGSEGV in deep term trees. | `gdb-abort.txt`, `gdb-abort-deep.txt` | CONFIRMED |

---

## 6. Conclusion

No issues found. The `drop_term_iterative` function:

1. **Handles all 9 `ast::Term` variants** — no missing child drainage.
2. **Does not retain child placeholders** — all children are moved to the work stack or replaced with `AnonVar` before parent drop.
3. **Drops the temporary AST in `sp_hmatch` on both write success and error** — `drop_term_iterative(ast)` at line 7544 executes before the `write_result` match, covering all error paths.

The GDB evidence confirms the original problem (recursive `drop_glue<ast::Term>` causing stack overflow on deep term trees) and the fix (iterative drop via explicit stack) addresses it correctly.

No source files were modified during this review.

STATUS: DONE
FILES CHANGED: none (read-only review)
COMMANDS RUN: none (read-only file inspection)
TESTS: none required
BLOCKERS: none
NEXT ACTION: none