# Protect query and host state

Type: grilling
Label: wayfinder:grilling
Blocked by: 01, 02

Status: proposed

## Proposed approach

Check the pinned fork against the reference query and error tests. Verify existing callbacks and cursors before proposing new interfaces.

Core owns direct run_module_predicate, atomic add_clauses, compile_query_region, unregister, reclaim and compaction. Use opaque machine-bound handles with generation checks. A live query exclusively borrows the machine. Reject stale or foreign handles and unsupported reentry. Keep live code pinned and compact only at safe points. The application owns cache keys, limits and invalidation on definition or import changes.

On failure undo unpublished code, indexes and loader changes. On every exit restore registers, trail, choice points and temporary storage. Preserve published rules and committed host effects. Copy escaping answers and exceptions before reclaim. Release foreign cursors exactly once.

Test early drop, cut, exhaustion, failed compile midway, nested exception, callback error, mutation, stale cache and repeated eviction. Follow each with a known-good call on the same machine. Stress deep terms and verify code and heap usage plateau after warmup.

## Bridge conversions and ownership

These are application contracts. Keep representations private to each adapter.

**Python** follows src/eval/python.rs and src/wam/python.rs.

- Preserve existing numeric coercion for symbols and strings, including numeric-looking text. Integer inputs outside i64 travel as decimal text. Decimal inputs use Python floats when representable. Ordinary expressions become lists. Keep the empty tuple call form distinct from an empty list argument.
- Convert None to (), booleans before integers to lowercase true/false, integers through i128 exactly, finite floats to MeTTa decimals, nonfinite values to symbols and strings to strings. Lists and tuples become expressions, dictionaries become ordered key/value pairs. Flag larger integer results as a precision risk.
- Keep other objects as opaque runtime-owned references. Preserve identity through nested calls and leading-dot methods. A printed object ID grants no access. Reject invalid handles, unbound inputs and missing receivers. Release unreachable objects without invalidating retained ones. Propagate Python exceptions without repeating effects.

**Prolog** follows src/eval/prolog/{convert,ops,builtins}.rs and src/wam/prelude.pl.

- Preserve symbol versus string, big integers, empty and nested lists, repeated variable identity and fresh variables per invocation. Respect quote stripping, Predicate wrappers, operators and the distinction between goal compounds and list data. SWI decimal arguments use floating point. Keep foreign records bound to their owning engine.
- callPredicate yields True per solution, with no result on failure. succeedsPredicate returns one True or False. Preserve ordered bindings and aliases for translatePredicate. Imported functions use a trailing output argument. Keep unknown unimported heads as data where the language requires it.
- assertzPredicate appends and retractPredicate removes one matching clause. Preserve committed changes across backtracking. Close cursors and foreign frames on every exit. Keep exceptions distinct from logical failure.

## Checks carried forward

- A failed callback binding must leave aliases and earlier bindings intact. Check fresh variables, unsupported terms, and recovery after an exception or panic.
- Test the existing cursor on retry, early exit, error and drop. Each resource must close exactly once. Run another query on the same machine.
- During nested imports, verify that active alternatives survive a successful load and a failed load. Check directory restoration, exceptions and committed changes. Record any failing case before proposing a new API.
