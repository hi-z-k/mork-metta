# 62: Optional `plugins` and `profile` feature compatibility on WAM

Status: needs-triage
Type: task
Blocked by: None

## Problem

Two optional Cargo features in the parity integration (`cc8207d`) are broken or absent on the WAM path (and `wam` enables neither):

- **`plugins` feature compilation fails (`--features plugins` and `--features wam,plugins`):**
  - `cargo check --offline --locked --features plugins` on `cc8207d` fails with 4 compiler errors:
    1. `error[E0432]` at `src/eval/io.rs:22`: `unresolved import crate::plugin::Plugin` (`eval_import_rs` at `src/eval/io.rs:111-113` calls `Plugin::new(&plugin_path)` / `plugin.register(funcs)`, whereas `src/plugin.rs` defines no `Plugin` struct and instead exposes `pub fn import_rs(...)` at `src/plugin.rs:279`).
    2. `error[E0599]` at `src/plugin.rs:209`: `LOADED_LIBS.write()` on `LazyLock<Mutex<Vec<libloading::Library>>>` (`Mutex` provides `.lock()`, not `.write()`).
    3. `error[E0277]` at `src/plugin.rs:231, 236`: `std::sync::Arc::from([])` fails `Arc<ExprData>: From<[_; 0]>`.
  - Furthermore, `eval_import_rs` (`src/eval/io.rs:84-121`) is not wired into VM dispatch/builtins, and WAM has no `"import-rs!"` entry in `BUILTINS` (`src/wam/lower.rs:68-254`), so `(import-rs! foo)` on WAM falls through as inert data `[(import-rs! foo)]` instead of returning `"import-rs!: plugins feature not enabled..."`. (`src/func.rs:601` classifies `"import-rs!"` as `Effect::SpaceMutate`.)
- **`profile` feature produces no WAM output (`--features wam,profile`):**
  - Inspected `src/main.rs:20-38`: the `--wam` branch prints `mork_metta::wam::run_source(&src)` lines and executes `return;` at line 31, **bypassing** `mork_metta::profile::print_profile_summary();` at `src/main.rs:59`.
  - Additionally, `src/wam/` contains **no `ProfileGuard` instrumentation** (only `src/eval/machine/vm/run.rs` and `src/eval/shared/fresh.rs:240` record `ProfileGuard` spans), so even if `print_profile_summary()` were invoked after `--wam`, no WAM profile data is collected.

## Evidence provenance

- Historical inventory note: `.scratch/wam-core/vm-feature-inventory.md` sections 1 (feature gates), 2.2 (VM builtins with no WAM lowering), 6 (effect classification), and 9 (feature-off behavior; note section 9's `[false]` example was from `python`/`torch`, whereas `import-rs!` has no WAM lowering and falls through as inert data).
- Parity checkpoint `cc8207d` / WAM-Core `82d2901`:
  - `Cargo.toml:8-14, 20-23`, `src/lib.rs:8-10`, `src/plugin.rs:208-236, 279`, `src/eval/io.rs:21-22, 83-121`, `src/func.rs:601`.
  - `src/main.rs:20-38, 59`, `src/profile.rs:1-183`, `src/eval/machine/vm/run.rs` (`ProfileGuard`), `src/eval/shared/fresh.rs:240`.
  - Verified directly via `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo check --offline --locked --features plugins` on `cc8207d` (failed with 4 errors above).

## Decision needed

For each of `plugins`/`import-rs!` and `profile`, decide:
1. **`plugins` / `import-rs!`:** fix the broken `plugins` feature on VM and support/reject on WAM, or keep `plugins` unsupported and return a consistent feature-disabled/unsupported error on both VM and WAM. Plugin loading is a security and ABI surface, so it needs sign-off before any WAM implementation.
2. **`profile`:** instrument WAM lowering/queries and call `print_profile_summary()` in the `--wam` branch of `src/main.rs`, or explicitly document that `profile` measures VM execution only (`--wam` emits no profile summary).

## Acceptance checks

- [ ] Record the decision for `plugins` and `profile`, including exact expected behavior with each feature on and off on both VM and WAM.
- [ ] Document WAM behavior for `import-rs!` and profile output in `--features wam`, `wam,plugins`, and `wam,profile`.
- [ ] If `plugins` is retained/supported: fix the `src/eval/io.rs` / `src/plugin.rs` compile errors first; if rejected on WAM, lower `"import-rs!"` (or reject explicitly) with the VM feature-off error shape so it cannot silently become inert data.
- [ ] If `profile` is supported on WAM: wire `print_profile_summary()` in `src/main.rs` `--wam` path and add WAM `ProfileGuard` spans + focused check; otherwise document the VM-only scope.
- [ ] Feature matrix (`default`, `wam`, `wam,profile`, and `wam,plugins` if fixed/retained) builds cleanly and the 94/103 WAM golden result is unchanged.
