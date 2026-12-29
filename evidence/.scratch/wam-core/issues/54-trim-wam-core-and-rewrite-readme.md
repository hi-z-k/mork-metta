# Trim WAM-Core and replace the inherited README

Status: complete
Blocked by: None

WAM-Core has diverged from Scryer Prolog, but its README still describes the upstream project. Review the fork for inherited code, tools, examples, documentation, and build or release files that no longer serve WAM-Core or its consumers.

- Trace candidates through the Core, the Extension API, the MeTTa compiler, the MORK hooks, and the build and test workflows. Record the reason and evidence for each proposed removal. Bring the list back for approval before deleting anything.
- Replace `WAM-Core/README.md` with a guide to the current project. Explain its relationship to Scryer Prolog, what the Core provides, how mork-metta uses the Extension API, and how to build, test, and embed WAM-Core. Preserve upstream attribution and license notices.
- Verify the standalone WAM-Core tests and the mork-metta WAM integration after cleanup. Preserve the 92-case golden baseline.

Acceptance criteria

- Every removal has a reviewed reason, and the supported build, test, and embedding paths still work.
- The README describes the current architecture and contains verified commands.
- The standalone tests and mork-metta WAM integration pass with no golden regressions.

## Progress

The README rewrite and published generic host-call API are at WAM-Core revision `5a87a5c5525f77fe66385784bf067b2b6b417369`. After user approval, cleanup commit `73b023c9` removed the reviewed unused examples, term-drawing tools, WAM book, Nix files, WiX installer, and typo config. The CLI, `tests-pl`, Docker build/workflow, CI, and active tooling remain because standalone tests or project workflows use them. `cargo fmt --all -- --check` passed. Full host `cargo test --locked --offline` passed: 72 unit, 1 embedding, 3 host-call, 47 Scryer CLI, and 4 space-hook tests. The container run exposed 11 OS filesystem-operation failures; the same full suite passed on the host. The integration pins the published Core API and both Python/torch examples pass on VM and WAM; its golden result is 94/103. Candidate evidence and the cross-reference correction are in `../cleanup-candidates.md`.
