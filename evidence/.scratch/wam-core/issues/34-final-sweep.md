# 34: Final sweep: all golden files pass

**What to build:** Every golden file passes on the WAM backend (python and torch may SKIP when Python is missing). Remaining ones include invertfunction, invertpeanoplus, plntest and plntestdirect.

**Blocked by:** 38, 44, 45, 46, 47, 48, 49, 50 (35 and 37 are closed)

**Status:** partial (89/103; see REVIEW.md)

- [ ] Golden harness: PASS 103, or 101 + 2 SKIP without Python
- [ ] Baseline lists all passing golden files
- [ ] cargo clippy with -D warnings is clean for the wam code
- [ ] Full test suite passes once
- [ ] rust-review and code-review findings are fixed
- [ ] No stale branches or worktrees
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/01-baseline.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.
