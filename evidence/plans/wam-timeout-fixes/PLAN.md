# WAM timeout fixes 10–14

## Goal

Reduce the outstanding WAM timeout workloads through measured changes while preserving ordered answers, multiplicity, effects, error behavior, and the existing 10-second golden limit.

## Target baseline

- Use the dedicated checkout `.scratch/wam-timeout-fixes/active` at application `cc8207d`.
- Its `Cargo.toml` pins WAM-Core `82d2901`.
- That checkout already has uncommitted prototype changes in `src/space/core.rs`, `src/wam/lower.rs`, `src/wam/mork_space.rs`, `src/wam/prelude.pl`, and `tests/golden_harness.rs`. Preserve them and review their diffs as existing candidate work; only add changes that can be separated safely.
- The parent checkout is `f1207fc` on `feat/wam-core` and lacks the target WAM-Core/MORK integration; do not implement these tickets there.

## Acceptance

- Work all five scopes: ordered MORK match (10), query execution (11), Hyperpose scheduling (12), WAM mutation (13), callable evaluation (14).
- Make optimizations only when measurements and semantic checks support them; a documented no-change conclusion is acceptable when the evidence rejects a proposed optimization.
- Preserve order, duplicates, writes, errors, cuts, and fallback behavior covered by each issue.
- Keep the unchanged fixture inputs and 10-second per-fixture gate. Report targeted outcomes, exact revisions, commands, outputs, elapsed time, and RSS when available.
- Review all diffs and run the relevant verification. Heavy full-suite execution uses `herdr-heavy` if available.

## Execution

1. Inspect the pre-existing candidate diffs and establish bounded measurements on the pinned checkout.
2. Implement disjoint changes: ordered match and mutation adapter; query execution, Hyperpose scheduling, and callable evaluation.
3. Integrate, inspect every diff, resolve conflicts, then run focused semantic checks and the pinned WAM golden verification available in this environment.
4. Record results and remaining timeouts in `REVIEW.md`.
