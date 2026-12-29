# Support VM-style MeTTa library imports on WAM

Status: complete
Blocked by: None

The WAM CLI currently lowers `(import! &self (library lib_zar))` as data and never loads `lib/lib_zar.metta`. This blocks the Prolog bridge example even though its Prolog wrappers can run once loaded. In the parity image, `examples/prolog_lib_zar.metta` returns `true, true` on VM and `[false]` on WAM; the WAM also prints the import expressions as data. Implement the MeTTa-library import subset needed for `library NAME` and direct `.metta` paths. Imported definitions must be available before caller definitions are compiled, repeated/cyclic imports must not recurse forever, and the import expression must evaluate to `True`.

Acceptance: `examples/prolog_lib_zar.metta` produces VM-equivalent output on WAM after the Prolog bridge work; a focused test covers direct path import, a library import, and a repeated import. Resolve paths relative to the process working directory with the VM's `lib/` convention. Keep Python/Prolog file-import behavior and unrelated VM import modes out of this change.

## Result (2026-12-04)

Implemented literal `(import! &self (library NAME))` and direct `.metta` path imports in WAM loading. Imported definitions are preloaded before caller definitions; canonical paths prevent repeated/cyclic loads; supported import expressions return `True`. Focused coverage verifies library and direct string/symbol paths, duplicates, nested/cyclic imports, unsupported forms and missing paths.

The Prolog example now also succeeds end to end on WAM. Its shared `lib_zar.pl` helper catches Scryer's unsupported `current_prolog_flag(argv, ...)` and uses `os:argv/1`; WAM loads `library(os)` for that compatibility path. VM output remains `true`, `true`; WAM output is `[True]`, `[True, True]`, `[true]` (the import result, two imported predicate results, and the successful count test). Focused test passed 1/1 and final Docker suite passed 194 tests, 7 ignored, 0 failed. Golden status remains 94/103 pass, 1 fail, 8 timeouts, 0 crashes.
