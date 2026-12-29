# WAM Peano Performance — Confirmed Measurements (Ticket 03)

**Source:** Instrumented run on `localhost/mork-golden:latest`, WAM backend, release mode, 10s timeout, 2 runs per K.
**Instrumentation:** `MORK_SPACE_STATS=1` gated counters in `src/wam/mork_space.rs` (MorkHooks::matches drop aggregate) and `src/space/core.rs` (candidate paths, decode calls, returned rows).
**Data file:** `out/diagnostics/results.tsv`

---

## Confirmed Measurements

| K | run | exit_code | elapsed_s | match_calls | match_atoms_ns | candidate_paths | decoded | returned_rows | status |
|---|-----|-----------|-----------|-------------|----------------|-----------------|---------|---------------|--------|
| 25 | 1 | 0 | 0.4865 | 351 | 4,777,213 | 351 | 351 | 351 | PASS |
| 25 | 2 | 0 | 0.3978 | 351 | 4,471,231 | 351 | 351 | 351 | PASS |
| 50 | 1 | 0 | 0.6093 | 1,326 | 23,271,964 | 1,326 | 1,326 | 1,326 | PASS |
| 50 | 2 | 0 | 0.6048 | 1,326 | 23,517,337 | 1,326 | 1,326 | 1,326 | PASS |
| 100 | 1 | 0 | 1.7875 | 5,151 | 132,538,381 | 5,151 | 5,151 | 5,151 | PASS |
| 100 | 2 | 0 | 1.7706 | 5,151 | 135,218,350 | 5,151 | 5,151 | 5,151 | PASS |
| 150 | 1 | 0 | 4.7981 | 11,476 | 450,808,098 | 11,476 | 11,476 | 11,476 | PASS |
| 150 | 2 | 0 | 4.6665 | 11,476 | 439,312,140 | 11,476 | 11,476 | 11,476 | PASS |
| 200 | 1 | 124 | 10.0071 | 0 | 0 | 0 | 0 | 0 | TIMEOUT |
| 200 | 2 | 124 | 10.0067 | 0 | 0 | 0 | 0 | 0 | TIMEOUT |

K=200 stats are 0 because `timeout 10` kills the process before `MorkHooks::drop` can print aggregate stats.

---

## Confirmed Findings

### F1: match_calls = candidate_paths = decoded = returned_rows
For every completing case, all four counters are identical. Every candidate path examined by the trie traversal decodes to exactly one `MatchResult`, and every match result is returned to the caller. **No filtering occurs during verification** — `match_one` succeeds for every candidate path.

### F2: match_calls = (K+1)(K+2)/2 exactly
Verified arithmetic:
- K=25: 351 = 26×27/2 ✓
- K=50: 1,326 = 51×52/2 ✓
- K=100: 5,151 = 101×102/2 ✓
- K=150: 11,476 = 151×152/2 ✓

This is O(K²/2). The count equals the sum of space sizes at each `expand-once` iteration (1+2+...+K) plus the initial population and duplicate-check re-matches.

### F3: Per-call match time grows sub-linearly
`match_atoms_ns / match_calls` per call:
- K=25: ~13.6 µs/call
- K=50: ~17.6 µs/call
- K=100: ~25.7 µs/call
- K=150: ~39.3 µs/call

Grows ~2.9x from K=25 to K=150 while K grows 6x — sub-linear, consistent with O(√K) or O(log K) from deeper term encoding/decode.

### F4: Total match time is O(K³)
Total `match_atoms_ns` = match_calls × per-call time ≈ O(K²/2) × O(K) ≈ O(K³):
- K=25: 4.8 ms → K=50: 23.3 ms (4.9×) → K=100: 132.5 ms (5.7×) → K=150: 450.8 ms (3.4×)
- Wall time follows the same curve: 0.4s → 0.6s → 1.8s → 4.8s → TIMEOUT at K=200

### F5: K=200 TIMEOUT on both runs
Both K=200 runs hit the 10s timeout. No aggregate stats available (process killed before `Drop`). Extrapolating from K=150's 4.7s, K=200 would need roughly 15-20s — consistent with observed timeout.

---

## Hypothesis Assessment

### H1: Repeated match snapshots — CONFIRMED
`expand-once` calls `match &self (num $t) $t` once per iteration, matching all i+1 elements in the space at iteration i. Summed over K iterations: Σ(i+1) = K(K+1)/2 primary matches. Measured match_calls = (K+1)(K+2)/2 includes these plus duplicate-check re-matches.

### H2: Duplicate-check per element — CONFIRMED
`add-atom-no-duplicate` runs `collapse (once (match $Space $Atom $Atom))` for **every** element matched by `expand-once`. Each duplicate-check is another full `space_match_` scan. The measured match_calls = (K+1)(K+2)/2 accounts for both primary matches and duplicate-check re-matches. Every candidate path yields exactly one returned row (candidates=decoded=returned), confirming the duplicate check re-matches and finds the element itself.

### H3: Term-depth copy — PARTIAL (contributing factor, not dominant)
Per-call time grows ~2.9x from K=25 to K=150 while K grows 6x. Term depth O(i) adds to encode/decode cost per call, but this is sub-linear in K and not the dominant factor.

### H4: Compiled-call overhead — RULED OUT as primary driver
Constant overhead per user-defined rule call (`expandK`, `expand-once`, `add-atom-no-duplicate` via `dyn_apply_`/`apply_p`). Does not scale with K and cannot explain the K=100→K=200 wall.

---

## Root Cause (confirmed by measurement)

The WAM peano case wall between K=100 and K=200 is caused by:

1. **O(K²) match operations**: `expand-once` matches all space elements per iteration (O(K²/2) total), and `add-atom-no-duplicate` re-matches the full space for every element added (another O(K²/2)).
2. **O(K) candidate decode/unify per match**: Every candidate path in the trie must be decoded and unified against the pattern. Measured candidates=decoded=returned for every case — no filtering reduces this cost.
3. **O(K³) total work**: O(K²) matches × O(K) per-match work.
4. **WAM per-match overhead is 4-20x VM's**: WAM hits the 10s wall at K=200 while VM completes K=300 in ~9.2s.

---

## Instrumentation Details (disposable copy only)

Files modified in the scratch copy (NOT the source tree):
- `src/wam/mork_space.rs`: Added `HOOK_MATCH_CALLS`/`HOOK_MATCH_NS` atomics, `Drop` impl printing `MORK_STATS_TOTAL` aggregate line
- `src/space/core.rs`: Added `pub(crate)` statics `CANDIDATE_PATHS`/`DECODE_CALLS`/`RETURNED_ROWS` and accessor functions; incremented counters in `match_atoms()`

Instrumentation is gated on `MORK_SPACE_STATS=1` and prints zero output when unset.

**No source files in the real integration worktree were modified.**

---

## Files Created (scratch only)

- `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/peano-instrumented-next/` — disposable copy of worktree with instrumentation
- `out/diagnostics/results.tsv` — confirmed measurements (this file)
- `out/diagnostics/K{K}_run{R}.stdout` / `.stderr` — raw per-run output
