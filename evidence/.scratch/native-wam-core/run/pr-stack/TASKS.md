# Stack implementation

- PR 1 uses the Core dependency and WAM backend files from `89ad7f8`.
  Defer the golden harness, fixture changes and parser round-trip test.
- PR 2 uses the bridge manifest and lock from `141bb67`, plus the
  Prolog-only versions of `src/wam/lower.rs`, `mod.rs`, `prelude.pl`
  and `lib/lib_zar.pl`. Verify the `prolog_lib_zar.metta` workload.
- PR 3 brings in Python registration and conversion in `src/wam/python.rs`,
  the VM Python bridge changes in `src/eval/python.rs` and
  `tests/python_method_parity.rs`. Verify with the Python bridge enabled.
- PR 4 uses the optimized query and lowering checkpoint. Use a published
  dependency pin with the same query APIs and check for missing startup
  dependencies. Include the query probes and benchmark drivers.
- PR 5 brings runtime code to `af7dabf` and verifies startup, MORK fact loads,
  oversized facts and the WAM smoke tests. Keep the complete-answer switch
  for PR 6.
- PR 6 adds the golden harness, fixtures and scripts and removes the
  temporary single-answer CLI difference. Check tree equality and run
  the WAM golden ratchet.

## Trim the review stack

- In `Cargo.toml`, retain each layer’s buildable WAM-Core pin and trim unrelated paths. The historical pin requires its default features.
- In `src/lib.rs`, keep the feature-gated `wam` export. Preserve the implementation of `Wam::new`, `Wam::load`, and `Wam::eval` in `src/wam/mod.rs`, along with its term conversion and MORK adapters.
- Restore the existing VM and CLI paths. Keep shared Python and MORK helpers where the WAM implementation uses them. Remove docs, profiling tools, and formatting changes.
- Move added tests, fixtures, and test-specific helpers to the last layer. Keep the production CLI as it is and run WAM fixtures through a test-only process.
- Verify all six layers. Publish one Conventional Commit per layer so a squash merge can use a changelog-ready title.

## Minimize WAM dependencies

- Check whether the first three app slices can use the already-published Core revision from the query slice with `default-features = false`.
- Remove the unused `wam-markup` application feature from the startup slice, the test slice, and the full integration branch.
- Resolve the final lockfile with Cargo. Keep it in the regression-test PR.
- Run the early focused suites and the complete WAM regression suite with the reduced dependency graph before publishing.
