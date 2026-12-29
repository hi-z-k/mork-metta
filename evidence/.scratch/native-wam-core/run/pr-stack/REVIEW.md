# Stack review

- Upstream `WAM-core` points to `dc2dd99`. The authenticated fork has write
  access, and the upstream organization grants pull-request access only.
  The first incremental PR can target upstream. Later incremental diffs
  need the preceding layer as a base until it merges.
- Five obsolete local branch names were removed. The four older worktrees
  stayed at their previous commits with the same Git status. The prior
  integration tip remains available as `archive/previous-wam-integration`.

- Six local commits now form a linear chain from upstream `WAM-core`.
  The final layer differs from `af7dabf` only in trailing whitespace in
  profiling comments and the generated VM status file.
- PR 1 passed 35 focused WAM tests and was opened upstream as
  <https://github.com/iCog-Labs-Dev/mork-metta/pull/3>.
- The five older local branch names are gone. Their dirty worktrees preserve
  the same status and content in detached checkouts. The archived integration
  commit also replaced the unused fork branch as the recovery reference.
- The final build was compared in the same blocks with the old WAM app
  `288c2a3` and the archived VM. The empty join took 39.98 ms on a reused
  machine versus 1,103.62 ms on the older WAM and 97.43 ms on the VM. Cold
  medians were 278.02, 1,375.71, and 153.94 ms respectively. All final
  cold workload results matched the archived VM.

- Layers 2 through 5 passed 31, 36, 10, and 22 focused tests. Layer 6
  passed the WAM golden ratchet and parser test with all features.
- Run the VM golden check with default features. The VM's `profile`
  feature adds a timing table to stdout. VM golden comparisons with that
  feature enabled include the table in their input and fail. The WAM
  CLI does not print the table.
- The default-feature VM golden run passed its ratchet at 75 pass, 13 fail,
  9 timeout, and 6 crash. All six focused verification runs passed.
- The six heads are published to the fork. Upstream PR #3 is the first
  review. The remaining reviews require the earlier changes on upstream
  `WAM-core` to avoid sending cumulative diffs.

## Implementation-only stack

- All six branches passed locked, offline Cargo checks with the WAM features used by each branch. The checks used Python 3.12 for the Python bridge.
- The final branch passed 149 focused release tests. Its WAM golden run passed 94 of 103 fixtures with the default 10-second timeout. Its default-feature VM golden run passed 76 of 103 at 20 seconds. Both passed the saved per-fixture and pass-count thresholds.
- The all-features check hits existing plugin compile errors in `src/eval/io.rs` and `src/plugin.rs`. Both files match upstream across the rewritten stack.
- The first five increments add implementation and required Cargo changes. PR 6 contains new tests and a test-only WAM runner. The app CLI remains the same across all six branches.
- The rewritten Git history uses one Conventional Commit per layer. `archive/wam-stack-before-code-only` preserves the previous stack locally. The open upstream review is [PR #4](https://github.com/iCog-Labs-Dev/mork-metta/pull/4).

## Lockfile handoff

- PRs 1–5 retain the upstream lockfile. Run `cargo update -p bstr` to resolve dependencies in a local copy before running a locked check.
- PR 6 contains a separate `build(wam): lock the WAM dependencies` commit. The full-stack tree matches the previously tested regression branch.
- GitHub reports 2,770 added lines and zero removed in PR #4. This includes two lines in `Cargo.toml`.

## Reduced dependency graph

- The first three branches use the same Core revision as the query execution branch, with default features disabled. Their generated package count fell from 435 to 294. The backend, Prolog, and Python checks passed 35, 31, and 36 focused tests.
- The integration and regression branches omit the app's optional markup feature. The lockfile fell from 292 to 270 package records and from 2,801 to 2,583 lines. The final build passed 149 focused tests and met the WAM golden baseline with 94 of 103 fixtures passing.
- PR 6 contains the reduced lockfile. PR #4 remains the only open upstream PR.
