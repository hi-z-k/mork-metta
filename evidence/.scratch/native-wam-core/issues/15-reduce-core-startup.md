# Reduce rule compilation at startup
Type: task
Status: complete
Blocked by: 06, 07

Measure an empty CLI, a CLI that evaluates arithmetic, Core machine creation, and app prelude installation independently. Use reports in `run/cold-base` and `run/warm-base`. The baseline creates the whole machine before running even a small query.

Review `src/machine/config.rs` and `src/machine/compile.rs` in WAM-Core. Prove any preparation at build time preserves module scope, callbacks, arithmetic, loading and errors. Never share pointers owned by another machine. If changing the boot representation requires assembly or relocation of instructions, specify how table and arena entries are reconstructed and test that two machines can mutate state independently.

A fast empty file skips initialization. Track it separately from a first real query so the startup gain remains visible.

## Build-time compilation candidate

Start with Core's `builtins.pl`. The earlier boot file populates operator and
meta-predicate declarations. The later `loader.pl` imports three libraries and
is followed by the rebind of `call/1` through `call/65`. Keep those boot steps
in their current order for the first prototype.

Derive the artifact from the existing bootstrap compiler. Store atom names,
numeric values, predicate and module references, and code offsets. At machine
creation resolve atoms through the canonical table, allocate fresh mutable code
slots while preserving aliases and undefined references, recreate arena-backed
literals, rebase code and skeleton locations, and install module metadata.
Compute listing paths at runtime as the source loader does. Exercise machines
with different allocation prefixes and reload a module in only one to check
that offsets and mutations are local.

## Implemented first step

Local Core commit `94366a7f` bypasses Unicode segmentation for an in-memory
cursor at proven ASCII boundaries. See the [review](../REVIEW.md) and
[paired timings](../run/startup-15/comparison.md). The app tested the
candidate through a local override before the final release.

## Completed release

WAM-Core `1100c062` installs precompiled `builtins.pl` during machine creation.
App `af7dabf` pins the published Core revision. Artifact generation and loading,
machine isolation, and the incompatible-schema source fallback passed their
focused tests. The locked app build and all-feature suite passed. All 11 cold
workloads matched the archived VM's output. Cold arithmetic still takes
longer than the archived VM.

[Verification and timings](../REVIEW.md)
