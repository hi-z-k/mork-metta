# T2: Golden outputs from Hyperon + parser round-trip test

Repo: /home/hi-z-k/Projects/mork-metta, branch `feat/wam-core`. Do not touch `src/`.
Hyperon: `.venv-hyperon/bin/metta-py <file>` (Hyperon 0.2.10). It prints one line per `!` query: a result list like `[3]` or `[a, b]`.

## Background
141 of the 144 `examples/*.metta` files use `!(test A B)`. Hyperon has no `test`, so it prints `[(test ...)]` unevaluated.
The oracle is what Hyperon returns for `A`.

## Step 1: `scripts/gen-golden.py` (Python 3, stdlib only)
For each `examples/<name>.metta`, in sorted order:
1. Read the file. Find each top-level `!` form with a paren-depth scanner. Skip `;` comments to end of line, and skip `"..."` strings with `\"` escapes.
2. Rewrite every top-level `!(test A B)` to `!A`. Leave other forms byte-for-byte unchanged. Write the result to a temp file.
3. Run `.venv-hyperon/bin/metta-py <tmp>` with a timeout of 20 s.
4. Write `tests/golden/<name>.expected`:
   - line 1: `# source: hyperon-0.2.10`
   - then one line per `!` query, in order, exactly as Hyperon printed it.
5. If the run times out, crashes (non-zero exit), or the number of output result lines is not equal to the number of `!` forms: do NOT write `.expected`. Append a line to `tests/golden/SKIP.md`: `- <name>: <timeout|error: first 100 chars of stderr|count mismatch N vs M>`.
6. Also, for each `!(test A B)` where Hyperon's line for A is not equal to `[B]` (after whitespace normalisation), append `- <name> #<query index>: hyperon=<line> test-expects=[B]` to `tests/golden/DISAGREE.md`. This is information only, not a failure.
Regenerating overwrites `SKIP.md`, `DISAGREE.md` and the `.expected` files. Add a header line to each md explaining what it is.

Flags: `--only <name>` runs one example. `--jobs N` (default 4) runs in parallel with concurrent.futures.

## Step 2: parser round-trip test `tests/parser_roundtrip.rs`
- For each `examples/*.metta`: `mork_metta::parser::parse_forms(&src)` → print each form back to text → parse again → assert the two form lists are equal.
- First read `src/parser.rs` to find the real API: the parse fn, `TopForm`, `Expr`, and whether a printer exists (`Display` or `to_sexpr_string`). If no printer for `Expr` exists, write a private `fn print_expr(&Expr) -> String` in the test file only. Do not edit `src/`.
- Report failures as one assert per file, with the file name in the message. Collect all of them and fail at the end, not on the first.

## Step 3: run
- `python3 scripts/gen-golden.py --jobs 4` (it may take several minutes).
- `cargo test --test parser_roundtrip 2>&1 | tail -n 30`

## Done when
- `tests/golden/` has `.expected` files plus `SKIP.md` and `DISAGREE.md`.
- The round-trip test compiles. Pass or fail, report the result honestly. Do NOT change the test to make it pass.

## DO NOT
- Do not edit `src/`, `examples/`, `Cargo.toml`, or `PLAN.md`. Do not commit. Do not install packages.

## Report (at most 20 lines)
Number of .expected files, SKIP count by reason, DISAGREE count, round-trip pass/fail with the failing file names, and any doubt about the Hyperon output format.
