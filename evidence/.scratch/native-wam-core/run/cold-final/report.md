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
| startup | vm | stable | 7.061 | 6.580 | 23980 |
| startup | base | stable | 212.998 | 209.691 | 23980 |
| startup | candidate | stable | 2.573 | 2.235 | 23980 |
| arithmetic | vm | stable | 8.335 | 7.632 | 23980 |
| arithmetic | base | stable | 216.794 | 213.077 | 23980 |
| arithmetic | candidate | stable | 215.513 | 212.550 | 23980 |
| recursion_search | vm | stable | 7.878 | 7.411 | 23980 |
| recursion_search | base | stable | 219.667 | 215.689 | 23980 |
| recursion_search | candidate | stable | 218.645 | 215.776 | 23980 |
| import | vm | stable | 8.548 | 7.911 | 23980 |
| import | base | stable | 223.743 | 219.176 | 23980 |
| import | candidate | stable | 226.109 | 222.382 | 23980 |
| query_hit | vm | stable | 7.049 | 6.643 | 23980 |
| query_hit | base | stable | 190.026 | 188.271 | 23980 |
| query_hit | candidate | stable | 194.628 | 192.251 | 23980 |
| query_miss | vm | stable | 7.130 | 6.743 | 23980 |
| query_miss | base | stable | 196.439 | 193.818 | 23980 |
| query_miss | candidate | stable | 190.820 | 188.820 | 23980 |
| facts_only_20000 | vm | stable | 39.766 | 38.835 | 23980 |
| facts_only_20000 | base | stable | 241.170 | 238.857 | 25130 |
| facts_only_20000 | candidate | stable | 231.255 | 229.027 | 23980 |
| join_none_20000 | vm | stable | 143.676 | 141.995 | 38220 |
| join_none_20000 | base | stable | 1280.169 | 1271.338 | 32752 |
| join_none_20000 | candidate | stable | 274.252 | 271.858 | 28554 |
| broad_match_20000 | vm | stable | 79.283 | 78.128 | 23980 |
| broad_match_20000 | base | stable | 289.822 | 287.433 | 29122 |
| broad_match_20000 | candidate | stable | 278.424 | 276.044 | 24136 |
| inc_rule_20000 | vm | stable | 250.861 | 249.122 | 25066 |
| inc_rule_20000 | base | stable | 333.595 | 331.158 | 25066 |
| inc_rule_20000 | candidate | stable | 325.159 | 321.493 | 25078 |
| mixed_control_5000 | vm | stable | 20.651 | 20.032 | 25124 |
| mixed_control_5000 | base | stable | 232.293 | 230.202 | 25124 |
| mixed_control_5000 | candidate | stable | 229.961 | 226.948 | 25124 |

| Case | Baseline vs VM | Candidate vs baseline | Candidate vs VM | Base / VM | Candidate / base | Candidate / VM |
| --- | --- | --- | --- | ---: | ---: | ---: |
| startup | matches | matches | matches | 30.167× [25.884, 30.832] | 0.012× [0.011, 0.014] | 0.364× [0.310, 0.418] |
| arithmetic | matches | matches | matches | 26.009× [24.571, 28.867] | 0.994× [0.982, 1.027] | 25.855× [24.438, 29.034] |
| recursion_search | matches | matches | matches | 27.883× [24.546, 29.084] | 0.995× [0.968, 1.035] | 27.753× [24.311, 29.233] |
| import | diverges | diverges | matches | — | — | 26.452× [23.987, 29.223] |
| query_hit | matches | matches | matches | 26.959× [26.281, 27.530] | 1.024× [1.004, 1.062] | 27.612× [27.141, 28.769] |
| query_miss | matches | matches | matches | 27.552× [26.701, 28.276] | 0.971× [0.941, 1.007] | 26.763× [26.503, 27.277] |
| facts_only_20000 | matches | matches | matches | 6.065× [5.944, 6.271] | 0.959× [0.939, 0.994] | 5.815× [5.715, 6.046] |
| join_none_20000 | matches | matches | matches | 8.910× [8.747, 9.298] | 0.214× [0.206, 0.222] | 1.909× [1.880, 1.967] |
| broad_match_20000 | matches | matches | matches | 3.656× [3.524, 3.696] | 0.961× [0.945, 0.975] | 3.512× [3.375, 3.566] |
| inc_rule_20000 | matches | matches | matches | 1.330× [1.298, 1.365] | 0.975× [0.956, 0.995] | 1.296× [1.260, 1.315] |
| mixed_control_5000 | matches | matches | matches | 11.248× [10.883, 11.511] | 0.990× [0.973, 1.009] | 11.135× [10.841, 11.440] |
