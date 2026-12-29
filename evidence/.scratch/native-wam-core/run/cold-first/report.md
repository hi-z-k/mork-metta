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
| startup | vm | stable | 7.188 | 6.705 | 24392 |
| startup | base | stable | 203.303 | 199.648 | 24392 |
| startup | candidate | stable | 2.637 | 2.305 | 24392 |
| arithmetic | vm | stable | 7.201 | 6.756 | 24392 |
| arithmetic | base | stable | 209.712 | 205.824 | 24392 |
| arithmetic | candidate | stable | 201.686 | 199.414 | 24392 |
| recursion_search | vm | stable | 7.893 | 7.415 | 24392 |
| recursion_search | base | stable | 207.243 | 204.688 | 24392 |
| recursion_search | candidate | stable | 200.909 | 198.666 | 24392 |
| import | vm | stable | 8.863 | 8.306 | 24392 |
| import | base | stable | 257.221 | 252.665 | 24392 |
| import | candidate | stable | 235.591 | 231.150 | 24392 |
| query_hit | vm | stable | 7.361 | 6.872 | 24392 |
| query_hit | base | stable | 208.655 | 205.938 | 24392 |
| query_hit | candidate | stable | 206.371 | 203.789 | 24392 |
| query_miss | vm | stable | 8.684 | 8.183 | 24392 |
| query_miss | base | stable | 213.547 | 210.408 | 24392 |
| query_miss | candidate | stable | 215.612 | 212.624 | 24392 |
| facts_only_20000 | vm | stable | 42.129 | 41.165 | 24392 |
| facts_only_20000 | base | stable | 263.559 | 257.739 | 25196 |
| facts_only_20000 | candidate | stable | 245.793 | 242.988 | 24392 |
| join_none_20000 | vm | stable | 151.760 | 149.852 | 38236 |
| join_none_20000 | base | stable | 1383.923 | 1370.847 | 32664 |
| join_none_20000 | candidate | stable | 575.657 | 569.953 | 32256 |
| broad_match_20000 | vm | stable | 83.956 | 82.709 | 24392 |
| broad_match_20000 | base | stable | 327.974 | 324.398 | 29132 |
| broad_match_20000 | candidate | stable | 296.632 | 291.960 | 24392 |
| inc_rule_20000 | vm | stable | 284.241 | 281.281 | 25216 |
| inc_rule_20000 | base | stable | 374.445 | 369.452 | 25216 |
| inc_rule_20000 | candidate | stable | 371.675 | 367.559 | 25216 |
| mixed_control_5000 | vm | stable | 22.521 | 21.406 | 25216 |
| mixed_control_5000 | base | stable | 255.378 | 250.192 | 25216 |
| mixed_control_5000 | candidate | stable | 248.408 | 244.533 | 25216 |

| Case | Baseline vs VM | Candidate vs baseline | Candidate vs VM | Base / VM | Candidate / base | Candidate / VM |
| --- | --- | --- | --- | ---: | ---: | ---: |
| startup | matches | matches | matches | 28.282× [27.505, 30.274] | 0.013× [0.012, 0.014] | 0.367× [0.340, 0.376] |
| arithmetic | matches | matches | matches | 29.124× [28.452, 30.701] | 0.962× [0.944, 0.982] | 28.009× [27.363, 28.993] |
| recursion_search | matches | matches | matches | 26.255× [24.297, 31.178] | 0.969× [0.894, 0.977] | 25.453× [23.734, 27.885] |
| import | diverges | diverges | matches | — | — | 26.581× [24.811, 26.707] |
| query_hit | matches | matches | matches | 28.346× [26.160, 28.346] | 0.989× [0.970, 1.010] | 28.035× [25.366, 28.462] |
| query_miss | matches | matches | matches | 24.591× [23.690, 25.730] | 1.010× [0.967, 1.077] | 24.829× [23.698, 27.718] |
| facts_only_20000 | matches | matches | matches | 6.256× [6.089, 6.412] | 0.933× [0.924, 0.958] | 5.834× [5.790, 5.923] |
| join_none_20000 | matches | matches | matches | 9.119× [9.014, 9.574] | 0.416× [0.382, 0.424] | 3.793× [3.653, 3.881] |
| broad_match_20000 | matches | matches | matches | 3.906× [2.476, 3.948] | 0.904× [0.904, 1.021] | 3.533× [2.360, 4.009] |
| inc_rule_20000 | matches | matches | matches | 1.317× [1.219, 1.394] | 0.993× [0.946, 1.281] | 1.308× [1.153, 1.786] |
| mixed_control_5000 | matches | matches | matches | 11.340× [11.340, 12.279] | 0.973× [0.884, 0.994] | 11.030× [10.851, 11.345] |
