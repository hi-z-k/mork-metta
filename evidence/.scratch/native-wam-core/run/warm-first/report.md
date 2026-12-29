# Reused machines

Times are medians in microseconds. Loading includes definition parsing. First and repeated calls include answer formatting. Repeated calls check every answer.
Each process constructs one machine and runs a single read-only query repeatedly.
Ratios compare repeated calls. Brackets give paired block-bootstrap 95% intervals.
Values above one mean that the numerator took longer.

| Case | Engine | Init | Load | First | Repeated |
|---|---|---:|---:|---:|---:|
| query_hit | vm | 640.737 | 15.728 | 355.492 | 10.116 |
| query_hit | base | 205538.264 | 333.335 | 658.330 | 174.500 |
| query_hit | candidate | 197974.156 | 327.478 | 896.773 | 41.571 |
| query_miss | vm | 618.019 | 21.654 | 606.859 | 83.242 |
| query_miss | base | 327824.549 | 362.520 | 776.793 | 169.565 |
| query_miss | candidate | 257225.965 | 400.571 | 667.257 | 31.693 |
| recursion_search | vm | 588.630 | 61.436 | 576.083 | 14.336 |
| recursion_search | base | 201601.676 | 698.470 | 849.683 | 201.215 |
| recursion_search | candidate | 198868.537 | 658.225 | 781.624 | 61.557 |
| broad_match_20000 | vm | 618.139 | 48524.662 | 23198.993 | 21849.692 |
| broad_match_20000 | base | 196662.401 | 53439.804 | 37109.476 | 34583.983 |
| broad_match_20000 | candidate | 202690.211 | 53533.787 | 35250.001 | 32952.892 |
| join_none_20000 | vm | 597.880 | 39215.161 | 108541.562 | 107972.418 |
| join_none_20000 | base | 198933.503 | 40389.135 | 1145807.580 | 1139502.170 |
| join_none_20000 | candidate | 207994.802 | 41473.831 | 306952.341 | 296116.324 |
| arithmetic | vm | 669.701 | 0.669 | 73.339 | 7.699 |
| arithmetic | base | 206036.067 | 76.712 | 135.172 | 49.247 |
| arithmetic | candidate | 198351.176 | 58.969 | 136.566 | 4.671 |
| increment | vm | 668.908 | 39.200 | 147.403 | 4.316 |
| increment | base | 201761.045 | 188.795 | 24.894 | 3.455 |
| increment | candidate | 226031.645 | 184.271 | 36.590 | 3.181 |

| Case | Baseline / VM | Candidate / baseline | Candidate / VM |
|---|---:|---:|---:|
| query_hit | 17.249 [16.585, 20.316] | 0.238 [0.225, 0.407] | 4.109 [3.724, 8.271] |
| query_miss | 2.037 [1.837, 2.037] | 0.187 [0.115, 0.312] | 0.381 [0.218, 0.636] |
| recursion_search | 14.036 [12.743, 14.036] | 0.306 [0.303, 0.467] | 4.294 [3.855, 6.551] |
| broad_match_20000 | 1.583 [1.227, 1.657] | 0.953 [0.854, 1.113] | 1.508 [1.366, 1.508] |
| join_none_20000 | 10.554 [8.753, 12.558] | 0.260 [0.247, 0.274] | 2.743 [2.402, 3.105] |
| arithmetic | 6.397 [6.090, 7.392] | 0.095 [0.089, 0.095] | 0.607 [0.578, 0.657] |
| increment | 0.800 [0.663, 0.906] | 0.921 [0.921, 2.093] | 0.737 [0.632, 1.732] |
