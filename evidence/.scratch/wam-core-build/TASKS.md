# Standalone library

- Update the package name in Cargo.toml and Cargo.lock. Update Rust crate imports and CI package lookups.
- Document the embedding API in src/lib.rs.
- Verify it through tests/embedding.rs, using MachineBuilder::new, MachineBuilder::with_streams, OutputStreamConfig::callback, and Machine::run_query.

# MORK integration

- [T02a](T02a-worker.md) applies the compatibility patch set, then verifies the existing hook tests.
- [T02b](T02b-worker.md) applies the typed hook API and tests defined by [the exact diff](T02b-typed-hooks.patch).
- [T02c](T02c-worker.md) connects the MORK adapter and verifies the ordered comparison with the VM. [Exact diff](T02c-mork-adapter.patch).

# Behavior and release checks

- [T03 tests](T03-worker.md) apply the exact parity fixture in [T03-parity.patch](T03-parity.patch).
- [T03 fix](T03-fix-worker.md) uses [T03-snapshot-error.patch](T03-snapshot-error.patch) to collect conjunctions before evaluating templates and match VM space errors.
- T04 runs the existing WAM golden harness and the release benchmark with [T04-check.sh](T04-check.sh). The WAM gate is 92 passes and every ratchet case must still pass.
