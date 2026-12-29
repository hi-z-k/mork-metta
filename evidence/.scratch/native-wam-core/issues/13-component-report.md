# Benchmark against the archived VM
Type: task
Status: claimed

Build the unchanged app and final candidate. Verify the archived VM digest. Measure identical inputs covering startup, fact loading, empty and broad joins, increment, mixed control, search, arithmetic and import. Keep raw timing, memory, output, environment and binary hashes. Exclude divergent results and label unmeasured components. Compare each change with the preceding build and VM.
