# Reused machines

Times are medians in microseconds. Loading includes definition parsing. First and repeated calls include answer formatting. Repeated calls check every answer.
Each process constructs one machine and runs a single read-only query repeatedly.
Ratios compare repeated calls. Brackets give paired block-bootstrap 95% intervals.
Values above one mean that the numerator took longer.

| Case | Engine | Init | Load | First | Repeated |
|---|---|---:|---:|---:|---:|
| query_hit | vm | 565.312 | 14.841 | 341.937 | 10.537 |
| query_hit | base | 201109.965 | 349.489 | 759.731 | 169.947 |
| query_hit | candidate | 180679.672 | 338.368 | 724.735 | 42.361 |
| query_miss | vm | 595.171 | 15.795 | 582.856 | 78.062 |
| query_miss | base | 200639.649 | 364.346 | 744.985 | 150.439 |
| query_miss | candidate | 181818.214 | 353.719 | 660.386 | 27.378 |
| recursion_search | vm | 578.354 | 50.035 | 566.267 | 15.606 |
| recursion_search | base | 201727.620 | 594.222 | 793.718 | 198.284 |
| recursion_search | candidate | 178372.519 | 605.655 | 749.394 | 61.591 |
| broad_match_20000 | vm | 586.618 | 48759.785 | 23037.446 | 22007.613 |
| broad_match_20000 | base | 197807.984 | 52676.043 | 36912.645 | 35513.086 |
| broad_match_20000 | candidate | 181415.806 | 52806.170 | 33444.005 | 31195.891 |
| join_none_20000 | vm | 616.170 | 39292.576 | 107837.833 | 97431.777 |
| join_none_20000 | base | 202074.554 | 40557.413 | 1100223.706 | 1103617.071 |
| join_none_20000 | candidate | 184940.395 | 41580.787 | 45675.642 | 39981.763 |
| arithmetic | vm | 616.518 | 0.632 | 81.110 | 8.472 |
| arithmetic | base | 225255.287 | 68.912 | 133.399 | 52.400 |
| arithmetic | candidate | 188551.339 | 65.404 | 133.976 | 5.316 |
| increment | vm | 571.679 | 23.335 | 89.505 | 4.131 |
| increment | base | 198220.255 | 178.798 | 23.788 | 3.305 |
| increment | candidate | 176820.853 | 186.322 | 24.457 | 3.130 |

| Case | Baseline / VM | Candidate / baseline | Candidate / VM |
|---|---:|---:|---:|
| query_hit | 16.129 [15.535, 17.070] | 0.249 [0.234, 0.268] | 4.020 [3.685, 4.449] |
| query_miss | 1.927 [1.849, 1.989] | 0.182 [0.175, 0.191] | 0.351 [0.332, 0.365] |
| recursion_search | 12.706 [12.362, 14.352] | 0.311 [0.277, 0.330] | 3.947 [3.869, 4.183] |
| broad_match_20000 | 1.614 [1.539, 1.660] | 0.878 [0.855, 0.905] | 1.418 [1.357, 1.464] |
| join_none_20000 | 11.327 [11.040, 11.803] | 0.036 [0.035, 0.038] | 0.410 [0.403, 0.428] |
| arithmetic | 6.185 [5.945, 6.565] | 0.101 [0.093, 0.116] | 0.628 [0.566, 0.736] |
| increment | 0.800 [0.717, 0.858] | 0.947 [0.916, 1.049] | 0.758 [0.678, 0.862] |
