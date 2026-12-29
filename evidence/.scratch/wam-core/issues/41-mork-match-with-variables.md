# 41: MORK match with variables

**What to build:** `match` through MORK works for atoms and patterns that hold variables, and the results bind the pattern variables on the WAM side. The VM source says MORK match is not yet "variable-aware", so this ticket first proves what works. Then it fixes the gap in the **MORK hook** (or reports the limit with a test).

**Where to look:** the VM note is at `src/eval/forms/query.rs:149` ("made variable-aware (migration phases 3–5)"). The VM's MORK space is in `src/space/core.rs`.

**Blocked by:** 40

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Tests cover a non-ground atom in the space, a non-ground pattern, repeated variables, and nested expressions
- [ ] Each test result equals the result of the VM backend on the same input
- [ ] A limit that cannot be fixed is written down with a failing-then-skipped test, and the user is told

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

MORK match with variables is integrated, but match order, duplicate multiplicity and branch-local effects still differ from VM on matespace cases. Not verified as complete.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-golden-parity/02](../../wam-golden-parity/issues/02-matespace.md); a semantics decision is required before changing ordering.
