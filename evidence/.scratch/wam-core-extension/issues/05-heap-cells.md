# Extension heap cells and memory ownership

Type: grilling
Blocked by: 02

## Question

Decide what extensions must provide for unification, comparison, copying, printing, and tracing references. Use MeTTa expressions and opaque store handles as examples. Specify what a future garbage collector must know about extension cells.

## Prerequisites

- [Core and extension boundary](02-core-boundary.md)

## Comments

Use the existing WAM heap encoding for the first integration. Measure its cost after MORK lookup works. Base the decision about native MeTTa cells and their memory contract on those results.
