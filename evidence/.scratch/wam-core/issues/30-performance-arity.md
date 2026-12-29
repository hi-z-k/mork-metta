# 30: Performance and maximum arity

**What to build:** Large programs finish inside the timeout: &self facts are indexed, and clauses wider than the fork arity limit compile.

**Blocked by:** 26 (add-atom and remove-atom on facts), 29 (Folds and nondeterminism)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: matespace, matespace2, matespace_small, matespacefast, peano, permutations, holbenchmark, scale
- [ ] No golden file takes more than 20 s in the release build
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

None of the eight named cases is green at the checkpoint: matespace_small FAIL; matespace, matespace2, matespacefast, peano, permutations, holbenchmark and scale TIMEOUT. Indexing/arity scope is folded into the integration, but performance is not verified.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: Performance remains open in [wam-timeout-fixes](../../wam-timeout-fixes/issues/01-peano.md) tickets 01, 02, 03, 04, 05, 06 and 07.
