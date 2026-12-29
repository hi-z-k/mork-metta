# Matched 3-Role Benchmark Report (`20261217T141332Z`)

- **Pinned Rev**: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- **Protocol**: `taskset -c 0`, `herdr-heavy` active=`True`, `1` warmup + `12` measured balanced blocks (all 6 permutations x 2), `timeout=120.0s`, `load_gate < 2.0`
- **CPU / Governor**: `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`governors={'cpu0': 'powersave'}`)
- **Binaries**:
  - `vm`: `.scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta` (`sha256: 031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`)
  - `stackfix_wam`: `.scratch/wam-component-profiling/ground-fact-install-17/bin/mork-metta-stackfix` (`sha256: fb41756d7c1a3edfbfcf4755fd3cec8dd93ffda6c377b065b34525323b2760f0`)
  - `direct_wam`: `.scratch/wam-core-clean-verify-20261217/bin/mork-metta-head-d0d6184` (`sha256: 6fffe1bb90e09cda7b5af84cb394fb86d028ec1760efeeaaeaa3c43c42f94dbf`)

## Timings & Semantic Equivalence

| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | Semantic Equiv (`sf=dr`, `vm=dr`) | RSS (KB) `sf / dr / vm` |
|---|---:|---:|---:|---|---|---|---:|
| `facts_only_20000` | 1.0986 | 0.2645 | 0.0435 | `4.154x` `[3.980, 4.320]` | `0.165x` `[0.154, 0.177]` | `True` / `True` | `54032` / `32248` / `32248` |
| `join_none_20000` | 2.1617 | 1.3491 | 0.1517 | `1.602x` `[1.556, 1.630]` | `0.112x` `[0.109, 0.117]` | `True` / `True` | `54462` / `38734` / `38532` |
| `broad_match_20000` | 1.2178 | 0.3222 | 0.0859 | `3.780x` `[3.628, 3.884]` | `0.267x` `[0.257, 0.270]` | `True` / `True` | `72390` / `34390` / `32248` |
| `inc_rule_20000` | 1.0987 | 0.3551 | 0.2383 | `3.094x` `[2.986, 3.314]` | `0.671x` `[0.652, 0.708]` | `True` / `True` | `36484` / `36612` / `36548` |
| `mixed_control_5000` | 0.6105 | 0.2611 | 0.0237 | `2.338x` `[2.226, 2.468]` | N/A (non-equivalent semantics) | `True` / `False` | `37316` / `37316` / `37316` |

