# Release review

## Planning review, 2026-12-18

Checked both repositories with `git status -sb` and `git log`, the app pin and Core features in both manifests, and the fork default with `git ls-remote --symref origin HEAD refs/heads/main`. The app at `288c2a3` pins published Core `4c6641fe` with HTML and XML. The public branch remains `wam-core` at `82d2901f`. The original work was saved at `3b8162c7` and the pre-removal snapshot at `361f1e36`.

Checked the remaining store with `git grep -n metta_spaces -- src` in Core and the match callback in app `src/wam/mork_space.rs`. Neither code inspection nor older timings establish the cost on the current pair. No builds or benchmarks ran during this planning review.

## Checks still required

- [ ] Record both full commit IDs, features, lockfiles, compiler, binary hashes, commands, exit codes and evidence paths.
- [ ] Core runs `cargo test --locked --lib --tests` and the same with `--no-default-features`. Run `cargo test --locked --doc` and test the previous defaults explicitly. Compare `cargo tree --locked -e normal,build` across configurations. Check the linked executable too.
- [ ] Verify a store-free query, second caller, vector and MORK stores, query recovery, deep terms, large facts and callback cleanup.
- [ ] In a clean app checkout without vendor or local overrides run `cargo test --locked` and `cargo test --locked --features wam`. Test supported Python, Prolog and plugin combinations. Use `herdr-heavy` with one test worker, `RUSTC_BOOTSTRAP=1` and `RUSTFLAGS="-C target-cpu=native"`. Record skipped configurations.
- [ ] For each workload record equivalent results, timings, paired intervals, peak memory and remaining gaps. Exclude unequal results from speed claims. Compare sizes under 07.
- [ ] Verify published pins, rollback, the quick start and the combined application PR. Record the release decision.

## Historical evidence only

- Before rollback fix, application wam_smoke passed 2 tests and wam_bulk_load, wam_ground_fact_install, wam_install, wam_metta, wam_startup_correctness passed 57 tests.
- After rollback fix, fork `cargo test --lib` passed 86 tests and application `herdr-heavy env RUSTC_BOOTSTRAP=1 'RUSTFLAGS=-C target-cpu=native' cargo test --features wam --test wam_smoke` passed 2 tests. Independent rollback review pending.

## First fork benchmark

The published Core revision dbcd3f908d5065573c9210e36a048dc864e00bad built in release mode. The matched stackfix/VM run is in [bench-fork-stackfix](bench-fork-stackfix/report.md). Fork versus VM medians were 251.5/43.5 ms for facts, 1243.9/147.7 ms for no-match join, 304.1/82.1 ms for broad match and 310.0/222.4 ms for increment. Mixed control had unequal semantics and is excluded from parity. These timings do not establish parity. The separate comparison follows.

The direct WAM comparison is in [bench-fork-reference](bench-fork-reference/report.md). The harness calls d0d6184 `stackfix_wam` and the fork candidate `direct_wam`. Ratios d0d6184/fork had 95% intervals including 1 for all four VM-equivalent workloads. Mixed control still differs from VM. The candidate release build included uncommitted Python import changes, though Python was not enabled in these cases. Its Core was pinned to dbcd3f9.

## Current implementation

The timestamped evidence under `run` supplements the historical runs. The fresh baseline uses the unchanged app `288c2a3` and Core `4c6641fe`. The archived VM hash matched. In three exploratory blocks, empty join took 8.9 times as long as on the VM. Mixed control had matching output. The import probe still differed on the baseline, including when the imported file ran an expression. These are baseline measurements.

Core's minimal dependency set contains 144 unique packages including the crate itself. The previous defaults resolve 320. HTML alone resolves 176. XML alone resolves 145. Enabling both resolves 177. Counts use `cargo tree --locked --offline -e normal,build --no-default-features` with the indicated features.

## Published Core and reviewed app

Core tests used `herdr-heavy env CARGO_BUILD_JOBS=3 cargo test --locked --release --lib --tests -- --test-threads=2`. All 142 tests passed. `cargo test --locked --release --doc` also passed its README example. The publishable source is `553d2d2d`. The local test revision `09d4fc84` differs only in two workflow files that require GitHub workflow permission to publish.

The app builds from the published pin. A release build with `wam` passed 142 tests across the library plus WAM interaction, ground fact, bulk load, install, smoke and startup suites. The reviewed test revision is `67f2e9d7`. The independent review found cyclic-pattern handling, query reclamation and import timing issues. The current source has regressions for all three. Imported rules still preload, and computed and embedded imports require further work.

The golden fixture keeps ordinary CLI parity tests and compares complete WAM answers in the full-answer CLI mode. Four discrepancies in the old golden invocation reproduced byte for byte on the baseline executable. The revised golden check uses the original expected results.

## Ticket 15 startup review

The reviewed-pair rerun on app `67f2e9d7` passed the WAM golden ratchet
(94 pass, 1 fail, 8 timeout) with the existing Python 3.13 runtime on
`LD_LIBRARY_PATH`. The reviewed 12-block report measured 2.444 ms for an
empty CLI invocation and 198.549 ms for the first arithmetic invocation.
The archived VM measured 6.586 ms and 6.935 ms respectively.

The candidate affects in-memory cursor reads used by embedded Prolog source
and query strings. Every ASCII pair is checked against bstr. The same test
checks byte-offset peeks in a string with CRLF, combining marks, a joined emoji
and malformed UTF-8. An independent code review found no discrepancies with
bstr's segmentation. Buffered reads retain their existing refill rules.

The minimal Core release run passed 143 tests, including the new reader
regression. Command used in the Core repository:

```sh
herdr-heavy env CARGO_BUILD_JOBS=3 CARGO_PROFILE_RELEASE_LTO=false \
  cargo test --locked --offline --release --no-default-features --lib --tests -- --test-threads=2
```

[Core test log](run/startup-15/core-tests.log)

The app passed 54 release tests across `wam_metta`, `wam_smoke`, and
`wam_startup_correctness`, including loading, arithmetic, exceptions,
callbacks, and machine isolation. The run used a temporary copy of app
`67f2e9d7` and a Cargo source override for the candidate Core. Cargo's only
lockfile change in the temporary copy was the Core source. The app's tracked
pin remains the published revision.

```sh
herdr-heavy env CARGO_BUILD_JOBS=3 CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target \
  RUSTC_BOOTSTRAP=1 'RUSTFLAGS=-C target-cpu=native' \
  cargo test --offline --release --features wam \
  --config "patch.'https://github.com/hi-z-k/WAM-Core.git'.wam-core.path='/home/hi-z-k/Projects/WAM-Core'" \
  --test wam_startup_correctness --test wam_metta --test wam_smoke \
  --message-format=json -- --test-threads=2
```

[App test log](run/startup-15/app-tests.jsonl)

The 40-block confirmation compared the released pin with local Core commit
`94366a7f`. Both builds returned the expected empty output and arithmetic
answer in every block. Cold arithmetic medians were 200.311 ms and 195.253 ms,
with a median paired change of −1.9% (95% interval −3.9% to −0.8%). Isolated
Core construction medians were 118.441 ms and 110.299 ms, with a paired change
of −6.0% (−8.1% to −4.3%). The intervals for the empty CLI, prelude and whole
app construction included zero at the recorded precision. Both CLI builds
used the same app source and release settings.

[Timing results](run/startup-15/comparison.md) · [Provenance](run/startup-15/provenance.txt)

## Integrated ticket 15 verification

The unchanged default app passed its locked release suite from an archive
of `67f2e9d7`. The startup release branch is based on the previous published
pin. It carries the tested parser diff without changing the published
workflow files. The Git push dry run succeeded.

[Default application test log](run/finish-15/default-app.log)

The baseline also passed the all-feature golden, Python parity, and startup
suites. WAM golden totals remained 94 pass, 1 fail, and 8 timeout. The CLI
loaded the SWI bridge for both sample programs with `SWI_HOME_DIR` set to
the installed runtime. Python fixture output differences that already occur
on the baseline are outside the startup change.

[Optional baseline log](run/finish-15/optional-baseline.log)

Core uses a 64,658-byte relocatable artifact of the built-ins stage. The
artifact records opcode and source fingerprints. The source compiler remains
available for incompatible fingerprints. Code locations are relative to the
built-ins stage, and installation reconstructs atoms, numeric literals, module
metadata, and mutable call slots in the destination machine. The release
branch carries the same code and artifact as the implementation branch.
Only the existing GitHub workflow files differ between their trees.

The Core release suite passed 145 tests with the artifact enabled. Its
dedicated tests regenerate the artifact from source and compare both boots,
including custom allocation prefixes, exceptions, modules, and isolation
after reloading a predicate in only one machine. A final import-only cleanup
moved test-only imports out of the library build and refreshed the artifact
header. The test fixture and WAM instructions are otherwise identical.

[Core generation log](run/finish-15/core-generation-fixed.log) · [Core test log](run/finish-15/core-tests.log)

The final boot tests passed both with default features disabled and with
`crypto-full`. The default-schema tests used the artifact. The crypto build
used source boot and passed the same behavior and isolation checks.
WAM-Core `1100c0624459f949e3433b52fd0d8b26f40dd869` is on the fork's
release branch. App commit `af7dabf248afd30dd35822cd27f61da102bcaad1` pins
that revision in the manifest and lockfile. The clean locked WAM release build
fetched Core from Git and returned `[3]` for the arithmetic smoke test.

[Final Core boot test log](run/finish-15/core-final-boot.log) · [Crypto fallback test log](run/finish-15/core-crypto-fallback.log) · [Locked app build](run/finish-15/pinned-build.log)

The clean pinned app passed all 273 release tests with all features enabled.
Ten preexisting tests or examples were marked ignored. The WAM golden
ratchet stayed at 94 pass, 1 fail, 8 timeout, and 0 crash.

```sh
herdr-heavy cargo build --locked --release --features wam
herdr-heavy env MORK_BACKEND=wam cargo test --locked --release --all-features \
  -- --test-threads=2 --nocapture
```

The test environment used the existing Python 3.13 and SWI installations.
[All-feature test log](run/finish-15/pinned-all-features.log)

Across 24 paired blocks, the precompiled built-ins reduced Core construction
by 13.4% (95% interval 12.1% to 14.2%) and cold arithmetic by 6.3%
(5.4% to 7.1%) compared with the parser-only candidate. App construction
improved by 8.1%. The isolated app prelude phase rose by 2.0%, with medians
of 72.317 ms and 73.769 ms. The empty CLI comparison was within noise.
All timed arithmetic results matched.

[Startup phase comparison](run/finish-15/startup-comparison.md)
