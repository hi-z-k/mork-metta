# Work list

Start with 06 and 08. The build audit can run alongside them. Measure each change separately. Ticket numbers refer to the [index](map.md).

| Order | Ticket | Files and work | Completion check |
|---|---|---|---|
| 1 | 06, 08 | In mork-metta use `tests/wam_perf_probe.rs`, `tests/wam_metta.rs` and `tests/golden_harness.rs`. Compare the pinned pair with the archived VM. Reduce mixed control to the first different binding or effect. | Record cold and reused-machine timings for equivalent cases. Save the failing input for any difference. |
| 2 | 07 | Compare Core `Cargo.toml` defaults with features off. In app `Cargo.toml` test removing HTML and XML separately and together. | Record which programs require each feature and compare the same release example across builds. |
| 3 | 09 | Trace the built-in space store through Core's instruction definitions, dispatch and callers. Keep generic clause and callback methods. | A second caller and both app stores work without built-in space instructions. |
| 4 | 10 | Profile `src/wam/mork_space.rs` and `src/wam/prelude.pl` after loading once. Test only the largest measured cost first. | A faster empty join still returns the correct matches on nearby inputs. |
| 5 | 11 | Separate startup, bulk loading, answer conversion and repeated rule calls. | Keep changes only with a measured benefit and unchanged answers. |
| 6 | 12, 05 | Check Core `README.md`, public exports and feature names against the tested revision. Repeat clean builds. | A new user can run the example with the documented defaults. Record outstanding risks before promotion. |

## Delivery after verification

Deliver one combined application PR after verification. Follow tickets 13 and 14. Preserve earlier branches.

Publish verified Core revisions only to the fork's origin before using their full commit IDs in the app. Keep the previous pin available for rollback. Branch promotion and publication are separate from this planning pass.

## Ticket 15 first implementation

In WAM-Core `src/arena/opt_in_buf_reader.rs`, add private
`fn first_grapheme(bytes: &[u8]) -> Option<&str>`. Return the first byte for
two leading ASCII bytes when the pair is not CRLF. Use the existing bstr path
for all other input. Call it only from `GraphemeRead for Cursor<T>::peek_grapheme`
so buffered reader boundary detection remains as implemented. In the same module,
compare against bstr for every ASCII pair and mixed Unicode and invalid byte
cases, including byte-offset peeks. Run the focused reader tests followed by the
Core and app startup suites. Compare alternated cold arithmetic and isolated
startup phases against the published pin.

## Ticket 15 completion

- WAM-Core `src/machine/config.rs` installs the embedded builtins artifact
  at the existing builtins stage. Keep operator, loader, and toplevel ordering.
  The private implementation lives in `src/machine/boot_builtins.rs` with
  targeted helpers where code or arena storage is defined. Include a reproducible
  regeneration path and equivalence tests for source and artifact startup.
- Preserve each machine's ownership of its indices, mutable slots, literals,
  streams, and callbacks. Verify the second machine survives a mutation in the
  first. Exercise correct answers, exceptions, and loading after initialization.
- Compare against local parser optimization `94366a7f` using the existing
  startup probe. Test Core in the minimum feature configuration and the app
  with the supported optional bridges, then publish through the existing
  release branch and update the app's Git pin.
- Record the verified revisions, feature combinations, and benchmarks. The
  six-PR split is a later delivery step.
