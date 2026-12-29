# A smaller WAM-Core and faster queries

WAM-Core should run rules and return answers without loading a language, a database or a network client. mork-metta should pay for the features a program uses. Measure size and speed separately.

## Where to start

On 2026-12-18 the fork's default branch was `wam-core` at `82d2901f`. There was no remote `main`. Review changes on `feat/native-wam-core` at `4c6641fe`, the revision pinned by mork-metta `288c2a3`. Use the default branch to check public compatibility. Use the pinned pair to measure improvements. Keep `preserve/full-core-before-space-prune` at `361f1e36` for comparison.

## What belongs in Core

Keep terms, clause loading, unification, indexing, backtracking, errors, queries and callbacks. An ordinary rule must run without consulting a store. Keep MeTTa syntax, evaluation rules, MORK, Python and SWI-Prolog in the application. Verify this with a recursive query that needs no store and a second caller that swaps a vector store for MORK.

## Work in order

1. **Measure the current pair.** Check answer order, duplicates, errors and effects. Resolve the mixed-control mismatch before timing that case. Record dependencies, binary size, peak memory and time to first answer.
2. **Reduce the default build.** Test a library with optional features off. Check why the app enables HTML and XML. Trace the remaining built-in space operations before removing any. Keep a tested way to enable every supported optional feature.
3. **Spend time where measurements justify it.** Recheck the empty join first. Separate startup and loading from repeated queries. Then test ways to return many answers without building the entire result twice. Reorder work if the new measurements disagree.
4. **Simplify the public branch.** Give users a short working example and a feature table. Move internal history out of the README. Check the public API, examples and upgrades before proposing a change to the default branch.

## When to ship

Require equivalent results, fewer dependencies and a smaller stripped executable for the same example. Report time and memory changes for each workload. Investigate regressions before release. Matching the archived VM on each comparable case remains the goal. Record any shortfall and the release decision explicitly.

[Work list](TASKS.md) · [Tickets](map.md) · [Checks and previous results](REVIEW.md)

## Ticket 15 startup experiment

Measure the reviewed app and pinned Core before changing boot compilation. Test a
bounded lexer optimization in Core first. Require a cold arithmetic improvement
and isolate the gain by timing Core construction and prelude loading separately.
Check for startup regressions and run the Core and app startup suites.
A compiled boot image remains a separate design with its own state isolation checks.
