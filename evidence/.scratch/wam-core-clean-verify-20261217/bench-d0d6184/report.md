# Matched 3-Role Benchmark Report (`20261217T121315Z`)

- **Pinned Rev**: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- **Protocol**: `taskset -c 0`, `herdr-heavy` active=`True`, `1` warmup + `12` measured balanced blocks (all 6 permutations x 2), `timeout=120.0s`, `load_gate < 2.0`
- **CPU / Governor**: `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`governors={'cpu0': 'powersave'}`)
- **Binaries**:
  - `vm`: `.scratch/wam-core-clean-verify-20261217/bin/mork-metta-head-d0d6184` (`sha256: 6fffe1bb90e09cda7b5af84cb394fb86d028ec1760efeeaaeaa3c43c42f94dbf`)
  - `stackfix_wam`: `.scratch/wam-component-profiling/ground-fact-install-17/bin/mork-metta-stackfix` (`sha256: fb41756d7c1a3edfbfcf4755fd3cec8dd93ffda6c377b065b34525323b2760f0`)
  - `direct_wam`: `.scratch/wam-core-clean-verify-20261217/bin/mork-metta-head-d0d6184` (`sha256: 6fffe1bb90e09cda7b5af84cb394fb86d028ec1760efeeaaeaa3c43c42f94dbf`)

## Timings & Semantic Equivalence

| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | Semantic Equiv (`sf=dr`, `vm=dr`) | RSS (KB) `sf / dr / vm` |
|---|---:|---:|---:|---|---|---|---:|
| `facts_only_20000` | 0.9839 | 0.2412 | 0.0413 | `4.078x` `[4.021, 4.138]` | `0.171x` `[0.168, 0.181]` | `True` / `True` | `54248` / `32540` / `32540` |
| `join_none_20000` | 1.9800 | 1.2406 | 0.1440 | `1.596x` `[1.553, 1.618]` | `0.116x` `[0.113, 0.118]` | `True` / `True` | `59790` / `38272` / `40116` |
| `broad_match_20000` | 1.0958 | 0.2921 | 0.0804 | `3.752x` `[3.688, 3.823]` | `0.275x` `[0.269, 0.286]` | `True` / `True` | `72142` / `34196` / `32540` |
| `inc_rule_20000` | 0.9631 | 0.2966 | 0.2133 | `3.247x` `[3.162, 3.298]` | `0.719x` `[0.699, 0.735]` | `True` / `True` | `36712` / `36776` / `36904` |
| `mixed_control_5000` | 0.5280 | 0.2275 | 0.0217 | `2.321x` `[2.269, 2.395]` | N/A (non-equivalent semantics) | `True` / `False` | `37800` / `37800` / `37800` |

