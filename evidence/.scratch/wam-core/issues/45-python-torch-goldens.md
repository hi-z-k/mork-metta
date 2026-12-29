# 45: python and torch: environment and dependency decisions

**What to build:** The user decisions and the setup that ticket 32 (the Python bridge code) needs. Then `python` and `torch` pass on the WAM backend.

**Facts (checked 2026-11-26), these correct the old text of this ticket:**
- Python **is** installed: `/usr/bin/python3` is 3.14.8. The goldens do not fail because Python is missing.
- The WAM backend has no `py-call` at all (`grep py-call src/wam` finds nothing). It prints `[false]` because `py-call` stays unevaluated. Ticket 32 (the bridge) is still open. That is the real cause.
- The VM has the bridge (`src/eval/python.rs`), but the harness builds without `--features python-bridge`. So the VM crashes with "python-bridge feature not enabled".
- `Cargo.lock` pins `pyo3 0.23.5`. pyo3 0.23 supports CPython up to 3.13, so a build against 3.14 will probably fail. Check this first with `PYO3_PYTHON=/usr/bin/python3 cargo check --features python-bridge`.
- `torch` is not installed. The examples need only `torch.tensor`, `torch.matmul`, `.tolist`, `getattr` and `list`. `python` needs only the standard library.
- Arch blocks system `pip install` (PEP 668). Use a project venv, not the system Python.

**Decisions for the user (recommended first):**
1. pyo3 and Python 3.14: (a) bump `pyo3` to a release with 3.14 support (this is a dependency change), or (b) build with `PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1` (no code change, but not fully supported), or (c) make a Python 3.13 venv with `uv`.
2. torch: install it (CPU wheel, about 200 MB) into a new `.venv-py/`, or accept `torch` as SKIP.
3. Harness: build the golden binary with `--features python-bridge` and point `PYO3_PYTHON` at the venv, or add a feature-gated harness run.

**Changes needed (after the decisions):**
- Do the chosen setup. Write the exact commands and package versions in `tests/golden/STATUS-wam.md`.
- Do ticket 32 (WAM `py-call`), then run both goldens on both backends.

**Blocked by:** None for the decisions. The golden pass needs 32.

**Status:** superseded by 52 if the user accepts the container route (2026-11-26)

- [ ] The user answered decisions 1 to 3
- [ ] `cargo check --features python-bridge` builds
- [ ] `python` passes on WAM, and `torch` passes or is a written SKIP
- [ ] No golden file regresses

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/05-python-bridge.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.
