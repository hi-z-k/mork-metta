# WAM component comparison

3 measured blocks per case on CPU 0. Archived VM digest verified.
Medians use successful measured invocations. Semantic checks include the warmup (block zero).
Time ratios compare medians over the same blocks for roles with stable matching results.
Brackets show paired block-bootstrap 95% intervals. Ratios above 1 mean the numerator took longer.
A one-block smoke omits the warmup and interval.

These cold-process measurements include loading, evaluation and output. Reused-machine
execution, first-answer latency and isolated internal phases are unmeasured.

| Case | Role | Outcome | Wall median (ms) | CPU median (ms) | Peak RSS median (KiB) |
| --- | --- | --- | ---: | ---: | ---: |
| startup | vm | stable | 7.317 | 6.904 | 24536 |
| startup | base | stable | 205.515 | 202.505 | 24536 |
| startup | candidate | stable | 204.983 | 202.811 | 24536 |
| arithmetic | vm | stable | 7.865 | 7.350 | 24536 |
| arithmetic | base | stable | 206.193 | 203.929 | 24536 |
| arithmetic | candidate | stable | 203.143 | 201.048 | 24536 |
| recursion_search | vm | stable | 8.201 | 7.698 | 24536 |
| recursion_search | base | stable | 214.257 | 211.711 | 24536 |
| recursion_search | candidate | stable | 211.491 | 208.861 | 24536 |
| import | vm | stable | 7.630 | 7.151 | 24536 |
| import | base | stable | 204.611 | 201.788 | 24536 |
| import | candidate | stable | 207.930 | 204.369 | 24536 |
| query_hit | vm | stable | 7.943 | 7.439 | 24536 |
| query_hit | base | stable | 205.431 | 203.136 | 24536 |
| query_hit | candidate | stable | 208.625 | 206.233 | 24536 |
| query_miss | vm | stable | 8.039 | 7.548 | 24536 |
| query_miss | base | stable | 206.126 | 203.935 | 24536 |
| query_miss | candidate | stable | 206.772 | 204.353 | 24536 |
| facts_only_20000 | vm | stable | 72.477 | 71.233 | 24536 |
| facts_only_20000 | base | stable | 256.642 | 254.047 | 25496 |
| facts_only_20000 | candidate | stable | 311.034 | 307.820 | 25512 |
| join_none_20000 | vm | stable | 151.840 | 150.074 | 38624 |
| join_none_20000 | base | stable | 1354.201 | 1342.069 | 33244 |
| join_none_20000 | candidate | stable | 1350.644 | 1340.154 | 33324 |
| broad_match_20000 | vm | stable | 87.332 | 85.240 | 24536 |
| broad_match_20000 | base | stable | 327.624 | 324.289 | 29512 |
| broad_match_20000 | candidate | stable | 328.773 | 323.071 | 29536 |
| inc_rule_20000 | vm | stable | 277.824 | 275.352 | 25172 |
| inc_rule_20000 | base | stable | 364.069 | 359.185 | 25172 |
| inc_rule_20000 | candidate | stable | 356.919 | 352.288 | 25172 |
| mixed_control_5000 | vm | stable | 22.995 | 22.318 | 25172 |
| mixed_control_5000 | base | stable | 253.881 | 251.297 | 25172 |
| mixed_control_5000 | candidate | stable | 259.141 | 256.315 | 25172 |

| Case | Baseline vs VM | Candidate vs baseline | Candidate vs VM | Base / VM | Candidate / base | Candidate / VM |
| --- | --- | --- | --- | ---: | ---: | ---: |
| startup | matches | matches | matches | 28.088× [27.450, 28.428] | 0.997× [0.997, 1.007] | 28.015× [27.629, 28.354] |
| arithmetic | matches | matches | matches | 26.216× [25.285, 27.027] | 0.985× [0.985, 1.099] | 25.828× [25.583, 29.244] |
| recursion_search | matches | matches | matches | 26.126× [23.281, 27.592] | 0.987× [0.968, 1.048] | 25.789× [24.391, 27.080] |
| import | diverges | matches | diverges | — | 1.016× [1.010, 1.035] | — |
| query_hit | matches | matches | matches | 25.863× [25.568, 29.056] | 1.016× [0.984, 1.041] | 26.265× [26.065, 28.596] |
| query_miss | matches | matches | matches | 25.640× [23.884, 25.673] | 1.003× [0.994, 1.003] | 25.720× [23.730, 25.720] |
| facts_only_20000 | matches | matches | matches | 3.541× [3.515, 5.038] | 1.212× [1.012, 1.405] | 4.291× [3.583, 7.080] |
| join_none_20000 | matches | matches | matches | 8.919× [8.879, 9.594] | 0.997× [0.816, 1.002] | 8.895× [7.831, 9.155] |
| broad_match_20000 | matches | matches | matches | 3.751× [3.659, 3.816] | 1.004× [0.992, 1.020] | 3.765× [3.722, 3.821] |
| inc_rule_20000 | matches | matches | matches | 1.310× [1.283, 1.310] | 0.980× [0.972, 1.012] | 1.285× [1.246, 1.326] |
| mixed_control_5000 | matches | matches | matches | 11.041× [10.552, 11.623] | 1.021× [0.969, 1.043] | 11.270× [11.002, 11.730] |
