# Check whether Core can drop the built-in space store

Type: task
Status: claimed
Blocked by: 01, 03, 07

The old host hooks are gone on the integration branch. A separate store still keeps copied terms in each machine. Removing it requires checking callers first.

1. Find every `$sp_*` call in libraries, generated programs, tests and external examples. Check dynamic names and public Rust imports too. Map each use to a supported callback or document the compatibility issue.
2. In Core trace `SpaceStore` and `SpaceDir` in `src/machine/metta_space.rs`, `metta_spaces` in `machine_indices.rs` and `src/macros.rs`, and the module in `src/machine/mod.rs`. Trace `sp_nb` and its siblings through `system_calls.rs`, `dispatch.rs`, `src/instructions.rs` and `build/instructions_template.rs`.
3. Migrate live callers first. Remove unused operations and their generated definitions together. Keep `Machine::add_clauses` and generic callbacks. Check public paths before renaming anything in `metta_install.rs`.

Pass when ordinary machines allocate no space store, no removed instruction is emitted, and the store-free, vector and MORK cases in 01 pass. Compare memory and executable size before and after. Keep any unresolved public dependency visible in 05.
