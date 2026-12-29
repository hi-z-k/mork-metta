# Peano hook phase follow-up (Ticket 03)

This follow-up profiles the WAM `SpaceHooks::matches` boundary in the disposable instrumented checkout. It separates incoming WAM `Term` to MORK `Pattern` conversion, `MorkSpace::match_atoms`, and result `Atom` to WAM `Term` conversion. Instrumentation is enabled only by `MORK_SPACE_STATS=1` and does not change evaluation order or matching behavior.

## Environment and command

Image: `localhost/mork-parity:local`. The focused release build used:

```sh
podman run --rm \
  -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/peano-instrumented-next:/work \
  -v /home/hi-z-k/.cargo/registry:/root/.cargo/registry:ro \
  -v /home/hi-z-k/.cargo/git:/root/.cargo/git:ro \
  -w /work \
  -e CARGO_TARGET_DIR=/work/out/target \
  -e RUSTC_BOOTSTRAP=1 \
  -e RUSTFLAGS='-C target-cpu=native' \
  -e PYO3_PYTHON=/opt/venv/bin/python \
  -e PYTHONPATH=/opt/venv/lib/python3.13/site-packages \
  localhost/mork-parity:local cargo build --release --locked --offline --features wam
```

The exact measurement command was:

```sh
podman run --rm \
  -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/peano-instrumented-next:/work \
  -w /work -e MORK_SPACE_STATS=1 \
  localhost/mork-parity:local sh /work/run_followup.sh
```

The script runs twice each with `timeout 10 /work/out/target/release/mork-metta --wam /work/examples/peano_K${K}.metta`; elapsed time is measured around each process with `date +%s%N`. Exact per-run stdout and stderr, including `MORK_STATS_TOTAL`, are in `out/diagnostics/followup/` alongside `results.tsv`.

## Results

| K | Run | Exit | Wall (s) | Match calls | Term→Pattern (ms) | MORK match (ms) | Atom→Term (ms) | Hook rows | Core candidates / decoded / returned |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 1 | 0 | 2.0518 | 5,151 | 100.7 | 155.1 | 148.7 | 10,101 | 5,151 / 5,151 / 5,151 |
| 100 | 2 | 0 | 2.2299 | 5,151 | 103.6 | 168.1 | 173.6 | 10,101 | 5,151 / 5,151 / 5,151 |
| 150 | 1 | 0 | 5.4603 | 11,476 | 346.7 | 508.8 | 520.7 | 22,651 | 11,476 / 11,476 / 11,476 |
| 150 | 2 | 0 | 5.5477 | 11,476 | 344.7 | 505.3 | 525.4 | 22,651 | 11,476 / 11,476 / 11,476 |

## Interpretation and limits

At K=150, the three instrumented hook phases sum to about 1.38 s of 5.50 s average wall time. The measured MORK matcher is about 0.51 s; Term→Pattern and Atom→Term conversion are about 0.35 s and 0.52 s. Roughly 4.13 s is outside these measured phases, so this does not locate the dominant remainder. The hook-row counter (22,651) differs from the core candidate/decode/return counters (11,476); keep those metrics distinct rather than interpreting them as equivalent work counts.

The process completed all four runs under the unchanged 10-second cap. Peak RSS was not captured. Remaining work is to profile Prolog enumeration/recursive WAM evaluation around `space_match_each_` and determine the cost outside this host hook; no optimization is justified by this profile alone.
