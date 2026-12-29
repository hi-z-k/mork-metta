# 36: `hyperpose` runs branches fairly, so `once` ends at the first answer

**What to build:** `(once (hyperpose (a b c)))` returns the first branch that finishes, even when an earlier branch is very expensive. Today the branches run one after the other, so the first expensive branch never ends.

**Changes needed:**
- Give each branch its own step budget and rotate between branches (iterative deepening on inferences), or run each branch on its own engine thread in the fork.
- Fix `integer out of range` for literals above 2^60 (for example `535372570000000063`) in the term conversion.

**Blocked by:** None (can start immediately)

**Status:** done (correct output; slow, see STATUS-wam)

- [ ] hyperpose_primes passes
- [ ] `collapse (hyperpose ..)` still returns every result
