# Agree on VM performance parity

Type: grilling
Label: wayfinder:grilling
Status: claimed
Assignee: Hizkeal

## Proposed approach

Remeasure mork-metta `288c2a3` with Core `4c6641fe`. Use this pair as the fixed WAM reference for new experiments. Compare each candidate against both this reference and the archived VM. Target VM speed on each equivalent workload.

[Earlier fork results](../bench-fork-stackfix/report.md) used Core `dbcd3f9` and an application with local edits. These cold medians in milliseconds help select experiments. They do not describe the current pin.

| Case | Earlier fork | VM | Next check |
|---|---:|---:|---|
| join_none_20000 | 1243.9 | 147.7 | [Count lookups and copies](10-speed-up-empty-joins.md) |
| facts_only_20000 | 251.5 | 43.5 | Separate startup from loading |
| broad_match_20000 | 304.1 | 82.1 | Compare first answer with all answers |
| inc_rule_20000 | 310.0 | 222.4 | Separate compilation from repeated calls |
| mixed_control_5000 | excluded | excluded | Resolve differing answers in 08 |

Run archived VM, fixed WAM reference and candidate in balanced randomized blocks on the same pinned CPU. Reuse one warmup and at least 12 measured blocks covering all six orders twice. Record governor, load before and after, toolchain, flags, inputs, hashes, timeout and RSS. Predeclare exclusions and repeat noisy blocks in full. Time uninstrumented release binaries. Profile separately.

Report cold process through output, first answer or exhaustion, and warm time per identical operation on a reused machine with reset data. Compare only modes both engines support. Validate answers and effects first. Report paired candidate/VM and candidate/reference time ratios with block-bootstrap 95% intervals per case and mode. Proposed evidence rule uses upper bound ≤1 for demonstrated parity, lower bound >1 for slower, otherwise inconclusive. No averaging away regressions. Predefine a larger independent rerun for inconclusive cases.

Rank by measured excess time. Change one cost at a time, keep the previous version for comparison and rerun all cases. Check startup deferral against first use and memory. A pin change or smaller source tree alone earns no speed credit.

## Bridge performance scope

Use representative user operations as targets, with no arbitrary per-call budget. Keep bridge costs separate from the five existing workloads.

- Python covers first import or evaluation, repeated scalar calls such as operator.add, a bound method, reuse of a live object and nested collection conversion. Separate interpreter startup and name resolution from conversion and execution. Reuse resolved callables only while bindings remain valid.
- Prolog covers first library load, repeated imported functions, existential lookup, all-answer binding enumeration and assert/retract cycles. Prefer direct native calls for known imports. Keep dynamic resolution and SWI compatibility costs visible.
- Compare identical inputs, results consumed, side effects and runtime state. Label native WAM versus SWI as an end-to-end comparison. Attribute adapter overhead only with the same engine. Count initialization once per cold run. Include conversion in warm costs. Keep missing or semantically different paths out of speed claims.
