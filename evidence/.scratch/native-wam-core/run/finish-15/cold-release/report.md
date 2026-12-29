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
| startup | vm | stable | 6.597 | 6.149 | 24596 |
| startup | base | stable | 2.345 | 2.020 | 24596 |
| startup | candidate | stable | 2.581 | 2.221 | 24596 |
| arithmetic | vm | stable | 7.101 | 6.619 | 24596 |
| arithmetic | base | stable | 200.431 | 198.185 | 24596 |
| arithmetic | candidate | stable | 182.636 | 180.200 | 24596 |
| recursion_search | vm | stable | 8.355 | 7.851 | 24596 |
| recursion_search | base | stable | 216.310 | 212.782 | 24596 |
| recursion_search | candidate | stable | 195.341 | 192.488 | 24596 |
| import | vm | stable | 8.616 | 7.890 | 24596 |
| import | base | stable | 216.727 | 213.417 | 24596 |
| import | candidate | stable | 196.133 | 193.226 | 24596 |
| query_hit | vm | stable | 7.971 | 7.302 | 24596 |
| query_hit | base | stable | 213.377 | 209.525 | 24596 |
| query_hit | candidate | stable | 192.521 | 189.070 | 24596 |
| query_miss | vm | stable | 7.437 | 6.986 | 24596 |
| query_miss | base | stable | 216.635 | 212.992 | 24596 |
| query_miss | candidate | stable | 196.007 | 193.004 | 24596 |
| facts_only_20000 | vm | stable | 44.011 | 42.894 | 24596 |
| facts_only_20000 | base | stable | 257.486 | 253.727 | 24596 |
| facts_only_20000 | candidate | stable | 233.596 | 229.535 | 24596 |
| join_none_20000 | vm | stable | 156.159 | 152.945 | 40658 |
| join_none_20000 | base | stable | 305.863 | 300.778 | 30174 |
| join_none_20000 | candidate | stable | 284.347 | 279.957 | 30228 |
| broad_match_20000 | vm | stable | 86.856 | 85.236 | 24596 |
| broad_match_20000 | base | stable | 317.025 | 312.585 | 25808 |
| broad_match_20000 | candidate | stable | 288.176 | 283.938 | 26444 |
| inc_rule_20000 | vm | stable | 283.881 | 280.002 | 25784 |
| inc_rule_20000 | base | stable | 359.514 | 354.072 | 25784 |
| inc_rule_20000 | candidate | stable | 338.787 | 334.704 | 25794 |
| mixed_control_5000 | vm | stable | 23.020 | 21.562 | 25852 |
| mixed_control_5000 | base | stable | 261.663 | 257.341 | 25852 |
| mixed_control_5000 | candidate | stable | 232.618 | 229.190 | 25852 |

| Case | Baseline vs VM | Candidate vs baseline | Candidate vs VM | Base / VM | Candidate / base | Candidate / VM |
| --- | --- | --- | --- | ---: | ---: | ---: |
| startup | matches | matches | matches | 0.356× [0.330, 0.372] | 1.100× [0.974, 1.182] | 0.391× [0.352, 0.399] |
| arithmetic | matches | matches | matches | 28.225× [23.712, 30.602] | 0.911× [0.831, 0.983] | 25.719× [21.776, 27.467] |
| recursion_search | matches | matches | matches | 25.891× [23.203, 30.200] | 0.903× [0.884, 0.946] | 23.381× [21.239, 27.189] |
| import | matches | matches | matches | 25.153× [24.463, 28.089] | 0.905× [0.891, 0.926] | 22.763× [22.052, 25.508] |
| query_hit | matches | matches | matches | 26.771× [24.013, 29.796] | 0.902× [0.891, 0.920] | 24.154× [21.792, 26.817] |
| query_miss | matches | matches | matches | 29.130× [23.467, 30.190] | 0.905× [0.882, 0.972] | 26.357× [21.373, 27.532] |
| facts_only_20000 | matches | matches | matches | 5.850× [5.558, 6.039] | 0.907× [0.844, 0.912] | 5.308× [4.927, 5.459] |
| join_none_20000 | matches | matches | matches | 1.959× [1.927, 1.989] | 0.930× [0.914, 0.944] | 1.821× [1.793, 1.849] |
| broad_match_20000 | matches | matches | matches | 3.650× [3.521, 3.747] | 0.909× [0.890, 0.962] | 3.318× [3.255, 3.474] |
| inc_rule_20000 | matches | matches | matches | 1.266× [1.235, 1.320] | 0.942× [0.907, 0.982] | 1.193× [1.168, 1.225] |
| mixed_control_5000 | matches | matches | matches | 11.367× [10.834, 12.005] | 0.889× [0.870, 0.906] | 10.105× [9.678, 10.583] |
