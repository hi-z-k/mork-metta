# 29: Folds and nondeterminism

**What to build:** foldall, forall, map-atom, maplist and hyperpose work, and nested superpose/collapse give the oracle results in the oracle order.

**Blocked by:** 20 (Higher-order calls and lambdas), 25 (&self facts and match)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: foldall, forall, foldallmatch, supercollapse, tests, superpose_primes, hyperpose_primes
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

Six of the seven named goldens pass: foldall, forall, foldallmatch, supercollapse, tests, superpose_primes. `hyperpose_primes` is the exception and still TIMEOUT, so folds and ordering are not fully green.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: Performance remains open in [wam-timeout-fixes/06-hyperpose.md](../../wam-timeout-fixes/issues/06-hyperpose.md); measurement context in [wam-golden-parity/04](../../wam-golden-parity/issues/04-compute-performance.md).
