# Permutations Reduced Scaling Audit — Ticket 03

## Source inspected

- `/home/hi-z-k/Projects/mork-metta-wam-integration/examples/permutations.metta` (K=8, golden expects 362880)
- `/home/hi-z-k/Projects/mork-metta-wam-integration/src/wam/lower.rs` (`body_for_aggregation` 1880-1894, `b_match` 1915-1923, `b_match_mode` 1925-1959, `is_simple_data_template` 1896-1912)
- `/home/hi-z-k/Projects/mork-metta-wam-integration/src/wam/prelude.pl` (`space_match_all_` 287-288, `space_match_each_` 289-290, `space_match_` 284-285)
- Binary: `/work/target-docker/release/mork-metta` (prebuilt image `localhost/mork-parity:local`, `mork-golden-target` volume mounted at `/work/target-docker`, no build)

## Reduced input files created

| File | K | Variables | Expected count |
|------|-----|-----------|----------------|
| `inputs/permutations_K6.metta` | 6 | $_1..$_6 ∈ {1..6} | 4320 |
| `inputs/permutations_K7.metta` | 7 | $_1..$_7 ∈ {1..7} | 35280 |

Each reduced file mirrors `examples/permutations.metta` structure but with K variables, all pairwise `!=` constraints among them, E facts for each permutation × state, and `!(test (length (collapse (match &self ...))) N)` at the end.

## Empirical measurements (current release binary, prebuilt image `localhost/mork-parity:local`)

Measured with only the prebuilt binary, no build:

```
podman run --rm -v mork-golden-target:/work/target-docker:Z \
  -v <inputs>:/diag:ro,Z -w /work localhost/mork-parity:local \
  timeout <N> /work/target-docker/release/mork-metta --wam /diag/permutations_K<N>.metta
```

with `timeout 10` for K=6 and `timeout 45` for K=7 (clean single-process run after a concurrent cargo build finished). Inputs mounted read-only at `/diag`.

| K | Expected count | Elapsed | Exit code | Status | stdout |
|---|---------------|---------|-----------|--------|--------|
| 6 | 4320 | 2.824555s | 0 | PASS | `[true]` |
| 7 | 35280 | 17.105347s | 0 | PASS | `[true]` |
| 8 | 362880 | 12.562870s | 124 | TIMEOUT (12s cap) | (none) |

### Baseline-bin measurements (OBSOLETE)

The earlier `baseline-bin` release WAM binary measurements (K=6 ~1.7–2.7s PASS, K=7 >30s TIMEOUT, K=8 >10s TIMEOUT) were measured against `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/baseline-bin`, an older release build. Those results are **obsolete** and are superseded by the prebuilt-image measurements above. They are retained only for historical comparison and must not be used to characterize current WAM behavior.

### Conflicting K=7 measurement (resolved)

An initial K=7 run recorded 30.605505s / exit 124 (TIMEOUT) under `timeout 30`, but that run executed concurrently with a heavy `cargo test --release` build that shared the same `mork-golden-target` target dir and CPU. After that build finished, a clean single-process K=7 run under `timeout 45` completed in **17.105347s / exit 0 / stdout `[true]` (PASS)**. The 30.6s result was a CPU-contention measurement artifact, not a true timeout; the clean 17.1s result is authoritative. A K=7 run under `timeout 12` correctly times out (17.1s > 12s cap), consistent with the 17.1s completion time.

### K=8

A K=8 run under `timeout 12` timed out (12.562870s, exit 124, no stdout). The **golden 10s timeout remains the official K=8 result**; the 12s cap run is supplementary only and does not override it.

### Measurement details

**K=6** (`permutations_K6.metta`, `timeout 10`):
```
[true]
EXIT: 0
ELAPSED_SECONDS=2.824555
```

**K=7** (`permutations_K7.metta`, `timeout 45`, clean single-process):
```
[true]
EXIT: 0
ELAPSED_SECONDS=17.105347
```

**K=7** (`permutations_K7.metta`, `timeout 12`, supplementary):
```
EXIT: 124 (TIMEOUT)
ELAPSED_SECONDS=12.557733
```

**K=8** (`examples/permutations.metta`, `timeout 12`, supplementary):
```
(empty stdout)
EXIT: 124 (TIMEOUT)
ELAPSED_SECONDS=12.562870
```

## Analysis

### Growth pattern

The count grows factorially (6! × 7 = 4,320; 7! × 8 = 35,280; 8! × 9 = 362,880). Under the prebuilt image binary, K=6 completes in 2.824555s and K=7 completes in 17.105347s; K=8 exceeds even a 12s cap.

### Current stream route (collapse → space_match_each_)

`collapse` lowers via `b_collapse` → `body_for_aggregation` (lower.rs:1749), which calls `b_match_mode(rest, out, goals, stream_multi=true)` (lower.rs:1889). For a conjunction pattern `, (...)` with a simple data template, `b_match_mode` (lower.rs:1946-1951) emits `space_match_each_` — the streaming path that feeds each match to the template as it is found, with no upfront materialization:

```prolog
space_match_each_(_, []).
space_match_each_(S, [P|Ps]) :- space_match_(S, P), space_match_each_(S, Ps).
```

The findall-based `space_match_all_` (prelude.pl:287-288) is only the fallback when the template is not simple data, and for the direct `b_match` path (`b_match` → `b_match_mode(stream_multi=false)`, lower.rs:1915-1923 → `space_match_all_` at lower.rs:1949). It is **not** the route taken by `collapse` for this workload.

### Stale claim removed

The earlier analysis claimed the timeout was explained by `b_match` hardcoding `stream_multi = false` (so `space_match_all_`/`findall` materialized all matches upfront). That claim is stale: `collapse` uses `stream_multi = true` and streams via `space_match_each_`, so `b_match`/`findall` do not explain the timeout on the `collapse` route. No WAM-Core/Cutover "dramatic improvement" claim is made; the source route is known from collapse streaming, and the remaining K=7/K=8 cost is inherent to the factorial match count.

## Files created (scratch only)

- `inputs/permutations_K6.metta` — reduced K=6 input
- `inputs/permutations_K7.metta` — reduced K=7 input
- `README.md` — this file

## Files not modified (read-only investigation)

No WAM-Core or mork-metta source files were modified. No tests or golden files were altered. No application code was edited.

## Verification

`git diff --stat` on the worktree shows only pre-existing changes from earlier tasks; no new source modifications from this audit.
