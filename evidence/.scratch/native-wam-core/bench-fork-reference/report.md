# Matched 3-Role Benchmark Report (`20261217T185447Z`)

- **Pinned Rev**: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- **Protocol**: `taskset -c 0`, `herdr-heavy` active=`True`, `1` warmup + `12` measured balanced blocks (all 6 permutations x 2), `timeout=120.0s`, `load_gate < 2.0`
- **CPU / Governor**: `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`governors={'cpu0': 'powersave'}`)
- **Binaries**:
  - `vm`: `.scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta` (`sha256: 031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`)
  - `stackfix_wam`: `.scratch/wam-core-clean-verify-20261217/bin/mork-metta-head-d0d6184` (`sha256: 6fffe1bb90e09cda7b5af84cb394fb86d028ec1760efeeaaeaa3c43c42f94dbf`)
  - `direct_wam`: `target/release/mork-metta` (`sha256: 5909dd610f4c07c295a416b77858b375e035c75b40c914240b1d7e85dd91ed44`)

## Timings & Semantic Equivalence

| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | Semantic Equiv (`sf=dr`, `vm=dr`) | RSS (KB) `sf / dr / vm` |
|---|---:|---:|---:|---|---|---|---:|
| `facts_only_20000` | 0.2733 | 0.2667 | 0.0461 | `1.025x` `[0.911, 1.046]` | `0.173x` `[0.152, 0.175]` | `True` / `True` | `32530` / `30900` / `30900` |
| `join_none_20000` | 1.4243 | 1.3453 | 0.1595 | `1.059x` `[0.986, 1.155]` | `0.119x` `[0.114, 0.130]` | `True` / `True` | `40686` / `32588` / `38274` |
| `broad_match_20000` | 0.3530 | 0.3465 | 0.0928 | `1.019x` `[0.903, 1.085]` | `0.268x` `[0.247, 0.294]` | `True` / `True` | `36518` / `30900` / `30900` |
| `inc_rule_20000` | 0.3219 | 0.3135 | 0.2238 | `1.027x` `[0.982, 1.062]` | `0.714x` `[0.686, 0.739]` | `True` / `True` | `35556` / `35620` / `35684` |
| `mixed_control_5000` | 0.2475 | 0.2399 | 0.0220 | `1.032x` `[1.015, 1.051]` | N/A (non-equivalent semantics) | `True` / `False` | `36580` / `36580` / `36580` |

