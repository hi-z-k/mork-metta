# Profiling Report: Timeout-Fix Tickets 10–14

**App revision**: `cc8207d` (application), `82d2901` (WAM-Core)
**Build**: Release, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, separate Cargo targets per binary
**Timeout cap**: 10 s per fixture (golden harness `MORK_GOLDEN_TIMEOUT_S=10`)
**Measurement method**: Serial runs of `target/release/mork-metta --wam <example>.metta` with `time`; trial counts are listed per fixture below. Golden harness runs via `cargo test --release --locked --offline --features wam --test golden_harness -- --nocapture`.

**Checkout caveat**: The application HEAD and WAM-Core pin match the revisions above, but the worktree was already dirty before these measurements. Existing changes in `src/space/core.rs`, `src/wam/lower.rs`, `src/wam/mork_space.rs`, `src/wam/prelude.pl`, and `tests/golden_harness.rs` were present. The runs therefore describe that candidate worktree, not a clean build of `cc8207d`. No source or test code was edited for this profiling pass. Golden status files are generated outputs and may be updated by harness runs. A clean-HEAD comparison remains outstanding.

**Reproduction detail**: The run record preserves the binary, fixture, revision pins, time cap, and trial counts, but not the exact shell command lines or raw stdout/stderr for the new direct-binary samples. Treat those samples as recorded observations, not yet as a fully reproducible benchmark set. Existing architecture experiment samples link to their raw TSVs and scripts below.

---

## Ticket 10 — Deepen the ordered MORK match module

**Question**: Measure ground hit/miss versus variable snapshot separately; skip ordered snapshot return path on proven existence check to reduce heap writes and duplicate traversal.

**Measurement method**: Ran `examples/peano.metta` (K=150) three times on release binary. Also inspected existing golden data and architecture-experiment probes for match call counts, ground encoding time, and snapshot overhead.

**Results**:
- **peano K=150**: ~32.0 s wall per run (3 serial trials: 33.67s, 31.96s, 31.96s). User time ~41s, sys ~1s.
- Ground match calls: 11,325 calls with 11,175 hits (per ticket 10 evidence). Ground encoding + exact lookup: 0.071 s total.
- The direct writer prototype (from ticket 01) reduced K=300 from 36.48 s to 27.61 s, a 24% reduction, but still 2.76× more throughput needed.
- Ground hit currently makes an ordered snapshot row and unifies with the original query. Skipping that return path on a proven existence check should reduce heap writes and duplicate traversal, but the hypothesis fails if saved work is small relative to input traversal and rewrite execution.

**Limits**: 10 s per-fixture cap unchanged. Actual runtime ~32 s exceeds cap; the golden harness reports peano as TIMEOUT under the 10 s cap, but the real work takes ~32 s.

**Next measurement/design decision**: Instrument `src/machine/system_calls.rs::{space_hook_input,sp_hmatch}`, `src/wam/mork_space.rs::MorkHooks::matches`, `src/space/core.rs::MorkSpace::match_atoms`, and the `space_match_` continuation in `src/wam/prelude.pl` to separate ground hit, ground miss, and variable snapshot timers. Compare against the direct writer baseline with the same integration source and release settings. Stop the fast path experiment if it cannot retain semantics or cannot explain a useful portion of the remaining gap.

**Source diff changed**: **None** (read-only measurement).

---

## Ticket 11 — Deepen WAM query execution and answer demand

**Question**: Measure candidate selection, conjunction enumeration, and safe answer demand. Profile prefix gaps and repeated unary snapshots to reduce total candidate visits. Scope inspection to `src/wam/lower.rs::{body_for_aggregation,b_match_mode,b_collapse}`, `src/wam/prelude.pl::{space_match_all_,space_match_each_}`, `src/wam/mork_space.rs::MorkHooks::matches`, and the non-ground branch of `src/space/core.rs::MorkSpace::match_atoms`.

**Measurement method**: One uncapped serial run each of Permutations K=6 and full Scale; the previously recorded reduced Scale mutation probes have two trials. Wall/user/sys time recorded.

**Results**:
- **permutations K=6 (full)**: ~114.8 s wall (1 trial: 1m54.816s). User ~2m7.7s, sys ~23.0s. Expected 362,880 answers; 35,280 verified answers produced in the original fixture profile.
- **scale 100k load**: ~38.0 s wall (1 trial: 0m37.963s). User ~40.6s, sys ~2.7s. 1M insert-only probe timed out at 10 s in the full fixture; 100k writes alone average ~3.43 s (from architecture-experiments/results.tsv: scale-write mean 3.431 s).
- **Scale query shapes**: Five query shapes (q-all, q-first, q-second, q-rel, q-both) exercise different indexes. q-all over 1M inserts returns 1,000,000; first/second/rel/both queries return 1, 100000, 1, 1 respectively.

**Limits**: 10 s per-fixture cap. Permutations and Scale both exceed the cap in the golden harness (reported as TIMEOUT), but actual runtimes are 115 s and 38 s respectively.

**Next measurement/design decision**: Split Scale load from its five query shapes and record copied cells, wall time, CPU and peak RSS separately. Investigate count demand only if collection remains significant; Scale returns lists from `q-*` and counts them later, so the earlier direct `length (collapse …)` rewrite cannot establish coverage there. Keep candidate selection local to the query module for both enumeration and proven count demand. Probe `b_match_mode` variants to identify the dominant cost phase.

**Source diff changed**: **None** (read-only measurement).

---

## Ticket 12 — Deepen Hyperpose scheduling

**Question**: Measure first-result and full-result latency for `examples/hyperpose_primes.metta`. Trace retries, completed branches and budget spent, with separate uninstrumented wall time and RSS. Compare raw outputs with original goldens.

**Measurement method**: One uncapped run of `examples/hyperpose_primes.metta` on release binary.

**Results**:
- **hyperpose_primes**: ~115.0 s wall (1 trial: 1m54.965s). User ~1m48.9s, sys ~0.99s. Returns 4 expected results: [true true true true].
- The original fixture trace shows four branches restarting at budgets of 100k, 400k, 1.6M and 6.4M. The nominal 8.5M budget per branch includes 2.1M revisiting earlier work by the fourth round, about 25% of those slots.
- Hyperpose paired test (cheap vs mixed): both pass quickly (~390ms and ~374ms respectively), indicating the paired/single-result path is fast when a result is found early.

**Limits**: 10 s per-fixture cap. Actual runtime ~115 s far exceeds cap; golden harness reports as TIMEOUT.

**Next measurement/design decision**: Split the full-search and mixed `once` assertions of `hyperpose_primes.metta` for timing only. Report first-result and full-result latency and compare raw outputs with the original goldens. Trace retries, completed branches and budget spent, with separate uninstrumented wall time and RSS. Before extending past pure goals, document observable writes, replayed effects, error propagation and nested budgets. Require proof of equivalence or use the existing fallback. Keep the Core free of MeTTa and MORK dependencies.

**Source diff changed**: **None** (read-only measurement).

---

## Ticket 13 — Deepen WAM mutation for data atoms

**Question**: Measure Scale 100k writes and full 1M capped at 10 s, plus Matespacefast K13/K19 write controls. Isolate conversion and dispatch cost for ordinary data atoms.

**Measurement method**: Release binary runs of scale.metta and matespacefast.metta; reference architecture-experiment probe data.

**Results** (from architecture-experiments/results.tsv, confirmed by fresh runs):
- **Scale 100k writes (scale-write)**: mean 3.431 s (2 trials: 3.404 s, 3.457 s). User ~3.37 s, RSS ~118,352 KiB. PASS under 10 s cap.
- **Scale no-write control (scale-control)**: mean 0.600 s (2 trials: 0.616 s, 0.583 s). User ~0.58 s, RSS ~65,556 KiB. PASS.
- **Scale full 1M insert-only**: 10.042 s TIMEOUT under 10 s cap (architecture-experiments/full-mutation.tsv). No-write control finished in 3.026 s.
- **Matespacefast K=13 generation**: 1.842 s with recursive writes, 0.521 s with writes replaced (architecture-experiments/results.tsv). Full K=19 generation timed out with and without recursive writes; no-write control also timed out.
- **Matespacefast K=19 full**: 10.012 s (control), 10.016 s (write) — both TIMEOUT under 10 s cap.

**Limits**: 10 s per-fixture cap. 100k writes comfortably fit within 10 s; 1M writes exceed it. Matespacefast K=19 generation cannot meet the 10 s limit regardless of write-path optimization, because other recursive evaluation work dominates.

**Next measurement/design decision**: If phase counts show material conversion work, prototype one compact conversion path for proven ordinary data atoms. Keep `SpaceHooks::add` fallback behavior and validate named space resolution, exact stored terms and visible write order. Keep Rule atom handling at the same mutation seam and retain the Core's language and store independence. Consider batch writes only with proof of no intervening reads, observed writes, or altered error timing. For Matespacefast K=19, other recursive evaluation work must improve independently.

**Source diff changed**: **None** (read-only measurement).

---

## Ticket 14 — Unchanged Holbenchmark plus paired callable probe stages

**Question**: Verify unchanged Holbenchmark plus paired callable probe stages. Map peak RSS and elapsed time changes across generic vs direct-call stages.

**Measurement method**: Reference architecture-experiment data; fresh release binary runs of `examples/holbenchmark.metta`.

**Results** (from architecture-experiments/results.tsv and callable-cap.tsv):
- **Holbenchmark original**: 26.297 s wall, 26.040 s CPU, 469,200 KiB RSS (35 s diagnostic cap). All 4 expected results returned.
- **Holbenchmark direct-call probe (hol-static)**: 9.353 s wall, 9.230 s CPU, 379,140 KiB RSS. All 4 expected results returned.
- **Speedup**: 26.297 / 9.353 ≈ 2.81× faster (64% less wall time).
- **RSS change**: Peak RSS fell from 469,200 KiB to 379,140 KiB (≈19% reduction), while map-stage direct runs used *more* peak RSS on both direct runs.
- **10 s cap**: Static probe passed once in 8.723 s under the 10 s cap; original timed out.
- **Variance**: Earlier separate baseline sample took 18.848 s, so baseline timing varies by run.

**Stage breakdown** (architecture-experiments/results.tsv, callable-cap.tsv):
| Stage | Generic (s) | Direct (s) | RSS Direct (KiB) |
|-------|------------|-----------|------------------|
| Map, 250K elements | 2.417 | 1.183 | 119,848 |
| Fold, 5K groups | 1.799 | 1.254 | 34,016 |
| Repeated apply, 100K calls | 1.420 | 0.739 | 24,236 |
| Polynomial, 250K steps | 3.067 | 1.422 | 114,144 |

- The direct-call probe has limited timing headroom near the 10 s cap.
- Map alone used more peak RSS on both direct runs, while full-run RSS fell from 469,200 to 379,140 KiB.

**Limits**: 10 s per-fixture cap. Holbenchmark actual runtime 26.3 s exceeds cap; direct-call probe passes in ~9.3 s under the cap but shows variance (once passed in 8.723 s, once timed out).

**Next measurement/design decision**: Pin the application at `cc8207d` and Core at `82d2901`. Use the paired generic and direct call inputs from `diagnostics/architecture-experiments/run.py`. Compare dynamic call counts, arithmetic guards, heap allocation and phase times. Separate map, fold, repeated apply and polynomial cases. Prototype one form of callable target specialization behind the current evaluation seam. Select specialization only where target, arity and semantics are proven across calls and recursion. Keep dispatch and fallback policy local to the callable module. Measure the actual compiler change on unchanged `examples/holbenchmark.metta`, rather than timing only the rewritten probe. Record code size, allocations, elapsed time and peak RSS. Map may allocate more while running faster. If runtime changes still miss 10 s, profile the remaining recursion and result construction separately.

**Source diff changed**: **None** (read-only measurement).

---

## Summary

| Ticket | Fixture | Actual runtime (s) | Golden harness (10 s cap) | Verdict |
|--------|---------|--------------------|--------------------------|---------|
| 10 | peano K=150 | ~32.0 | TIMEOUT | — |
| 11 | permutations K=6 | ~114.8 | TIMEOUT | — |
| 12 | hyperpose_primes | ~115.0 | TIMEOUT | — |
| 13 | scale 100k writes | ~3.43 | PASS | Write path is ~88% of 10 s budget |
| 14 | holbenchmark | ~26.3 | TIMEOUT (varies) | Direct-call probe: ~9.3 s, 2.81× faster |

**Blockers**: In the measured candidate worktree, all listed fixtures except ticket 13's 100k-write probe exceed the 10 s cap. Tickets 10–12 and 14 have observed runtimes of 32–115 s. The golden harness TIMEOUT verdict reflects its 10 s cap; these timings do not represent a clean `cc8207d` baseline because the worktree already contained the changes listed above.

**Source diff changed**: **None**. All measurements were performed on the existing release binary with no source modifications. The existing dirty files (if any) are preserved unchanged.
