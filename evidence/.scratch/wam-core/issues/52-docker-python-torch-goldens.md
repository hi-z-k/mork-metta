# 52: run the python and torch goldens inside a container

**What to build:** A `Dockerfile` and one script `scripts/golden-docker.sh` that build and run the WAM/VM goldens with `--features python-bridge` in a container with Python 3.13 and torch. This replaces the host venv/pyo3 work in ticket 45. Replaces nothing else: the normal goldens still run on the host.

**Why this works:** pyo3 0.23.5 builds against Python 3.13 and the image carries torch, so the host Python 3.14 is never used. The host only needs `docker` (installed at /usr/bin/docker; podman is also there).

**Changes needed:**
1. `docker/golden.Dockerfile`: base `rust:1-bookworm`, add `python3.13`-class Python (use `python:3.13-bookworm` base plus rustup, or `rust` image plus `apt install python3 python3-venv` and a venv at `/opt/venv` with `pip install torch --index-url https://download.pytorch.org/whl/cpu`). Set `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"` is NOT safe in an image built on another CPU: set it at `docker run` time, not at build time.
2. Mount the repo and `/home/hi-z-k/Projects/scryer-prolog` (the fork path dependency) read-write; mount a cargo target volume so rebuilds are fast.
3. Script runs `MORK_BACKEND=wam cargo test --release --features "wam python-bridge" --test golden_harness`, with `PYO3_PYTHON=/opt/venv/bin/python`.
4. Depends on ticket 32 (WAM `py-call`) for the WAM result; the VM can be checked first because it already has `src/eval/python.rs`.

**Needs the user's OK before:** pulling the images (about 2 GB with torch CPU) and installing nothing on the host.

**Blocked by:** user OK for the download. Ticket 32 for the WAM part.

**Status:** superseded (2026-12-08); original: ready-for-agent (user approved the image download 2026-11-26).

- [ ] Image builds; `python3 -c "import torch"` works inside
- [ ] VM `python` and `torch` goldens pass in the container
- [ ] WAM ones pass after ticket 32

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/05-python-bridge.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent (user approved the image download 2026-11-26; VM part first).

The container outcome was delivered through the dedicated container and Python/torch followups: both `examples/python.metta` and `examples/torch.metta` pass on VM and WAM in the parity image. The original fork-path build steps are historical.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [wam-golden-parity/06](../../wam-golden-parity/issues/06-container-test-environment.md) and [wam-golden-parity/05](../../wam-golden-parity/issues/05-python-bridge.md).
