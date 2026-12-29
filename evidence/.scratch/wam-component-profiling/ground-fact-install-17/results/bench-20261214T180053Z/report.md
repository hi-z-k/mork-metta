# Matched 3-Role Benchmark Report (`20261214T180053Z`)

- **Pinned Rev**: `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`
- **Protocol**: `taskset -c 0`, `herdr-heavy` active=`True`, `1` warmup + `12` measured balanced blocks (all 6 permutations x 2), `timeout=120.0s`, `load_gate < 2.0`
- **CPU / Governor**: `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`governors={'cpu0': 'powersave'}`)
- **Binaries**:
  - `vm`: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta` (`sha256: 031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`)
  - `stackfix_wam`: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/ground-fact-install-17/bin/mork-metta-stackfix` (`sha256: 3c320d22abf0baa4ca7d9df5b74f3e5165941066ceb668f477412f929cb21db4`)
  - `direct_wam`: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-component-profiling/ground-fact-install-17/bin/mork-metta-direct` (`sha256: f9cdc7100a5f0d99f71485ace9e0df3837e8fd7083e89b5b7dfd8eca52454e33`)

## Timings & Semantic Equivalence

| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | Semantic Equiv (`sf=dr`, `vm=dr`) | RSS (KB) `sf / dr / vm` |
|---|---:|---:|---:|---|---|---|---:|
| `facts_only_20000` | 1.0748 | 0.4457 | 0.0432 | `2.412x` `[2.355, 2.480]` | `0.097x` `[0.095, 0.101]` | `True` / `True` | `66562` / `42446` / `31088` |
| `join_none_20000` | 1.9891 | 1.3557 | 0.1290 | `1.467x` `[1.450, 1.488]` | `0.095x` `[0.093, 0.098]` | `True` / `True` | `67208` / `49788` / `47682` |
| `broad_match_20000` | 1.1789 | 0.4922 | 0.0822 | `2.395x` `[2.293, 2.550]` | `0.167x` `[0.164, 0.194]` | `True` / `True` | `80094` / `46584` / `31088` |
| `inc_rule_20000` | 1.0566 | 1.0654 | 0.2288 | `0.992x` `[0.972, 1.003]` | `0.215x` `[0.209, 0.218]` | `True` / `True` | `46474` / `46640` / `36180` |
| `mixed_control_5000` | 0.5805 | 0.4181 | 0.0222 | `1.388x` `[1.327, 1.414]` | N/A (non-equivalent semantics) | `True` / `False` | `42186` / `37012` / `37012` |

