# 42: MORK for remove-atom, new-space and state; delete the native store

**What to build:** Every space operation on the WAM backend goes through the **MORK space**: `remove-atom`, `new-space`, `get-atoms`, `bind!` and state. Then the old native store (the `$sp_*` builtins in the **Fork** and their prelude code) is removed. After this, MORK is the only store.

**Blocked by:** 41

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] All space operations use MORK hooks
- [ ] No `$sp_*` builtin or prelude helper remains
- [ ] No golden file regresses

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

MORK is the store in the parity integration. The native-store deletion and the "no `$sp_*` helper remains" acceptance were not independently re-checked here, so the ticket is not marked complete.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-golden-parity/02](../../wam-golden-parity/issues/02-matespace.md).
