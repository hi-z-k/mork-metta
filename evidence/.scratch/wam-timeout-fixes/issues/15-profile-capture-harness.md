# 15 — Repair the WAM profile capture tool
Status: superseded

Remaining work moved to [Design complete component probes and cost attribution](../../wam-component-profiling/issues/08-component-measurement-design.md) and [Run and verify the three-configuration benchmark](../../wam-component-profiling/issues/09-collect-benchmark-evidence.md). The original capture requirements remain available below for provenance.

## Review findings

The current [run.py](../diagnostics/full-profile/run.py) accepts one binary and fixture, lacks a manifest and alternating pairs, and executes each trial again to collect RSS. CPU fields are hardcoded to zero, RSS uses a shared temporary file, and the parity container has no /usr/bin/time. On timeout the first launch discards partial output. Single-run metadata can overwrite a previous run. The smoke command can claim success even when neither exit status meets the expected result. Provenance points at fixed repositories, labels a binary hash as the image hash, and records the backend name in place of the CPU.

## Implementation

Modify only diagnostics/full-profile/run.py and add a usage example beside it. Use the process capture approach in [ticket 17's evaluator](../callable-prototype/eval.py): one child invocation per sample, stdout and stderr written directly to distinct files, monotonic wall time and Linux wait4 resource usage from the timed command. Use GNU timeout with a bounded kill grace. Preserve the exit code and partial output. Record missing metrics explicitly.

Expose `run.py --plain BIN --instrumented BIN --manifest FILE --output-dir NEW_DIR`. The JSON manifest has a fixtures array with unique safe id, path, cap_s, and optional pairs (default 3). Resolve fixture paths relative to the manifest. Use one warmup per role per fixture, then alternate role order across measured pairs. Create the output directory exclusively before starting children. Record exact argv, cwd, input and binary hashes, CPU and distinct image ID. Accept build provenance for each role from an explicit JSON input with app/Core revisions, toolchain, build flags and source diff or diff artifact hash. Never infer the instrumented revision from the main checkout. Compare completed pairs' stdout bytes and save comparisons alongside raw outputs and metrics. Mark timed-out samples as incomplete.

## Acceptance

Run `herdr-heavy python3 diagnostics/full-profile/run.py --smoke` from the feature scratch directory. Use deterministic synthetic children and assert 0 and 124, retained partial output, exact argv and hashes, one execution per sample, populated resource metrics, alternating order for three pairs, and rejection of an existing output directory before any child starts. Run the smoke inside the parity container as well.
