# Swappable space store contract

Type: grilling
Status: resolved
Blocked by: 02

## Question

Define add, remove, and match, including matching variables and nested atoms, answer order, early stop, and rule visibility. Use add and match with a variable through MORK as the first acceptance case. The host selects the store when it creates the machine. Keep the interface open to other stores. Decide how to migrate the existing MORK space tickets once this contract is set.

## Prerequisites

- [Core and extension boundary](02-core-boundary.md)

## Comments

Start with MORK's existing `match_atoms` lookup. A WAM query yields each collected match in turn. Check variable bindings, result order, and the effect of changes to the space. Consider MORK's streaming lookup after the initial integration. Before using it, check whether an early stop such as `once` also stops the store's search.

## Answer

Use the VM and MORK's existing `match_atoms` lookup as the reference. Collect results at the start of each lookup. A change to the space can affect a later lookup. The current lookup keeps its original results. The WAM yields each collected match in turn and preserves the VM's variable bindings and result order.

The first comparison adds two facts to MORK and matches them with a variable. Check that the VM and WAM return the same values in the same order. Test removal and rules next. Consider streaming later, with a check that an early stop also stops store work.

## Rule updates

Use the VM as the reference for rule addition and removal. Compare what a later match sees and what a later function call does after each change.
