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
| startup | vm | stable | 6.586 | 6.215 | 24576 |
| startup | base | stable | 189.091 | 187.281 | 24576 |
| startup | candidate | stable | 2.444 | 2.119 | 24576 |
| arithmetic | vm | stable | 6.935 | 6.530 | 24576 |
| arithmetic | base | stable | 190.986 | 189.146 | 24576 |
| arithmetic | candidate | stable | 198.549 | 195.687 | 24576 |
| recursion_search | vm | stable | 7.127 | 6.740 | 24576 |
| recursion_search | base | stable | 190.597 | 188.506 | 24576 |
| recursion_search | candidate | stable | 189.742 | 187.967 | 24576 |
| import | vm | stable | 7.397 | 6.947 | 24576 |
| import | base | stable | 190.650 | 188.649 | 24576 |
| import | candidate | stable | 189.985 | 188.157 | 24576 |
| query_hit | vm | stable | 6.937 | 6.542 | 24576 |
| query_hit | base | stable | 191.170 | 188.648 | 24576 |
| query_hit | candidate | stable | 188.726 | 186.671 | 24576 |
| query_miss | vm | stable | 7.034 | 6.602 | 24576 |
| query_miss | base | stable | 189.481 | 187.305 | 24576 |
| query_miss | candidate | stable | 189.133 | 186.880 | 24576 |
| facts_only_20000 | vm | stable | 39.648 | 38.912 | 24576 |
| facts_only_20000 | base | stable | 238.734 | 235.888 | 25150 |
| facts_only_20000 | candidate | stable | 226.433 | 223.936 | 24576 |
| join_none_20000 | vm | stable | 140.734 | 138.267 | 38276 |
| join_none_20000 | base | stable | 1273.452 | 1264.126 | 32736 |
| join_none_20000 | candidate | stable | 270.291 | 268.066 | 28722 |
| broad_match_20000 | vm | stable | 77.790 | 76.685 | 24576 |
| broad_match_20000 | base | stable | 291.692 | 289.124 | 29104 |
| broad_match_20000 | candidate | stable | 272.567 | 270.315 | 24576 |
| inc_rule_20000 | vm | stable | 251.914 | 250.109 | 25754 |
| inc_rule_20000 | base | stable | 333.027 | 329.781 | 25762 |
| inc_rule_20000 | candidate | stable | 317.510 | 315.229 | 25766 |
| mixed_control_5000 | vm | stable | 20.248 | 19.625 | 25820 |
| mixed_control_5000 | base | stable | 232.673 | 230.636 | 25820 |
| mixed_control_5000 | candidate | stable | 228.831 | 225.944 | 25820 |

| Case | Baseline vs VM | Candidate vs baseline | Candidate vs VM | Base / VM | Candidate / base | Candidate / VM |
| --- | --- | --- | --- | ---: | ---: | ---: |
| startup | matches | matches | matches | 28.712× [28.502, 29.344] | 0.013× [0.012, 0.013] | 0.371× [0.351, 0.383] |
| arithmetic | matches | matches | matches | 27.540× [26.681, 28.191] | 1.040× [0.996, 1.064] | 28.630× [26.909, 29.329] |
| recursion_search | matches | matches | matches | 26.744× [26.347, 27.142] | 0.996× [0.985, 1.007] | 26.624× [26.078, 26.903] |
| import | diverges | diverges | matches | — | — | 25.683× [21.972, 26.735] |
| query_hit | matches | matches | matches | 27.557× [27.005, 27.851] | 0.987× [0.970, 1.002] | 27.205× [26.654, 27.421] |
| query_miss | matches | matches | matches | 26.936× [26.676, 27.848] | 0.998× [0.977, 1.010] | 26.887× [26.598, 27.506] |
| facts_only_20000 | matches | matches | matches | 6.021× [5.868, 6.163] | 0.948× [0.934, 0.986] | 5.711× [5.571, 5.910] |
| join_none_20000 | matches | matches | matches | 9.049× [8.924, 9.293] | 0.212× [0.206, 0.218] | 1.921× [1.862, 1.973] |
| broad_match_20000 | matches | matches | matches | 3.750× [3.662, 3.805] | 0.934× [0.922, 0.996] | 3.504× [3.439, 3.704] |
| inc_rule_20000 | matches | matches | matches | 1.322× [1.306, 1.348] | 0.953× [0.939, 0.978] | 1.260× [1.250, 1.293] |
| mixed_control_5000 | matches | matches | matches | 11.491× [11.327, 11.797] | 0.983× [0.956, 1.010] | 11.301× [11.131, 11.621] |
