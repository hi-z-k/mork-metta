# T36a answers — hyperpose dispatch and find-divisor stack overflow

Research only. No file under `src/` was edited. `target/release/mork-metta` was rebuilt
twice for the experiments below (once with `--features wam`, once the old no-feature
binary was already gone).

**TL;DR: both reported symptoms have the same root cause — the release binary used for
the runs was built WITHOUT `--features wam` (`Cargo.toml:9` has `default = []`). The
`--wam` branch in `src/main.rs` is behind `#[cfg(feature = "wam")]` (`src/main.rs:20`),
so the flag was silently ignored and every run went through the default CEK engine.**

---

## Q1. Why `hyperpose` did not reach the lowering table

### Reproduction and root cause

With a no-WAM build, these two commands produce **identical** output, which proves
`--wam` is ignored:

```sh
target/release/mork-metta --wam /tmp/opencode/t36a/b.metta   # !(test (collapse (superpose (1 2))) (1 2))
target/release/mork-metta       /tmp/opencode/t36a/b.metta
# both: is (1 2), should (1 2). ✅
#       true
```

The trailing `true` (not `[true]`) is the default backend's `Runtime::load_file` output
(`src/main.rs:53-58`), not `wam::run_source`'s `[...]` line format
(`src/wam/mod.rs:189-191`). With a WAM-enabled build the same file prints `[true]`.

Why the flag is ignored:

- `Cargo.toml:9` — `default = []`
- `Cargo.toml:14` — `wam = ["dep:scryer-prolog"]`
- `src/main.rs:20-21` — the whole `--wam` branch is inside `#[cfg(feature = "wam")]`:
  ```rust
  #[cfg(feature = "wam")]
  if args.iter().any(|a| a == "--wam") {
  ```
- `src/main.rs:26` — `match mork_metta::wam::run_source(&src) {`

The T36a build line omitted `--features wam`, so `src/main.rs:20-38` was not compiled
in. Control fell through to `src/main.rs:47-62` (default CEK path, thread `eval-worker`).
There, `hyperpose` is not a recognised form, so it is evaluated as an inert call and
returns `(hyperpose (2 4))`; `collapse` then collects that as `((hyperpose (2 4)))`.

### Every place in `src/` that names `superpose` or `collapse`

| Location | Role | Decides `--wam` lowering? |
|---|---|---|
| `src/wam/lower.rs:85` (`superpose`), `:86` (`collapse`), `:87` (`hyperpose`) | `BUILTINS` dispatch table, consulted by `Lowerer::body` at `src/wam/lower.rs:255-258` | **Yes — this is the only WAM decision point. `hyperpose` is already present at line 87.** |
| `src/eval/machine/vm/compiler.rs:298` (`collapse`), `:303` (`superpose`) | CEK VM compiler special forms; no `hyperpose` arm | No for WAM, but **this is the list that actually ran** and made `hyperpose` inert |
| `src/func.rs:553-554` and `src/func.rs:592-593` | `expr_weight` and `is_pure_expr_inner` effect/weight classification only | No — metadata, never dispatches or lowers |
| `src/wam/prelude.pl:41` (`rt_special_`), `:54-55` (`rt_`) | Dynamic `eval_p` fallback for expressions built at run time (used by `eval`, higher-order calls) | No — not consulted for statically lowered calls |
| `src/wam/prelude.pl:274-275` | `hyperpose_/2` helper used by the lowered goal | No — runtime support, not dispatch |
| `src/wam/lower.rs:974` | `b_hyperpose` fallback to `b_superpose` when the argument is not a literal list | No — internal fallback |
| `src/wam/mod.rs:47`, `src/eval/machine/vm/run.rs:966` | comments | No |

The actual WAM decision is a single lookup:

`src/wam/lower.rs:255-258`
```rust
            if let Some((_, f)) = BUILTINS.iter().find(|(n, _)| *n == h.as_str())
                && f(self, h, rest, out, goals)?
            {
                return Ok(());
            }
```
with `hyperpose` already registered at `src/wam/lower.rs:87`:
```rust
    ("hyperpose", |l, h, r, o, g| l.b_hyperpose(h, r, o, g)),
```

### Exact one-line fix

Add the missing feature to the build line (this is the whole fix for the reported
symptom):

```sh
RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo build --release --features wam
```

Verified after this rebuild: `--wam /tmp/opencode/t36a/b.metta` prints `[true]`
(WAM path), and `--wam /tmp/opencode/t36a/a.metta` no longer returns inert
`(hyperpose ...)` data — it reaches `b_hyperpose`.

### Follow-up issue after the feature fix (separate, do not conflate)

`--wam /tmp/opencode/t36a/a.metta` now reaches the lowering but fails because the
prelude helper is unavailable:

```
Error: Compound("error", [Compound("existence_error", [Atom("procedure"),
       Compound("/", [Atom("call_with_inference_limit"), Integer(3)])]), ...])
```

`src/wam/prelude.pl:275` calls `call_with_inference_limit/3`, which is defined in
Scryer's `library(iso_ext)` (`/home/hi-z-k/Projects/scryer-prolog/src/lib/iso_ext.pl:228`),
and `src/wam/prelude.pl` does not import it. Separate one-line fix if `hyperpose` is to
actually run:

```prolog
:- use_module(library(iso_ext)).
```

(That is outside Q1's dispatch question; Q1's answer is the `--features wam` build flag.)

---

## Q2. Is the lowered `find-divisor` tail recursive, and why does the Rust stack overflow?

### The lowered `find-divisor` IS tail recursive

The source recursion (`examples/hyperpose_primes.metta:1-6`) is:

```metta
(= (find-divisor $n $test-divisor)
   (if (> (* $test-divisor $test-divisor) $n)
       $n
       (if (== 0 (% $n $test-divisor))
           $test-divisor
           (find-divisor $n (+ $test-divisor 1)))))
```

`b_if` (`src/wam/lower.rs:443-479`) lowers each `if` to a Prolog if-then-else via
`if_then_else`:

`src/wam/lower.rs:458-462`
```rust
                goals.push(if_then_else(
                    Term::Compound("==".into(), vec![cv, atom("True")]),
                    conjunction(then_goals),
                    conjunction(else_goals),
                ));
```

`src/wam/lower.rs:1384-1388`
```rust
fn if_then_else(cond: Term, then: Term, els: Term) -> Term {
    Term::Compound(
        ";".into(),
        vec![Term::Compound("->".into(), vec![cond, then]), els],
    )
}
```

The recursive `find-divisor` call is the last expression of the innermost else. A call
to a defined function is emitted by `Lowerer::body` as its own final goal
(`src/wam/lower.rs:305-307`):

```rust
            } else if self.defs.contains_key(h) {
                args.push(out.clone());
                goals.push(Term::Compound(h.clone(), args));
```

and `conjunction` preserves ordering with the last goal in final position
(`src/wam/lower.rs:1405-1410`):

```rust
pub(super) fn conjunction(mut goals: Vec<Term>) -> Term {
    let mut acc = goals.pop().unwrap_or_else(|| Term::Atom("true".into()));
    while let Some(g) = goals.pop() {
        acc = Term::Compound(",".into(), vec![g, acc]);
    }
    acc
}
```

So the generated clause ends in `( C1 -> T1 ; ( C2 -> T2 ; find-divisor(...) ) )`: the
recursive call is a true last call. The WAM performs last-call optimisation, so it runs
in constant Prolog local stack.

Verified with the WAM-enabled build and the exact defs plus `!(prime? 5421844300001)`:

```
target/release/mork-metta --wam /tmp/opencode/t36a/prime.metta
[True]          # exit 0
```

### Why the reported run overflowed the Rust stack

The message names `eval-worker`, and that thread exists only in the default CEK path:

`src/main.rs:47-49`
```rust
    let builder = std::thread::Builder::new()
        .name("eval-worker".into())
        .stack_size(8 * 1024 * 1024);
```

The `--wam` branch (`src/main.rs:20-38`) runs on the main thread and returns before this
builder. Therefore the overflow report is itself proof that the WAM path was not active
(same feature gap as Q1).

Reproduced with the same rebuilt binary and `/tmp/opencode/t36a/prime.metta`:

- without `--wam` → `thread 'eval-worker' (...) has overflowed its stack`,
  `fatal runtime error: stack overflow, aborting`, exit 134;
- with `--wam` → `[True]`, exit 0.

`gdb` on the failing default-path run shows the SIGSEGV is not in clause evaluation at
all; it is repeated **recursive `Drop` of the environment chain**:

```
#10 alloc::sync::{impl#42}::drop<mork_metta::env::EnvNode, ...>
#13 core::ptr::drop_glue<mork_metta::env::EnvNode>
#15 alloc::sync::Arc<mork_metta::env::EnvNode, ...>::drop_slow
#16 alloc::sync::{impl#42}::drop<mork_metta::env::EnvNode, ...>
#18 core::ptr::drop_glue<mork_metta::env::Env>
#20 core::ptr::drop_in_place<mork_metta::env::EnvNode>
#21 alloc::sync::Arc<mork_metta::env::EnvNode, ...>::drop_slow
...
```

`Env` is an `Arc`-wrapped linked list:

`src/env.rs:22-34`
```rust
pub(crate) enum EnvNode {
    Empty,
    Cons {
        name: Arc<str>,
        value: Arc<Atom>,
        next: Env,
    },
    Link { prefix: Env, base: Env },
}
```

`src/env.rs:77`
```rust
pub struct Env(pub(crate) Arc<EnvNode>);
```

`n = 5421844300001` needs about 2.33M divisor steps, so the CEK path builds a ~2.33M-link
environment chain on the heap. Dropping that chain recurses one native frame per link
(`Arc::drop_slow` → `EnvNode` drop glue). The 8 MB `eval-worker` stack dies inside that
drop recursion — the Prolog heap/WAM stack is not involved, and the lowered WAM clause
never grows either.

### Exact one-line fix

Use the WAM build/run for this workload (same fix as Q1), which is what avoids the
CEK `Env` chain entirely:

```sh
RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo build --release --features wam \
  && target/release/mork-metta --wam examples/hyperpose_primes.metta
```

If the default CEK path must survive this depth, the real fix is a non-recursive
`Drop for EnvNode` (iterative unlinking), which is not a one-line change and is outside
this read-only task.

---

## Experiment summary

| Command | Result |
|---|---|
| `target/release/mork-metta --wam a.metta` (pre-WAM build) | `is ((hyperpose (2 4))), should (2 4). ❌` + `true` |
| `target/release/mork-metta b.metta` (pre-WAM build) | identical output → `--wam` ignored |
| `cargo build --release --features wam` | exit 0 |
| `target/release/mork-metta --wam b.metta` (post-build) | `[true]` → WAM path active |
| `target/release/mork-metta --wam prime.metta` | `[True]`, exit 0 → tail recursion works |
| `target/release/mork-metta prime.metta` | `thread 'eval-worker' has overflowed its stack`, exit 134 |
| `gdb ... prime.metta` | SIGSEGV inside recursive `Arc<EnvNode>` drop |
