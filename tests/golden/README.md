# Golden tests

`*.expected` files hold the expected stdout result lines for `examples/<name>.metta`.
- `!(test A B)` lines expect the verdict `[true]` (PeTTa/mork test semantics).
- Bare `!expr` lines hold Hyperon 0.2.10 output.
- `DISAGREE.md`: Hyperon's A vs the test's B. Information only.
- `SKIP` files list examples left out of the golden set.

Regenerate: `scripts/gen-golden.py`, using a venv made with
`uv venv --python 3.12 .venv-hyperon && uv pip install --python .venv-hyperon hyperon`.

Run (one heavy job at a time):
- vm: `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --test golden_harness`
- wam: same with `MORK_BACKEND=wam` (needs the wam build).
Env: `MORK_GOLDEN_TIMEOUT_S` (default 10).

Output files:
- `STATUS-<backend>.md`: totals and one line per example (PASS/FAIL/TIMEOUT/CRASH).
- `baseline-<backend>.txt`: minimum pass count. The test fails if the pass count drops below it.
