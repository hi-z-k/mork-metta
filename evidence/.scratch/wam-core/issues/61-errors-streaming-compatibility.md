# 61: Error and result-streaming compatibility decisions

Status: needs-triage
Type: task
Blocked by: None

## Problem

The VM and WAM disagree on streaming vs eager materialization and have uncompared error surfaces across Prolog bridge builtins (`cc8207d`):

- **Streaming vs eager materialization (`once`/`repeat` divergence):**
  - **VM `callPredicate`** (`src/eval/prolog/builtins.rs:19-30`, `src/eval/prolog/ops.rs:140-177`): `call_predicate_goal` delegates to `run_goal`, which loops over `next_solution` until exhaustion (`StepStatus::False`/`Last`/`Exception`) and **eagerly materializes** all solutions into a `Vec<Atom>` before returning `NDet::stream((0..n).map(|_| Atom::sym("True")))`. Similarly, VM `translatePredicate` (`src/eval/machine/vm/run.rs:2343-2385`, `src/eval/prolog/ops.rs:290-347`) calls `translate_goal` -> `run_goal` and eagerly materializes all solutions before returning `ResultSet`. Consequently, unbounded generators such as `(once (callPredicate repeat))` or `(once (translatePredicate repeat))` **hang / diverge** on the VM.
  - **WAM `callPredicate` and `translatePredicate`** (`src/wam/lower.rs:186-188, 2110-2159, 2256-2308`, `src/wam/prelude.pl:496-498, 514-516`): both `call_predicate_p/2` and `translate_predicate_p/2` invoke `call(Goal)` and **stream solutions lazily** via WAM backtracking (`self.machine.run_query`, `src/wam/mod.rs:412`). Under WAM, `(once (callPredicate repeat))` cuts after the first solution and returns `[True]`. (Meanwhile, WAM `succeeds_predicate_p/2` at `prelude.pl:500-504` deliberately uses `findall` to mirror VM's eager exhaustion so late exceptions remain visible.)
- **Mid-stream and invalid-goal exceptions:**
  - VM `run_goal` (`ops.rs:163-166`) discards previously collected solutions if a later solution raises a Prolog exception, whereas `call_function` (`ops.rs:211-216`) preserves earlier solutions and appends an error atom. WAM streams earlier `LeafAnswer`s before returning `WamError` on `LeafAnswer::Exception` (`src/wam/mod.rs:413-428`).
  - WAM `prolog_goal_term_` (`src/wam/prelude.pl:562-575`) throws `error(type_error(callable, In), Ctx)` on non-callable goals and Scryer throws `existence_error` on unknown bare goals (`src/wam/lower.rs:3199-3207`), whereas `b_translate_predicate` (`src/wam/lower.rs:2117-2125`) returns `Ok(false)` for non-list or `$var`-head goals (falling through to generic data/call instead of `translate_predicate_p`).
- **Error surface:** whether a bad bridge call should surface as a MeTTa error atom, a Rust `Err`/`WamError`, or a CLI exit/panic across all bridge paths (`callPredicate`, `succeedsPredicate`, `translatePredicate`, imported predicates) is not decided.

## Evidence provenance

- Historical audit notes (preserved for context): `.scratch/wam-core/wam-prolog-bridge-parity-audit.md` section 3 (which recorded the pre-2026-12-04 arithmetic-only `b_translate_predicate` returning a single `[]`, later superseded by `translate_predicate_p/2` in section 6's 2026-12-04 update) and `.scratch/wam-core/vm-feature-inventory.md` sections 2.2 and 8.
- Parity checkpoint `cc8207d` / WAM-Core `82d2901`:
  - VM: `src/eval/prolog/builtins.rs:19-38`, `src/eval/prolog/ops.rs:140-241, 290-347`, `src/eval/machine/vm/run.rs:2343-2385`.
  - WAM: `src/wam/lower.rs:182-196, 2110-2159, 2256-2308, 3122-3217, 3643+`, `src/wam/prelude.pl:496-516, 562-575`, `src/wam/mod.rs:412-430`.

## Decision needed

Record the required behavior for each cell below, then implement/align to it:

| Case | VM behavior (`cc8207d`) | WAM behavior (`cc8207d`) | Required |
| --- | --- | --- | --- |
| Finite goal with multiple solutions | Eagerly collects `Vec` in `run_goal`, then emits `NDet::stream` / `ResultSet` | Streams lazily via `call(Goal)` (all solutions in Prolog order) | decide |
| Unbounded goal under `once` (e.g. `(once (callPredicate repeat))`) | Diverges / hangs in `run_goal` | Cuts after first solution (`[True]`) | decide |
| Goal with no solutions | Empty (`NDet::empty()` / empty `ResultSet`) | Empty (`fail`), except non-list/`$var`-head `translatePredicate` falls through | fix fallthrough & confirm |
| Unsupported goal head / unknown predicate | Prolog `existence_error` exception | `existence_error` in `call_predicate_p`/`translate_predicate_p`; fallthrough if `b_translate_predicate` returns `Ok(false)` | decide |
| Non-callable goal | Prolog exception / conversion error | `type_error(callable, ...)` in `prolog_goal_term_`, or fallthrough for non-list `translatePredicate` | decide |
| Prolog exception (initial & mid-stream) | `run_goal` discards prior solutions and returns `Err(PrologError::Exception)`; `call_function` appends error atom | Streams prior `LeafAnswer`s then returns `WamError` (`succeeds_predicate_p` uses `findall`) | decide |
| Syntax/parse error in goal | Not compared directly against `prolog_goal_term_` | Not compared | decide |

## Acceptance checks

- [ ] Verify the remaining uncompared rows (syntax/parse error, non-callable `translatePredicate` / `$var` head, mid-stream exceptions) with exact VM/WAM `file:line` provenance.
- [ ] Record the streaming decision (`once`/`repeat` lazy streaming vs eager materialization) and the error-surface decision (MeTTa error atom vs `Err`/`WamError`).
- [ ] Add parity tests for every decided row; where a backend cannot match without breaking another contract, record a skipped test plus a documented limit.
- [ ] Every bridge path has an explicit outcome: result, empty, or error—eliminate silent fallthrough in `b_translate_predicate` (`src/wam/lower.rs:2117-2125`).
- [ ] No golden regression from 94 PASS / 1 FAIL / 8 TIMEOUT.
