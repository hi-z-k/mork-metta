# WAM review stack

Base `iCog-Labs-Dev/mork-metta:WAM-core` at `dc2dd99`. The verified app
tree at `af7dabf` is the target for layer 6. Use published, immutable WAM-Core
dependency pins in each layer. Preserve the active branch and any worktree
changes from old branches.

1. Add the MORK-backed WAM backend from the earlier backend checkpoint.
2. Add Prolog predicate calls, registration, translation and MeTTa imports.
3. Add Python host callbacks, conversion, file imports and bridge tests.
4. Add direct WAM query execution and recovery, with query performance probes.
5. Add lazy startup, the direct MORK insertion and batched match paths,
   portable startup code and the final published Core pin.
6. Add the shared golden fixtures and harness, VM and WAM result ratchets,
   and complete-answer CLI option.

Acceptance. Each layer is a direct child of the preceding layer and builds
without a vendor override. Verify focused tests at each layer. The final
tree equals `af7dabf`. Use the full-gain cold and reused-machine reports for
claims about earlier WAM and archived VM. Attribute startup compilation
separately.

## Implementation-only review stack

- Keep the feature-gated WAM library, MORK hooks, and the files Cargo needs to resolve WAM-Core.
- Use the existing MeTTa parser and MORK space. Keep the term conversion because WAM-Core takes a different rule representation from the VM.
- Keep the upstream CLI, VM, Prolog bridge, docs, and tests as they are. Run the saved WAM tests outside the submitted diff.
- Publish the six revised branch heads in order. Update the open backend PR and keep the next five reviews on the fork.
