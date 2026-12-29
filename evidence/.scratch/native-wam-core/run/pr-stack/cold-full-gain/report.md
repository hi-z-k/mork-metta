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
| startup | vm | stable | 6.976 | 6.520 | 24656 |
| startup | base | stable | 206.172 | 203.462 | 24656 |
| startup | candidate | stable | 2.718 | 2.377 | 24656 |
| arithmetic | vm | stable | 7.342 | 6.889 | 24656 |
| arithmetic | base | stable | 209.118 | 205.732 | 24656 |
| arithmetic | candidate | stable | 189.538 | 185.117 | 24656 |
| recursion_search | vm | stable | 7.819 | 7.341 | 24656 |
| recursion_search | base | stable | 220.538 | 217.471 | 24656 |
| recursion_search | candidate | stable | 194.108 | 191.854 | 24656 |
| import | vm | stable | 8.517 | 7.962 | 24656 |
| import | base | stable | 232.813 | 229.885 | 24656 |
| import | candidate | stable | 229.959 | 226.662 | 24656 |
| query_hit | vm | stable | 7.599 | 7.097 | 24656 |
| query_hit | base | stable | 213.683 | 211.025 | 24656 |
| query_hit | candidate | stable | 195.443 | 192.765 | 24656 |
| query_miss | vm | stable | 8.149 | 7.657 | 24656 |
| query_miss | base | stable | 252.569 | 249.006 | 24656 |
| query_miss | candidate | stable | 192.534 | 190.168 | 24656 |
| facts_only_20000 | vm | stable | 41.110 | 40.183 | 24656 |
| facts_only_20000 | base | stable | 259.400 | 256.769 | 25534 |
| facts_only_20000 | candidate | stable | 230.789 | 226.256 | 24656 |
| join_none_20000 | vm | stable | 153.937 | 151.781 | 38716 |
| join_none_20000 | base | stable | 1375.707 | 1365.497 | 33246 |
| join_none_20000 | candidate | stable | 278.022 | 275.150 | 28454 |
| broad_match_20000 | vm | stable | 85.660 | 84.364 | 24656 |
| broad_match_20000 | base | stable | 323.957 | 320.240 | 29526 |
| broad_match_20000 | candidate | stable | 280.374 | 276.677 | 24656 |
| inc_rule_20000 | vm | stable | 287.091 | 283.548 | 25702 |
| inc_rule_20000 | base | stable | 374.157 | 370.622 | 25710 |
| inc_rule_20000 | candidate | stable | 333.768 | 330.718 | 25712 |
| mixed_control_5000 | vm | stable | 23.519 | 22.735 | 25768 |
| mixed_control_5000 | base | stable | 262.454 | 259.596 | 25768 |
| mixed_control_5000 | candidate | stable | 234.833 | 231.656 | 25768 |

| Case | Baseline vs VM | Candidate vs baseline | Candidate vs VM | Base / VM | Candidate / base | Candidate / VM |
| --- | --- | --- | --- | ---: | ---: | ---: |
| startup | matches | matches | matches | 29.554× [29.044, 30.827] | 0.013× [0.013, 0.014] | 0.390× [0.383, 0.421] |
| arithmetic | matches | matches | matches | 28.481× [25.402, 29.571] | 0.906× [0.874, 0.925] | 25.814× [22.941, 26.342] |
| recursion_search | matches | matches | matches | 28.207× [26.069, 29.834] | 0.880× [0.854, 0.917] | 24.827× [23.235, 26.182] |
| import | diverges | diverges | matches | — | — | 26.999× [23.627, 30.538] |
| query_hit | matches | matches | matches | 28.119× [27.265, 29.845] | 0.915× [0.874, 1.003] | 25.719× [24.574, 28.383] |
| query_miss | matches | matches | matches | 30.995× [23.917, 35.684] | 0.762× [0.650, 1.014] | 23.628× [20.489, 28.586] |
| facts_only_20000 | matches | matches | matches | 6.310× [6.177, 6.398] | 0.890× [0.866, 0.915] | 5.614× [5.416, 5.772] |
| join_none_20000 | matches | matches | matches | 8.937× [8.806, 9.120] | 0.202× [0.198, 0.206] | 1.806× [1.763, 1.844] |
| broad_match_20000 | matches | matches | matches | 3.782× [3.604, 4.691] | 0.865× [0.702, 0.898] | 3.273× [3.131, 3.400] |
| inc_rule_20000 | matches | matches | matches | 1.303× [1.267, 1.343] | 0.892× [0.874, 0.919] | 1.163× [1.137, 1.207] |
| mixed_control_5000 | matches | matches | matches | 11.159× [10.866, 11.746] | 0.895× [0.880, 0.904] | 9.985× [9.726, 10.530] |
