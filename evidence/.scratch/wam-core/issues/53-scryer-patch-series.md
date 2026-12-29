# 53: depend on upstream Scryer plus a patch series in this repo

**What to build:** Replace the separate fork repo (`hi-z-k/scryer-prolog`, branch `mork-hooks`) with a pinned upstream checkout plus patch files that live in this repo. The **WAM backend** then depends on upstream mthom/scryer-prolog at one fixed commit.

**Why:** The user does not want to keep a fork. Our changes touch private parts of Scryer (instruction table, `dispatch.rs`, `system_calls.rs`, `pub(super)` fields), so they cannot sit outside Scryer's source. A patch series is the smallest honest way (see chat 2026-11-26: option 1).

**Changes needed:**
1. Find the merge-base of branch `mork-hooks` with upstream `master`. Pin the newest upstream commit that the patches apply to (write the SHA in `scripts/scryer-pin.txt`).
2. Make the patches: `git format-patch <merge-base>..mork-hooks -o patches/scryer/` in the fork. One topic per patch (store builtins, `metta_install`, `metta_space`, tests). Split a mixed commit by hand if needed. Use numbered names.
3. Write `scripts/setup-scryer.sh` (bash, `set -euo pipefail`): clone upstream to `vendor/scryer-prolog` if missing, `git checkout` the pin, `git am patches/scryer/*.patch`. Safe to run again (reset to the pin first, ask nothing). Add `vendor/` to `.gitignore`.
4. Change `Cargo.toml` (`wam` feature): path dependency `../scryer-prolog` becomes `vendor/scryer-prolog`. Update the `CLAUDE.md` Build section with the setup step.
5. Check: a clean clone, `scripts/setup-scryer.sh`, build with the Build flags, run the goldens. Result must be 92 or higher.
6. Later patches (tickets 40, 51 step 3) are added as new files in `patches/scryer/`, not as commits in a fork.
7. Optional follow-up ticket: open an upstream issue to ask for a public hook API, then delete our patches.

**Blocked by:** Nothing. Do it after ticket 51 experiment 4 so the two jobs do not touch the same files. Ticket 40 should use this layout.

**Needs the user's OK before:** any push to a remote, or deleting the fork repo (do not delete it; keep it as backup).

**Status:** superseded (2026-12-08); original: ready-for-agent (user asked for this ticket 2026-11-26).

- [ ] `patches/scryer/*.patch` exist and apply cleanly on the pinned upstream commit
- [ ] `scripts/setup-scryer.sh` works on a clean clone and is safe to run twice
- [ ] `Cargo.toml` and `CLAUDE.md` updated; no path to `~/Projects/scryer-prolog` is left
- [ ] Goldens: 92 PASS or higher on the **WAM backend**

## Superseded (2026-12-08)

**Status:** superseded. Original status: ready-for-agent (user asked for this ticket 2026-11-26).

Superseded by the WAM-Core cutover: `0d57d9f` retired the vendored Scryer setup script and patch stack, and the integration depends on published WAM-Core pinned at `82d2901...` instead of a local Scryer checkout. The fork is kept as historical backup and must not be deleted.

Evidence: application commit `cc8207d` ("Record WAM golden parity results"), WAM-Core pin `82d2901fbfd72a4cdb905237edfa822bfff82127`; `tests/golden/STATUS-wam.md` and `tests/golden/passing-wam.txt` record 94 PASS / 1 FAIL / 8 TIMEOUT / 0 CRASH of 103.

Current followups: [54](54-trim-wam-core-and-rewrite-readme.md) and the WAM-Core dependency pin.
