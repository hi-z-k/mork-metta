# Reused machines

Times are medians in microseconds. Loading includes definition parsing. First and repeated calls include answer formatting. Repeated calls check every answer.
Each process constructs one machine and runs a single read-only query repeatedly.
Ratios compare repeated calls. Brackets give paired block-bootstrap 95% intervals.
Values above one mean that the numerator took longer.

| Case | Engine | Init | Load | First | Repeated |
|---|---|---:|---:|---:|---:|
| query_hit | vm | 544.524 | 14.007 | 305.575 | 10.428 |
| query_hit | base | 184496.985 | 315.382 | 696.421 | 155.817 |
| query_hit | candidate | 185808.250 | 316.702 | 666.052 | 37.385 |
| query_miss | vm | 550.118 | 14.318 | 509.409 | 74.170 |
| query_miss | base | 187043.277 | 319.005 | 664.929 | 137.170 |
| query_miss | candidate | 187007.935 | 307.889 | 595.463 | 25.685 |
| recursion_search | vm | 526.295 | 55.477 | 450.256 | 14.639 |
| recursion_search | base | 186999.573 | 559.693 | 715.197 | 183.558 |
| recursion_search | candidate | 187863.808 | 557.250 | 607.443 | 59.025 |
| broad_match_20000 | vm | 571.016 | 45629.869 | 21084.107 | 20181.400 |
| broad_match_20000 | base | 190387.826 | 49245.302 | 33725.943 | 32822.440 |
| broad_match_20000 | candidate | 188920.386 | 50134.520 | 31511.641 | 29838.398 |
| join_none_20000 | vm | 569.544 | 36461.323 | 97994.440 | 89934.276 |
| join_none_20000 | base | 187834.470 | 37440.718 | 1020501.203 | 998274.863 |
| join_none_20000 | candidate | 185141.258 | 37978.621 | 41879.306 | 37127.930 |
| arithmetic | vm | 558.469 | 0.573 | 78.187 | 7.526 |
| arithmetic | base | 185257.168 | 63.893 | 118.891 | 46.829 |
| arithmetic | candidate | 187363.060 | 56.904 | 119.358 | 4.550 |
| increment | vm | 551.595 | 21.212 | 81.558 | 3.780 |
| increment | base | 184678.298 | 177.435 | 22.977 | 3.050 |
| increment | candidate | 188793.139 | 180.558 | 23.317 | 3.013 |

| Case | Baseline / VM | Candidate / baseline | Candidate / VM |
|---|---:|---:|---:|
| query_hit | 14.942 [14.319, 16.685] | 0.240 [0.233, 0.259] | 3.585 [3.436, 4.125] |
| query_miss | 1.849 [1.824, 1.949] | 0.187 [0.177, 0.194] | 0.346 [0.333, 0.360] |
| recursion_search | 12.539 [11.470, 13.414] | 0.322 [0.312, 0.335] | 4.032 [3.695, 4.348] |
| broad_match_20000 | 1.626 [1.609, 1.699] | 0.909 [0.873, 0.932] | 1.479 [1.461, 1.506] |
| join_none_20000 | 11.100 [10.881, 11.268] | 0.037 [0.037, 0.038] | 0.413 [0.405, 0.418] |
| arithmetic | 6.223 [5.981, 6.409] | 0.097 [0.095, 0.103] | 0.605 [0.580, 0.659] |
| increment | 0.807 [0.774, 0.829] | 0.988 [0.942, 1.016] | 0.797 [0.769, 0.808] |
