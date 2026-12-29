# 23: Atom and set operations

**What to build:** Structural operations on expressions work: car-atom, cdr-atom, cons-atom, index-atom, size-atom, length, msort, first-from-pair, second-from-pair, xor, and unique, union, intersection, subtraction in both plain and -atom forms.

**Blocked by:** 16 (Prefactor: builtin table and Prolog prelude)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: atomops, multiset_operations, streamops, xor, logicprogset, functionhead2, functionhead3
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All seven named goldens pass: atomops, multiset_operations, streamops, xor, logicprogset, functionhead2, functionhead3.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none.
