# 32: Python bridge, skipped when Python is missing

**What to build:** py-call and getattr work in the WAM backend when built with the python-bridge feature. When Python (or a module a golden file needs, such as torch) is not installed, the harness marks that golden file SKIP with a reason, and the ratchet ignores it.

**Blocked by:** 16 (Prefactor: builtin table and Prolog prelude)

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] Golden files pass when Python is installed: python; torch when torch is installed
- [ ] Without Python, both show SKIP with a reason, not FAIL or CRASH
- [ ] The ratchet does not count SKIP as a failure
- [ ] Ratchet does not go down
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/05-python-bridge.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent.

`python` and `torch` PASS at the checkpoint; current scope and evidence are the dedicated Python/torch followups, including the container image.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-golden-parity/05](../../wam-golden-parity/issues/05-python-bridge.md) (complete) and [wam-golden-parity/06](../../wam-golden-parity/issues/06-container-test-environment.md) (complete).
