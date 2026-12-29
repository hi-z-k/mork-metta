# Reused machines

Times are medians in microseconds. Loading includes definition parsing. First and repeated calls include answer formatting. Repeated calls check every answer.
Each process constructs one machine and runs a single read-only query repeatedly.
The last column compares repeated calls only. Values above one mean the candidate took longer.

| Case | Engine | Init | Load | First | Repeated | Candidate / VM (95% interval) |
|---|---|---:|---:|---:|---:|---|
| query_hit | vm | 578.485 | 14.457 | 321.909 | 11.090 |  |
| query_hit | base | 211224.661 | 346.884 | 797.086 | 168.579 |  |
| query_hit | candidate | 197355.106 | 343.854 | 670.394 | 175.155 | 15.793 [15.569, 16.455] |
| query_miss | vm | 692.324 | 15.776 | 649.884 | 95.466 |  |
| query_miss | base | 199438.660 | 359.495 | 595.388 | 150.426 |  |
| query_miss | candidate | 242693.963 | 372.020 | 771.521 | 157.477 | 1.650 [1.377, 2.111] |
| recursion_search | vm | 652.830 | 55.932 | 584.959 | 14.320 |  |
| recursion_search | base | 201850.363 | 597.637 | 782.375 | 211.180 |  |
| recursion_search | candidate | 219449.865 | 667.396 | 840.769 | 209.923 | 14.660 [14.660, 15.831] |
| broad_match_20000 | vm | 619.195 | 51046.921 | 24335.941 | 22260.218 |  |
| broad_match_20000 | base | 209116.898 | 54937.027 | 37936.299 | 37364.928 |  |
| broad_match_20000 | candidate | 214784.673 | 54969.559 | 38201.984 | 36477.409 | 1.639 [1.470, 1.672] |
| join_none_20000 | vm | 557.952 | 35868.472 | 98011.320 | 91663.596 |  |
| join_none_20000 | base | 218722.710 | 38085.198 | 1014629.954 | 1108928.470 |  |
| join_none_20000 | candidate | 217857.149 | 43337.593 | 1171536.038 | 1043500.463 | 11.384 [11.004, 12.339] |
| arithmetic | vm | 626.850 | 0.513 | 87.748 | 7.925 |  |
| arithmetic | base | 199221.096 | 84.161 | 161.308 | 51.581 |  |
| arithmetic | candidate | 199658.201 | 62.413 | 117.102 | 53.668 | 6.772 [5.554, 7.022] |
| increment | vm | 600.618 | 20.673 | 82.119 | 3.879 |  |
| increment | base | 194565.847 | 190.025 | 28.973 | 3.193 |  |
| increment | candidate | 200239.131 | 200.296 | 25.180 | 3.289 | 0.848 [0.846, 0.892] |
