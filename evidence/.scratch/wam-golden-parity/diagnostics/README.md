# Diagnostic artifacts

The [report section](../../../plans/wam-golden-parity/REVIEW.md#post-cutover-diagnosis) explains the findings and their limits. The main test runner is `probes/run.py`. It runs one process at a time, sets `RAYON_NUM_THREADS=4`, applies a 10-second timeout, and records exit status, elapsed time, peak RSS, stdout and stderr. Linux `wait4` reports resource use for the timeout process and its waited-for child. `OBSERVED` marks a probe designed to collect a value without a pass criterion. Reduced fixtures are beside their results.

From the main worktree:

```bash
diag="$PWD/.scratch/wam-golden-parity/diagnostics"
herdr-heavy python3 "$diag/probes/run.py" matespace
herdr-heavy python3 "$diag/probes/run.py" space
herdr-heavy python3 "$diag/probes/run.py" compute
herdr-heavy python3 "$diag/probes/run.py" peano --filter '100|125|150|200' --output "$diag/probes/peano-clean"
herdr-heavy python3 "$diag/probes/run.py" peano --backend wam --filter '50|100|125|150' \
    --binary "$diag/peano-target/release/mork-metta" --output "$diag/probes/peano-instrumented"
herdr-heavy bash "$diag/python/run.sh"
```

The probe runner defaults to the preserved executable `baseline-bin`. See `provenance.txt` for its hash, the source revision, and the image ID. The Peano counter build uses the scratch copy `peano-source` and reports counters on stderr. Counter timings overlap where stated in the report.
