# Comparing the WAM backend with the archived VM

Build the application with `--features wam`. Add `wam-markup` only if the program uses the HTML or XML parsers. Use the same Rust compiler, release profile and target flags for each application build.

The WAM CLI prints the first answer per runnable by default, like the VM.
Pass `--wam --all-answers` to print every answer. The golden suite uses this
mode for the WAM. The performance harness uses the ordinary CLI.

## Cold processes

Save the executable from the unchanged WAM revision before building the candidate. Use the archived VM executable as the reference. Run on a quiet host. The harness records the selected CPU, binary and input hashes, load averages, complete outputs, exit status, wall time, CPU time and peak resident memory.

```sh
herdr-heavy python3 scripts/wam_compare.py \
  --vm /path/to/archived-vm \
  --base /path/to/baseline-wam \
  --candidate /path/to/candidate-wam \
  --out /path/to/new-output
```

Use a new output directory for every run. Keep the provenance and raw output with the report. The table includes only matching, successful runs in speed comparisons. The search and broad-match cases compare unordered results with duplicates retained. Other cases compare output order. Recheck cases affected by high host load across a new full run.

## Reused machines

Build a probe against each release library. Set `--cfg wam` for the WAM builds and omit it for the archived VM. Point the compiler at the dependency directory from each build.

```sh
rustc --edition=2024 -C opt-level=3 -C target-cpu=native --cfg wam \
  -L dependency=/path/to/target/release/deps \
  --extern mork_metta=/path/to/target/release/libmork_metta.rlib \
  scripts/wam_warm.rs -o /path/to/warm-candidate

herdr-heavy python3 scripts/wam_phases.py \
  --vm /path/to/warm-vm \
  --base /path/to/warm-base \
  --candidate /path/to/warm-candidate \
  --out /path/to/new-phase-output
```

Each process creates a machine and loads the definitions once. It then times the first read-only query and repeated calls on the same machine. Each call includes answer formatting. Compare the answers first. Ratios above one indicate that the numerator took longer. The initialization and load columns distinguish start-up cost from query execution. These probes exercise different components through the app APIs, so their times include host work as well as Core execution.

## Core footprint

In WAM-Core, count unique packages from `cargo tree --locked -e normal,build` with no default features and with `--features all-simple-cross,tls,http`. Compare stripped executables from equivalent builds and record peak memory separately. Use the same consumer and compiler options throughout.

Check HTML and XML separately with `cargo test --locked --test markup_features --features html` and the corresponding `xml` command. Check embedding and callback cleanup with `cargo test --locked --test embedding`.
