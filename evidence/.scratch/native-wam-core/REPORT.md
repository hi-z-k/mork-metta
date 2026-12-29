# Native WAM performance and footprint

## Revisions

- Fixed WAM baseline `288c2a39156bbfb52995a94d36b6aa1dbb652590` and Core `4c6641fe0957aa78d38c3621e1b3831c2c7ef2f2`.
- Revised Core `553d2d2df358968f319744be7e5668a306ff7fd7` on `release/native-wam-core`. The locally tested `09d4fc84` differs by two workflow files only. GitHub declined those files because the credential lacks workflow permission.
- Archived VM executable SHA-256 `031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8`.

## Core footprint and correctness

| Build | Unique Core dependencies including the root crate |
|---|---:|
| Previous defaults | 320 |
| HTML and XML | 177 |
| HTML only | 176 |
| XML only | 145 |
| Minimal | 144 |

The app resolves 201 packages with `wam` and 224 with `wam-markup`, including application and build dependencies. The first candidate's stripped binary was 7,709,800 bytes, down from 8,670,632 bytes. The comparison used identical release flags.

All 142 Core release tests passed. They cover library queries, standalone embedding, interchangeable data providers, callback cleanup, disabled feature errors and the existing Prolog suite. [Test log](run/logs/core-latest)

## Experiments before batching

- [Fresh baseline](run/cold-base/report.md) covers separate fresh processes with three measured blocks. Its mixed-control results match the archived VM. Its definitions-only import prints an extra result.
- [Initial WAM candidate](run/cold-first/report.md) cut cold empty-join time to 0.416 times the fixed WAM baseline. Results matched, including the repaired top-level file import.
- [Warm comparison](run/warm-first/report.md) separates creation, load, first query and repeated calls. The initial candidate ran arithmetic at 0.607 times the VM's time and the small miss at 0.381 times. It still took 2.743 times as long for the large empty join.
- [Exact lookup experiment](run/lookup-experiment/comparison.txt) covers empty, one-hit and 1,000-hit joins at different input sizes. These samples use the earlier application changes, through the lookup optimization and before batch matching.

## Remaining questions

The first ordinary CLI query still pays for Core boot compilation and app prelude loading. Isolated probe measurements estimated 175 ms and 97 ms respectively on the historical pinned Core in three exploratory runs. The work left for matching the VM on cold queries is described in [ticket 15](issues/15-reduce-core-startup.md).

The pinned candidate adds a batched path for compatible joins. Dynamic imports and the full optional bridge performance matrix require separate verification.

## Batched joins and Core list results

The twelve-block run on app `278e978` and Core `553d2d2d` returned matching output on every candidate versus VM case.

| Component | Fixed WAM / VM | Candidate / VM |
|---|---:|---:|
| Empty file, cold | 30.167× | 0.364× |
| Arithmetic, cold | 26.009× | 25.855× |
| Search, cold | 27.883× | 27.753× |
| Import, cold | Different output | 26.452× |
| Fact loading, cold | 6.065× | 5.815× |
| Empty join, cold | 8.910× | 1.909× |
| Broad match, cold | 3.656× | 3.512× |
| Increment, cold | 1.330× | 1.296× |
| Mixed control, cold | 11.248× | 11.135× |
| Hit on a reused machine | 15.411× | 3.605× |
| Miss on a reused machine | 1.888× | 0.360× |
| Search on a reused machine | 12.333× | 3.939× |
| Broad match on a reused machine | 1.652× | 1.437× |
| Empty join on a reused machine | 11.350× | 0.415× |
| Arithmetic on a reused machine | 6.316× | 0.613× |
| Increment on a reused machine | 0.808× | 0.804× |

The warmed empty join dropped from 1,013.6 ms to 37.0 ms. The archived VM took 89.3 ms. Times include query execution and answer formatting.

[Cold report with intervals and RSS](run/cold-final/report.md) · [Reused machine report](run/warm-final/report.md)

The [Core-only probe](run/core-decoding/probe.rs) generates and decodes a numeric list on a reused machine. Six alternating blocks each checked the complete list. At 1,000 values the median fell from 1.87 ms to 1.15 ms. At 20,000 values it fell from 463.95 ms to 25.92 ms. This isolates a Core query component using the old and new Core builds. The VM comparisons are the app runs above.

App `67f2e9d7` adds cyclic-pattern fallback, query cache reclamation before loading rules, and literal import timing fixes. The [cold rerun](run/cold-reviewed/report.md) and [reused-machine rerun](run/warm-reviewed/report.md) use that revision. They record 2.444 ms for an empty CLI file, 198.549 ms for a first arithmetic query and 37.128 ms for an empty join on a reused machine. The corresponding archived VM times were 6.586 ms, 6.935 ms and 89.934 ms. The [WAM golden rerun](run/logs/golden-full-wam-with-python) passed the ratchet at 94 pass, 1 fail and 8 timeouts.

## Startup parser experiment

Local Core commit `94366a7f` reduced the median paired cold arithmetic time by
1.9% and the isolated Core construction time by 6.0% over 40 paired blocks.
The test held the app revision fixed at `67f2e9d7`. The prelude and empty CLI
comparisons showed no measurable change. The app used a local override for
the experiment and remains pinned to the published Core.
[Timing and intervals](run/startup-15/comparison.md)

## Published startup artifact

WAM-Core `1100c062` installs precompiled built-ins and app `af7dabf` pins
that revision. Against the parser-only candidate, isolated Core construction
improved by 13.4% and cold arithmetic by 6.3% across 24 paired blocks. The
locked all-feature app suite passed 273 tests. The 12-block cold comparison
matched the archived VM's results across all 11 workloads. Cold arithmetic
remained 25.7 times as slow as the archived VM in that comparison.

[Startup phase comparison](run/finish-15/startup-comparison.md) · [Cold workload comparison](run/finish-15/cold-release/report.md)
