# 40: MORK hooks: add-atom and match on ground atoms

**What to build:** On the WAM backend, `add-atom` writes a ground atom into a **MORK space**, and `match` reads it back. This uses new **MORK hooks** in the **Fork**. The host passes the space to the machine. This is the tracer bullet: one atom goes in and comes out through MORK, end to end. The old native store is still there for everything else.

**Blocked by:** None (38 is now a golden decision, not code, so it does not block MORK)

**Status:** superseded (2026-12-08); original note: ready-for-agent with route C (fork stays independent of MORK).

- [ ] A MeTTa example adds a ground atom to a space and `match` returns it, with the atom stored in a MORK space
- [ ] The Fork has no dependency on MORK
- [ ] No golden file regresses from the current baseline

## Progress 2026-11-27
- Part 1 DONE (commit on feat/wam-core, patch 0007): fork has `SpaceHooks` trait + `$sp_hadd/2`, `$sp_hmatch/3`, set by `Machine::set_space_hooks`. Text-based; 2 fork tests pass.
- Part 2 TODO (lead design): host `src/wam/hooks.rs` implements `SpaceHooks` over a `MorkSpace`. Plan: change `add` to take `&Term` (pub(crate) `Term::from_heapcell` exists) so the host needs no Prolog text parser; `matches` returns Prolog list text; prelude parses with `read_from_chars`. Host converts Term->Expr with existing `back()` in src/wam/mod.rs, Expr->`mork Atom`. Then `space_put_`/`space_match_` for `&self`-independent test spaces go through hooks.
- Open: T52 docker run (helper, spec T52b) result not yet read.

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

MORK space hooks are integrated (`src/wam/mork_space.rs` at `0d57d9f`), but the matespace family still FAILs or times out, so the tracer-bullet scope is historical rather than complete. The pre-MORK research in [40-facts.md](40-facts.md) is historical too.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-golden-parity/02](../../wam-golden-parity/issues/02-matespace.md) for space correctness and [wam-timeout-fixes/03](../../wam-timeout-fixes/issues/03-matespace.md) for performance.
