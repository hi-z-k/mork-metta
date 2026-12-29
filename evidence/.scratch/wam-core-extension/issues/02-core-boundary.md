# Core and extension boundary

Type: grilling
Status: resolved

## Question

Which parts belong to the Core, the MeTTa extension, and the MORK extension? Define which parts of the WAM state each can access, what the host registers, and what remains private. Use a standalone Core build and the mork-metta host as acceptance cases.

## Answer

WAM-Core is a standalone library. The mork-metta WAM backend integrates MeTTa and MORK with it. The Core has no dependency on either integration.

The host chooses the store in its code when it creates the WAM machine. The interface must permit another store. The first implementation uses MORK as its acceptance case.

A new or changed store is selected by creating a machine with that store. The details of add, remove, and match belong to [Swappable space store contract](03-store-contract.md).

## Comments

Keep the first public API small and stable. It must cover machine creation, host registration, store selection, and query execution as needed by mork-metta. A second integration is not a release requirement. Use stable interfaces for the supported host operations and keep internal heap and instruction details private until their contracts are specified.
