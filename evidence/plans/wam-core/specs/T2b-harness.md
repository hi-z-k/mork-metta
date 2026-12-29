# T2b: Backend-agnostic golden harness (test PR)

Repo: /home/hi-z-k/Projects/mork-metta. Depends on T2 (`tests/golden/*.expected` exist).
Build: `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --test golden_harness`.
This file must compile and run WITHOUT any cargo feature. It must not reference the WAM code.

## File: `tests/golden_harness.rs`
- Backend = env `MORK_BACKEND`, default `vm`. Extra binary args: `vm` → none, `wam` → `["--wam"]`. Any other value → panic with a clear message.
- For each `tests/golden/*.expected` (sorted by name): run `env!("CARGO_BIN_EXE_mork-metta") <extra args> examples/<name>.metta` as a child process with piped stdout/stderr.
  Timeout = env `MORK_GOLDEN_TIMEOUT_S`, default 10. Poll `try_wait` every 50 ms; kill the child on timeout.
  Run up to 4 children at once (std threads plus a channel; no new dependencies).
- Expected = file lines that do not start with `#`. Actual = stdout lines that start with `[` (the backend may print other lines; ignore them).
- Line equality: strip the outer `[`/`]`. Split on `,` only at paren depth 0 and outside `"..."` (honour `\"`). Trim each item, sort, compare the vectors. Different line counts = FAIL.
- Result for each file: `PASS`, `FAIL` (with the first differing expected/actual pair, each cut to 200 chars), `TIMEOUT`, or `CRASH` (non-zero exit, with the first 200 chars of stderr).
- Write `tests/golden/STATUS-<backend>.md`: header with backend name and totals, then one line per file.
- Ratchet: read the integer in `tests/golden/baseline-<backend>.txt` (missing file = 0). `assert!(pass >= baseline, ...)`, and name the files that regressed if a previous STATUS file exists. Print the totals with `eprintln!`.
- Create `tests/golden/baseline-vm.txt` containing the current vm pass count, after a run.

## File: `tests/golden/README.md` (at most 25 lines)
What the golden files are (`!(test A B)` → the verdict `[true]`, PeTTa/mork test semantics; bare `!expr` → Hyperon 0.2.10 output; DISAGREE.md = Hyperon's A vs the test's B, information only), how to regenerate (`scripts/gen-golden.py`, with `.venv-hyperon` made by `uv venv --python 3.12 .venv-hyperon && uv pip install --python .venv-hyperon hyperon`),
how to run each backend, and what the SKIP/DISAGREE/STATUS/baseline files mean.

## DO NOT
Do not edit `src/`, `examples/`, `Cargo.toml`, or the `.expected` files. Do not commit.

## Report (at most 15 lines)
STATUS, files, vm totals (PASS/FAIL/TIMEOUT/CRASH), and the 3 most common FAIL kinds.
