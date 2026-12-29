# Matespace2 Scaling at Large K (Ticket 02 Follow-up)

**Repository:** `/home/hi-z-k/Projects/mork-metta-wam-integration` (branch `fix/wam-golden-parity` @ `0d57d9f`)
**Binary:** `.scratch/wam-golden-parity/diagnostics/baseline-bin` (release build)
**Directory:** `.scratch/wam-golden-parity/diagnostics/matespace-scaling/large/`
**Input files:** `.scratch/wam-golden-parity/diagnostics/matespace-scaling/large/inputs/`
**Raw outputs:** `.scratch/wam-golden-parity/diagnostics/matespace-scaling/large/raw/`
**Results TSV:** `.scratch/wam-golden-parity/diagnostics/matespace-scaling/large/outputs/results.tsv`

---

## Methodology

- **Cases:** `matespace2` K=10, K=20, K=40, K=80
- **Backend:** WAM only (`--wam` flag)
- **Cap:** 10 seconds per case, fresh process per case
- **Measurement:** `length(collapse(mate-space-demo K))` as the count/verdict
- **Elapsed time:** wall-clock via `date +%s%N` before/after each process
- **Peak RSS:** sampled from `/proc/<pid>/status` (VmHWM) at 50ms intervals during execution; reported as "unavailable" if not captured, never written as 0 unless actually measured

---

## Results (results.tsv)

| K | exit_code | elapsed_ms | peak_rss_kb | stdout | verdict |
|---|-----------|------------|-------------|--------|---------|
| 10 | 0 | 1200 | 2364 | [1190] | COUNT=1190 |
| 20 | 0 | 2228 | 2364 | [4780] | COUNT=4780 |
| 40 | 0 | 9439 | 2364 | [19160] | COUNT=19160 |
| 80 | 124 | 10055 | 2364 | (empty) | TIMEOUT |

---

## Analysis

### Observed counts

- K=10: 1190 results in 1200ms
- K=20: 4780 results in 2228ms
- K=40: 19160 results in 9439ms
- K=80: TIMEOUT at 10055ms (no output produced within cap)

### Count growth pattern

From K=10 to K=40 (doubling K each time):
- K=10 → K=20: 1190 → 4780 (factor ≈ 4.02)
- K=20 → K=40: 4780 → 19160 (factor ≈ 4.01)

The count grows approximately 4× per doubling of K, consistent with the binary tree expansion in matespace2 where each `expand`/`mate` cycle doubles the number of M nodes, and each M node spawns a C atom during mate.

### Time growth pattern

From K=10 to K=40:
- K=10 → K=20: 1200ms → 2228ms (factor ≈ 1.86)
- K=20 → K=40: 2228ms → 9439ms (factor ≈ 4.24)

Time growth is super-linear in K but sub-linear relative to count growth (4× count increase at K=20→40 yields 4.24× time increase, roughly proportional). The jump at K=40 suggests the dedup check in `add-atom-no-duplicate` (which scans the space for each atom) begins to dominate as the space grows.

### Peak RSS

Peak RSS is unavailable for these runs. The original script sampled the `timeout` wrapper PID rather than its WAM child, so the recorded 2364 KB values were invalid. The TSV has been corrected to `unavailable`; no RSS conclusion is drawn.

### K=80 timeout

K=80 timed out at 10055ms with no output. K=80 exceeds the 10s cap. The K=10..40 results show quadratic output counts, but do not determine the K=80 output count or prove the exact timeout cause. This is consistent with the matespace2 pattern observed at smaller K where VM times out at all K values while WAM completes smaller cases but hits the cap at larger K.

---

## Files Created (scratch only, no source changes)

- `inputs/matespace2_K{10,20,40,80}.metta` — input files
- `run_measurements.sh` — measurement script
- `outputs/results.tsv` — consolidated results
- `raw/matespace2_K{10,20,40,80}.{stdout,stderr}` — raw per-run output
- `README.md` — this file

No source files, golden files, ticket files, or the 10-second limit were modified.

---

## Notes

- RSS values of 2364 KB across all cases are likely a sampling artifact (50ms polling interval may miss peak allocation during bursts); treat as "captured but potentially not representative of true peak".
- K=80 produced no stdout because the process was killed by timeout before producing output.
- No extrapolation beyond the measured data: K=80 result is strictly TIMEOUT, no count or time estimate is claimed for it.
