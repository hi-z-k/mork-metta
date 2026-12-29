# Holbenchmark timeout
Status: ready-for-agent
Baseline: individual map, fold and polynomial checks pass in 7.80, 5.96 and 7.39 s, but combined workload exceeds 10 s. One reduced map probe returned false.
Spec: isolate the false result, profile the combined run, and optimize the dominant evaluator/lowering paths while preserving results.
Acceptance: original golden passes within 10 s, reduced map correctness is explained and tested, and other arithmetic/evaluator regressions pass.

## Reduced map correctness (2026-12-04)

The prior reduced fixture changed `(range 1000000)` to `(range 10000)` but retained the expected length `1000000`. Its `[false]` is correct for that fixture, not evidence of a WAM map defect. A scratch copy with expected length corrected to `10000` returned `[true]`; the original returned `[false]`; both exited 0. VM's prior run timed out at 10 seconds, so no VM comparison is claimed.

Reproduction in `localhost/mork-parity:local`, using the existing compiled binary and unchanged 10-second cap:

```sh
podman run --rm -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/holbenchmark-map:/cases -v mork-golden-target:/work/target-docker:Z -w /cases localhost/mork-parity:local sh -c 'for f in original corrected; do timeout 10 /work/target-docker/release/mork-metta --wam /cases/$f.metta > $f.wam.out 2> $f.wam.err; printf "%s wam exit=%s\n" "$f" "$?"; cat $f.wam.out; done'
```

Fixtures and stdout/stderr are in `../diagnostics/holbenchmark-map/`. Original golden expectations remain unchanged. The combined benchmark timeout remains open for profiling and optimization.

## Next measurement and halt condition

Run the unchanged original benchmark once with its 10-second golden gate and once with a diagnostic 45-second cap on the same frozen release binary; capture all four exact `[true]` lines, elapsed time and peak RSS, then compare existing isolated map/fold/apply/poly measurements from the same binary. CLI output is buffered until completion, so absent output on timeout cannot identify the active stage. Stop before code changes if output differs, the diagnostic cap is exhausted, memory data is unavailable, or single-process timing cannot separate stages; add bounded per-stage instrumentation in scratch only if needed.

### Prepared stage comparison

`../diagnostics/holbenchmark-stages/combined.metta` is an exact copy of the original example (SHA-256 `3803dd9aa406189dc2cfcd36f7cdf2d23f14b914a49e8ff9b3788645032d0f23`); the four full-size isolated fixtures retain each original runnable expression and expected result. Run the combined file with the 10-second golden cap and a separately recorded 45-second diagnostic cap; verify four `[true]` lines if it completes. Then time each stage with the same binary, one `[true]` each, and record process startup and RSS limitations. These files are prepared only; no timing has run.

Plausible shared code targets include higher-order call dispatch and arithmetic lowering in `src/wam/lower.rs` (`b_arith`, `apply_p` path) and Scryer recursive execution, but individual wall times do not distinguish them. Do not implement a targeted optimization until a controlled profile identifies the dominant cost while preserving all outputs.

### Stage fixture correction (2026-12-05)

The initial staged `fold-full` fixture was copied from `probes/compute/` and lacked both `fold-nested` and `deep-nest` definitions, so its quick `[false]` was an invalid fixture. The archived successful `probes/holbenchmark/` version contains all original definitions and the identical original test. All four stage files have now been replaced with those archived full-definition fixtures. The corrected fold returned `[true]` and exit 0 within 10 seconds using the saved baseline binary; this was a correctness smoke during concurrent build activity, so no performance inference is drawn. Exact command:

```sh
podman run --rm -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes:/trial -w /trial/diagnostics/holbenchmark-stages localhost/mork-parity:local sh -c 'timeout 10 /trial/peano-results/baseline --wam holbenchmark-fold-full.metta > fold-corrected.stdout 2> fold-corrected.stderr; status=$?; printf "exit=%s\n" "$status"; cat fold-corrected.stdout; exit "$status"'
```

Discard all timing or correctness conclusions from the prior incorrectly extracted stage fixtures. Rerun every corrected stage on a free CPU slot and check `[true]`; the unchanged combined fixture remains the original benchmark.

The corrected full-definition fixtures each returned `[true]` in the sequential retry. Map took 7.05 s, fold 5.82 s, apply 0.95 s and polynomial evaluation 7.78 s. The unchanged combined file previously exceeded 10 s. These are whole-process measurements for separate fixtures and are not additive. Profile map, fold and polynomial evaluation before choosing the code change. [Retry table](../implementation-pass/logs/holbenchmark-retry.tsv)
