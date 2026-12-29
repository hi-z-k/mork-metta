# Reused machines

Times are medians in microseconds. Loading includes definition parsing. First and repeated calls include answer formatting. Repeated calls check every answer.
Each process constructs one machine and runs a single read-only query repeatedly.
Ratios compare repeated calls. Brackets give paired block-bootstrap 95% intervals.
Values above one mean that the numerator took longer.

| Case | Engine | Init | Load | First | Repeated |
|---|---|---:|---:|---:|---:|
| query_hit | vm | 537.383 | 20.117 | 303.781 | 10.260 |
| query_hit | base | 190842.321 | 317.661 | 711.629 | 158.110 |
| query_hit | candidate | 186494.163 | 315.392 | 653.833 | 36.989 |
| query_miss | vm | 541.753 | 14.583 | 516.765 | 73.577 |
| query_miss | base | 186573.182 | 316.750 | 660.720 | 138.914 |
| query_miss | candidate | 188498.492 | 319.647 | 621.833 | 26.475 |
| recursion_search | vm | 530.746 | 60.144 | 508.336 | 14.848 |
| recursion_search | base | 186015.229 | 558.183 | 738.413 | 183.124 |
| recursion_search | candidate | 185730.948 | 570.634 | 710.823 | 58.485 |
| broad_match_20000 | vm | 575.685 | 45710.819 | 20917.049 | 20192.852 |
| broad_match_20000 | base | 186284.820 | 50168.166 | 34003.514 | 33362.819 |
| broad_match_20000 | candidate | 185440.842 | 49137.132 | 31175.438 | 29024.055 |
| join_none_20000 | vm | 586.121 | 35918.230 | 98219.070 | 89300.514 |
| join_none_20000 | base | 186525.084 | 37992.079 | 1022819.234 | 1013558.967 |
| join_none_20000 | candidate | 188752.323 | 38452.412 | 41488.728 | 37033.476 |
| arithmetic | vm | 566.784 | 0.532 | 77.368 | 7.411 |
| arithmetic | base | 182788.619 | 61.752 | 115.853 | 46.811 |
| arithmetic | candidate | 187901.385 | 68.924 | 121.942 | 4.545 |
| increment | vm | 571.910 | 23.101 | 83.569 | 3.727 |
| increment | base | 186303.244 | 181.262 | 23.505 | 3.013 |
| increment | candidate | 188517.174 | 174.429 | 23.065 | 2.996 |

| Case | Baseline / VM | Candidate / baseline | Candidate / VM |
|---|---:|---:|---:|
| query_hit | 15.411 [14.554, 17.382] | 0.234 [0.221, 0.247] | 3.605 [3.394, 3.938] |
| query_miss | 1.888 [1.757, 1.936] | 0.191 [0.180, 0.196] | 0.360 [0.333, 0.375] |
| recursion_search | 12.333 [11.728, 12.922] | 0.319 [0.303, 0.329] | 3.939 [3.668, 4.081] |
| broad_match_20000 | 1.652 [1.600, 1.668] | 0.870 [0.861, 0.896] | 1.437 [1.409, 1.466] |
| join_none_20000 | 11.350 [11.120, 11.576] | 0.037 [0.036, 0.037] | 0.415 [0.405, 0.418] |
| arithmetic | 6.316 [6.142, 6.454] | 0.097 [0.095, 0.105] | 0.613 [0.600, 0.672] |
| increment | 0.808 [0.795, 0.840] | 0.994 [0.952, 1.008] | 0.804 [0.788, 0.815] |
