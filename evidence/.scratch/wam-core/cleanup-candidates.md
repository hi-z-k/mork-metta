# WAM-Core Cleanup Candidates

**Repository:** `/home/hi-z-k/Projects/WAM-Core` (revision `5a87a5c5` "Add host call hooks and update WAM-Core documentation")
**Previously pinned by mork-metta:** `36974932a0918a55357917d7b70326918d509667`; current integration pin is `5a87a5c5525f77fe66385784bf067b2b6b417369` ("Add host call hooks and update WAM-Core documentation")
**Consumer:** `/home/hi-z-k/Projects/mork-metta-wam-integration` (uses `wam-core` as a git library dependency, features `wam`, `python-bridge`)
**Issue:** 54 (user approved cleanup on 2026-12-04; cross-reference correction below narrows deletions to items not used by standalone tests or CI)

---

## Summary

mork-metta consumes `wam-core` as an embeddable library (`cdylib` + `rlib`), importing only these public symbols:

- `wam_core::Term` — `src/wam/lower.rs:8`, `src/wam/mod.rs:9`, `src/wam/mork_space.rs:3`, `src/wam/python.rs:6`
- `wam_core::{LeafAnswer, Machine, MachineBuilder, Term}` — `src/wam/mod.rs:9`
- `wam_core::{SpaceHookError, SpaceHooks, Term}` — `src/wam/mork_space.rs:3`
- `wam_core::{HostCallError, HostCallHooks, Term}` — `src/wam/python.rs:6`

Everything else in WAM-Core is either needed for WAM-Core's own development (benchmarks, tests, CI) or is inherited upstream Scryer Prolog material not needed by mork-metta.

---

## Reviewed Items

### 1. `src/bin/scryer-prolog.rs` — RETAIN: standalone tests use the CLI

**Path:** `/home/hi-z-k/Projects/WAM-Core/src/bin/scryer-prolog.rs`

**Evidence:** `tests/scryer/cli` exercises the `scryer-prolog` binary, and the CI workflow builds/packages it. This was omitted from the first inventory. Removing the binary would break supported WAM-Core tests and distribution.

**Consumer impact:** None for mork-metta, which uses `wam-core` as a library dependency via `wam_core::{Machine, MachineBuilder, Term, ...}`. The WAM-Core library itself (`src/lib.rs`, `src/machine/`, `src/arena/`, etc.) is unaffected.

**Decision:** Keep the binary and its test harness.

---

### 2. `src/examples/` — Upstream example Prolog programs

**Path:** `/home/hi-z-k/Projects/WAM-Core/src/examples/`

**Files:**
- `domain.pl`, `echo_server.pl`, `expert_system.pl`, `least_time.pl`, `minatotask.pl`, `plres.pl`, `utf8.pl`
- `bimetatrans/` directory (`bimetatrans.pl`, `bimetatrans_tests.pl`, `README.md`)

**Evidence of non-use by mork-metta:**
- Not referenced in `Cargo.toml`
- Not referenced in `build/main.rs` (the build script only scans `src/lib/` for `.pl` files via `find_prolog_files("src/lib")` — `src/examples/` is never scanned)
- Not referenced in any mork-metta source file
- `src/examples/README.md` is empty

**Consumer impact:** None. These are standalone example programs demonstrating Prolog features, not library code.

**Risk:** Low. These files are not compiled into the `wam-core` library and are not loaded by any mork-metta code.

---

### 3. `tests-pl/` — RETAIN: WAM-Core tests depend on it

**Path:** `/home/hi-z-k/Projects/WAM-Core/tests-pl/`

**Files include:** `ffi_cstr.pl`, `ffi_f64_minus_zero.pl`, `ffi_f64_nan.pl`, `ffi_heap.pl`, `ffi_invalid_type.pl`, `ffi_locals.pl`, `ffi_return_values.pl`, `ffi_struct.pl`, `ffi_utf8_panic.pl`, `invalid_decl1.pl` through `invalid_decl16.pl`, `iso-conformity-tests.pl`, and many issue-specific test files.

**Evidence:** `tests/scryer/cli/src_tests.rs`, `tests/scryer/issues.rs`, and other test harnesses load files under `tests-pl/`; CI runs those tests. The initial inventory searched production source but missed test references.

**Consumer impact:** None. These are standalone Prolog test scripts from upstream Scryer Prolog, not part of the library API.

**Decision:** Keep all of `tests-pl/` and its consuming tests.

---

### 4. `tools/` — Upstream developer utilities

**Path:** `/home/hi-z-k/Projects/WAM-Core/tools/`

**Files:** `showterm.el`, `showterm.pl`, `showterm.png`, `README.md`

**Evidence of non-use by mork-metta:**
- Not referenced in `Cargo.toml`
- Not referenced in `build/main.rs`
- Not referenced in any Rust source file
- Not referenced in `.github/workflows/ci.yml`
- These are Emacs Lisp and Prolog scripts for drawing Prolog terms as trees (requires Graphviz `dot` and ImageMagick `convert`)

**Consumer impact:** None. These are developer convenience tools, not library code.

**Risk:** Low. Not compiled, not loaded, not referenced.

---

### 5. `wambook/` — Upstream documentation book

**Path:** `/home/hi-z-k/Projects/WAM-Core/wambook/`

**Files:** `errata.txt`, `wambook.pdf` (and hidden files)

**Evidence of non-use by mork-metta:**
- Not referenced in `Cargo.toml`
- Not referenced in `build/main.rs`
- Not referenced in `doclog.config.pl` (which references `INDEX.dj`, `src/lib/`, `learn/`, and `logo/` — but not `wambook/`)
- Not referenced in any Rust source file

**Consumer impact:** None. This is a standalone PDF documentation book and errata file.

**Risk:** Low. Not compiled, not loaded, not referenced by any build or test process.

---

### 6. `Dockerfile` — RETAIN with its CI workflow

**Path:** `/home/hi-z-k/Projects/WAM-Core/Dockerfile`

**Evidence of non-use by mork-metta:**
- Not referenced in `Cargo.toml`
- Not referenced in `build/main.rs`
- Referenced only in a comment in `.github/dependabot.yml:33` (`# Look for a `Dockerfile` in the `root` directory`)
- Not used by mork-metta's build or test pipeline

**Evidence:** `.github/workflows/docker-publish.yml` builds this Dockerfile. Removing only the file would break WAM-Core's own image publishing workflow.

**Decision:** Keep the Dockerfile and Docker publish workflow together.

---

### 7. `flake.nix` / `flake.lock` — Upstream Nix package definition

**Path:** `/home/hi-z-k/Projects/WAM-Core/flake.nix`, `/home/hi-z-k/Projects/WAM-Core/flake.lock`

**Evidence of non-use by mork-metta:**
- Not referenced in `Cargo.toml`
- Not referenced in `build/main.rs`
- Not referenced in any Rust source file or CI config
- mork-metta uses `Cargo.toml` git dependency, not Nix

**Consumer impact:** None. mork-metta does not use Nix to build wam-core.

**Risk:** Low. Removing Nix files only affects Nix users of upstream Scryer Prolog.

---

### 8. `scryer-prolog.wxs` — Upstream Windows installer (WiX)

**Path:** `/home/hi-z-k/Projects/WAM-Core/scryer-prolog.wxs`

**Evidence of non-use by mork-metta:**
- Not referenced in `Cargo.toml`
- Not referenced in `build/main.rs`
- Not referenced in any Rust source file or CI config
- References `target/release/scryer-prolog.exe` (the upstream CLI binary, candidate #1)

**Consumer impact:** None. mork-metta does not build Windows installers.

**Risk:** Low. Only affects Windows packaging of upstream Scryer Prolog.

---

### 9. `.github/` — RETAIN: WAM-Core CI and release workflows

**Path:** `/home/hi-z-k/Projects/WAM-Core/.github/`

**Files:** `workflows/ci.yml`, `workflows/docker-publish.yml`, `dependabot.yml`, `actions/setup-rust/` (action.yml, cleanup.sh)

**Evidence:** `.github/workflows/ci.yml` runs WAM-Core tests, clippy and packaging; its CLI and `tests-pl` dependencies are described above. The Docker publish workflow consumes `Dockerfile`.

**Consumer impact:** These workflows validate and publish WAM-Core itself, even though mork-metta has its own CI.

**Decision:** Keep WAM-Core CI, release, and Docker workflows.

---

### 10. `_typos.toml`, `doclog.config.pl`, `clippy.toml` — RETAIN active tool configuration

**Path:** `/home/hi-z-k/Projects/WAM-Core/_typos.toml`, `/home/hi-z-k/Projects/WAM-Core/doclog.config.pl`, `/home/hi-z-k/Projects/WAM-Core/clippy.toml`

**Evidence of non-use by mork-metta:**
- Not referenced in `Cargo.toml`
- Not referenced in `build/main.rs`
- `doclog.config.pl` configures documentation generation for upstream Scryer Prolog (references `INDEX.dj`, `src/lib/`, `learn/`, `logo/`)
- `_typos.toml` configures spell checking
- `clippy.toml` configures clippy lints

**Evidence:** Clippy reads `clippy.toml` automatically and CI runs clippy. `doclog.config.pl` names the inputs for upstream documentation generation. `_typos.toml` is optional local tooling, but removing the whole group would discard active config.

**Decision:** Keep the active configurations; the cleanup below removes only `_typos.toml` after confirming it is not used by CI.

---

## Not Recommended for Removal (still needed)

| Path | Reason |
|------|--------|
| `Cargo.toml` | Defines the `wam-core` crate, features, and dependencies used by mork-metta |
| `Cargo.lock` | Locks dependency versions for reproducible builds |
| `src/lib.rs` | Crate root, public API entry point |
| `src/machine/` | Core WAM machine implementation (used by mork-metta) |
| `src/arena/` | Memory arena (used by machine) |
| `src/lib/` | Prolog standard library modules (auto-included by `build/main.rs`) |
| `benches/` | Referenced in `Cargo.toml` `[[bench]]` sections and `benches/setup.rs` |
| `build/main.rs` | Build script that embeds `src/lib/*.pl` as library modules |
| `tests/` | Rust integration tests (`tests/embedding.rs` referenced in README as minimal example) |
| `INDEX.dj` | Referenced by `doclog.config.pl:2` (`readme_file("INDEX.dj")`) |
| `learn/` | Referenced by `doclog.config.pl:6` (`learn_pages_source_folder("learn")`) |
| `logo/` | Referenced by `doclog.config.pl:11` (`copy_file("logo/scryer.png", ...)`) |
| `README.md` | User-facing documentation (explicitly excluded by task instructions) |

---

## Approved deletions applied

The user approved the reviewed cleanup. After correcting the test/CI references, the deletion set was narrowed to `src/examples/`, `tools/`, `wambook/`, `flake.nix`, `flake.lock`, `scryer-prolog.wxs`, and `_typos.toml`. The CLI, `tests-pl/`, Dockerfile, `.github/`, `doclog.config.pl`, and `clippy.toml` are retained because WAM-Core's own test, CI, or documentation workflows use them. Commit `73b023c9` is pushed to `origin/wam-core`.

**Verification:** `cargo fmt --all -- --check` passed. Full host `cargo test --locked --offline` passed (72 unit, 1 embedding, 3 host-call, 47 Scryer CLI, 4 space-hook; doc tests 0). The first container full-suite attempt failed 11 OS filesystem-operation tests; the writable-container rerun still could not run those OS operations, while its other tests passed. Running the full suite on the host passed, confirming the removed files did not break the WAM-Core test/build workflows.

---

## Files Not in Scope

- `README.md` — Explicitly excluded by task instructions ("Do not change README")
- `src/lib.rs` and all `src/` Rust source — Core library, required by mork-metta
- `Cargo.toml`, `Cargo.lock` — Dependency manifest and lockfile, required
