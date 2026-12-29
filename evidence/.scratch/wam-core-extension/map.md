# WAM-Core and swappable extensions

Label: wayfinder:map

## Destination

An ADR, an Extension API spec, and ordered build tickets for WAM-Core, the self-maintained Scryer Fork. The spec defines how mork-metta uses the library with MeTTa and MORK, and how a host selects a store. The build tickets include a final performance comparison with the VM backend.

## Notes

Use the root glossary and the local Markdown tracker. The approved direction is a pure WAM Core with separate extensions and a focus on speed. WAM-Core is the chosen name for the Fork. The WAM backend still builds from the pinned Scryer checkout with local patches. Use the golden harness and the recorded step-cost measurements when setting acceptance criteria.

## Decisions so far

- [Core and extension boundary](issues/02-core-boundary.md) — WAM-Core is a library. mork-metta integrates MeTTa and MORK and selects the store when it creates the machine.

- [Swappable space store contract](issues/03-store-contract.md) — Use the VM lookup behavior and test matching two MORK facts with a variable first.

## Not yet specified

- The exact source files and signatures for the first extension. They depend on the agreed Core boundary and store contract.
- The extension compatibility policy. It depends on which parts of the API third parties use.

## Out of scope

- Building the new Core or cutting over the dependency during this planning effort.
- Implementing a garbage collector, tuning hyperpose, and continuing the step-cost experiments.
