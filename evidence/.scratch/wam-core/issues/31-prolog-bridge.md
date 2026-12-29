# 31: Prolog bridge

**What to build:** MeTTa programs can call Prolog directly on the WAM: is, progn and translatePredicate work without the prolog-bridge feature.

**Blocked by:** 20 (Higher-order calls and lambdas)

**Status:** complete

- [x] Golden files pass: translatepredicate, parse, smartdispatch, logicprog
- [x] Ratchet does not go down
- [x] All existing tests pass (unit, integration, VM backend and fork tests)

The four named WAM golden cases pass. Final full Docker suite: 194 passed, 7 ignored, 0 failed; golden status remains 94/103, above the 92-case ratchet.
