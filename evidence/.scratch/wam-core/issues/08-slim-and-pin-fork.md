# 08: Slim the fork's dependencies and pin it by rev

**What to build:** the fork builds with only what the WAM backend needs (no tokio/http/crypto by default; fix its no-default-features build). mork-metta depends on it by git + rev, with an upstream-update checklist.

**Blocked by:** 05

**Status:** superseded (2026-12-08) — see the Superseded section below.

- [ ] cargo build --features wam pulls no http/tls crates
- [ ] Cargo.toml uses git + rev, not a local path
- [ ] update checklist written (rebase, Scryer tests, golden, bump rev)

## Superseded (2026-12-08)

**Status:** superseded. Original status: needs-triage.

The Scryer fork slim/pin plan was replaced by the published WAM-Core git dependency pinned by revision (`82d2901...`). Commit `0d57d9f` retired `scripts/setup-scryer.sh` and `patches/scryer/*`. The original checks (no http/tls crates, no local path, upstream-update checklist) were not re-verified against WAM-Core, so this closes as historical, not complete.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [53](53-scryer-patch-series.md) and [54](54-trim-wam-core-and-rewrite-readme.md).
