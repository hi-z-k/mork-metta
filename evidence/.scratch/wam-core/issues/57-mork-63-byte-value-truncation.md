# 57: MORK silently truncates symbols beyond 63 bytes

Status: ready-for-agent
Type: research
Blocked by: None

## Problem

The MORK kernel parser used by the WAM space hooks truncates symbol bytes longer than 63 bytes and increments a `truncated` counter instead of erroring. The non-interning tokenizer copies at most 63 bytes into a 64-byte buffer; the interning path stores the symbol through a write permit. If the dependency is built without interning, distinct long atoms can silently become the same truncated atom, and any value or symbol at or below 63 bytes is unaffected only because it fits the fixed buffer.

The WAM adapter passes atoms and match results through MORK (`src/wam/mork_space.rs`), so this is reachable from MeTTa programs, not only from MORK's own parser.

## Evidence provenance

- MORK checkout used by `Cargo.lock`: `~/.cargo/git/checkouts/mork-167f07d1dd6a17d8/47694d1/kernel/src/space.rs`, `ParDataParser` buffer (`[u8; 64]` without interning) and tokenizer truncation at approximately lines 321-343.
- Dependency is declared on branch `chore/cleanup`, not pinned by revision, in `Cargo.toml`.
- Parity checkpoint `cc8207d` / WAM-Core `82d2901`; the 94/103 golden run does not exercise long symbols.

## Acceptance checks

- [ ] Record the exact MORK revision in `Cargo.lock` and whether the `interning` feature is enabled for the dependency.
- [ ] Add a probe that writes and reads back (a) a 64-byte symbol, (b) a 65-byte symbol, and (c) a `>63`-byte string value through the MORK space hooks; document observed round-trip output and the `truncated` count.
- [ ] Determine whether truncation can produce a false match between two distinct long symbols; add a test for the collision if it can.
- [ ] Fix or bound the behavior: size the buffer for the input, reject over-long symbols with a clear error, or record an explicit documented limit with a skipped regression test.
- [ ] If the dependency must move to a revision or different branch, record the change and obtain approval before updating `Cargo.toml`; no golden regressions.

## Out of scope

General MORK performance; changing the MeTTa symbol grammar.
