# Check VM feature equivalence

Type: grilling
Label: wayfinder:grilling
Blocked by: 02, 03, 04

Status: claimed

## Proposed approach

Build a matrix from src/main.rs, src/eval, src/builtins, src/compile and the feature flags. Each row records operation, fixture, independent expectation, VM result, reference WAM result, fork result, configuration and disposition. Cover static and dynamic rules, control, imports, numbers, spaces, errors, plugins and supported bridge combinations. Mark unavailable configurations unverified.

Compare typed values, variable aliasing, multiplicity, observable order, exit status, errors and final space contents. Normalize only documented display differences. Preserve raw outputs. Test partial consumption and the next query after failure. Golden totals alone cannot close a row.

Reduce mixed_control_5000 to the first divergent expression and compare intermediate bindings, effects and formatting. Add a minimal regression plus the original workload. If the VM disagrees with intended semantics, record a decision before changing the oracle. Exclude unresolved cases from speed claims and keep them visible in release review.

## Known bridge differences

- The VM supports Python file loading in src/eval/python.rs. The WAM gained runtime file imports in 70e6398 and path resolution changes in 463ed0e. Verify both on the current pin. Include examples/python_import.metta in the intended feature scope. Preserve relative module resolution and distinguish a missing module from a disabled bridge.
- Native WAM predicate support exists independently of the VM’s prolog-bridge flag. Separate native predicate support from SWI file consultation, library loading and foreign records. Use examples/prolog_lib_zar.metta and examples/translatepredicate.metta as concrete use cases.
- VM succeedsPredicate collects solutions while the prelude uses once. Later effects and exceptions can differ. Limit early termination to equivalent cases. For translatePredicate compare visible bindings and returned values separately because the VM helper and prelude use different success values internally.
