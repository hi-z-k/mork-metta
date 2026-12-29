# 43: Rule atoms in MORK, and compiled

**What to build:** Every rule is a **Rule atom** in the MORK space and also a **Function predicate**. This holds for rules from the program text and for rules that `add-atom` or `remove-atom` change at run time. One write path updates both copies. `match &self (= ...)` sees the rules. The compiled side decides result order.

**Problems to handle (from the design talk):**
- Removing one rule means rebuilding the whole **Function predicate** of that function, because **Install** only appends code.
- MORK keeps one copy of a repeated atom; the VM backend does the same.
- The two copies must never differ.

**Blocked by:** 42

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] A test compares the Rule atoms in the space with the installed Function predicates after load, after add-atom and after remove-atom
- [ ] `match &self (= (f $x) $b)` returns the rules, in the same set as the VM backend
- [ ] Rule order in results is unchanged
- [ ] No golden file regresses

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

Rule atoms plus compiled predicates are part of the integration, but cross-copy consistency after load/add-atom/remove-atom was not re-verified, and matespace results still diverge.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-golden-parity/02](../../wam-golden-parity/issues/02-matespace.md).
