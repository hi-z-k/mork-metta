# 35: Native space store with per-position index

**What to build:** Space atoms live in a fast store, so adding and matching atoms stays cheap with 1M atoms and with deep terms. Today every `add-atom` costs about 0.2ms (3 `assertz` plus a `write_term_to_chars` key), and every conjunct of a `match` scans all atoms of the space.

**Changes needed:**
- Store atoms in a Rust-side table (hash of whole atom for the duplicate check; index per position and per head symbol for `match`). Reach it through new hook predicates in the fork (`mork-hooks`), or keep the `$space` facts and add one hook for the term hash.
- Replace `space_put_`, `space_remove_`, `space_match_` and `sp_key_` in `src/wam/prelude.pl` with calls to the hooks.
- `match` with a pattern that has a constant at any position uses the index; otherwise it scans in insertion order.
- Atoms are not compiled as clauses, so deep terms (Peano depth 300) no longer hit `MAX_ARITY` (255).

**Blocked by:** None (can start immediately)

**Status:** wontfix (superseded 2026-11-26: the `$sp_*` native store landed in 3b8b912, and ticket 42 deletes it for MORK. Index work moves to the MORK hooks; the timeouts listed below now belong to 44, 47, 48, 49 and 50.)

- [ ] scale passes within 10s
- [ ] permutations passes within 10s
- [ ] peano (K=300), invertpeanoplus, matespace, matespacefast pass within 10s
- [ ] holbenchmark passes within 10s
- [ ] No regression: golden stays at or above 88 PASS
