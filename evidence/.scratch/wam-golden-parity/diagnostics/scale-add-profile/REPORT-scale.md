# Scale insertion phase profile

Disposable copy of peano instrumented checkout; separate copied Cargo target. `MORK_SPACE_STATS=1` aggregates `MorkHooks::add` input `Term` to `Atom` conversion and `MorkSpace::add_atom` including space map lookup. Timers add overhead; elapsed includes startup, WAM execution, hook dispatch and instrumentation. Peak RSS was not captured.

Build: `podman run --rm -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/scale-add-profile:/work -v /home/hi-z-k/.cargo/registry:/root/.cargo/registry:ro -v /home/hi-z-k/.cargo/git:/root/.cargo/git:ro -w /work -e CARGO_TARGET_DIR=/work/out/target -e RUSTC_BOOTSTRAP=1 -e RUSTFLAGS='-C target-cpu=native' localhost/mork-parity:local cargo build --release --locked --offline --features wam` (exit 0).

Fixture `scale-load.metta` copied from `diagnostics/probes/compute/scale-100000-load.metta`. Command: `podman run --rm -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/scale-add-profile:/work -w /work -e MORK_SPACE_STATS=1 localhost/mork-parity:local sh -c 'for run in 1 2; do start=$(date +%s%N); timeout 15 ./out/target/release/mork-metta --wam scale-load.metta > scale-run-$run.out 2> scale-run-$run.err; status=$?; end=$(date +%s%N); echo "run=$run status=$status elapsed_ns=$((end-start))"; cat scale-run-$run.err; done'`.

| Run | Exit | Wall | Adds | Conversion | Store |
| --- | --- | --- | --- | --- | --- |
| 1 | 0 | 6.422 s | 100000 | 0.150 s | 0.349 s |
| 2 | 0 | 8.000 s | 100000 | 0.173 s | 0.399 s |

The unmeasured remainder (5.923/7.428 s) includes WAM recursion, heap conversion and host dispatch, startup and instrumentation; it cannot be attributed to a single component. The variation limits comparison with earlier 4.092 s baseline. Next profile WAM-Core host-call and compiled recursive evaluation before selecting a change. Raw per-run outputs are beside this report.
