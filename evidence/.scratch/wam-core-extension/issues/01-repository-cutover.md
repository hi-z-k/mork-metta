# WAM-Core repository and cutover

Type: grilling

## Question

Which Git history should WAM-Core start from? Compare renaming hi-z-k/scryer-prolog and bringing it to the tested patch-set state with creating an independent repository from the pinned snapshot and applied patches. Account for the six local commits ahead of origin/mork-hooks. Decide the repository owner, library layout, dependency pin, and when the setup script and patch series can retire. Keep the patched backend until WAM-Core passes the same golden harness at the current pass baseline. Require a clean checkout build before the dependency cutover.

## Comments

The implementation will start from a clean upstream snapshot. In the local Fork, `master` matches upstream and the GitHub Fork at `47f2c4e7`. The `wam-core` implementation branch starts at that commit. The `mork-hooks` branch retains the six original local commits at `7fd9c12f`. The `mork-metta-patches` branch retains the full seven-patch checkout at `c56b673a`.

### Approved direction

Publish the `wam-core` branch in the existing Fork and rename the repository to `WAM-Core`. Keep the patch branches as backups. Pin the mork-metta dependency to a WAM-Core commit. Once the new backend meets the cutover checks, make the WAM-Core implementation the default branch and retire the patch-based setup.
