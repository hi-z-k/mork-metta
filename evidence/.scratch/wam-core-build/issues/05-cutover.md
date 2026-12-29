# Switch mork-metta to WAM-Core

Status: complete (local integration and PR stack)
Blocked by: None

Pin the validated library commit. Make the WAM-Core implementation the default branch and retire the patch-based setup. Preserve the patch branches.

The local cutover landed in integration commit `0d57d9f` and PR stack layer `stack/wam-02-mork-core`. The local stack includes the validated library pin and removes the vendored patch-based setup. Publication and the default-branch change remain pending.
