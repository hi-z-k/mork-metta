# Phase probes (tickets 08/09)

Bounded whole-process measurement for **initialization vs repeated-query cost** across pinned historical WAM, current WAM, and VM.

- Harness: `run_phase_probes.py` (runs inside `localhost/mork-parity` container; writes only under `--out`).
- Results: `RESULTS.md`.
- Artifacts: `artifacts/run-<UTC>/` (provenance, oracle, summary, samples, blocks, raw outputs, inputs).
- Latest run id: `artifacts/LATEST`.

Design guards: distinct queries (`!(+ i 0)`, i=1..10) with distinct expected answers (no memoization elision, correctness checked). Reports whole-process wall/CPU/RSS and a *descriptive algebraic residual* only — **not** a measured phase. Direct comparable in-process phase instrumentation is unavailable across the frozen binaries.
