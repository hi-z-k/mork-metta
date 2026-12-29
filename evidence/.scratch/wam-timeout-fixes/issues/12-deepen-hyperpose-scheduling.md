# Deepen Hyperpose scheduling

Status: ready-for-agent

Recommendation: Strong. This ticket owns scheduler progress. [Hyperpose timeout](06-hyperpose.md) owns the fixture verdict and records the probe harness.

## Evidence and hypothesis

The [original fixture trace](../diagnostics/hyperpose-instrument/full.stderr) shows four branches restarting at budgets of 100k, 400k, 1.6M and 6.4M. The nominal 8.5M budget per branch includes 2.1M revisiting earlier work by the fourth round, about 25% of those slots. This is budget evidence, not a CPU fraction. The reduced mixed `once` probe was indistinguishable from its cheap control. Hypothesis: retaining state across slices avoids repeated inference while keeping current result semantics. If useful arithmetic alone exceeds the remaining budget or retained state costs more than it saves, this does not close the timeout.

## Work

1. Use application `cc8207d` and Core `82d2901`. Split the full-search and mixed `once` assertions of `examples/hyperpose_primes.metta` for timing only. Report first-result and full-result latency and compare raw outputs with the original goldens. Trace retries, completed branches and budget spent, with separate uninstrumented wall time and RSS.
2. Inspect `src/wam/lower.rs::b_hyperpose`, `src/wam/prelude.pl::{hyperpose_,hp_,hp_try_}` and Core `src/lib/iso_ext.pl::call_with_inference_limit/3`. Keep retained state and branch progress local to the scheduling module. Prototype resuming pure branches at the existing scheduling seam and measure the cost of saved state. Keep the Core free of MeTTa and MORK dependencies.
3. Before extending past pure goals, document observable writes, replayed effects, error propagation and nested budgets. Require proof of equivalence or use the existing fallback. Keep repeated scheduling cost separate from useful prime arithmetic in the report.

## Acceptance

- Compare recorded retries, scheduling order and per-branch progress on identical inputs. Demonstrate fairness for an expensive earlier branch and preserve answer order, duplicates, branch failures, errors, nested limits and cleanup after `once` or cut.
- Run the unchanged `hyperpose_primes` fixture with all expected results under 10 s in three serial runs and in the WAM golden harness. Retain the 10 s cap and existing golden files. Report wall time, CPU and peak RSS with pinned builds.

Run the pinned parity image under `herdr-heavy` using the Cargo cache mounts and bridge environment from [checkpoint verification](../layer-verify/validate.sh). Use a separate Cargo target for each binary. Inside the container, from the disposable candidate checkout:

```sh
env MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10 RUSTC_BOOTSTRAP=1 \
  RUSTFLAGS="-C target-cpu=native" \
  cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge \
  --test golden_harness -- --nocapture
```

Inspect each reported case because the harness's aggregate ratchet alone does not prove that a specific timeout is gone.
