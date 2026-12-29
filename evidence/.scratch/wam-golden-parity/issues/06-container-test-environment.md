# Provide a container for WAM parity tests

Status: complete
Blocked by: None

Build a reproducible container for the VM and WAM parity work with Rust, Python 3.13, CPU torch, NumPy and SWI-Prolog. Use it for the Python regression tests, the Python and torch examples, and Prolog bridge tests. Record the image, commands and results. Dependency installation inside the container is authorized.

Acceptance: the image builds, Python imports torch and NumPy, SWI-Prolog starts, and a feature-enabled Rust test runs inside the container. Preserve the existing user-owned Docker files and use a separate container definition.

## Results

Built `localhost/mork-parity:local` from [Containerfile](../container/Containerfile). The image contains Python 3.13.18, CPU torch 2.15.0, NumPy 2.5.5, SWI-Prolog 9.0.4 and Rust 1.98.0. Build output is in [build.log](../container/build.log).

The feature-enabled Python regression test built and ran in the container. Its first run failed all five tests because the test inputs lacked the `!` query marker. A correction and container rerun were sent to the helper. See [python-tests.log](../container/python-tests.log) for the first run.

The corrected Python regression tests passed in `localhost/mork-parity:local`: 5 passed, 0 failed, using `cargo test --release --locked --offline --features wam,python-bridge --test python_method_parity`. Python, NumPy, torch and SWI-Prolog were verified in the image. The same image and offline Cargo caches also built the integration against the published WAM-Core pin and ran the WAM golden harness from a disposable writable copy; see `plans/wam-golden-parity/REVIEW.md` for the 94/103 results.
