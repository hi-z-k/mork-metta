# Restore Python and torch support on WAM

Status: complete
Blocked by: None

Refresh old tickets 32, 45 and 52. Inspect `src/eval/python.rs`, `src/wam/lower.rs`, `src/wam/prelude.pl`, feature flags and `examples/python.metta` / `examples/torch.metta`. Specify host callbacks, ownership and error behavior for `py-call`; compare VM behavior. Respect existing untracked `docker/` and `scripts/golden-docker.sh` in the main worktree. Determine installed Python/torch and feature availability without installing packages or modifying the system.

Acceptance: standard-library Python example passes with the feature enabled, torch example passes when its dependency is available, unavailable dependencies have explicit evidence and do not masquerade as passing; feature-off behavior and WAM-Core independence remain correct. Dependency changes and installs require the applicable approval policy.

## Initial inspection

See [Python bridge review](../python-review.md). The WAM has no `py-call` or `py-eval` lowering and WAM-Core currently exposes space callbacks, not a general host-call API. The VM uses PyO3 and retains Python objects as grounded values; a WAM implementation must preserve object identity, mutation, conversion and exceptions. The review proposes possible host seams; their suitability has not been verified. Do not overload a space callback as a general-purpose foreign-call API without a design review.

The machine has `/opt/miniconda3/bin/python` 3.13.15 and an importable CPU torch installation; the default `/usr/bin/python3` is 3.14.8 and lacks torch. The existing `wam` feature does not enable `python-bridge`. A leading `.tolist` call also needs verification against the VM implementation.

## Implementation and verification

WAM-Core now provides generic host-call hooks. The integration pins published revision `5a87a5c5525f77fe66385784bf067b2b6b417369` and implements Python calls with opaque host handles. In the Podman parity image (Python 3.13.18, CPU torch 2.15.0, NumPy 2.5.5, SWI-Prolog 9.0.4), the focused `python_method_parity` test passed 5/5, and the feature-off test `wam_py_disabled_returns_feature_error` passed 1/1. With `wam,python-bridge,prolog-bridge`, both `examples/python.metta` and `examples/torch.metta` returned `[true]` on VM and WAM. The WAM golden suite recorded 94/103 pass, 1 fail (`matespace_small`), 8 timeouts and 0 crashes; this improves on the prior 92/103 baseline with 3 failures and the same 8 timeouts. The harness passed its unchanged baseline threshold of 92. Full command output: `../diagnostics/python-verification.log`; per-case output: `../diagnostics/python/out/repo/tests/golden/STATUS-wam.md`.

WAM-Core's iterative deep-result drop fix is published at `82d2901fbfd72a4cdb905237edfa822bfff82127`; the integration pin now uses it. The post-fix Docker golden still passes both `python` and `torch` with `PYTHONPATH=/opt/venv/lib/python3.13/site-packages`.
