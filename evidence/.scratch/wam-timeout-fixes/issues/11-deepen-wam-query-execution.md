# Deepen WAM query execution and answer demand

Status: ready-for-agent

Recommendation: Strong. Related fixture acceptance: [Permutations](02-permutations.md), [Scale](04-scale.md), [Matespace](03-matespace.md). [Ordered match](10-deepen-ordered-mork-match.md) owns exact existence and the shared heap encoding path. This ticket owns candidate selection, conjunction enumeration and safe answer demand.

## Evidence and hypothesis

The direct pure Permutations template already streams the conjunction through `space_match_each_`. Each unary match can still materialize paths and rows. K=7 took 16.02 s for 35,280 answers. K=8 expects 362,880. The constant-template `findall` probe at K=6 moved 1.97 s to 1.94 s in a combined prototype. The one-million-atom Scale load plus all-match probe took 41.49 s. Hypothesis: prefix gaps and repeated unary snapshots dominate some query shapes, so pruning candidates or reusing work should reduce total candidate visits. The hypothesis fails where candidate count closely tracks necessary answer work.

## Work

1. Use application `cc8207d` and Core `82d2901` as baseline. Count prefix candidates, fallback full scans, verified rows and snapshot opens by conjunction depth. Measure first answer, full enumeration and collection separately for Permutations K=6 and K=7. Split Scale load from its five query shapes. Record copied cells, wall time, CPU and peak RSS.
2. Scope inspection to `src/wam/lower.rs::{body_for_aggregation,b_match_mode,b_collapse}`, `src/wam/prelude.pl::{space_match_all_,space_match_each_}`, `src/wam/mork_space.rs::MorkHooks::matches`, and the non-ground branch of `src/space/core.rs::MorkSpace::match_atoms`. Choose a single scratch experiment after the counters identify the dominant cost. Candidate pruning must keep the current ordered enumeration and verify repeated variables.
3. Investigate count demand only if collection remains significant. Require proof of unchanged multiplicity, errors and effects. Scale returns lists from `q-*` and counts them later, so the earlier direct `length (collapse …)` rewrite cannot establish coverage there. Leave effectful and unknown templates on the existing ordered snapshot path. Keep candidate selection local to the query module for both enumeration and proven count demand.

## Acceptance

- Record a measurable change in the targeted work, with three paired serial samples, exact commands and output.
- Check unchanged `permutations` and `scale` within 10 s in three runs and in the full WAM golden harness. Check any Matespace case reached by a shared optimization at the same limit. Report load and query outcomes separately if insertion remains the gating phase in Scale.
- Run match regressions for ordered answers, duplicate counts, repeated variables, decimal cases, write snapshots, cut and pure/unknown template selection. Keep the existing golden files and semantics.

Run the pinned parity image under `herdr-heavy` using the Cargo cache mounts and bridge environment from [checkpoint verification](../layer-verify/validate.sh). Use a separate Cargo target for each binary. Inside the container, from the disposable candidate checkout:

```sh
env MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10 RUSTC_BOOTSTRAP=1 \
  RUSTFLAGS="-C target-cpu=native" \
  cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge \
  --test golden_harness -- --nocapture
```

Inspect each reported case because the harness's aggregate ratchet alone does not prove that a specific timeout is gone.
