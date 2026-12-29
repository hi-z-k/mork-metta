# 19: Types: typed evaluation and dispatch

**What to build:** An argument whose declared type is Atom or Expression is not evaluated before the call. Functions can dispatch on the type of an argument. Comparing type symbols (Atom, Number) works.

**Blocked by:** 18 (Types: declarations and get-type)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass: specialize, specializefunctiontypes, matchtypes, myinterpreter
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

All four named goldens pass: specialize, specializefunctiontypes, matchtypes, myinterpreter.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: none.
