# Paused benchmark work

**Resume outcome (2026-12-13):** item 1 below is now done. `baseline-run/run_v2.py` replaced the reviewed `run.py` (kept as evidence) and two complete collections exist under `baseline-run/artifacts/`: `20261213T130806Z` (primary, 0/216 samples load-flagged) and `20261213T125800Z` (retained, all samples load-flagged). Read `baseline-run/REPORT.md`. Do not re-run the baseline matrix; continue with items 2–4.

**Update (2026-12-13, phase-collector validation):** audited host run `phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/` integrated into `RESULTS.md` (section 9). Evidence: 176 process samples (160 measured) + 80 measured phase records; output/parity/oracle/exit/timeout checks pass; 10 paired observations per probe/backend; median overhead gate passes but with large host-noise outliers (max +448.5%); VM wall residual 87–91% unmeasured, WAM ~2.4–2.6%; no decision-grade component comparison. Pinned source is `eec065f` (do not treat parent git HEAD as source revision). Plain 357 source files match eec065f; instrumented equals declared patch; timestamped manifests valid for this run, generic manifests stale/mismatched; Python sys injection wrapper used (per run record).

Paused at user request on 2026-12-10. Preserve all existing artifacts and check for active processes before restarting. This is not a completed experiment.

## Scope and decisions

Compare historical WAM (`f1207fc`, patched Scryer), WAM-Core/MORK WAM (`eec065f`, Core `82d2901`) and VM from the same `eec065f` executable. Historical and current integrations differ in storage, features and revisions, so their difference does not isolate WAM-Core. The user wants orchestration through available free OpenCode models, with the lead deciding and reviewing. Run heavy work through `herdr-heavy`.

## Evidence already available

- `RESULTS.md` is the interim numerical report; `COMPONENTS.md` maps measured and unmeasured components. Tickets 07–10 under `issues/` remain open.
- `multiquery/RESULTS.md` records duplicate/order-sensitive probes and verified match differences. Historical WAM preserves duplicate stored atoms in tested cases, while current MORK-backed WAM and VM deduplicate; VM's bare CLI displays one answer. Ordering is not established as a guarantee. The timed multiquery run overlapped other heavy work and is exploratory.
- Phase collector host validation run `phase-instrumentation/results/phase-collector-validation-host-20261213T211901Z-pid1529187/` (pinned `eec065f`, not parent git HEAD) is audited/integrated in `RESULTS.md` §9: collector/parity sanity passes, but overhead outliers + VM 87–91% unmeasured residual mean no decision-grade component comparison.
- Previous primary VM/WAM matrix and Callgrind evidence live under `../wam-core/benchmark-63/`; the majority of timing samples exceeded the original load threshold. Do not claim confirmatory results from them.

## Interrupted work and restart

1. Check `baseline-run/`: `run.log` ends with the heavy-lock wait message; no completed result was confirmed at pause. Inspect process state and artifacts before restarting; avoid duplicates. Review `run.py` for the previously identified metadata/resource-accounting limitations.
2. Historical compatible Callgrind build log `callgrind-3way/build-compatible-01.log` reports a successful release build. `historical.callgrind` was produced by a failed native-binary SIGILL attempt and must not be treated as valid. Verify the compatible binary, hash and outputs before a fresh profile; save new raw artifacts and annotations. The active delegate received a cancellation request.
3. Inspect `multiquery/run_v2.py`, `run_probes_v2.py`, `README_v2.md`, `RESULTS_v2.md`, and `artifacts-v2/`; an OpenCode worker was interrupted by quota while regenerating results. Verify hashes, timeout/error self-tests and consistency before relying on them. Use strict independent answer oracles and preserve failures.
4. Reconcile `multiquery/RESULTS.md` with the main `RESULTS.md`, review all new measurements, record commands and provenance, and continue the full component coverage and phase-isolated measurements. Avoid treating Callgrind instruction fractions as native wall-time shares.

## Pause check

The known running Callgrind delegate was sent a cancel request. At handoff inspection no matching `herdr-heavy`/benchmark processes or running Podman containers were visible. Verify again on resume. OpenCode free-model delegates encountered quota limits; try an available free model when resuming.
