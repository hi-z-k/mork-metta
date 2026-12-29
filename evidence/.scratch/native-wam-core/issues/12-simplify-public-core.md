# Make the default branch easy to use

Type: task
Status: claimed
Blocked by: 07, 09

Compare the public `wam-core` branch with the verified candidate before promotion. Use the current default branch name in links.

- Open Core `README.md` with what the library does, the smallest working Cargo dependency and one runnable example that installs a rule, runs a query and reads an answer.
- List optional features, their costs and how to enable them. Include the upgrade command or manifest change for users of previous defaults. Match `Cargo.toml` exactly.
- In `src/lib.rs` and public API docs explain terms, callbacks and query cleanup where used. Move long method lists to API docs. Remove obsolete hook names, internal ticket numbers, experiment labels and MeTTa-only setup from the quick start. Retain attribution, license, error behavior and safety requirements.
- Check examples and CI against defaults, features off and the previous feature set. Flag broken public paths or feature changes for release review. Keep historical records on preserved branches.

Pass when a clean consumer can copy the example, get the documented answer and find optional features without reading implementation files. Run the documentation tests as well.
