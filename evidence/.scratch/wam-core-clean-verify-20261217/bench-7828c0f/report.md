# Matched 3-Role Benchmark Report (`20261217T112818Z`)

- **Pinned Rev**: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- **Protocol**: `taskset -c 0`, `herdr-heavy` active=`True`, `1` warmup + `12` measured balanced blocks (all 6 permutations x 2), `timeout=120.0s`, `load_gate < 2.0`
- **CPU / Governor**: `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`governors={'cpu0': 'powersave'}`)
- **Binaries**:
  - `vm`: `.scratch/wam-core-clean-verify-20261217/bin/mork-metta-head-7828c0f` (`sha256: 763a4d4534b7c50c81bed60123bdb6da1a6223cb6d1fae4c5f36c801e869dbfa`)
  - `stackfix_wam`: `.scratch/wam-component-profiling/ground-fact-install-17/bin/mork-metta-stackfix` (`sha256: fb41756d7c1a3edfbfcf4755fd3cec8dd93ffda6c377b065b34525323b2760f0`)
  - `direct_wam`: `.scratch/wam-core-clean-verify-20261217/bin/mork-metta-head-7828c0f` (`sha256: 763a4d4534b7c50c81bed60123bdb6da1a6223cb6d1fae4c5f36c801e869dbfa`)

## Timings & Semantic Equivalence

| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | Semantic Equiv (`sf=dr`, `vm=dr`) | RSS (KB) `sf / dr / vm` |
|---|---:|---:|---:|---|---|---|---:|
| `facts_only_20000` | 1.1005 | 0.2740 | 0.0448 | `4.017x` `[3.859, 4.271]` | `0.164x` `[0.157, 0.179]` | `True` / `True` | `56028` / `31906` / `30796` |
| `join_none_20000` | 2.1300 | 1.3164 | 0.1487 | `1.618x` `[1.587, 1.693]` | `0.113x` `[0.111, 0.117]` | `True` / `True` | `54154` / `38278` / `39112` |
| `broad_match_20000` | 1.1637 | 0.3103 | 0.0832 | `3.751x` `[3.516, 3.853]` | `0.268x` `[0.251, 0.276]` | `True` / `True` | `72034` / `34048` / `30796` |
| `inc_rule_20000` | 1.0294 | 0.3090 | 0.2259 | `3.331x` `[3.260, 3.392]` | `0.731x` `[0.710, 0.749]` | `True` / `True` | `36412` / `35228` / `35292` |
| `mixed_control_5000` | 0.5830 | 0.2486 | 0.0228 | `2.345x` `[2.221, 2.413]` | N/A (non-equivalent semantics) | `True` / `False` | `36060` / `36060` / `36060` |

