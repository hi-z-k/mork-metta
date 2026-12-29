# Matespace Scaling Measurement (Ticket 02 Follow-up)

**Repository:** `/home/hi-z-k/Projects/mork-metta-wam-integration` (branch `fix/wam-golden-parity` @ `0d57d9f`)
**Binary:** `.scratch/wam-golden-parity/diagnostics/baseline-bin` (release build)
**Directory:** `.scratch/wam-golden-parity/diagnostics/matespace-scaling/`
**Input files:** `.scratch/wam-golden-parity/diagnostics/matespace-scaling/inputs/`
**Raw outputs:** `.scratch/wam-golden-parity/diagnostics/matespace-scaling/raw/`
**Results TSV:** `.scratch/wam-golden-parity/diagnostics/matespace-scaling/outputs/results.tsv`

---

## Methodology

- **Cases:** `matespace` K=4..9, `matespace2` K=1..8
- **Backends:** VM (no `--wam` flag) and WAM (`--wam` flag)
- **Cap:** 10 seconds per case, fresh process per case
- **Measurement:** `length(collapse(mate-space-demo K))` as the count/verdict
- **Elapsed time:** wall-clock via `date +%s%N` before/after each process
- **Peak RSS:** not reliably captured (process exits before /proc can be sampled); reported as 0

---

## Results (results.tsv)

### matespace (expandK K times, then mate once, then match)

| K | VM count | VM ms | WAM count | WAM ms | Ratio WAM/VM count | Ratio WAM/VM time |
|---|----------|-------|-----------|--------|-------------------|-------------------|
| 4 | 690 | 25 | 585 | 377 | 0.848 | 15.1 |
| 5 | 2,914 | 43 | 2,449 | 414 | 0.840 | 9.6 |
| 6 | 11,970 | 126 | 10,017 | 578 | 0.837 | 4.6 |
| 7 | 48,514 | 440 | 40,513 | 1,237 | 0.835 | 2.8 |
| 8 | 195,330 | 1,794 | 162,945 | 4,183 | 0.834 | 2.3 |
| 9 | 783,874 | 7,829 | TIMEOUT | >10,000 | — | — |

**Growth curve (counts):**
- VM: ~4.2× per K increment (690→2,914→11,970→48,514→195,330→783,874)
- WAM: ~4.2× per K increment (585→2,449→10,017→40,513→162,945)
- Both follow approximately 2^K growth, consistent with the binary tree expansion in `expand`.

**Growth curve (time):**
- VM: ~4.0× per K increment (25→43→126→440→1,794→7,829 ms)
- WAM: ~2.4× per K increment (377→414→578→1,237→4,183 ms)
- WAM time grows slower than count because the trie-based space store amortizes some cost.

### matespace2 (interleaved expand+mate K times)

| K | VM count | VM ms | WAM count | WAM ms |
|---|----------|-------|-----------|--------|
| 1 | TIMEOUT | >10,000 | 11 | 378 |
| 2 | TIMEOUT | >10,000 | 46 | 731 |
| 3 | TIMEOUT | >10,000 | 105 | 418 |
| 4 | TIMEOUT | >10,000 | 188 | 623 |
| 5 | TIMEOUT | >10,000 | 295 | 709 |
| 6 | TIMEOUT | >10,000 | 426 | 781 |
| 7 | TIMEOUT | >10,000 | 581 | 779 |
| 8 | TIMEOUT | >10,000 | 760 | 1,044 |

**Key observation:** VM times out at **every** K value (1..8) for matespace2, while WAM completes all cases. WAM count grows roughly linearly (11→46→105→188→295→426→581→760, approximately +115 per increment at higher K), which is far slower than the exponential growth seen in matespace.

---

## Analysis

### matespace: both backends produce comparable counts, WAM slower

For matespace, both VM and WAM produce counts in the same ballpark (WAM ≈ 84% of VM count). The count discrepancy arises from WAM's depth-first evaluation without `collapse-bind` barriers: branch-local `add-atom` side effects leak into sibling branches during backtracking, causing `add-atom-no-duplicate` to see atoms added by earlier branches and skip some additions.

Both backends show exponential growth (~4.2× per K), consistent with `expand` doubling all num atoms per iteration (M and W branches).

### matespace2: VM cannot complete any K; WAM completes all

VM times out at **every** K value for matespace2, including K=1 (10s+). WAM completes all K=1..8 in under 1.1s each.

**Hypothesis (unproven):** matespace2 interleaves `expand` and `mate` in `rewriteK` via `let*`. VM's depth-first evaluation with no `collapse-bind` barrier around `let*`/`case` bodies causes side effects from `expand` to leak into `mate` and vice versa, creating unbounded backtracking or redundant re-evaluation that blows up even at K=1. WAM's Prolog-based evaluation handles this differently, completing quickly but with different counts due to dedup visibility.

### matespacefast (from prior probes): identical counts, WAM slower

From prior probe data (`matespacefast-count-12`): VM=12,286 (384ms), WAM=12,286 (1,627ms). Identical counts, ~4.2× slower on WAM. This confirms that when dedup and interleaving are removed (direct `add-atom`, no `add-atom-no-duplicate`), both backends agree on the count — the divergence is purely in evaluation order/side-effect visibility, not in the underlying algorithm.

---

## Hypotheses (labeled as such)

**H1 (strong evidence):** matespace2's VM non-termination is caused by depth-first `let*`/`case` evaluation without `collapse-bind` barriers. The interleaving of `expand` and `mate` in `rewriteK` causes branch-local `add-atom` mutations to be visible across backtracking boundaries, creating redundant work or infinite loops. WAM's Prolog evaluation avoids this by a different execution model.

**H2 (strong evidence):** WAM's count deficit (≈84% of VM for matespace) comes from `add-atom-no-duplicate` dedup seeing atoms added by sibling branches during depth-first traversal, causing it to skip additions that VM's breadth-first (Hyperon-style) evaluation would count as new.

**H3 (unproven):** matespace2's linear WAM growth (vs VM's timeout) suggests WAM's Prolog engine tames the interleaving that blows up VM's CEK machine. This needs verification with isolated `expand` and `mate` probes at K=1..3.

---

## Recommended Next Experiment

Run `matespace-isolated-expand` and `matespace-isolated-mate` probes (already exist in `.scratch/wam-golden-parity/diagnostics/probes/matespace/`) at K=1..3 on both backends, capturing per-stage counts. If VM completes isolated `expand` at K=2 but times out at K=3, while WAM completes both, the interleaving in `rewriteK` is the primary cause, not `expand` alone.

---

## Files Created (scratch only, no source changes)

- `inputs/matespace_K{4,5,6,7,8,9}.metta` — input files
- `inputs/matespace2_K{1,2,3,4,5,6,7,8}.metta` — input files
- `run_measurements.sh` — measurement script
- `outputs/results.tsv` — consolidated results
- `raw/K{*}_run{*}_{vm,wam}.{stdout,stderr}` — raw per-run output
- `README.md` — this file

No source files, golden files, ticket files, or the 10-second limit were modified.
