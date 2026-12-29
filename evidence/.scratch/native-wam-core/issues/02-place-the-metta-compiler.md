# Place the MeTTa compiler

Type: grilling
Label: wayfinder:grilling
Blocked by: 01

Status: proposed

## Proposed approach

mork-metta owns syntax, variable scope, rule priority, overrides, evaluation, imports, decimal equality, quoting and error policy. Keep these in src/wam/lower.rs and prelude.pl. Classify every prelude dependency as generic WAM operation, application clause or registered host predicate. Keep the existing term installer as a compatibility adapter during migration.

Target a typed clause batch with predicate key, head arguments, ordered goals, clause-local variable IDs, literals and compound terms. Validate arity, unsupported forms and variable references before publication. Reuse the loader and indexer. Do not freeze bytecode or expose registers. Start with the existing Term representation where lossless. Add a separate representation only for a demonstrated gap.

Install rules once per definition change. Execute calls, recursion, alternatives and backtracking in WAM. No text round trip, VM fallback or host evaluator per goal. Compare generated clauses against reference answers for recursion, repeated variables, anonymous variables, overrides and dynamic updates. Measure compilation separately from repeated calls.
