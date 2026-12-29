# 33: Prolog bridge operations on the WAM backend

**What to build:** The Prolog bridge operations from the VM backend also work on the WAM backend: Predicate, callPredicate, succeedsPredicate, assertzPredicate, retractPredicate, import_prolog_function and add-translator-rule!. They run on the fork, not on SWI-Prolog. They give the same results as on the VM backend with the prolog-bridge feature. Nondeterministic predicates give all their solutions.

**Blocked by:** 31 (Prolog bridge)

**Status:** complete

- [x] Each operation has an integration test on the WAM backend
- [x] The tests use the same MeTTa programs and expected results as the VM backend prolog bridge tests
- [x] assertzPredicate and retractPredicate change what a later callPredicate finds
- [x] import_prolog_function makes a Prolog predicate callable as a MeTTa function
- [x] A predicate with more than one solution gives every solution, in Prolog order
- [x] Ratchet does not go down
- [x] All existing tests pass (unit, integration, VM backend and fork tests)

WAM focused tests cover these operations plus generic `translatePredicate`, dynamic imports, translator rules and consulting `lib_zar.pl`. The `prolog_lib_zar.metta` sample succeeds on both backends. Full Docker suite: 194 passed, 7 ignored, 0 failed; WAM golden remains 94/103, above the 92-case ratchet.
