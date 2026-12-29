# 59: Verify bridge evaluation and generic `translatePredicate` parity

Status: ready-for-agent
Type: task
Blocked by: None

## Problem

The parity checkpoint contains a generic `translatePredicate` path and an embedded-Scryer implementation of the predicate operations, but neither has been verified against the VM beyond focused unit tests and one golden case.

- `b_translate_predicate` (`src/wam/lower.rs`) keeps the arithmetic lowering and routes other callable literal-head goals through `translate_predicate_p/2`; the prelude converts goals with `prolog_goal_term_` and calls them nondeterministically.
- `Predicate`, `callPredicate`, `succeedsPredicate`, `assertzPredicate`, and `retractPredicate` are lowered onto the embedded Scryer database.
- The audit marks `translatePredicate` as partial for the VM's full behavior: free-variable marshalling beyond unification, multi-solution enumeration per call, and failed-goal behavior are not compared case by case.
- Focused coverage exists (`translate_predicate_generic_member_and_arithmetic`, `src/wam/lower.rs` unit tests) for `member/2`, `append/3`, arithmetic, no-solution, and non-callable heads, but it is not a VM/WAM parity suite and is not part of the 94/103 golden evidence.

## Evidence provenance

- `.scratch/wam-core/wam-prolog-bridge-parity-audit.md` sections 2-3 and the 2026-12-04 implementation update.
- `.scratch/wam-core/vm-feature-inventory.md` sections 3 and 5 (VM vs WAM `translatePredicate` table).
- Parity checkpoint `cc8207d` / WAM-Core `82d2901`; `translatepredicate`, `logicprog`, `logicprogset` PASS in `tests/golden/STATUS-wam.md`.

## Acceptance checks

- [ ] Add a VM/WAM parity test that runs identical programs through `--features prolog-bridge` VM and WAM and compares ordered output.
- [ ] Cover `translatePredicate` with `member/2` bindings, `append/3`, an unsupported goal, a non-callable goal, arithmetic, and variables bound both before and after the call.
- [ ] Cover bridge evaluation: `callPredicate` with zero, one, and multiple solutions; `assertzPredicate`/`retractPredicate` visibility to later calls; `succeedsPredicate` truth values.
- [ ] Fix observed divergences within the WAM lowering/prelude, or record a documented limit with a skipped test and the user informed.
- [ ] The 94/103 golden result is unchanged and no previously passing case regresses.

## Out of scope

Runtime function registration (`import_prolog_function`) and translator-rule registration; see ticket 60. Streaming and error-shape decisions; see ticket 61.
