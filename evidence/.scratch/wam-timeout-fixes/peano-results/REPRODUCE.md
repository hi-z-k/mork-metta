# Peano heap writer prototype reproduction

The scratch integration copy uses the working tree from `fix/wam-golden-parity`. Both executables use the same copied sources. The baseline resolves WAM-Core at `82d2901fbfd72a4cdb905237edfa822bfff82127`. The prototype changes only that dependency to the adjacent `../peano-core` archive of the same revision with `prototype.patch` applied. The baseline manifest is saved as `baseline.Cargo.toml`.

Build both in `localhost/mork-parity:local`. Mount the ticket directory at `/trial`, Cargo's registry and git caches read-only at `/root/.cargo/{registry,git}`, and the existing `mork-golden-target` volume at `/work-target`. Use working directory `/trial/peano-integration` and set `CARGO_TARGET_DIR=/work-target`, `RUSTC_BOOTSTRAP=1`, and `RUSTFLAGS=-C target-cpu=native`.

- Baseline command: `cargo build --release --locked --offline --features wam`. Copy `/work-target/release/mork-metta` to `/trial/peano-results/baseline`.
- Prototype command: `cargo build --release --offline --features wam`. The path dependency requires resolving the scratch lockfile once. Copy the result to `/trial/peano-results/prototype`.
- In the same container, run `sh /trial/peano-results/measure.sh`. This alternates executable runs, measures wall time around each process, and checks successful stdout. K=100 and K=150 inputs change the iteration argument and expected count. K=300 uses the original example. Each run has a 10-second cap. Peak RSS is unavailable for this run.
- The script then runs the copied Core space hook tests and integration tests using the exact prototype dependency via `cargo test --release --locked --offline --features wam --test peano_core_space_hooks --test wam_metta`.
