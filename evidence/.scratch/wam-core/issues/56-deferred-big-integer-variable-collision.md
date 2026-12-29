# 56: Deferred big-integer pattern lowering can collide on `T1` across asserted items

Status: ready-for-agent
Type: task
Blocked by: None

## Problem

In the parity integration (`cc8207d`), `Lowerer::pattern` (`src/wam/lower.rs:400-405`) handles numeric literals that are not lowered inline (out-of-`i64` `Numeric::Int` values and unquoted `Numeric::Dec` values) by allocating a variable via `self.fresh()` (`T{n}`, `src/wam/lower.rs:375-378`), building `number_codes(v, ...)` (`number_goal`, `src/wam/lower.rs:5000-5014`), and pushing it to `self.deferred_nums`.

Within a single `Lowerer` instance (such as multiple big-integer literals inside one top-level form or one `let`/`let*`), `self.next` advances monotonically (`T1`, `T2`, ...) so literals within that single item do not collide. However, `Wam::load_from_dir` (`src/wam/mod.rs:213-272`) creates a **fresh** `Lowerer` (`self.lowerer(&self.defs)`, resetting `next = 0`) for **each** top-level asserted item—each non-equation fact (lines 214-226), specialization fact (lines 236-244), equation exposed as a fact when `wants_eqs` (lines 253-262), and dynamic definition fact (lines 264-272)—and appends every item's `lowerer.take_deferred()` and `space_put_`/`space_add_` into a single shared `asserts: Vec<Term>` compiled into one Prolog clause `'$q{n}' :- conjunction(asserts)` (`src/wam/mod.rs:331-341`). Because `take_deferred()` (`src/wam/lower.rs:2651-2660`) emits `deferred_nums` using per-lowerer `T1`, `T2`, ... names into that single clause, out-of-`i64` integer literals across multiple asserted items in the same `Wam::load` collide on `T1` (causing `number_codes(T1, ...)` for later items to fail or mis-unify against the first item's binding).

This is a known, deliberately deferred defect recorded during Ticket 21 Stage A and carried into the parity checkpoint. It is not covered by the 94/103 golden result.

## Evidence provenance

- Historical Ticket 21 note (`.scratch/wam-timeout-fixes/ticket21/verification-evidence.md`, note 2): "`Wam::load` top-level multi-bigint `deferred_nums` collision on `T1` remains untouched outside Stage A scope." (Referring to multiple asserted items loaded in `Wam::load`, not multiple literals within a single form.)
- Parity checkpoint `cc8207d` / WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127` (94/103):
  - `src/wam/lower.rs:375-405, 2651-2660, 5000-5014`: `Lowerer::fresh`, `Lowerer::pattern` numeric fallback into `deferred_nums`, `take_deferred` / `drain_deferred`, `number_goal`.
  - `src/wam/mod.rs:213-272, 331-341`: per-item `self.lowerer(&self.defs)` inside `Wam::load_from_dir` appending into shared `asserts` / single `'$q{n}'` clause.

## Acceptance checks

- [ ] Reproduce the collision on the pinned checkout (`cc8207d`) with a reduced fixture containing out-of-`i64` integer literals across multiple top-level asserted items in a single `Wam::load` (for example two top-level facts with distinct out-of-`i64` integers, or fact + `dyn_defs`/`wants_eqs` entries), and record expected vs actual output.
- [ ] Confirm in the same probe whether multiple big-integer literals within a single asserted item remain distinct (`T1`, `T2`, ...) while cross-item literals collide on `T1`.
- [ ] Add the cross-item fixture as a regression test under the WAM integration tests; it must fail before the fix and pass after.
- [ ] Fix by preventing variable-name collisions across asserted items in `Wam::load_from_dir` (for example by threading/offsetting the temporary counter across `asserts` lowerers, scoping each asserted item's `take_deferred()` + assertion into separate clauses/goals, or giving `deferred_nums` a unique namespace across items).
- [ ] If the cross-item collision does not reproduce, save the reduced probe and close as no-change with explicit evidence.
- [ ] Focused `wam::lower` / `wam` unit tests pass and the WAM golden result does not regress from 94 PASS / 1 FAIL / 8 TIMEOUT.

## Out of scope

Performance work; general numeric representation changes; the MORK value-length issue in ticket 57.
