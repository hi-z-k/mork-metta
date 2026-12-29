# Peano WAM-Core host boundary profile

Core revision: 82d2901fbfd72a4cdb905237edfa822bfff82127, archived into this scratch directory. Timers instrument `src/machine/system_calls.rs` around `space_hook_input`, host `matches`, `space_term_to_ast`, and heap write plus iterative AST drop. Times exclude output unification. Instrumentation adds timing and atomic overhead.

Build: `podman run --rm -v <peano-instrumented-next>:/work -v <core-phase>:/core -v /home/hi-z-k/.cargo/registry:/root/.cargo/registry:ro -v /home/hi-z-k/.cargo/git:/root/.cargo/git:ro -w /work -e CARGO_TARGET_DIR=/work/out/target -e RUSTC_BOOTSTRAP=1 -e RUSTFLAGS="-C target-cpu=native" localhost/mork-parity:local cargo build --release --offline --features wam` (exit 0; build.log). Scratch integration manifest temporarily replaced its WAM-Core git pin with `/core`; it was restored afterward.

Run: `podman run --rm -v <peano-instrumented-next>:/work -w /work -e CORE_PHASE_STATS=1 -e MORK_SPACE_STATS=1 localhost/mork-parity:local sh -c 'for k in 100 150; do for n in 1 2; do start=$(date +%s%N); timeout 20 /work/out/target/release/mork-metta --wam /work/examples/peano_K${k}.metta > /work/out/diagnostics/followup/core_K${k}_${n}.out 2> /work/out/diagnostics/followup/core_K${k}_${n}.err; rc=$?; end=$(date +%s%N); echo "wall_ns=$((end-start)) exit=$rc" >> /work/out/diagnostics/followup/core_K${k}_${n}.err; [ "$rc" = 0 ] || exit "$rc"; done; done'` (exit 0).

| K | run | wall s | input s | host callback s | AST s | heap write/drop s |
|---|---|---:|---:|---:|---:|---:|
|100|1|2.006|0.158|0.402|0.069|0.263|
|100|2|2.126|0.177|0.420|0.070|0.277|
|150|1|5.269|0.510|1.340|0.271|0.967|
|150|2|5.205|0.509|1.316|0.273|0.968|

At K=150 the phases total about 3.08s of 5.24s, leaving about 2.16s outside these phases including unification and Prolog execution. Host callback includes the previously measured storage and conversion phases: do not add these nested figures again. Candidate: directly write host Terms to WAM heap without intermediate AST, preserving variable identity, ordering, errors, and stack safety. The 1.24s measured AST/write/drop combined includes necessary heap writing and does not establish expected speedup; further measurement is needed. Raw run artifacts: `../peano-instrumented-next/out/diagnostics/followup/core_K*.{out,err}`.
