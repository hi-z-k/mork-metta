# Define WAM parity for the Prolog bridge and other VM features

Type: research
Status: audit complete (2026-12-08) at app `cc8207d`, WAM-Core `82d2901`; followups 56-62
Blocked by: None

## Current status (2026-12-08)

The VM/WAM compatibility audit is complete. It was performed against the parity integration at application commit `cc8207d` ("Record WAM golden parity results") with WAM-Core pinned at `82d2901fbfd72a4cdb905237edfa822bfff82127`; the recorded result is 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103 (`tests/golden/STATUS-wam.md`, `tests/golden/passing-wam.txt`).

Audited as implemented on the parity integration: `Predicate`, `callPredicate`, `succeedsPredicate`, `assertzPredicate`, and `retractPredicate` on the embedded Scryer database; `py-call`/`py-eval` through WAM-Core host-call hooks; MeTTa `library` and direct `.metta` imports. The 94/103 run includes `python`, `torch`, `translatepredicate`, `logicprog`, `logicprogset`, and the Prolog library example.

Audited as open or partial and moved to separate followups:

- [56](56-deferred-big-integer-variable-collision.md) — deferred big-integer pattern lowering collision on `T1`.
- [57](57-mork-63-byte-value-truncation.md) — MORK truncates symbols beyond 63 bytes; buffer/interning investigation.
- [58](58-import-mode-parity.md) — extensionless, importer-relative and Python import parity (decision).
- [59](59-bridge-evaluation-translatepredicate-parity.md) — VM/WAM evaluation and generic `translatePredicate` parity tests.
- [60](60-translator-registration-imported-predicates.md) — `import_prolog_function` / `add-translator-rule!` and imported-predicate lifecycle (decision).
- [61](61-errors-streaming-compatibility.md) — streaming and error-surface compatibility (decision).
- [62](62-plugin-profile-compatibility.md) — optional `plugins` and `profile` features (decision).

No claim of full VM compatibility is made. The earlier sections below are preserved as the historical audit record; the 2026-12-04 "Current implementation boundary" is superseded by this status.

## Question

What does the WAM backend need to support for existing VM programs to work when they switch backends? Document the Prolog bridge first, then identify the other VM features that need WAM support.

The WAM backend has a limited arithmetic implementation of `translatePredicate`, and that example passes the golden harness. The VM backend's `prolog-bridge` feature uses SWI-Prolog. The older bridge tickets proposed using WAM-Core for the same operations. Compare their observable behavior to determine what WAM-Core can support directly and what needs compatibility work.

## Implementation stage: dynamic predicate operations

Implement and compare `assertzPredicate/1` and `retractPredicate/1` against the VM. The WAM must return `True` after an assertion, make the clause visible to later calls in the same runtime, return `True` when retract removes a clause and `False` when no clause matches, and make the removal visible to later calls. Add tests for those cases and for `callPredicate` preserving multiple solutions. Keep `import_prolog_function`, `add-translator-rule!`, and full `translatePredicate` compatibility in the inventory until their behavior and implementation boundaries are separately verified.

### Stage results

Implemented WAM `assertzPredicate/1` and `retractPredicate/1`, including rule clauses and subsequent-call visibility. Three focused tests passed; the full WAM lowerer unit module passed 16/16; feature-off `cargo check --release --locked --offline --lib --tests` passed. Tests cover fact/rule assertion, true/false retract results, removal visibility, and multiple clauses. Remaining bridge work includes VM exception parity for invalid goals, `import_prolog_function`, `add-translator-rule!`, and full `translatePredicate` behavior. WAM-Core does not directly link to the VM's SWI-Prolog bridge; WAM calls its embedded Scryer predicates.

- Inventory `Predicate`, `callPredicate`, `succeedsPredicate`, `assertzPredicate`, `retractPredicate`, `import_prolog_function`, `add-translator-rule!`, and the full VM behavior of `translatePredicate`. Record support for solution order, variable bindings, failed goals, errors, and whether changes to predicates are visible to later calls. Check behavior with the Cargo feature enabled and disabled.
- Compare VM and WAM builtins, optional Cargo features, and public entry points against existing examples, tests, and documented usage. Record whether each relevant capability already works, is incomplete, or is missing. Track Python bridge gaps against the existing Python ticket.
- For each required gap, record a minimal MeTTa program, its expected VM behavior and observed WAM behavior, and the likely implementation boundary. Flag compatibility decisions that need maintainer input.
- Use the resulting checklist to scope implementation tickets. Each should name the parity tests to run through both backends. Preserve the existing WAM golden baseline and the 10-second limit.

Related tickets are [Prolog bridge](31-prolog-bridge.md), [Prolog bridge operations on the WAM backend](33-prolog-bridge-ops.md), and [Restore Python and torch support on WAM](../../wam-golden-parity/issues/05-python-bridge.md).


## Current implementation boundary (2026-12-04)

The [parity plan](../../../plans/wam-golden-parity/TASKS.md) records subsequent implementation and focused verification of generic `translatePredicate`, literal and dynamic `import_prolog_function`, translator-rule registration, Prolog file consultation, and the MeTTa library imports. The stack's focused bridge tests also verify existence errors for unknown bare goals and type errors for non-callable goals. Remaining scope is a current VM/WAM audit, including binding, side-effect, and error behavior beyond those tests.

WAM-Core generic host-call support is published at `5a87a5c5525f77fe66385784bf067b2b6b417369`; MORK integration now pins that revision. The WAM uses the embedded Scryer database for `Predicate`, `callPredicate`, `succeedsPredicate`, `assertzPredicate`, and `retractPredicate`; facts/rules, visibility, result multiplicity and basic success/failure have focused coverage. The 94/103 golden run includes these operations and Python/torch passes.

The parity inventory remains incomplete for VM's runtime function-table mutation (`import_prolog_function`), translator cache mutation (`add-translator-rule!`), invalid-goal exception parity and full `translatePredicate` compatibility. These are not implemented by the dynamic clause stage. No claim of full Prolog bridge parity is made; a follow-up implementation needs runtime lifecycle tests and a WAM design for exposing Scryer predicates as MeTTa-callable functions.
