# Refresh the 11 outstanding golden cases

Status: done
Blocked by: None

Run the release executable built from integration commit `0d57d9f` with the pinned core. For each case listed in the plan, run WAM (`--wam`) and VM individually with a 10-second wall-clock limit; record exit status, elapsed time, maximum RSS, stdout and stderr in `.scratch/wam-golden-parity/baseline.tsv` and per-case artifacts. Compare output against `tests/golden/<case>.expected`, respecting the harness's output normalization. Identify environment prerequisites without installing dependencies. Do not edit source or the existing `STATUS-vm.md`.

Acceptance: all 22 backend/case combinations have reproducible measurements or explicitly explained launch failures; current golden status and historical differences are distinguished from current evidence.

## Results

Serial run completed with `herdr-heavy python3 .scratch/wam-golden-parity/measure_baseline.py`; see [measurements](../baseline.tsv) and per-case stdout/stderr/meta files. The 23-line table check passed. WAM reproduced 3 failures and all 8 timeouts. VM passed `peano` in 8.21 s and `permutations` in 7.21 s; the default VM build crashed on Python/torch because the optional Python feature was disabled. Both backends timed out on the remaining long cases; VM also timed out on `matespace_small`. The WAM `matespace_small` returned `[false]` in 0.37 s. Measurements are single runs at the existing cap, so cases near 10 s need repeated measurements before drawing performance conclusions.
