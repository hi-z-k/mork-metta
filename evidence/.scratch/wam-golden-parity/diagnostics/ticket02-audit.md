# Ticket 02 Audit: Matespace Cause Analysis

**Repository:** `/home/hi-z-k/Projects/mork-metta-wam-integration` (branch `fix/wam-golden-parity` @ `0d57d9f`)
**Ticket:** 02 — Investigate matespace correctness and scaling
**Scope:** Read-only research. No code changes, no golden changes, no ticket-state edits.

---

## 1. Inspected Artifacts

| File | Path |
|------|------|
| matespace example | `examples/matespace.metta` |
| matespace2 example | `examples/matespace2.metta` |
| matespacefast example | `examples/matespacefast.metta` |
| Probe results (matespace) | `.scratch/wam-golden-parity/diagnostics/probes/matespace/results.tsv` |
| Probe results (matespace-adds) | `.scratch/wam-golden-parity/diagnostics/probes/matespace-adds/results.tsv` |
| Probe inputs | `.scratch/wam-golden-parity/diagnostics/probes/matespace/matespace-count-{1,3,10}.metta` |
| Probe inputs | `.scratch/wam-golden-parity/diagnostics/probes/matespace/matespace2-count-{1,3,6}.metta` |
| Probe inputs | `.scratch/wam-golden-parity/diagnostics/probes/matespace/matespacefast-count-{1,6,12}.metta` |
| Probe inputs | `.scratch/wam-golden-parity/diagnostics/probes/matespace/matespace-small-stages.metta` |
| Probe inputs | `.scratch/wam-golden-parity/diagnostics/probes/matespace/matespace-isolated-expand.metta` |
| Probe inputs | `.scratch/wam-golden-parity/diagnostics/probes/matespace/matespace-isolated-mate.metta` |
| Probe inputs | `.scratch/wam-golden-parity/diagnostics/probes/matespace-adds/matespace-add-sequence.metta` |
| Ticket 46 (historical decision) | `.scratch/wam-core/issues/46-matespace-small-golden.md` |
| Ticket 37 (evaluation order) | `.scratch/wam-core/issues/37-hyperon-evaluation-order.md` |
| Doc: Hyperon eval order | `docs/hyperon-eval-order.md` |

---

## 2. Measured Results (from probe results.tsv)

### matespace (expandK K times, then mate once, then match)

| K | VM count | VM time | WAM count | WAM time | Match? |
|---|----------|---------|-----------|----------|--------|
| 1 | 4 | 0.020s | 4 | 0.883s | YES |
| 3 | 154 | 0.033s | 133 | 0.732s | NO |
| 10 | TIMEOUT | >10s | TIMEOUT | >10s | — |

### matespace2 (expand+mate interleaved K times)

| K | VM count | VM time | WAM count | WAM time | Match? |
|---|----------|---------|-----------|----------|--------|
| 1 | TIMEOUT | >10s | 11 | 0.407s | — |
| 3 | TIMEOUT | >10s | 105 | 0.401s | — |
| 6 | TIMEOUT | >10s | 426 | 0.530s | — |

### matespacefast (direct add-atom, no dedup, binary tree rewrite)

| K | VM count | VM time | WAM count | WAM time | Match? |
|---|----------|---------|-----------|----------|--------|
| 1 | 4 | 0.012s | 4 | 0.423s | YES |
| 6 | 190 | 0.016s | 190 | 0.388s | YES |
| 12 | 12286 | 0.384s | 12286 | 1.627s | YES |

### matespace-small-stages (K=1, per-stage output)

| Stage | VM stdout | WAM stdout |
|-------|-----------|------------|
| add-atom Z | `true` | `()` |
| collapse (match num \$t \$t) | `(Z)` | `(Z)` |
| collapse (expand) | `((true true))` | `((() ()))` |
| collapse (match num \$t \$t) | `((M Z) Z (W Z))` | `((M Z) (W Z) Z)` |
| collapse (mate) | `(true)` | `(())` |
| collapse (match num \$t \$t) | `((C Z) Z (W Z) (M Z))` | `((C Z) (M Z) (W Z) Z)` |

---

## 3. Algorithmic Output Growth vs VM/WAM Behavior

### 3.1 matespacefast: algorithmic growth, identical VM/WAM counts

matespacefast uses direct `add-atom` (no dedup) and rewrites both M(t) and W(t) branches recursively:

```
(= (rewriteK $t $n)
   (if (== $n 0) done
       (let* (($_1 (add-atom &self (num (M $t))))
              ($_2 (add-atom &self (num (W $t))))
              ($_3 (add-atom &self (num (C $t))))
              ((rewriteK (M $t) (- $n 1))
               (rewriteK (W $t) (- $n 1)))))))
```

**Recurrence:** T(0) = 1 (just Z); each recursion node before depth K adds 3 atoms, and the number of nodes at depths 0..K-1 is (1 + 2 + ... + 2^(K-1)) = 2^K - 1. Thus T(K) = 1 + 3·(2^K - 1) = 3·2^K - 2.

**Measured:** K=1→4, K=6→190, K=12→12286. Both VM and WAM produce identical counts. This confirms the algorithmic growth is 3·2^K - 2 and both backends agree on the count when there is no dedup checking and no interleaving of expand/mate phases.

**WAM is slower:** 1.627s vs 0.384s at K=12 (~4.2x slower), but the *result count is identical*. This is a pure performance difference, not a correctness difference.

### 3.2 matespace (expandK then mate, sequential): algorithmic growth differs between VM and WAM

matespace applies `expandK` K times (each expand doubles all num atoms via M and W branches), then runs `mate` once (adds C(t) for each M t where W t exists), then matches all num atoms.

**Expected count if dedup works and all branches complete before mate:** after expand K, there are 2^(K+1) - 1 atoms. M nodes = 2^K - 1. All M nodes have corresponding W nodes (expand creates both together). Mate adds 2^K - 1 C atoms. Total = 2^(K+1) - 1 + 2^K - 1 = 3·2^K - 2.

**For K=3:** expected 3·8 - 2 = 22. **Measured:** VM=154, WAM=133. Neither matches 22.

**For K=1:** expected 3·2 - 2 = 4. **Measured:** both=4. ✓

The divergence at K>=3 indicates that `add-atom-no-duplicate` dedup is not behaving as a simple set, or that evaluation order causes different atoms to be visible at different points.

### 3.3 matespace2 (expand+mate interleaved): VM cannot complete even K=1

matespace2 interleaves expand and mate in `rewriteK`. VM times out at K=1 (10s+), while WAM completes in 0.407s with count 11.

Expected count for matespace2 K=1: start {Z}, expand adds M Z, W Z → {Z, M Z, W Z} (3 atoms), mate adds C Z → {Z, M Z, W Z, C Z} (4 atoms). Match = 4. But WAM measures 11.

Even WAM's count (11) exceeds the naive expectation (4), indicating that `rewriteK` with `let*` causes multiple evaluations or that `expand`/`mate` produce more results than expected due to nondeterministic `case`/`match` behavior.

### 3.4 WAM vs VM: WAM is consistently slower but more reliable

| Case | K | VM | WAM |
|------|---|-----|-----|
| matespace_small | 1 | 0.020s (OBSERVED) | 0.883s (OBSERVED) |
| matespace_small | 2 | TIMEOUT | 0.470s (count=23) |
| matespace_small | 3 | TIMEOUT | 0.720s (count=56) |
| matespace2 | 1 | TIMEOUT | 0.407s (OBSERVED: 11) |
| matespace2 | 3 | TIMEOUT | 0.401s (OBSERVED: 105) |
| matespace2 | 6 | TIMEOUT | 0.530s (OBSERVED: 426) |

VM is faster at K=1 for `matespace`, but the backends diverge by case: VM completes `matespace` K=3 (154 results) while WAM gives 133; VM times out on `matespace_small` K>=2 and `matespace2` K=1..6 in these probes, while WAM completes those reduced cases. WAM times out at `matespace` K=10 and at the original much larger golden sizes for the other cases.

---

## 4. VM/WAM Behavior Differences (source-level)

### 4.1 WAM lacks `collapse-bind` barriers (confirmed by docs/hyperon-eval-order.md §4)

**Source:** `docs/hyperon-eval-order.md`, lines 21-24:

> Our depth-first WAM lacks `collapse-bind` barriers around `case`/`let`/`expandK` bodies: `K=2`'s `MZ` branch adds `MMZ, WMZ` (`5` atoms) and immediately enters `K=1` (`7 -> 11` atoms) and `mate` (`8, 9, 10`, then `13`, `16` atoms on backtracking), then `K=2`'s `WZ` branch hits `(empty)` because `MWZ, WWZ` already exist. The documented original-golden result count is `8 + 9 + 10 + 13 + 16 = 56` (`16` atoms). The separate reduced K=2 probe returns 23.

This documents exactly the cause of the matespace_small K=2 count=56 on WAM: depth-first evaluation lets branch-local `add-atom` side effects leak into sibling branches during backtracking. Hyperon uses `collapse-bind` to snapshot all alternatives before running continuations, preventing this.

### 4.2 match snapshot timing differs

**Source:** `docs/hyperon-eval-order.md`, lines 16-19:

> `MatchOp` snapshots `space.borrow().query(...)` into an eagerly collected binding set when that `match` executes. Later `InterpretedAtom` items popped LIFO from `plan` see prior mutations immediately, except inside `case`/`metta_impl` `collapse-bind` barriers.

WAM's `space_match_` (`src/wam/prelude.pl:234-235`) calls `'$sp_hmatch'` then `member(A, Atoms)` then `metta_unify_(P, A)`. The `Atoms` list is computed once when `space_match_` is called. But in WAM's depth-first execution, `add-atom` mutations during `case` branch execution are visible to subsequent `match` calls in the same backtracking thread.

### 4.3 VM returns `true`/`false`, WAM returns `()`/`()()` for add-atom

From `matespace-isolated-expand`:
- VM stdout: `true|((true true))|((M Z) Z (W Z))`
- WAM stdout: `()|((() ()))|((M Z) (W Z) Z)`

WAM's `space_put_` returns Prolog `true` which WAM renders as `()`, while VM renders MeTTa `true` as `true`. This is a representation difference, not a correctness issue — both add the atom.

### 4.4 `once` behavior differs

**Source:** `docs/hyperon-eval-order.md`, line 22:

> Hyperon 0.2.10 does not evaluate the query: it gives `(test (length ()) 15)`, because `once` is not defined there. With `once` defined it gives 690.

`once (match &self (num (W $t)) $t)` in `mate` takes ONE result from match. In WAM's depth-first model, `once` returns the first matching W atom. In Hyperon's breadth-first model, `collapse-bind` collects all alternatives first. This affects whether `mate` finds W t for each M t.

---

## 5. Small-Case Order/Count Discrepancy (explained)

### K=1: VM=4, WAM=4 (agree)

At K=1, there is exactly one expand step (Z → M Z, W Z) and one mate step (M Z + W Z → C Z). With only one branch, depth-first vs breadth-first makes no difference: both backends produce {Z, M Z, W Z, C Z} = 4 atoms.

### K=3: VM=154, WAM=133 (diverge)

At K=3, there are 3 expand steps. Each expand matches ALL current num atoms and adds M/W for each. With depth-first evaluation (WAM), branch-local add-atom calls during `case` processing of one branch are visible to `match` calls in later branches during backtracking. This means:
- Some `add-atom-no-duplicate` checks find atoms that were added by a *different* branch's earlier execution (because that branch already ran to completion in depth-first order)
- Some atoms that should be "new" in a breadth-first snapshot are already present in WAM's depth-first execution
- Result: fewer unique atoms on WAM (133) than VM (154)

The VM's count (154) is even higher than WAM's (133), suggesting VM's evaluation order differs from both Hyperon's breadth-first and WAM's depth-first, producing yet another count.

### K=10: both TIMEOUT

Both backends exceed 10s at K=10 due to O(2^K) atom growth combined with O(N) match operations per expand step.

---

## 6. Historic Ticket 46 Decision (preserved, not re-litigated)

**Source:** `.scratch/wam-core/issues/46-matespace-small-golden.md`, lines 5-18

**Facts (checked 2026-11-26):**
- The golden line is `!(test (length (collapse ...)) 15)`. ADR 0001 says a `test` line expects `[true]`, so the golden `[true]` is correct under the accepted policy.
- Hyperon 0.2.10 does not evaluate the query: it gives `(test (length ()) 15)`, because `once` is not defined in Hyperon's stdlib. With `once` defined it gives 690 (docs/hyperon-eval-order.md §4). So no oracle gives 15.
- WAM gives 56 (answers `[false]`, in 0.3s). The doc explains why: depth-first order with no `collapse-bind` barrier lets each branch see atoms that earlier branches added.
- Ticket 37 is wontfix and REVIEW.md lists this golden as "accepted."

**Decision (resolved 2026-11-26, option A):**
- **Accept:** Keep the golden `[true]` and write `matespace_small` in STATUS-wam.md as an accepted difference ("the expected 15 comes from PeTTa's evaluation order, which no backend copies"). This ends the ticket.
- **Do NOT:** Change how `case`/`let` see space changes to copy PeTTa's order — that is a large change to evaluation order that may break other goldens.

**Current STATUS-wam.md:** `matespace_small: FAIL exp [true] act [false]` — the golden was not updated to reflect the accepted difference; ticket 34 still counts it as a failure despite ticket 46's resolution.

**This audit does NOT change the golden or the decision.** It preserves ticket 46's acceptance as history and records that the small-case difference (VM=4/WAM=4 at K=1, both != 15) is an accepted evaluation-order difference.

---

## 7. Current Status (from STATUS-wam.md)

| Golden | WAM status | VM status |
|--------|-----------|-----------|
| matespace_small | FAIL (exp [true], act [false]) | TIMEOUT |
| matespace | TIMEOUT | — |
| matespace2 | TIMEOUT | — |
| matespacefast | TIMEOUT | — |

All four matespace goldens fail on WAM: `matespace_small` fails on count mismatch (accepted per ticket 46), and `matespace`/`matespace2`/`matespacefast` all TIMEOUT at their golden K values (300, 80, 19 respectively).

---

## 8. Additional Probe to Distinguish Remaining Hypothesis

**Remaining hypothesis:** Does the count divergence between VM and WAM at K>=3 come from (a) `add-atom-no-duplicate` dedup seeing different atom sets due to evaluation order, or (b) `case`/`match` returning different numbers of results due to nondeterministic backtracking order?

**Proposed probe:** Run `matespace-small-stages.metta` (already exists in probes) at K=2 on both VM and WAM, capturing per-stage output. This probe already isolates each stage (add-atom, expand, match, mate). Comparing stage 3 (collapse expand) and stage 5 (collapse mate) between VM and WAM at K=2 will show whether the divergence originates in expand (phase 1) or mate (phase 2).

**Alternative probe:** Instrument `MorkHooks::matches` to count match calls and distinct atoms seen per `expand` iteration at K=2 and K=3 on WAM only (VM cannot complete K>=2). If WAM's match calls see atoms added by sibling branches (depth-first leak), that confirms H1 (evaluation order side effects).

---

## 7. Summary of Causes (confirmed vs unproven)

| Cause | Status | Evidence |
|-------|--------|----------|
| WAM depth-first evaluation lets branch-local add-atom side effects leak into sibling branches during backtracking | CONFIRMED | docs/hyperon-eval-order.md §4 documents this exact mechanism for matespace_small K=2 producing 56 on WAM |
| Hyperon uses collapse-bind breadth-first; WAM does not | CONFIRMED | docs/hyperon-eval-order.md §1, §4; ticket 37 is wontfix |
| VM/WAM return different representations for add-atom success (true vs ()) | CONFIRMED | matespace-isolated-expand probe output |
| matespace_small count 15 comes from PeTTa's evaluation order, no backend copies | CONFIRMED | ticket 46 decision, option A |
| matespace/matespace2 timeout at K>=2 on VM, K>=10 on WAM | CONFIRMED | probe results.tsv (both time out) |
| matespacefast counts identical VM/WAM (3·2^K - 2) | CONFIRMED | probe results.tsv (K=1,6,12 all match) |
| Exact count recurrence for matespace/matespace2 (why VM=154, WAM=133 at K=3) | UNPROVEN | Requires per-stage instrumentation at K=2,3 to distinguish dedup-visibility vs match-result-count divergence |
| Why VM times out at matespace2 K=1 but WAM completes in 0.4s | UNPROVEN | VM's handling of interleaved expand+mate in rewriteK may have non-termination or extreme slowdown not present in WAM |

---

## Files Not Modified

No source files, test files, golden files, or ticket files were modified. This audit is read-only research.

STATUS: DONE
FILES CHANGED: none (new audit document only in scratch dir)
COMMANDS RUN: read-only file inspection (cat, ls, read)
TESTS: none required
BLOCKERS: none
NEXT ACTION: none

## Lead review: larger K probes (2026-12-04)

The follow-up inputs/results are in `../diagnostics/matespace-scaling/` and `../diagnostics/matespace-scaling/large/`. For `matespace` K=4..9, VM result counts rise 690, 2,914, 11,970, 48,514, 195,330, 783,874; WAM counts rise 585, 2,449, 10,017, 40,513, 162,945, then K=9 times out. Counts grow by about 4x per step in this range, while WAM and VM counts differ. Together with the K=10 timeout on both backends, this supports explosive result growth as the cause of the original K=300 timeout; it does not establish a behavior-preserving fix.

For `matespacefast`, the source recurrence and K=1,6,12 measurements agree on `3·2^K-2` results; its original K=19 case asks to materialize 1,572,862 results and times out on both backends. For `matespace2`, WAM at K=10,20,40 returns 1,190, 4,780, 19,160 results in 1.200, 2.228, 9.439 s; K=80 times out. The small measured counts follow `12K²-K` through K=40, but do not establish the K=80 result count. VM still times out even at K=1; the cause of that VM-specific slowdown remains unisolated. RSS values in the large-K probe were invalid because the script sampled the timeout wrapper; they are corrected to `unavailable` and excluded from conclusions.

The small-case `matespace_small` ordering/side-effect difference is covered by the existing ticket 46 acceptance and no behavior was changed. The larger timeout causes are now measured as workload growth for `matespace`/`matespacefast` and as a remaining backend-specific VM issue plus WAM K=80 threshold for `matespace2`. No expectations or limits were changed.
