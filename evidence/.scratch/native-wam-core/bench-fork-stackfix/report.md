# Matched 3-Role Benchmark Report (`20261217T185217Z`)

- **Pinned Rev**: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- **Protocol**: `taskset -c 0`, `herdr-heavy` active=`True`, `1` warmup + `12` measured balanced blocks (all 6 permutations x 2), `timeout=120.0s`, `load_gate < 2.0`
- **CPU / Governor**: `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`governors={'cpu0': 'powersave'}`)
- **Binaries**:
  - `vm`: `.scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta` (`sha256: 031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`)
  - `stackfix_wam`: `.scratch/wam-component-profiling/ground-fact-install-17/bin/mork-metta-stackfix` (`sha256: fb41756d7c1a3edfbfcf4755fd3cec8dd93ffda6c377b065b34525323b2760f0`)
  - `direct_wam`: `target/release/mork-metta` (`sha256: 5909dd610f4c07c295a416b77858b375e035c75b40c914240b1d7e85dd91ed44`)

## Timings & Semantic Equivalence

| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | Semantic Equiv (`sf=dr`, `vm=dr`) | RSS (KB) `sf / dr / vm` |
|---|---:|---:|---:|---|---|---|---:|
| `facts_only_20000` | 1.0909 | 0.2515 | 0.0435 | `4.337x` `[4.166, 4.529]` | `0.173x` `[0.166, 0.186]` | `True` / `True` | `54028` / `30480` / `30480` |
| `join_none_20000` | 2.0890 | 1.2439 | 0.1477 | `1.679x` `[1.658, 1.699]` | `0.119x` `[0.117, 0.121]` | `True` / `True` | `54944` / `32614` / `38246` |
| `broad_match_20000` | 1.1579 | 0.3041 | 0.0821 | `3.807x` `[3.761, 3.872]` | `0.270x` `[0.264, 0.275]` | `True` / `True` | `71682` / `30480` / `30480` |
| `inc_rule_20000` | 1.0164 | 0.3100 | 0.2224 | `3.279x` `[3.126, 3.341]` | `0.718x` `[0.683, 0.742]` | `True` / `True` | `35244` / `35308` / `35308` |
| `mixed_control_5000` | 0.5830 | 0.2477 | 0.0231 | `2.353x` `[2.246, 2.450]` | N/A (non-equivalent semantics) | `True` / `False` | `35948` / `35948` / `35948` |

