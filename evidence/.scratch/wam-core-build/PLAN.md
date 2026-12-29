# WAM-Core integration

1. Build the WAM-Core crate from the upstream snapshot and verify that an independent host can create a machine and run a query.
2. Expose host operations over typed terms. Keep the MORK adapter in mork-metta. Confirm that a two-fact lookup returns the VM's bindings in the same order.
3. Compare removal, dynamic rules, mutation during enumeration, empty results, errors, once, and cut against the VM.
4. Meet the 92/103 WAM golden baseline and preserve its per-file ratchet. Measure VM and WAM-Core startup, elapsed time, and peak RSS with one release binary.
5. Pin the verified library revision and retire patch setup on the cutover branch when the checks pass. Preserve both patch backups and the previous integration tip.

See [the implementation specification](../wam-core-extension/spec.md) and [tickets](issues).
