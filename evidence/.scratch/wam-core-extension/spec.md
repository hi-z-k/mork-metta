# WAM-Core specification

## Goal

Use WAM-Core as a library in mork-metta. The WAM-Core library owns WAM execution. The mork-metta WAM backend supplies MeTTa behavior and connects the machine to MORK.

## Public API

The host creates a machine, registers the operations that MeTTa needs, and supplies a store when it creates the machine. The host starts a query, gets answers in turn, and can stop the query. These are stable public operations. Keep heap and instruction internals private.

The store contract covers add, remove, and match. The first implementation uses MORK. The contract permits other stores. Start with the current WAM heap encoding.

## Match behavior

Use the VM as the reference. Collect MORK matches at the start of a lookup and yield the collected answers in the same order as the VM. A change to the space can affect the next lookup. Check VM behavior for empty results, errors, once, cut, and rules added or removed during execution.

## Implementation order

1. Start the library on the clean upstream snapshot on the `wam-core` branch. Verify that it builds and runs without mork-metta.
2. Add the machine and query interfaces. Connect MeTTa and the MORK space from mork-metta. Add two facts and check that a variable match gives the same bindings and order on both backends.
3. Add parity checks for removal, rules, early stop, and errors. Keep the patched backend available during integration.
4. Run the existing golden harness. Verify that WAM-Core meets the current pass baseline. Compare WAM-Core and the VM on the same machine and inputs in release builds. Record output agreement, elapsed time, peak memory, and startup separately.
5. Pin mork-metta to the validated WAM-Core commit. Make the WAM-Core implementation the default branch and retire the patch-based build. Keep the patch branches as backups.

Use the measurements to decide whether to add streaming matches or change the heap encoding.

## Working branches

Start the library work on `wam-core` in the Fork. Use `integration/wam-core-library` in mork-metta for the host changes. The integration branch starts at the current `feat/wam-core` commit. Keep that commit as the reference for the patched backend during migration.
