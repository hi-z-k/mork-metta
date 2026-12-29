# 39: Split feat/wam-core into four stacked PRs

**What to build:** Divide the **WAM backend** (`feat/wam-core`, about 3,600 lines without `Cargo.lock`) into three feature PRs and one test PR. Each PR must build and pass its own tests. Base of PR 1 is `test/golden-harness`.

**Changes needed:**
- Optional PR 0 `chore/fmt-eval`: the `cargo fmt` changes in `src/eval/`, `src/func.rs`, `src/parser.rs` and old tests (commit 57c4e14). Or drop them.
- PR 1 `feat/wam-1-core` (about 1,050 lines): the **Fork** dependency in `Cargo.toml`, the `--wam` flag in `main.rs`, `src/wam/mod.rs` skeleton (load, eval, show, `run_source`), and in `lower.rs` the Lowerer core (pattern, body, rule, fact) with the basic forms: if, math, arith, cmp, and/or/not, let, let*, case, chain, is-var. Tests: `wam_smoke.rs`, `wam_install.rs`.
- PR 2 `feat/wam-2-control` (about 650 lines): superpose, hyperpose, collapse, once, cut, foldall, progn, lambda, quote, clp, `=`; in `prelude.pl` the runtime evaluator (`eval_p`, `apply_p`), repr, parse, map_atom, type signatures, hyperpose budgets. Needs only PR 1.
- PR 3 `feat/wam-3-spaces` (about 550 lines): match, new-space, bind, add-atom, remove-atom, translatePredicate; in `prelude.pl` the native space store, dynamic rules, sort, multiset and stream set operations. Needs only PR 1.
- PR 4 `test/wam-golden` (about 600 lines, base: PR 3 merged): `tests/wam_metta.rs`, `golden_harness.rs` edits, `STATUS-wam.md`, `passing-wam.txt`, `baseline-wam.txt`, edits to older tests, `docs/hyperon-eval-order.md`.
- Method: `lower.rs` is one file. For each PR, take the full file from `feat/wam-core` and delete the sections of later PRs. Check each PR with `herdr-heavy cargo test --release --features wam`.
- Do not push or merge without user approval. Line counts are estimates.

**Blocked by:** 38, 44 (MORK on the WAM backend), and 45 to 50 (the other failing goldens), so each PR holds final code. Start after the user says go.

**Status:** local stack complete; publishing pending (2026-12-08; original status: ready-for-human)

## Local stack and publishing status (2026-12-08)

Four local branches exist on the `origin/unstable` (`dc2dd99`) ancestry: `stack/wam-01-golden` -> `stack/wam-02-mork-core` -> `stack/wam-03-bridges-imports` -> `stack/wam-04-golden-evidence`. The tip `cc8207d` has the exact parity checkpoint tree `2381b92`. Layer checks: the golden-foundation parser test passed; the WAM/MORK layer passed 35 focused WAM tests; the bridge/import and evidence layer passed 194 tests (7 ignored) with all 103 WAM golden classifications matching the checkpoint; the layer-one VM golden harness passed 75 against a 73-pass ratchet. Per-layer heavy builds remain pending for some layers, and the original four-PR layout below is superseded by this stack.

**Publishing is pending:** no branches have been pushed and no PRs opened. The checkboxes below are not all satisfied.

Evidence: [Refresh the WAM PR split](../../wam-timeout-fixes/issues/08-refresh-wam-pr-stack.md), its `pr-checkpoint/` and `layer-verify/` artifacts, and [LEGACY-TICKETS.md](../../../plans/wam-timeout-fixes/LEGACY-TICKETS.md).

- [ ] Four branches exist and each one builds
- [ ] Each PR passes its own tests
- [ ] The union of the four PRs equals `feat/wam-core` (empty `git diff`, ignoring the dropped fmt noise)
- [ ] Glossary and code agree on whether `src/wam` uses a Prolog prelude (see GLOSSARY.md, "WAM backend")
