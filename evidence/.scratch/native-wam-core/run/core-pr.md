## Summary

- Keep clause installation, query execution and host callbacks in WAM-Core.
- Remove the built-in MeTTa store and the six instructions that used it.
- Make optional features explicit and decode query lists in linear time.
- Replace the long API inventory with a runnable embedding example.

## Evidence

- Previous defaults resolve 320 packages. The minimal build resolves 144, including the root package in both counts.
- All 142 release tests passed. They cover the standalone engine, host callbacks, interchangeable stores and disabled features.
- The README example passed as a Rust documentation test.

## Upgrade

Enable `all-simple-cross,tls,http` to restore the previous set of default features. Integrations that used the internal store must register host callbacks for their storage operations. The previous branch and dependency pin remain available.
