# WAM component comparison

12 measured blocks per case on CPU 0. Archived VM digest verified.
Medians use successful measured invocations. Semantic checks include the warmup (block zero).
Time ratios compare medians over the same blocks for roles with stable matching results.
Brackets show paired block-bootstrap 95% intervals. Ratios above 1 mean the numerator took longer.
A one-block smoke omits the warmup and interval.

These cold-process measurements include loading, evaluation and output. Reused-machine
execution, first-answer latency and isolated internal phases are unmeasured.

| Case | Role | Outcome | Wall median (ms) | CPU median (ms) | Peak RSS median (KiB) |
| --- | --- | --- | ---: | ---: | ---: |
| startup | vm | stable | 7.689 | 7.210 | 24332 |
| startup | base | stable | 2.740 | 2.361 | 24332 |
| startup | candidate | stable | 3.076 | 2.646 | 24332 |
| arithmetic | vm | stable | 7.235 | 6.745 | 24332 |
| arithmetic | base | stable | 212.340 | 207.971 | 24332 |
| arithmetic | candidate | stable | 199.792 | 197.363 | 24332 |
| recursion_search | vm | stable | 7.491 | 7.037 | 24332 |
| recursion_search | base | stable | 208.932 | 206.588 | 24332 |
| recursion_search | candidate | stable | 203.978 | 200.602 | 24332 |
| import | vm | stable | 7.615 | 7.132 | 24332 |
| import | base | stable | 208.821 | 205.781 | 24332 |
| import | candidate | stable | 198.372 | 195.454 | 24332 |
| query_hit | vm | stable | 7.458 | 6.994 | 24332 |
| query_hit | base | stable | 209.950 | 207.346 | 24332 |
| query_hit | candidate | stable | 199.546 | 197.356 | 24332 |
| query_miss | vm | stable | 7.398 | 6.967 | 24332 |
| query_miss | base | stable | 207.707 | 205.381 | 24332 |
| query_miss | candidate | stable | 201.427 | 197.466 | 24332 |
| facts_only_20000 | vm | stable | 42.778 | 41.842 | 24332 |
| facts_only_20000 | base | stable | 257.620 | 254.818 | 24332 |
| facts_only_20000 | candidate | stable | 248.988 | 246.182 | 24332 |
| join_none_20000 | vm | stable | 154.064 | 152.054 | 38888 |
| join_none_20000 | base | stable | 307.837 | 304.601 | 28368 |
| join_none_20000 | candidate | stable | 302.027 | 298.743 | 28438 |
| broad_match_20000 | vm | stable | 96.966 | 94.971 | 24332 |
| broad_match_20000 | base | stable | 351.439 | 346.107 | 24332 |
| broad_match_20000 | candidate | stable | 344.206 | 337.908 | 24332 |
| inc_rule_20000 | vm | stable | 317.292 | 312.712 | 25518 |
| inc_rule_20000 | base | stable | 407.909 | 402.224 | 25518 |
| inc_rule_20000 | candidate | stable | 402.463 | 395.950 | 25530 |
| mixed_control_5000 | vm | stable | 25.576 | 24.636 | 25584 |
| mixed_control_5000 | base | stable | 286.293 | 281.378 | 25584 |
| mixed_control_5000 | candidate | stable | 281.612 | 275.913 | 25584 |

| Case | Baseline vs VM | Candidate vs baseline | Candidate vs VM | Base / VM | Candidate / base | Candidate / VM |
| --- | --- | --- | --- | ---: | ---: | ---: |
| startup | matches | matches | matches | 0.356× [0.335, 0.473] | 1.122× [0.811, 1.303] | 0.400× [0.344, 0.445] |
| arithmetic | matches | matches | matches | 29.350× [27.686, 30.472] | 0.941× [0.897, 0.992] | 27.616× [26.297, 28.559] |
| recursion_search | matches | matches | matches | 27.891× [26.358, 29.381] | 0.976× [0.936, 1.014] | 27.229× [25.813, 28.525] |
| import | matches | matches | matches | 27.421× [26.693, 28.833] | 0.950× [0.928, 0.977] | 26.049× [25.586, 27.438] |
| query_hit | matches | matches | matches | 28.150× [26.946, 30.251] | 0.950× [0.856, 0.964] | 26.755× [25.419, 27.463] |
| query_miss | matches | matches | matches | 28.076× [25.718, 30.258] | 0.970× [0.917, 0.977] | 27.227× [24.488, 28.197] |
| facts_only_20000 | matches | matches | matches | 6.022× [5.820, 6.337] | 0.966× [0.931, 1.039] | 5.820× [5.631, 6.330] |
| join_none_20000 | matches | matches | matches | 1.998× [1.961, 2.048] | 0.981× [0.941, 1.013] | 1.960× [1.895, 2.023] |
| broad_match_20000 | matches | matches | matches | 3.624× [3.550, 3.833] | 0.979× [0.944, 0.991] | 3.550× [3.479, 3.666] |
| inc_rule_20000 | matches | matches | matches | 1.286× [1.238, 1.357] | 0.987× [0.946, 1.009] | 1.268× [1.218, 1.323] |
| mixed_control_5000 | matches | matches | matches | 11.194× [10.517, 11.663] | 0.984× [0.953, 1.000] | 11.011× [10.240, 11.499] |
