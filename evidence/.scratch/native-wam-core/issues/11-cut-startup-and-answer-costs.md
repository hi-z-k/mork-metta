# Reduce startup time and the cost of returning answers

Type: task
Status: claimed
Blocked by: 04, 06

Use separate experiments in mork-metta. Rank them again after ticket 10.

- **Loading.** In `src/wam/mod.rs` and `src/wam/space_bootstrap.rs` time an empty machine, the prelude, and `facts_only_20000`. Test delaying only unused work. Include first use and verify bulk loading, oversized facts and recovery after errors.
- **Many answers.** In `src/wam/mork_space.rs` compare the current list with Core's existing `Machine::register_extension_cursor` for `broad_match_20000`. Measure first answer, all answers and peak memory. Use a stable view of the data or keep the list. Check mutation between answers, early exit, errors and cleanup under 03 and 04.
- **Repeated calls.** For `inc_rule_20000` separate rule installation in `src/wam/lower.rs` from execution in `src/wam/query.rs`. Test reuse only if reinstallation is measured. Redefining a rule must invalidate stale results.

Keep each change separate. Require identical behavior and a paired improvement under 06 in the targeted time or reduced peak memory across repeated runs. Report costs moved to first use or later answers. Revert unexplained slowdowns.
