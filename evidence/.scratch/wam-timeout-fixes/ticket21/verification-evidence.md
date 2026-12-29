# Ticket 21 Stage A — Prototype Verification Evidence

## Scope Implemented
- Isolated prototypes only: `.scratch/wam-timeout-fixes/peano-core` and `.scratch/wam-timeout-fixes/peano-integration`. No active or root tracked files were modified.
- `peano-core`:
  - Added default `SpaceHooks::contains_exact(&mut self, _space: &str, _pattern: &Term) -> Result<Option<bool>, SpaceHookError>` returning `Ok(None)` in `src/machine/space_hooks.rs`.
  - Registered `SpHExists` (`$sp_hexists/3`) in `build/instructions_template.rs`, `src/instructions.rs`, `src/machine/mod.rs`, `src/machine/dispatch.rs`, and `src/machine/system_calls.rs` (`Machine::sp_hexists`), unifying `registers[3]` with `yes`/`no`/`fallback` and propagating `SpaceHookError` via `throw_space_error` identically to `sp_hmatch`.
  - Added Core-to-hook tests in `tests/space_hooks.rs`, including `space_hooks_contains_exact_term_string_peano_unicode_and_fallbacks` verifying `Term::from_heapcell` delivery of `Term::String` / nested `Term::List` for Peano terms (`['Z']`, `['S', 'Z']`, `[num, ['S', 'Z']]`, `[num, ['S', ['S', 'Z']]]`), Unicode (`['α', 'β']`), empty `[]`, `$str('SZ')`, variables, digits vs integer atoms, floats, and rationals.
  - Preserved Stage B writer in `peano-core`; extracted baseline and Stage-A-only diffs cleanly.
- `peano-integration`:
  - Added `MorkSpace::contains_exact_atom(&self, atom: &Atom) -> Result<bool, String>` in `src/space/core.rs` using `MORK_SPACE_ENCODE_BUF` and a single read lock over `inner.btm.get_val_at(&buf[..len])` (and raised `approx_size(Atom::Num(_))` to `65` to cover up to 63-byte integer encodings).
  - Implemented `SpaceHooks::contains_exact` on `MorkHooks` in `src/wam/mork_space.rs` for the ground subset (`Term::Atom`, `Term::Integer`, nested proper `Term::List`, and non-empty `Term::String` treated as the proper list of one-character atoms used by `back()`/`space_expr`), extracting `exact_ground_symbol` as the shared atom safety predicate and validating `space_term(&atom, 0) == Ok(expected)` against the converted expected `Term::List`. Empty `Term::Atom("")` (rejected by `exact_ground_symbol` before `Atom::sym` or encoding), empty `Term::String("")`, unsafe/ambiguous characters (`$`, ASCII digits), `Term::Compound("$str", ...)`, depth > `MAX_EXACT_DEPTH`, arity > `MAX_EXACT_LIST_ARITY`, `$`-prefixed symbols, integer/decimal-like symbols, `"[]"`, `"True"`/`"False"`, >63-byte symbols/integers, `Term::Var`, `Term::Float`, `Term::Rational`, and `Term::Compound` return `Ok(None)` without conflating `Term::Compound("$str", ...)` with `Term::String`.
  - Added `space_match_exact_/3` in `src/wam/prelude.pl` preserving `space_resolve_/2` and `space_reference_/1`, returning `Out = P` on `yes`, `fail` on `no`, and falling back to `'$sp_hmatch'(S, P, Atoms), member(A, Atoms), metta_unify_(P, A), Out = P` on `fallback`.
  - Lowered only direct `once(match SPACE $Atom $Atom)` (matching `$Var` pattern/template) in `Lowerer::b_once` via `try_lower_once_exact_match` in `src/wam/lower.rs`, preserving `SPACE` evaluation.
  - Added unit and direct Core-to-hook tests in `src/wam/mork_space.rs` (`contains_exact_handles_nonempty_term_string_peano_unicode_and_str_separation`, `contains_exact_core_to_mork_hooks_direct_call_path`, `contains_exact_rejects_empty_atom_and_nested_empty_atom_without_mutation`) and isolated `#[cfg(test)]`-only instrumented end-to-end `once(match)` tests in `src/wam/mod.rs` (`once_exact_match_instrumented_call_path_and_fallback_parity`, `once_exact_match_empty_atom_takes_none_and_matches_baseline_fallback`) proving hits (`Some(true)`), misses (`Some(false)`), and fallbacks (`None`, including bare and nested empty `Term::Atom("")` against stored variables and without space mutation) with zero `matches()` calls on exact paths and full fallback parity (no instrumentation in production).

## Commands Executed and Observed Results

1. `cd .scratch/wam-timeout-fixes/peano-core && herdr-heavy cargo test --release --offline --test space_hooks`
   - Exit code: `0`
   - `space_hooks`: `14 passed; 0 failed; 0 ignored`

2. `cd .scratch/wam-timeout-fixes/peano-integration && RUSTC_BOOTSTRAP=1 RUSTFLAGS='-C target-cpu=native' herdr-heavy cargo test --release --offline --features wam --lib wam`
   - Exit code: `0`
   - `mork_metta` (`--lib wam` filter): `44 passed; 0 failed; 0 ignored`

3. `cd .scratch/wam-timeout-fixes/peano-integration && RUSTC_BOOTSTRAP=1 RUSTFLAGS='-C target-cpu=native' herdr-heavy cargo test --release --offline --features wam --test peano_core_space_hooks --test wam_metta`
   - Exit code: `0`
   - `peano_core_space_hooks`: `7 passed; 0 failed; 0 ignored`
   - `wam_metta`: `31 passed; 0 failed; 0 ignored`

## Patches Under `.scratch/wam-timeout-fixes/ticket21`
- `stage-b-writer-peano-core.patch` (825 lines): pre-edit Stage B writer-only diff vs `~/.cargo/git/checkouts/wam-core-03516ece8f005bd6/82d2901`
- `peano-integration-baseline-vs-cc8207d.patch` (21 lines): pre-edit `Cargo.toml`/`Cargo.lock` diff vs `cc8207d` (note: `tests/peano_core_space_hooks.rs` also exists in `peano-integration` outside `cc8207d`)
- `peano-core-stage-a-only.patch` (692 lines): Stage A-only diff on `peano-core` vs Stage B baseline
- `peano-core-combined-a-plus-b.patch` (1507 lines): combined Stage A + Stage B diff vs `~/.cargo/git/checkouts/wam-core-03516ece8f005bd6/82d2901`
- `peano-integration-stage-a.patch` (1301 lines): Stage A source/test diff on `peano-integration` vs `cc8207d`

## SHA256 Hashes
```text
d93ebcc8de788b056f399fe3c78b8c765281854c353c560e9948801fed76f7b6  .scratch/wam-timeout-fixes/ticket21/peano-core-combined-a-plus-b.patch
ade6ec6c5e43988c80edba1dd16cb984298967a13e2f2df745c83813e2af5b78  .scratch/wam-timeout-fixes/ticket21/peano-core-stage-a-only.patch
91da1e646ec6a51aeaba5a59d0a37206fb4715b7eabc453ea2e7d9b02d7d3ecb  .scratch/wam-timeout-fixes/ticket21/peano-integration-baseline-vs-cc8207d.patch
f906ad812b85907d9d86bcba8498965dc32af2a7f7b3e8bf6cbc8926856f2875  .scratch/wam-timeout-fixes/ticket21/peano-integration-stage-a.patch
977611063533d5087b0354757c234cb1a708b3328e8099cea7d91246ed808567  .scratch/wam-timeout-fixes/ticket21/stage-b-writer-peano-core.patch
48ef808731b07a037a33f143050ae0a1767418e1bb37387dfb72430d3a5a5135  .scratch/wam-timeout-fixes/peano-core/src/machine/space_hooks.rs
f7fa585aabe7a7ace8b818040388d94f598b890a0853701ebff73c86cce2a7f2  .scratch/wam-timeout-fixes/peano-core/build/instructions_template.rs
823137057fe4331d6735b7e353e14f3e7ada8dd04afa96f9c3465ad7c4cb4ab6  .scratch/wam-timeout-fixes/peano-core/src/instructions.rs
349f95085f513081786e33a9b673b14280de53fa703af5bb024af258033338ea  .scratch/wam-timeout-fixes/peano-core/src/machine/mod.rs
fb6939e3bb0520c175d1a6a134e833b15dc09c484c9a62073a2aef1937d98d51  .scratch/wam-timeout-fixes/peano-core/src/machine/dispatch.rs
d81d9f2917c245c47e449e867b0dfb9a39c8615a1767b2b71ce2cab1799ef0fa  .scratch/wam-timeout-fixes/peano-core/src/machine/metta_install.rs
ce8c640580903f68a72a9f9c8e2308fd218e0009c6b5eb9759ab802cc96cb754  .scratch/wam-timeout-fixes/peano-core/src/machine/system_calls.rs
8e190ec76c7209390cf8974bd8665f560d6f018681a899940f4a2ce7b567d6fd  .scratch/wam-timeout-fixes/peano-core/tests/space_hooks.rs
835f83852eb3867ca316b0a7728747c43c29cee44c9fc13aeb92ccb283655e0e  .scratch/wam-timeout-fixes/peano-integration/src/space/core.rs
090d448327d87d964d3f4c3aed6f38ff548930c6336f0ce6ccb391af8f9142cf  .scratch/wam-timeout-fixes/peano-integration/src/wam/mork_space.rs
12dfd5d5694400c6915275a4bca58e70562b400336ed99b3194d6550b3a33064  .scratch/wam-timeout-fixes/peano-integration/src/wam/mod.rs
abb5bff72f1fdb51d1634b2f922ad14ca78700a30b9afd96bea24ad80bef100e  .scratch/wam-timeout-fixes/peano-integration/src/wam/lower.rs
c4fb0a31627cd119bfc63218d4c293d30ae85155e2874f8a379fc9d4c9fefff0  .scratch/wam-timeout-fixes/peano-integration/src/wam/prelude.pl
7f80c18ed468c8ba0f35542c03bbcd955f00f0d792ee1584e3865d21e911c0fd  .scratch/wam-timeout-fixes/peano-core/target/release/deps/space_hooks-0102f50e501d5431
5781a1558aacf6d7915d33a64ec94a66ca74e49335249b5e83c44e7de9c02701  .scratch/wam-timeout-fixes/peano-integration/target/release/deps/mork_metta-a364ced4a8e50333
b48c5a5bfa015832c7a0ee2fa763da3a93267143b0ab993995159d5e58121e4d  .scratch/wam-timeout-fixes/peano-integration/target/release/deps/peano_core_space_hooks-4cd95e01061e58ab
6dc371318c406edffff12db16fdf86c19fa104c4153c38b87c5cdcc2f45006ab  .scratch/wam-timeout-fixes/peano-integration/target/release/deps/wam_metta-0c2575170661b37b
```

## Notes / Observations for Lead
1. **`Term::String` coverage gap resolved**:
   - `MorkHooks::contains_exact` now treats non-empty `Term::String(s)` identically to `back()`/`space_expr` (a proper list of one-character atoms) whenever every character passes `exact_ground_symbol` and depth/arity limits hold, comparing `space_term(&atom, 0)` against the expected converted `Term::List`. Empty `Term::String("")`, unsafe characters (`$`, ASCII digits), and `Term::Compound("$str", ...)` continue returning `Ok(None)` without conflation.
   - Because `Term::string("hello")` is now an eligible non-empty `Term::String` (distinct from `$str("hello")`), the pre-existing `contains_exact_falls_back_on_ambiguous_and_excluded_terms` test in `src/wam/mork_space.rs` was updated to verify `Term::string("")`, `Term::string("5")`, `Term::string("a5")`, `Term::string("$")`, `Term::string("a$b")`, and overlong `Term::String` in `fallback_terms`, while `contains_exact_handles_nonempty_term_string_peano_unicode_and_str_separation` verifies `Term::string("hello")` / `Term::string("SZ")` vs `$str(...)`.
2. **Pre-existing observations preserved**:
   - `Lowerer::try_lower_once_exact_match` still lowers only identical `$Var` pattern/template `once(match SPACE $Atom $Atom)` forms.
   - `Wam::load` top-level multi-bigint `deferred_nums` collision on `T1` remains untouched outside Stage A scope.
