# WAM backend: map

Goal: a second MeTTa backend on the Scryer WAM. Its golden-harness results match the oracle (Hyperon 0.2.10).
Detailed plan: `PLAN.md`. Specs for agents: `plans/wam-core/specs/`.

## Decisions so far
- Fork `hi-z-k/scryer-prolog`, branch `mork-hooks` (pushed). Hooks are kept small and rebased on upstream.
- Two PRs: `test/golden-harness` (from `unstable`), and `feat/wam-core` stacked on it.
- Oracle = Hyperon 0.2.10 in `.venv-hyperon/`. Superseded by the 2026-11-25 policy below.
- T2 done: 88 golden files. 56 skipped (39 count mismatch, 14 timeout, 3 error). DISAGREE has 146 entries, mostly dialect differences (lowercase `true`, helpers Hyperon lacks).
- The parser round trip fails on 7 files (git_import2, he_math, math, nars_direct, nars_tuffy, pln_direct, pln_tuffy), and nilbc doesn't parse at all.
- Scryer does not compile with `default-features = false`, so use its default features until ticket 08.
- 2026-11-25: Oracle policy = "test B first" (user choice). A `!(test A B)` line expects `[true]` (PeTTa/mork test semantics). Bare `!expr` uses Hyperon. Now 104 golden files and 40 skips. See docs/adr/0001.
- 2026-11-25: Smoke test (ticket 02) passes with Scryer default features.
- Branch `test/golden-harness` was made at dc2dd99 (= unstable). The WAM files stay uncommitted in the tree until PR 1 is committed.
- 2026-11-25: PIVOT. User rejected the Prolog translator. The WAM runs MeTTa directly: fork module `src/metta/` compiles MeTTa into Instructions and installs them. Tickets 03, 04, 05 are wontfix; new tickets 09-14. See PLAN.md.
- 2026-11-25: Parser round trip fixed (whole decimals keep `.0`; nilbc `;(:` damage restored). nilbc is skipped (Hyperon timeout).
- 2026-11-25: Commits: test/golden-harness has 6 (chore, 2x fix, 3x test). feat/wam-core adds 2 more (build, test). Nothing pushed.
- 2026-11-26: Tickets 38-49 checked against the code. 38 and 46 are golden/policy decisions (ready-for-human), not WAM bugs. 45: Python 3.14 is installed; the real gaps are WAM py-call (32), pyo3 0.23 vs 3.14, and torch. invertpeanoplus moved to new ticket 50 (it never stops; it is not slow). 47 waits for 42 (space-heavy). 35 closed (superseded by 42). 40 no longer waits for 38.
- 2026-11-26 order: (1) user decides 38, 46, 45. (2) In parallel: MORK 40→41→42→43→44, 50, 49. (3) After 42: 47; 48 after 49. (4) 34 final sweep, then 39 PR split.
- 2026-11-26: User approved. 38 = A, 46 = A (matespace_small accepted). 50 fixed (constructor unified before arg calls). WAM golden 92/103. VM golden harness is flaky near 10 s under load (peano 9.4 s).
