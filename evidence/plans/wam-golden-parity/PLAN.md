# WAM golden parity after WAM-Core cutover

Worktree: `/home/hi-z-k/Projects/mork-metta-wam-integration`, branch `fix/wam-golden-parity`, starting at `0d57d9f79fa3a27649780e55afa2f803d5b52891`. WAM-Core is pinned to `36974932a0918a55357917d7b70326918d509667`.

The last release golden run has 92 passes, 3 failures (`matespace_small`, `python`, `torch`), 8 timeouts (`holbenchmark`, `hyperpose_primes`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `scale`), and no crashes. The existing test-verdict policy and 10-second limit remain in force. Do not change expectations or ratchets to create passes. The previous acceptance of the `matespace_small` difference is historical; investigate it in this new effort before changing evaluation semantics.

First refresh isolated, bounded VM/WAM measurements and exact outputs against the pinned revision. Group work by verified root cause; preserve solution order, snapshot semantics, early termination and parity tests. Use existing tickets 32, 45–49, 51 and 52 as history; new scope is indexed in `.scratch/wam-golden-parity/issues/`. No dependency installation or WAM-Core publication is authorized by this plan alone.

Acceptance: all 11 cases pass on WAM within the existing limit, or each remaining limitation has measured evidence and an explicit user decision; all 92 ratchet cases and existing tests pass; no unresolved user decision is silently converted to a skip. Compare VM behavior where supported. Record exact commands, results, versions and changes in REVIEW.md.
