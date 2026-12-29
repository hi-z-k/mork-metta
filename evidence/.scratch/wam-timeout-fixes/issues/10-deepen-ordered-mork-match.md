# Deepen the ordered MORK match module

Status: ready-for-agent

Recommendation: Strong. Related fixture acceptance: [Peano](01-peano.md), [Matespace](03-matespace.md). Continue the [ground versus snapshot measurements](07-peano-residual.md) here. [Query execution](11-deepen-wam-query-execution.md) owns candidate enumeration and counts.

## Evidence and hypothesis

In the K=150 Peano profile, 11,325 ground match calls included 11,175 hits. Ground encoding and exact lookup took 0.071 s total. The direct heap writer prototype reduced K=300 from 36.48 s to 27.61 s, still requiring 2.76× more throughput. The ground hit currently makes an ordered snapshot row and unifies it with the original query. Skipping that return path on a proven existence check should reduce heap writes and duplicate traversal. The hypothesis fails if the saved work is small relative to input traversal and rewrite execution.

## Work

1. Start at application `cc8207d`, Core `82d2901`. Record match calls, input nodes, output cells and time for ground hit, ground miss and variable snapshot separately. Instrument Core `src/machine/system_calls.rs::{space_hook_input,sp_hmatch}`, application `src/wam/mork_space.rs::MorkHooks::matches`, `src/space/core.rs::MorkSpace::match_atoms`, and the `space_match_` continuation in `src/wam/prelude.pl`. Keep overlapping timers distinct.
2. Compare the already measured direct writer from [ticket 01](01-peano.md) with one scratch change to ground existence. Use `src/wam/lower.rs::{b_once,b_match_mode}` and the current MORK hook seam. Limit the experiment to the direct `once (match SPACE A A)` shape with runtime groundness and proven match equivalence. Preserve lowering and evaluation of the space and template. Return to ordered snapshots for any case where equivalence is unproven.
3. Keep heap conversion policy local to the match module and existing MORK adapter. Retain snapshot ordering and variable identity. Compare allocations and elapsed time against the direct writer baseline with the same integration source and release settings. Stop the fast path experiment if it cannot retain semantics or cannot explain a useful portion of the remaining gap.

## Acceptance

- Compare complete ordered results and effects for ground hits and misses, missing space, decimal and float comparisons, repeated variables, variable snapshots, cuts, writes, and errors.
- Check original `peano`, `matespace`, and `matespace2` against the existing golden files under 10 s per fixture. Record three serial runs and the WAM golden harness verdict before calling a timeout fixed. A timing improvement with a differing verdict is a semantic failure.
- Preserve the existing match, snapshot and cut tests. Record exact pins, commands, output, time and peak RSS.

Run the pinned parity image under `herdr-heavy` using the Cargo cache mounts and bridge environment from [checkpoint verification](../layer-verify/validate.sh). Use a separate Cargo target for each binary. Inside the container, from the disposable candidate checkout:

```sh
env MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10 RUSTC_BOOTSTRAP=1 \
  RUSTFLAGS="-C target-cpu=native" \
  cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge \
  --test golden_harness -- --nocapture
```

Inspect each reported case because the harness's aggregate ratchet alone does not prove that a specific timeout is gone.
