# Parity worktree checkpoint

Base commit: `0d57d9f79fa3a27649780e55afa2f803d5b52891`  
Result tree: `2381b92b2a6a0dd186f10411d71f4cdd764fcd8c`

The binary-safe patch captures the tracked changes and the two explicitly selected new source/test files from `fix/wam-golden-parity`. See `paths.tsv` for the file set and `patch.sha256` for its digest. Build artifacts are outside the checkpoint.

To reproduce, start from the base commit in a clean isolated worktree and use `git apply --index /absolute/path/to/parity-working-tree.patch`. Compare `git write-tree` to `tree.txt`. This replay was verified with a temporary Git index. The working index and branch were untouched.

The four numbered patches are a local dry run against the recommended `origin/unstable` base at `dc2dd99`. Applying them in order with a temporary index produced the four trees in `layers.tsv`, ending at the exact checkpoint. Layer three keeps the intertwined bridge and import changes together. Layer four contains only generated WAM golden evidence.

The existing layer one golden status file has six trailing whitespace lines. The replay preserved them to keep the historical tree exact. Per-layer builds and branch creation still need to run once the review target is confirmed.
