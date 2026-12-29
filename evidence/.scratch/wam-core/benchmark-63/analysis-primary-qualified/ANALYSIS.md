# [INTERMEDIATE] VM vs WAM Benchmark Analysis (Ticket 63 / 64 / 67)

> **Status: INTERMEDIATE ANALYSIS** — Machine-generated descriptive report from `analyze_results.py`. Verify run completion, provenance integrity, and per-cell caveats before treating any cell as final.

## 1. Provenance & Methodology

- **Report Status:** Intermediate
- **Run Status:** `completed` | **Integrity Valid:** `True`
- **Protocol version:** `64-v2` (run metadata: `64-v2`)
- **Manifest:** `/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/manifest.json` (`sha256:2ad492fb27b0f4b8c04298802e37b5abe08b316198b4ee57572ea8ba950b2df0`)
- **Results:** `/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63/runs/ticket66-primary-20261208T155500Z/results.jsonl` (`sha256:328d210a60674104fc91720e43a760a50c024e199672fdd7e2d60d6bb8cf6801` (1894110 parsed bytes))
- **Binary SHA-256:** `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177` (manifest pin: `4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177`)
- **Selected cases:** 84 case(s)
- **App / WAM-Core / MORK revisions:** `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1` / `82d2901fbfd72a4cdb905237edfa822bfff82127` / `47694d1adf9ae5d7afc87a533b35b6f8f126e7b9`
- **Scaling governor / CPU affinity:** `powersave` / `[0]`
- **Analysis generated (UTC):** `2026-12-08T17:07:06.287730+00:00`
- **Record accounting:** 1778 total records (1610 measured, 168 per-case warmup excluded, 0 session warmup excluded, 1371 interference-flagged, 0 undeclared extra pairs excluded, 0 invalid-cap records excluded, 0 paired invalid-wall exclusions).

### Statistical Method & Practical Threshold

- **Ratio definition:** Paired `VM / WAM` wall-time ratio (`< 0.95` indicates VM is faster; `> 1.05` indicates WAM is faster), computed **only** over declared paired measured invocations (`1 <= pair <= expected_pairs`, `is_warmup = false`, matching `cap_s`) where **both** backends achieved `PASS` (`ok = true`, `timed_out = false`, positive finite `wall_s`).
- **Per-backend metrics:** Wall/CPU/RSS medians and IQRs are computed over each backend's correct complete (`PASS`) samples with valid positive finite `wall_s` only; `FAIL`, `TIMEOUT`, `CRASH`, `MISSING`, and invalid `wall_s` exclusions are reported separately.
- **Bootstrap 95% CI:** Paired-block percentile bootstrap (`B = 10000` resamples, base seed `20261263`, per-case SHA-256-derived seed) resampling independent 2-pair balanced blocks `(pair - 1) // 2` with replacement (Type-7 linear interpolation at 2.5% and 97.5%). Frozen primary confirmatory floor requires `10` pairs and `5` complete 2-pair blocks.
- **Execution order & limitations:** Actual execution order is derived from input record sequence when available and cross-checked against `order_mode` and manifest `order_schedule`. Limitation: Runner records lack per-sample timestamps or sequence IDs; execution order is inferred from input record sequence when available and cannot detect post-hoc file reordering or determine order for single-sided pairs.
- **Interference confirmatory-label gate:** Per PROTOCOL.md 3.4, any cell containing an interference_suspected pair and lacking documented valid replacement blocks cannot receive confirmatory vm_advantage, wam_advantage, or equivalent_within_margin labels. Its paired estimates are retained as provisional/descriptive, and the affected flagged block counts plus the missing replacement support are reported.
- **Replacement blocks:** Unsupported (`protocol_version` 64-v2 replacement blocks are never silently substituted; pairs outside `1..expected_pairs` are excluded as undeclared extra pairs).
- **Practical equivalence band:** `±5.0%` around `1.0` -> `[0.9500, 1.0500]`.

### Small-Sample & Validity Caveats

- Frozen primary 10s matrix requires N=10 paired PASS samples across 5 complete 2-pair blocks for confirmatory conclusions; cells with fewer pairs or blocks are downgraded to preliminary_small_sample or incomplete_or_failed.
- Main 10s matrix (N=10, 5 balanced 2-pair blocks) has 5^5=3125 ordered block resamples (126 unique multisets), quantizing 2.5%/97.5% percentile tails.
- Diagnostic 120s cells (N=3, 2 blocks: 1x2-pair + 1x1-pair) have only 2^2=4 ordered block resamples (3 unique multisets) and are strictly exploratory.
- Incomplete bootstrap blocks (size != 2 from odd pair counts or missing/failed pairs) carry unequal resample weights and break 2-pair order balance.
- Wholly absent bootstrap blocks (where both pairs of a 2-pair block are missing/failed/excluded) are omitted from bootstrap draws, reducing effective n_blocks below expected_n_blocks.
- Protocol replacement blocks (PROTOCOL.md 3.4.4) are unsupported; extra pairs outside 1..expected_pairs are excluded rather than substituted.
- Any interference_suspected pair in a cell without documented valid replacement blocks suppresses confirmatory advantage/equivalence labels; estimates remain provisional/descriptive and flagged block counts are disclosed.
- Runner records lack per-sample timestamps or sequence IDs; execution order is inferred from input record sequence when available and cannot detect post-hoc file reordering or determine order for single-sided pairs.
- Component cases (20 cells) are exploratory with unadjusted per-cell 95% intervals.
- Short invocations (<100ms) reflect process launch, dynamic linking, and runtime initialization overhead.
- **Measured startup floor (`comp_c1_startup_empty`):** VM median `0.0109s`, WAM median `0.4023s`.

## 2. Rollup by Timeout Cap (10s vs 120s Strictly Separate)

| Cap Bucket | Cases | Both Full PASS | Integrity Invalid | Paired PASS Samples | VM P/F/T/C/M | WAM P/F/T/C/M | Flagged Interference | Flagged Blocks | Confirmatory Suppressed | Conclusions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `10s` | 79 | 71 | 0 | 710 | 768/0/22/0/0 | 710/0/60/20/0 | 1343 | 340 | 73 | provisional_descriptive_interference_suspected (incomparable_no_paired_pass; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported): 1, provisional_descriptive_interference_suspected (incomparable_no_paired_pass; flagged_pairs=7/10; flagged_blocks=4/5; replacement_blocks=unsupported): 1, provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported): 6, provisional_descriptive_interference_suspected (inconclusive_overlaps_margin; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported): 1, provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=1/10; flagged_blocks=1/5; replacement_blocks=unsupported): 2, provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported): 52, provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=3/10; flagged_blocks=2/5; replacement_blocks=unsupported): 1, provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=4/10; flagged_blocks=2/5; replacement_blocks=unsupported): 2, provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=5/10; flagged_blocks=3/5; replacement_blocks=unsupported): 2, provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=6/10; flagged_blocks=3/5; replacement_blocks=unsupported): 1, provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=8/10; flagged_blocks=4/5; replacement_blocks=unsupported): 1, provisional_descriptive_interference_suspected (margin_wam_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported): 3, vm_advantage: 5, wam_advantage: 1 |
| `120s` | 5 | 4 | 0 | 12 | 15/0/0/0/0 | 12/0/3/0/0 | 28 | 9 | 5 | diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=2/3; flagged_blocks=1/2; replacement_blocks=unsupported): 1, diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported): 3, diagnostic_provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported): 1 |

## 3. Primary 10s-Cap Matrix

### 3.1 Category: `workload` (39 cases)

| Case ID | Group | Paired/Exp | VM P/F/T/C/M | WAM P/F/T/C/M | VM Wall Med (IQR) s | WAM Wall Med (IQR) s | VM RSS Med (IQR) KiB | WAM RSS Med (IQR) KiB | Paired Ratio VM/WAM [95% CI] | Conclusion |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `fib_15` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0126 (0.0013) | 0.4426 (0.0394) | 14056 (1912) | 23616 (3177) | 0.0280 [0.0244, 0.0295] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fib_25` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0136 (0.0024) | 0.7499 (0.1137) | 16598 (166) | 31678 (2040) | 0.0172 [0.0164, 0.0240] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fib_32` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0124 (0.0019) | 8.0362 (0.4586) | 16742 (186) | 77052 (2169) | 0.0016 [0.0015, 0.0017] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fib_33` | `compute` | 0/10 | 10/0/0/0/0 | 0/0/10/0/0 | 0.0114 (0.0010) | — | 16754 (111) | — | — | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fibsmart_10000` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.1275 (0.0072) | 0.4204 (0.0356) | 33240 (300) | 39164 (196) | 0.2993 [0.2956, 0.3101] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fibsmart_50000` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.8771 (0.0361) | 0.6555 (0.0113) | 308544 (276) | 180246 (232) | 1.3590 [1.3201, 1.3869] | `provisional_descriptive_interference_suspected (margin_wam_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fibsmart_150000` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 5.0086 (0.1815) | 2.2837 (0.0728) | 2469670 (1025) | 1267890 (1078) | 2.1884 [2.1551, 2.2316] | `provisional_descriptive_interference_suspected (margin_wam_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `factorial_4000` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0681 (0.0028) | 0.4066 (0.0230) | 32690 (225) | 43768 (1625) | 0.1678 [0.1673, 0.1690] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `factorial_25000` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 1.1403 (0.0883) | 1.1334 (0.1010) | 632134 (2340) | 599390 (1972) | 1.0103 [0.9878, 1.0937] | `provisional_descriptive_interference_suspected (inconclusive_overlaps_margin; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `factorial_50000` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 4.1137 (0.3917) | 3.4345 (0.2133) | 2470184 (1992) | 2286272 (3753) | 1.1795 [1.1600, 1.2322] | `provisional_descriptive_interference_suspected (margin_wam_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_100_broad` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0120 (0.0010) | 0.3856 (0.0375) | 17252 (11) | 35628 (172) | 0.0323 [0.0303, 0.0340] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_1000_zero` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0145 (0.0010) | 0.4113 (0.0144) | 17272 (8) | 36954 (322) | 0.0350 [0.0344, 0.0363] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_1000_selective` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0143 (0.0008) | 0.4048 (0.0066) | 17296 (4) | 37134 (87) | 0.0351 [0.0341, 0.0362] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_1000_broad` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0212 (0.0009) | 0.4223 (0.0169) | 17418 (201) | 37148 (271) | 0.0502 [0.0499, 0.0524] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_10000_zero` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0457 (0.0025) | 0.7376 (0.0272) | 20024 (69) | 104842 (1619) | 0.0616 [0.0599, 0.0651] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_10000_selective` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0467 (0.0037) | 0.7420 (0.0184) | 20022 (242) | 104580 (177) | 0.0636 [0.0626, 0.0638] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_10000_broad` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.1126 (0.0041) | 0.8900 (0.0389) | 32984 (50) | 104664 (328) | 0.1270 [0.1255, 0.1290] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_30000_broad` | `space_queries` | 0/10 | 10/0/0/0/0 | 0/0/0/10/0 | 0.3055 (0.0124) | — | 66896 (181) | — | — | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_100_broad` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0134 (0.0025) | 0.3895 (0.0469) | 17372 (6) | 35668 (1449) | 0.0346 [0.0337, 0.0379] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_1000_zero` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0141 (0.0007) | 0.4052 (0.0212) | 17400 (7) | 37172 (159) | 0.0347 [0.0344, 0.0367] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_1000_selective` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0144 (0.0010) | 0.4151 (0.0084) | 17514 (8) | 37082 (149) | 0.0349 [0.0338, 0.0363] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_1000_broad` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0312 (0.0073) | 0.4603 (0.0465) | 17650 (11) | 37134 (301) | 0.0690 [0.0661, 0.1137] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_10000_zero` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0453 (0.0024) | 0.7881 (0.0460) | 20100 (367) | 100544 (4167) | 0.0577 [0.0452, 0.0605] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_10000_selective` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0486 (0.0023) | 0.7794 (0.0358) | 19960 (227) | 100588 (1971) | 0.0619 [0.0615, 0.0662] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_10000_broad` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.2074 (0.0091) | 1.0323 (0.0363) | 34852 (192) | 99608 (664) | 0.1956 [0.1869, 0.1999] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_30000_broad` | `space_queries` | 0/10 | 10/0/0/0/0 | 0/0/0/10/0 | 0.5847 (0.1406) | — | 63066 (4445) | — | — | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_20` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0210 (0.0022) | 0.4400 (0.0108) | 18308 (11) | 35712 (319) | 0.0483 [0.0473, 0.0486] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_50` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0814 (0.0065) | 0.6774 (0.0308) | 18432 (18) | 35516 (379) | 0.1233 [0.1170, 0.1274] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_150` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 1.3162 (0.1164) | 5.4184 (0.5475) | 19182 (211) | 77186 (3332) | 0.2471 [0.2364, 0.2618] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_200` | `scaling` | 0/10 | 10/0/0/0/0 | 0/0/10/0/0 | 2.9062 (0.2359) | — | 21666 (214) | — | — | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_4` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0150 (0.0006) | 0.4138 (0.0289) | 18978 (14) | 35512 (142) | 0.0368 [0.0358, 0.0375] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_5` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0354 (0.0034) | 0.5404 (0.0891) | 19102 (12) | 34364 (6043) | 0.0656 [0.0640, 0.0672] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_6` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.2003 (0.0140) | 1.7541 (0.1122) | 27386 (268) | 35646 (1544) | 0.1154 [0.1141, 0.1181] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_7` | `scaling` | 0/10 | 10/0/0/0/0 | 0/0/10/0/0 | 1.6558 (0.0938) | — | 134100 (2299) | — | — | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_1000` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0340 (0.0069) | 0.4261 (0.0359) | 16994 (255) | 35612 (163) | 0.0812 [0.0776, 0.0948] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_10000` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.2212 (0.0163) | 0.8724 (0.0653) | 30544 (529) | 47632 (949) | 0.2574 [0.2501, 0.2641] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_50000` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 1.1033 (0.0907) | 2.7605 (0.3619) | 73100 (832) | 152326 (4218) | 0.3989 [0.3838, 0.4116] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_150000` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 3.1817 (0.1228) | 7.0193 (0.4544) | 215494 (1246) | 298020 (3042) | 0.4509 [0.4487, 0.4565] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_200000` | `scaling` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 4.0251 (0.0491) | 8.8195 (0.1013) | 251660 (705) | 452928 (11566) | 0.4545 [0.4543, 0.4572] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=4/10; flagged_blocks=2/5; replacement_blocks=unsupported)` |

### 3.2 Category: `workload_golden` (8 cases)

| Case ID | Group | Paired/Exp | VM P/F/T/C/M | WAM P/F/T/C/M | VM Wall Med (IQR) s | WAM Wall Med (IQR) s | VM RSS Med (IQR) KiB | WAM RSS Med (IQR) KiB | Paired Ratio VM/WAM [95% CI] | Conclusion |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `fib_30_golden` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0119 (0.0016) | 3.2999 (0.2587) | 16746 (171) | 60086 (1678) | 0.0035 [0.0032, 0.0040] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fibsmart_100_golden` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0124 (0.0010) | 0.3892 (0.0170) | 16754 (185) | 35676 (191) | 0.0316 [0.0307, 0.0326] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `factorial_10_golden` | `compute` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0110 (0.0017) | 0.3940 (0.0284) | 16688 (180) | 35742 (251) | 0.0287 [0.0274, 0.0297] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_golden` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0108 (0.0011) | 0.3658 (0.0125) | 17228 (11) | 35666 (299) | 0.0302 [0.0289, 0.0313] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_golden` | `space_queries` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0109 (0.0006) | 0.3805 (0.0240) | 17344 (8) | 35590 (184) | 0.0288 [0.0279, 0.0298] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_300_golden` | `scaling` | 0/10 | 8/0/2/0/0 | 0/0/10/0/0 | 9.4668 (0.4745) | — | 36222 (4192) | — | — | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_8_golden` | `scaling` | 0/10 | 0/0/10/0/0 | 0/0/10/0/0 | — | — | — | — | — | `provisional_descriptive_interference_suspected (incomparable_no_paired_pass; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_1000000_golden` | `scaling` | 0/10 | 0/0/10/0/0 | 0/0/10/0/0 | — | — | — | — | — | `provisional_descriptive_interference_suspected (incomparable_no_paired_pass; flagged_pairs=7/10; flagged_blocks=4/5; replacement_blocks=unsupported)` |

### 3.3 Category: `component` (20 cases)

> Note: Component cells are exploratory (Ticket 67); 95% intervals are unadjusted across 20 cells.

| Case ID | Group | Paired/Exp | VM P/F/T/C/M | WAM P/F/T/C/M | VM Wall Med (IQR) s | WAM Wall Med (IQR) s | VM RSS Med (IQR) KiB | WAM RSS Med (IQR) KiB | Paired Ratio VM/WAM [95% CI] | Conclusion |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `comp_c1_startup_empty` | `comp_1_cli_init` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0109 (0.0005) | 0.4023 (0.0402) | 16944 (11) | 25164 (6238) | 0.0272 [0.0260, 0.0281] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c1_parse_2000_facts` | `comp_1_cli_init` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0159 (0.0010) | 0.4859 (0.0330) | 16984 (14) | 31454 (112) | 0.0328 [0.0312, 0.0335] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c1_repeated_100q` | `comp_1_cli_init` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0125 (0.0015) | 0.4026 (0.0227) | 17040 (15) | 25278 (82) | 0.0306 [0.0303, 0.0311] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c2_compile_50_a4` | `comp_2_compile_install` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0121 (0.0009) | 0.4089 (0.0160) | 17082 (13) | 26596 (1503) | 0.0299 [0.0292, 0.0306] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c2_compile_400_a4` | `comp_2_compile_install` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0200 (0.0014) | 0.5429 (0.0396) | 17114 (8) | 52838 (389) | 0.0371 [0.0358, 0.0389] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c2_compile_400_a1` | `comp_2_compile_install` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0157 (0.0011) | 0.4321 (0.0310) | 18908 (6) | 30538 (258) | 0.0361 [0.0342, 0.0389] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c3_direct_loop_5000` | `comp_3_dispatch_builtins` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0566 (0.0025) | 0.4111 (0.0303) | 17192 (10) | 25916 (3897) | 0.1356 [0.1318, 0.1430] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=4/10; flagged_blocks=2/5; replacement_blocks=unsupported)` |
| `comp_c3_higher_order_map_200` | `comp_3_dispatch_builtins` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0134 (0.0009) | 0.4002 (0.0218) | 19072 (0) | 23524 (289) | 0.0338 [0.0304, 0.0344] | `vm_advantage` |
| `comp_c4_deep_unify_20` | `comp_4_match_search` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0115 (0.0009) | 0.3908 (0.0141) | 19152 (4) | 29632 (9733) | 0.0290 [0.0282, 0.0310] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=8/10; flagged_blocks=4/5; replacement_blocks=unsupported)` |
| `comp_c4_branch_search_all` | `comp_4_match_search` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0113 (0.0012) | 0.3726 (0.0097) | 19214 (4) | 35582 (242) | 0.0304 [0.0301, 0.0319] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c4_branch_search_once` | `comp_4_match_search` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0115 (0.0013) | 0.3818 (0.0112) | 19280 (7) | 35622 (559) | 0.0306 [0.0296, 0.0316] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=5/10; flagged_blocks=3/5; replacement_blocks=unsupported)` |
| `comp_c5_space_mutate_1000` | `comp_5_mork_space` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0288 (0.0012) | 0.4378 (0.0090) | 19352 (11) | 29244 (10181) | 0.0663 [0.0652, 0.0678] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=5/10; flagged_blocks=3/5; replacement_blocks=unsupported)` |
| `comp_c5_space_exact_5000` | `comp_5_mork_space` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0236 (0.0014) | 0.5735 (0.0456) | 19432 (4) | 53100 (4022) | 0.0415 [0.0391, 0.0432] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c6_repr_build_1000` | `comp_6_repr_memory` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0314 (0.0013) | 0.3769 (0.0076) | 19512 (7) | 35492 (4036) | 0.0841 [0.0805, 0.0847] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c7_answer_1000` | `comp_7_answer_output` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0154 (0.0009) | 0.4029 (0.0454) | 19632 (3) | 31204 (274) | 0.0379 [0.0361, 0.0399] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c8_import_metta` | `comp_8_bridges_optional` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0105 (0.0002) | 0.3476 (0.0046) | 19716 (4) | 29614 (697) | 0.0302 [0.0291, 0.0328] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c8_py_minimal` | `comp_8_bridges_optional` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0330 (0.0096) | 0.3677 (0.0066) | 21870 (285) | 34780 (488) | 0.0901 [0.0891, 0.1432] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c8_py_torch_golden` | `comp_8_bridges_optional` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 2.6899 (0.1869) | 3.0255 (0.3613) | 244560 (186) | 257538 (716) | 0.9021 [0.8912, 0.9070] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=1/10; flagged_blocks=1/5; replacement_blocks=unsupported)` |
| `comp_c8_prolog_tp_golden` | `comp_8_bridges_optional` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0601 (0.0007) | 0.3472 (0.0020) | 19864 (0) | 25308 (1810) | 0.1736 [0.1720, 0.1740] | `vm_advantage` |
| `comp_c8_prolog_append_100` | `comp_8_bridges_optional` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0788 (0.0017) | 0.3537 (0.0249) | 22274 (105) | 27564 (237) | 0.2293 [0.2046, 0.2316] | `vm_advantage` |

### 3.4 Category: `edge` (12 cases)

| Case ID | Group | Paired/Exp | VM P/F/T/C/M | WAM P/F/T/C/M | VM Wall Med (IQR) s | WAM Wall Med (IQR) s | VM RSS Med (IQR) KiB | WAM RSS Med (IQR) KiB | Paired Ratio VM/WAM [95% CI] | Conclusion |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `edge_empty_program` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0113 (0.0014) | 0.4123 (0.0184) | 16452 (11) | 24140 (4089) | 0.0273 [0.0256, 0.0287] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=1/10; flagged_blocks=1/5; replacement_blocks=unsupported)` |
| `edge_empty_uncollapsed` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0113 (0.0007) | 0.4273 (0.0428) | 16490 (7) | 23638 (1294) | 0.0267 [0.0260, 0.0280] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_empty_collapsed` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0103 (0.0005) | 0.3588 (0.0311) | 16534 (14) | 24172 (3732) | 0.0279 [0.0267, 0.0291] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_singleton` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0102 (0.0006) | 0.3723 (0.0157) | 16574 (15) | 25474 (1545) | 0.0278 [0.0266, 0.0322] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_duplicate_eval_clauses` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0104 (0.0006) | 0.3652 (0.0155) | 19500 (9) | 25208 (314) | 0.0292 [0.0274, 0.0302] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_duplicate_space_facts` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0104 (0.0006) | 0.3780 (0.0157) | 16652 (11) | 25264 (1605) | 0.0276 [0.0266, 0.0290] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_no_match` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0104 (0.0005) | 0.3738 (0.0115) | 19698 (12) | 23262 (77) | 0.0276 [0.0270, 0.0290] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_many_answer_200` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0119 (0.0007) | 0.3819 (0.0138) | 16742 (19) | 23686 (221) | 0.0313 [0.0306, 0.0318] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=6/10; flagged_blocks=3/5; replacement_blocks=unsupported)` |
| `edge_ordered_superpose` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0120 (0.0025) | 0.3914 (0.0976) | 19906 (4) | 23172 (305) | 0.0284 [0.0263, 0.0344] | `vm_advantage` |
| `edge_once_first_answer` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0105 (0.0011) | 0.3607 (0.0173) | 16816 (4) | 23310 (207) | 0.0282 [0.0277, 0.0308] | `vm_advantage` |
| `edge_expected_parse_error` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0103 (0.0007) | 0.0093 (0.0005) | 20096 (11) | 20096 (14) | 1.1093 [1.0863, 1.1232] | `wam_advantage` |
| `edge_expected_missing_import` | `correctness_edge` | 10/10 | 10/0/0/0/0 | 10/0/0/0/0 | 0.0106 (0.0006) | 0.3834 (0.0331) | 16900 (7) | 25116 (1784) | 0.0286 [0.0265, 0.0291] | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=3/10; flagged_blocks=2/5; replacement_blocks=unsupported)` |

## 4. Separate 120s Diagnostic Cap (`diagnostic_120s`)

> **Small-sample caveat:** 120s diagnostic cells use `N = 3` pairs (2 blocks: one 2-pair block + one 1-pair block -> only 4 distinct ordered block-bootstrap draws). Kept strictly separate from the 10s primary matrix and treated as exploratory.

| Case ID | Group | Paired/Exp | VM P/F/T/C/M | WAM P/F/T/C/M | VM Wall Med (IQR) s | WAM Wall Med (IQR) s | VM RSS Med (IQR) KiB | WAM RSS Med (IQR) KiB | Paired Ratio VM/WAM [95% CI] | Conclusion |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `fib_33_diag120` | `compute` | 3/3 | 3/0/0/0/0 | 3/0/0/0/0 | 0.0110 (0.0007) | 12.9517 (0.2638) | 16788 (76) | 117584 (1090) | 0.0008 [0.0008, 0.0009] | `diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported)` |
| `peano_300_diag120` | `scaling` | 3/3 | 3/0/0/0/0 | 3/0/0/0/0 | 9.3664 (0.0988) | 37.3012 (1.2990) | 38864 (2986) | 403040 (17812) | 0.2504 [0.2504, 0.2572] | `diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported)` |
| `permutations_7_diag120` | `scaling` | 3/3 | 3/0/0/0/0 | 3/0/0/0/0 | 2.4156 (0.4168) | 14.3491 (0.2514) | 133720 (1472) | 50064 (1620) | 0.1652 [0.1307, 0.1786] | `diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported)` |
| `permutations_8_diag120` | `scaling` | 0/3 | 3/0/0/0/0 | 0/0/3/0/0 | 16.1857 (0.8514) | — | 944208 (650) | — | — | `diagnostic_provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported)` |
| `scale_200000_diag120` | `scaling` | 3/3 | 3/0/0/0/0 | 3/0/0/0/0 | 4.0262 (0.1872) | 9.6765 (0.5379) | 251156 (1128) | 453316 (1768) | 0.4531 [0.4048, 0.4545] | `diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=2/3; flagged_blocks=1/2; replacement_blocks=unsupported)` |

## 5. Correctness Failures, Timeouts, Crashes, and Missing Samples

| Case ID | Cap | VM P/F/T/C/M | WAM P/F/T/C/M | Unpaired | Sample Failure / Timeout / Crash / Exclusion Detail |
| --- | --- | --- | --- | --- | --- |
| `fib_33` | 10s | 10/0/0/0/0 | 0/0/10/0/0 | 0 | wam p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); absent bootstrap blocks [0, 1, 2, 3, 4] |
| `foldallmatch_30000_broad` | 10s | 10/0/0/0/0 | 0/0/0/10/0 | 0 | wam p1 CRASH (rc=-6): exit=-6 stderr="\nthread 'main' (1039) has overflowed its stack\nfatal runtime e; wam p2 CRASH (rc=-6): exit=-6 stderr="\nthread 'main' (1046) has overflowed its stack\nfatal runtime e; absent bootstrap blocks [0, 1, 2, 3, 4] |
| `foldallspacecount_30000_broad` | 10s | 10/0/0/0/0 | 0/0/0/10/0 | 0 | wam p1 CRASH (rc=-6): exit=-6 stderr="\nthread 'main' (1526) has overflowed its stack\nfatal runtime e; wam p2 CRASH (rc=-6): exit=-6 stderr="\nthread 'main' (1527) has overflowed its stack\nfatal runtime e; absent bootstrap blocks [0, 1, 2, 3, 4] |
| `peano_200` | 10s | 10/0/0/0/0 | 0/0/10/0/0 | 0 | wam p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); absent bootstrap blocks [0, 1, 2, 3, 4] |
| `peano_300_golden` | 10s | 8/0/2/0/0 | 0/0/10/0/0 | 0 | vm p9 TIMEOUT (rc=-15): deadline exceeded (exit=-15); vm p10 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); absent bootstrap blocks [0, 1, 2, 3, 4] |
| `permutations_7` | 10s | 10/0/0/0/0 | 0/0/10/0/0 | 0 | wam p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); absent bootstrap blocks [0, 1, 2, 3, 4] |
| `permutations_8_golden` | 10s | 0/0/10/0/0 | 0/0/10/0/0 | 0 | vm p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); vm p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); absent bootstrap blocks [0, 1, 2, 3, 4] |
| `scale_1000000_golden` | 10s | 0/0/10/0/0 | 0/0/10/0/0 | 0 | vm p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); vm p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); absent bootstrap blocks [0, 1, 2, 3, 4] |
| `permutations_8_diag120` | 120s | 3/0/0/0/0 | 0/0/3/0/0 | 0 | wam p1 TIMEOUT (rc=-15): deadline exceeded (exit=-15); wam p2 TIMEOUT (rc=-15): deadline exceeded (exit=-15); absent bootstrap blocks [0, 1] |

## 6. Interference-Filtered Sensitivity Disclosure

### 6.1 Confirmatory-Label Gate (Primary Estimates Retained as Provisional/Descriptive)

> **Confirmatory labels suppressed:** Cells below contain interference_suspected pair(s) and have no documented valid replacement blocks. Per PROTOCOL.md 3.4, `vm_advantage`, `wam_advantage`, and `equivalent_within_margin` labels are not permitted; paired estimates remain provisional/descriptive and are retained here for transparency.

**Gate summary:** 78 affected cell(s), 349 flagged block(s), replacement blocks supported: `False`.

| Case ID | Cap | Flagged Pairs | Flagged Blocks / Expected | Replacement Blocks | Paired PASS Retained | Conclusion |
| --- | --- | --- | --- | --- | --- | --- |
| `fib_15` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fib_25` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fib_32` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fib_33` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 0/10 | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fib_30_golden` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fibsmart_100_golden` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fibsmart_10000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fibsmart_50000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_wam_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `fibsmart_150000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_wam_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `factorial_10_golden` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `factorial_4000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `factorial_25000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (inconclusive_overlaps_margin; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `factorial_50000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_wam_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_golden` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_100_broad` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_1000_zero` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_1000_selective` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_1000_broad` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_10000_zero` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_10000_selective` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_10000_broad` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallmatch_30000_broad` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 0/10 | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_golden` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_100_broad` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_1000_zero` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_1000_selective` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_1000_broad` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_10000_zero` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_10000_selective` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_10000_broad` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `foldallspacecount_30000_broad` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 0/10 | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_20` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_50` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_150` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_200` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 0/10 | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `peano_300_golden` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 0/10 | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_4` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_5` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_6` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_7` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 0/10 | `provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `permutations_8_golden` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 0/10 | `provisional_descriptive_interference_suspected (incomparable_no_paired_pass; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_1000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_10000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_50000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_150000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `scale_200000` | 10s | 1, 2, 3, 4 | 2/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=4/10; flagged_blocks=2/5; replacement_blocks=unsupported)` |
| `scale_1000000_golden` | 10s | 4, 5, 6, 7, 8, 9, 10 | 4/5 | unsupported | 0/10 | `provisional_descriptive_interference_suspected (incomparable_no_paired_pass; flagged_pairs=7/10; flagged_blocks=4/5; replacement_blocks=unsupported)` |
| `edge_empty_program` | 10s | 10 | 1/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=1/10; flagged_blocks=1/5; replacement_blocks=unsupported)` |
| `edge_empty_uncollapsed` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_empty_collapsed` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_singleton` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_duplicate_eval_clauses` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_duplicate_space_facts` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_no_match` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `edge_many_answer_200` | 10s | 1, 2, 3, 4, 5, 6 | 3/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=6/10; flagged_blocks=3/5; replacement_blocks=unsupported)` |
| `edge_expected_missing_import` | 10s | 8, 9, 10 | 2/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=3/10; flagged_blocks=2/5; replacement_blocks=unsupported)` |
| `comp_c1_startup_empty` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c1_parse_2000_facts` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c1_repeated_100q` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c2_compile_50_a4` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c2_compile_400_a4` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c2_compile_400_a1` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c3_direct_loop_5000` | 10s | 1, 2, 3, 4 | 2/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=4/10; flagged_blocks=2/5; replacement_blocks=unsupported)` |
| `comp_c4_deep_unify_20` | 10s | 3, 4, 5, 6, 7, 8, 9, 10 | 4/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=8/10; flagged_blocks=4/5; replacement_blocks=unsupported)` |
| `comp_c4_branch_search_all` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c4_branch_search_once` | 10s | 1, 2, 3, 4, 5 | 3/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=5/10; flagged_blocks=3/5; replacement_blocks=unsupported)` |
| `comp_c5_space_mutate_1000` | 10s | 6, 7, 8, 9, 10 | 3/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=5/10; flagged_blocks=3/5; replacement_blocks=unsupported)` |
| `comp_c5_space_exact_5000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c6_repr_build_1000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c7_answer_1000` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c8_import_metta` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c8_py_minimal` | 10s | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | 5/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=10/10; flagged_blocks=5/5; replacement_blocks=unsupported)` |
| `comp_c8_py_torch_golden` | 10s | 1 | 1/5 | unsupported | 10/10 | `provisional_descriptive_interference_suspected (margin_vm_faster; flagged_pairs=1/10; flagged_blocks=1/5; replacement_blocks=unsupported)` |
| `fib_33_diag120` | 120s | 1, 2, 3 | 2/2 | unsupported | 3/3 | `diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported)` |
| `peano_300_diag120` | 120s | 1, 2, 3 | 2/2 | unsupported | 3/3 | `diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported)` |
| `permutations_7_diag120` | 120s | 1, 2, 3 | 2/2 | unsupported | 3/3 | `diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported)` |
| `permutations_8_diag120` | 120s | 1, 2, 3 | 2/2 | unsupported | 0/3 | `diagnostic_provisional_descriptive_interference_suspected (incomparable_vm_only_passed; flagged_pairs=3/3; flagged_blocks=2/2; replacement_blocks=unsupported)` |
| `scale_200000_diag120` | 120s | 1, 2 | 1/2 | unsupported | 3/3 | `diagnostic_provisional_descriptive_interference_suspected (diagnostic_vm_faster; flagged_pairs=2/3; flagged_blocks=1/2; replacement_blocks=unsupported)` |

### 6.2 Interference-Filtered Sensitivity (Non-Confirmatory)

> **Descriptive sensitivity view only (non-confirmatory):** Flagged samples are preserved in primary totals above. The table below reports post-hoc descriptive statistics after excluding pairs with `interference_suspected` without replacement; protocol replacement blocks (PROTOCOL.md 3.4.4) are **unsupported** and not silently substituted. Do not treat as a primary or confirmatory verdict.

| Case ID | Group | Paired/Exp | VM P/F/T/C/M | WAM P/F/T/C/M | VM Wall Med (IQR) s | WAM Wall Med (IQR) s | VM RSS Med (IQR) KiB | WAM RSS Med (IQR) KiB | Paired Ratio VM/WAM [95% CI] | Descriptive Sensitivity Summary |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `fib_15` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fib_25` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fib_32` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fib_33` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fib_30_golden` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fib_33_diag120` | `compute` | 0/3 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fibsmart_100_golden` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fibsmart_10000` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fibsmart_50000` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `fibsmart_150000` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `factorial_10_golden` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `factorial_4000` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `factorial_25000` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `factorial_50000` | `compute` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_golden` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_100_broad` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_1000_zero` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_1000_selective` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_1000_broad` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_10000_zero` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_10000_selective` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_10000_broad` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallmatch_30000_broad` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_golden` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_100_broad` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_1000_zero` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_1000_selective` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_1000_broad` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_10000_zero` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_10000_selective` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_10000_broad` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `foldallspacecount_30000_broad` | `space_queries` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `peano_20` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `peano_50` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `peano_150` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `peano_200` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `peano_300_golden` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `peano_300_diag120` | `scaling` | 0/3 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `permutations_4` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `permutations_5` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `permutations_6` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `permutations_7` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `permutations_8_golden` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `permutations_7_diag120` | `scaling` | 0/3 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `permutations_8_diag120` | `scaling` | 0/3 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `scale_1000` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `scale_10000` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `scale_50000` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `scale_150000` | `scaling` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `scale_200000` | `scaling` | 6/10 | 6/0/0/0/0 | 6/0/0/0/0 | 4.0244 (0.0415) | 8.7621 (0.0788) | 252142 (1423) | 451700 (11083) | 0.4572 [0.4572, 0.5585] | `descriptive_sensitivity_only (vm_faster on 6/10 unflagged pairs)` |
| `scale_1000000_golden` | `scaling` | 0/10 | 0/0/3/0/0 | 0/0/4/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `scale_200000_diag120` | `scaling` | 1/3 | 1/0/0/0/0 | 1/0/0/0/0 | 4.0101 (0.0000) | 9.9059 (0.0000) | 251020 (0) | 451720 (0) | 0.4048 [CI n/a] | `descriptive_sensitivity_only (insufficient_data on 1/3 unflagged pairs)` |
| `edge_empty_program` | `correctness_edge` | 9/10 | 9/0/0/0/0 | 10/0/0/0/0 | 0.0115 (0.0013) | 0.4123 (0.0184) | 16448 (12) | 24140 (4089) | 0.0269 [0.0256, 0.0298] | `descriptive_sensitivity_only (vm_faster on 9/10 unflagged pairs)` |
| `edge_empty_uncollapsed` | `correctness_edge` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `edge_empty_collapsed` | `correctness_edge` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `edge_singleton` | `correctness_edge` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `edge_duplicate_eval_clauses` | `correctness_edge` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `edge_duplicate_space_facts` | `correctness_edge` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `edge_no_match` | `correctness_edge` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `edge_many_answer_200` | `correctness_edge` | 4/10 | 5/0/0/0/0 | 4/0/0/0/0 | 0.0123 (0.0018) | 0.3749 (0.0218) | 16748 (0) | 23628 (41) | 0.0315 [0.0315, 0.0325] | `descriptive_sensitivity_only (vm_faster on 4/10 unflagged pairs)` |
| `edge_expected_missing_import` | `correctness_edge` | 7/10 | 7/0/0/0/0 | 8/0/0/0/0 | 0.0104 (0.0008) | 0.3766 (0.0369) | 16900 (4) | 25936 (3329) | 0.0290 [0.0265, 0.0296] | `descriptive_sensitivity_only (vm_faster on 7/10 unflagged pairs)` |
| `comp_c1_startup_empty` | `comp_1_cli_init` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c1_parse_2000_facts` | `comp_1_cli_init` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c1_repeated_100q` | `comp_1_cli_init` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c2_compile_50_a4` | `comp_2_compile_install` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c2_compile_400_a4` | `comp_2_compile_install` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c2_compile_400_a1` | `comp_2_compile_install` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c3_direct_loop_5000` | `comp_3_dispatch_builtins` | 6/10 | 6/0/0/0/0 | 6/0/0/0/0 | 0.0574 (0.0022) | 0.4182 (0.0218) | 17192 (6) | 24700 (1899) | 0.1352 [0.1188, 0.1567] | `descriptive_sensitivity_only (vm_faster on 6/10 unflagged pairs)` |
| `comp_c4_deep_unify_20` | `comp_4_match_search` | 2/10 | 2/0/0/0/0 | 3/0/0/0/0 | 0.0116 (0.0005) | 0.4025 (0.0175) | 19138 (2) | 23188 (1022) | 0.0285 [CI n/a] | `descriptive_sensitivity_only (insufficient_data on 2/10 unflagged pairs)` |
| `comp_c4_branch_search_all` | `comp_4_match_search` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c4_branch_search_once` | `comp_4_match_search` | 5/10 | 5/0/0/0/0 | 5/0/0/0/0 | 0.0113 (0.0015) | 0.3825 (0.0066) | 19288 (4) | 35592 (6680) | 0.0298 [0.0291, 0.0339] | `descriptive_sensitivity_only (vm_faster on 5/10 unflagged pairs)` |
| `comp_c5_space_mutate_1000` | `comp_5_mork_space` | 5/10 | 5/0/0/0/0 | 5/0/0/0/0 | 0.0286 (0.0005) | 0.4437 (0.0120) | 19348 (0) | 27060 (4212) | 0.0647 [0.0640, 0.0647] | `descriptive_sensitivity_only (vm_faster on 5/10 unflagged pairs)` |
| `comp_c5_space_exact_5000` | `comp_5_mork_space` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c6_repr_build_1000` | `comp_6_repr_memory` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c7_answer_1000` | `comp_7_answer_output` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c8_import_metta` | `comp_8_bridges_optional` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c8_py_minimal` | `comp_8_bridges_optional` | 0/10 | 0/0/0/0/0 | 0/0/0/0/0 | — | — | — | — | — | `descriptive_sensitivity_only (no_paired_pass)` |
| `comp_c8_py_torch_golden` | `comp_8_bridges_optional` | 9/10 | 9/0/0/0/0 | 9/0/0/0/0 | 2.6928 (0.2099) | 3.0594 (0.3825) | 244596 (212) | 257608 (848) | 0.9016 [0.8912, 0.9069] | `descriptive_sensitivity_only (vm_faster on 9/10 unflagged pairs)` |
- `fib_15` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `fib_25` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `fib_32` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `fib_33` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `fib_30_golden` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `fib_33_diag120` sensitivity bootstrap coverage: `0/2` block(s) (absent=[0, 1], block_sizes=[]).
- `fibsmart_100_golden` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `fibsmart_10000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `fibsmart_50000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `fibsmart_150000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `factorial_10_golden` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `factorial_4000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `factorial_25000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `factorial_50000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_golden` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_100_broad` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_1000_zero` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_1000_selective` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_1000_broad` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_10000_zero` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_10000_selective` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_10000_broad` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallmatch_30000_broad` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_golden` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_100_broad` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_1000_zero` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_1000_selective` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_1000_broad` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_10000_zero` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_10000_selective` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_10000_broad` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `foldallspacecount_30000_broad` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `peano_20` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `peano_50` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `peano_150` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `peano_200` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `peano_300_golden` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `peano_300_diag120` sensitivity bootstrap coverage: `0/2` block(s) (absent=[0, 1], block_sizes=[]).
- `permutations_4` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `permutations_5` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `permutations_6` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `permutations_7` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `permutations_8_golden` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `permutations_7_diag120` sensitivity bootstrap coverage: `0/2` block(s) (absent=[0, 1], block_sizes=[]).
- `permutations_8_diag120` sensitivity bootstrap coverage: `0/2` block(s) (absent=[0, 1], block_sizes=[]).
- `scale_1000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `scale_10000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `scale_50000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `scale_150000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `scale_200000` sensitivity bootstrap coverage: `3/5` block(s) (absent=[0, 1], block_sizes=[2, 2, 2]).
- `scale_1000000_golden` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `scale_200000_diag120` sensitivity bootstrap coverage: `1/2` block(s) (absent=[0], block_sizes=[1]).
- `edge_empty_program` sensitivity bootstrap coverage: `5/5` block(s) (absent=[], block_sizes=[2, 2, 2, 2, 1]).
- `edge_empty_uncollapsed` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `edge_empty_collapsed` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `edge_singleton` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `edge_duplicate_eval_clauses` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `edge_duplicate_space_facts` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `edge_no_match` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `edge_many_answer_200` sensitivity bootstrap coverage: `2/5` block(s) (absent=[0, 1, 2], block_sizes=[2, 2]).
- `edge_expected_missing_import` sensitivity bootstrap coverage: `4/5` block(s) (absent=[4], block_sizes=[2, 2, 2, 1]).
- `comp_c1_startup_empty` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c1_parse_2000_facts` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c1_repeated_100q` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c2_compile_50_a4` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c2_compile_400_a4` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c2_compile_400_a1` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c3_direct_loop_5000` sensitivity bootstrap coverage: `3/5` block(s) (absent=[0, 1], block_sizes=[2, 2, 2]).
- `comp_c4_deep_unify_20` sensitivity bootstrap coverage: `1/5` block(s) (absent=[1, 2, 3, 4], block_sizes=[2]).
- `comp_c4_branch_search_all` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c4_branch_search_once` sensitivity bootstrap coverage: `3/5` block(s) (absent=[0, 1], block_sizes=[1, 2, 2]).
- `comp_c5_space_mutate_1000` sensitivity bootstrap coverage: `3/5` block(s) (absent=[3, 4], block_sizes=[2, 2, 1]).
- `comp_c5_space_exact_5000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c6_repr_build_1000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c7_answer_1000` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c8_import_metta` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c8_py_minimal` sensitivity bootstrap coverage: `0/5` block(s) (absent=[0, 1, 2, 3, 4], block_sizes=[]).
- `comp_c8_py_torch_golden` sensitivity bootstrap coverage: `5/5` block(s) (absent=[], block_sizes=[1, 2, 2, 2, 2]).
