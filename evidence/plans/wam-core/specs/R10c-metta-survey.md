# R10c: MeTTa construct survey for the WAM compile

Read-only survey. Sources read: `src/parser.rs`, `src/atom.rs`, `tests/golden_harness.rs`,
the 103 `tests/golden/*.expected` files and their matching `examples/*.metta` inputs.

---

## [x] 1. Rust representation of a parsed MeTTa atom

There are two layers: the parser's `Expr` (what the reader produces) and the evaluator's
`Atom` (what the space stores). Both are enums.

### Parsed form — `parser::Expr`

`src/parser.rs:32-43`:

```rust
/// A parsed but not-yet-compiled MeTTa expression.
#[derive(Clone, Debug, PartialEq)]
pub enum Expr {
    /// A symbolic token: `fib`, `$N`, `+`, `if`, `=`
    Symbol(String),
    /// A string literal: `"hello"`, `"foo bar"`
    Str(String),
    /// An integer literal: `30`, `-1`, `354224848179261915075`
    Number(Numeric),
    /// A parenthesized list: `(fib 30)`, `(+ $N 1)`
    List(Arc<[Expr]>),
}
```

Mapping to the requested categories (all at `src/parser.rs`):

| Category | Variant | Line |
|---|---|---|
| symbol | `Expr::Symbol(String)` | `src/parser.rs:36` |
| variable | `Expr::Symbol` — a `$`-prefixed token, no separate variant | `src/parser.rs:35` |
| grammar / expression | `Expr::List(Arc<[Expr]>)` | `src/parser.rs:42` |
| integer | `Expr::Number(Numeric::Int(..))` | `src/parser.rs:40`, `src/parser.rs:216-218` |
| string | `Expr::Str(String)` | `src/parser.rs:38` |

Top-level forms are split into definitions vs runnables by `src/parser.rs:23-30`:

```rust
/// A top-level form in a MeTTa file.
#[derive(Clone, Debug)]
pub enum TopForm {
    /// A function definition: `(= (head ...) body)`
    Definition(Expr),
    /// A runnable expression: `!(expr)`
    Runnable(Expr),
}
```

### Runtime form — `atom::Atom`

`src/atom.rs:161-180`:

```rust
#[derive(Clone, Debug)]
pub enum Atom {
    /// A symbolic name: function names, variable names (with $ prefix), data symbols.
    /// Stored as a highly-optimized interned symbol (8 bytes) so cloning is zero-cost
    /// and comparisons are instant. Avoids allocating Arcs for identical symbols.
    Sym(Symbol),
    /// A string literal value, distinct from symbols.
    /// `"hello"` in source → `Str("hello")`, NOT equal to symbol `hello`.
    Str(Arc<str>),
    /// An arbitrary-precision integer or decimal.
    Num(Numeric),
    /// An S-expression — ordered list of atoms. Arc-shared so clone is O(1).
    /// Carries a precomputed `has_var` bit (see `ExprData`).
    Expr(Arc<ExprData>),
    /// An anonymous function created by `|->`. Boxed to keep Atom at 32 bytes.
    Closure(Box<ClosureData>),
    /// A grounded value from the host language (e.g. a Python object).
    /// Wrapped in Arc so cloning is O(1). Requires the `Grounded` trait.
    Gnd(Arc<dyn Grounded>),
}
```

Supporting declarations:

- `Numeric` (integer vs exact decimal) — `src/atom.rs:13-19`:
  ```rust
  #[derive(Clone, Debug)]
  pub enum Numeric {
      /// Arbitrary-precision signed integer.
      Int(IBig),
      /// Arbitrary-precision signed decimal (exact, no NaN/Inf).
      Dec(DBig),
  }
  ```
- `ExprData`, the backing store for `Atom::Expr` — `src/atom.rs:123-127`:
  ```rust
  #[derive(Debug)]
  pub struct ExprData {
      has_var: bool,
      items: Box<[Atom]>,
  }
  ```
  It derefs to `[Atom]` (`src/atom.rs:144-150`), so `Atom::Expr` is read as a slice.
- Variables have no dedicated variant. `src/atom.rs:70-71`:
  > `/// Variables like `$N` are represented as `Sym("$N")` at the parsing stage and`
  > `/// are replaced by their values from the environment during evaluation.`
  `Atom::is_open` detects them by the `$` prefix (`src/atom.rs:288-294`).
- Two reader entry points exist: `parse_forms` builds `Expr` (`src/parser.rs:143-180`),
  while `parse_atom_bytes` builds `Atom` directly without an `Expr` intermediate
  (`src/parser.rs:312-409`).

Caveat found while reading: the module doc at `src/parser.rs:12` says
`/// No string literals, no quoting, no dotted pairs.` but the enum has `Expr::Str`
(`src/parser.rs:37-38`) and the reader handles quoted strings
(`src/parser.rs:203-206`, `src/parser.rs:356-394`). The doc comment is stale; the code
supports strings.

---

## [x] 2. Distinct head symbols in the golden `.metta` files

Corpus: the 103 `tests/golden/*.expected` names that have a matching `examples/<name>.metta`
(all 103 do). Each file was processed by removing double-quoted strings, stripping `;`
comments, joining lines, then extracting the token right after `(`:

```sh
sed -E 's/"[^"]*"//g' FILE | sed -E 's/;.*$//'
# ... joined, then:
grep -oP '\(\s*\K[^\s()]+' | sort | uniq -c | sort -rn
```

Totals: 3011 token-headed `(` occurrences, 401 distinct head tokens, of which 18 are
numeric literals (187 occurrences, e.g. `(1 2 3)` list data) and 383 are non-numeric.
Runnable forms were counted separately with `grep -o '!('`: **317** occurrences.

The spec caps the table at 40 rows, so below is every head token with **>= 14**
occurrences (39 symbols) plus the `!` runnable prefix, which is 40 rows. The other
344 distinct heads each occur <= 13 times.

| # | Head | Count | Note |
|---:|---|---:|---|
| 1 | `!` | 317 | runnable prefix `!(...)`, not a token after `(` |
| 2 | `test` | 288 | golden assertion wrapper |
| 3 | `=` | 265 | rule / definition form |
| 4 | `+` | 76 | arithmetic |
| 5 | `S` | 66 | Peano data constructor |
| 6 | `collapse` | 66 | |
| 7 | `if` | 63 | |
| 8 | `f` | 61 | example function name |
| 9 | `match` | 49 | |
| 10 | `let` | 46 | |
| 11 | `a` | 41 | example symbol/function |
| 12 | `add-atom` | 38 | |
| 13 | `num` | 37 | |
| 14 | `fib` | 37 | |
| 15 | `g` | 36 | |
| 16 | `superpose` | 35 | |
| 17 | `foo` | 34 | |
| 18 | `\|->` | 34 | lambda |
| 19 | `==` | 33 | |
| 20 | `-` | 30 | |
| 21 | `->` | 29 | type arrow |
| 22 | `stv` | 26 | PLN truth value |
| 23 | `$x` | 26 | variable-headed application |
| 24 | `cons` | 25 | list data constructor |
| 25 | `:` | 25 | type declaration |
| 26 | `let*` | 23 | |
| 27 | `$f` | 23 | variable-headed application |
| 28 | `friend` | 22 | |
| 29 | `<` | 22 | |
| 30 | `bar` | 20 | |
| 31 | `*` | 19 | |
| 32 | `case` | 17 | |
| 33 | `quote` | 15 | |
| 34 | `once` | 15 | |
| 35 | `link` | 15 | |
| 36 | `=alpha` | 15 | |
| 37 | `prime?` | 14 | |
| 38 | `myfunc` | 14 | |
| 39 | `foldall` | 14 | |
| 40 | `add-atom-no-duplicate` | 14 | |

Notable heads below the cutoff, for translator triage: `and` 13, `empty` 13,
`remove-atom` 13, `length` 12, `reduce` 5, `or` 3, `chain` 3, `car-atom` 1,
`cdr-atom` 1, `cons-atom` 1, `is-member` 1, `map-atom` 1, `println!` 1, `bind!` 1.

---

## [x] 3. Three real `(= (f $x ...) body)` rules from the goldens

### 3a. Recursive — `fib`

`examples/fib.metta:1-5`:

```metta
(= (fib $N)
   (if (< $N 2)
       $N
       (+ (fib (- $N 1))
          (fib (- $N 2)))))
```

Two recursive calls in the body (`examples/fib.metta:4-5`) under `+`; the guard is a
nested `if` (`examples/fib.metta:2`). The golden runs it at
`examples/fib.metta:7`: `!(test (fib 30) 832040)`.

### 3b. Data constructor — `cons` (the goldens use lowercase `cons`, not `Cons`)

`examples/listhead.metta:2-5`:

```metta
(= (len ()) 0)
(= (len (cons $Head $Tail))
   (let $N0 (len $Tail)
        (+ $N0 1)))
```

`cons` is the list constructor, matched in the rule head at `examples/listhead.metta:3`;
the base case matches the empty list `()` at line 2. A nested-constructor variant is
`examples/nestedcons.metta:1-2`:

```metta
(= (f (cons $a (cons $b $L)))
   $b)
```

There is no capital-C `Cons` anywhere in `examples/*.metta`; case-sensitive
`grep -rn '\bCons\b' examples/*.metta` returns no matches, while the lowercase
constructor `cons` occurs 25 times as a head token. The golden equivalent of the
requested "Cons" example is therefore this lowercase `cons` rule.

### 3c. `if` — `factorial`

`examples/factorial.metta:1-4`:

```metta
(= (facF $n)
   (if (== $n 0)
       1
       (* $n (facF (- $n 1)))))
```

Guarded recursion: `if` at line 2, recursive call `(facF ...)` at line 4.
Golden: `examples/factorial.metta:6` `!(test (facF 10) 3628800)`.

---

## [x] 4. Golden expected output for `!(fib 10)` and a Cons list

### 4a. `!(fib 10)`

**No golden contains `!(fib 10)`.** `grep -rn "fib 10\b" examples/*.metta` finds
nothing; the only hits repo-wide are an obsolete translator note
(`plans/wam-core/specs/T3-translator.OBSOLETE.md:123`), the R10c spec itself, and issue
text under `.scratch/`. Therefore there is no golden line to quote for that exact call;
I am not inventing one.

What the goldens do establish:

- The nearest fib golden checks through `test`, `examples/fib.metta:7`:
  `!(test (fib 30) 832040)`, with `tests/golden/fib.expected:1-2`:
  ```
  # source: test-verdict + hyperon-0.2.10
  [true]
  ```
- Other fib goldens use `fib 100`: `examples/fibsmart.metta:9`
  `!(test (fib 100) 354224848179261915075)`, likewise `[true]`
  (`tests/golden/fibsmart.expected:2`).
- The output format for a **bare** runnable is `[<result sexpr>]`. Example:
  `examples/spaces2.metta:6` is `!(bar 42)`, and `tests/golden/spaces2.expected:2`
  is `[(bar 42)]`; line 3 is `[(bar 43)]` for `examples/spaces2.metta:7`.
  The harness reads expected lines, filters `#` comments
  (`tests/golden_harness.rs:69-75`) and compares stdout lines wrapped as `[..]`
  (`tests/golden_harness.rs:118-137`).

So a bare `!(fib 10)` would print one `[<sexpr>]` line in this format, but the concrete
line is **not** backed by any golden in this repo, hence it is not asserted here.

### 4b. Cons list

Golden assertion for a cons cell, `examples/listhead.metta:10`:

```metta
!(test (cons 42 ()) (42))
```

Expected output `tests/golden/listhead.expected:4`:

```
[true]
```

The three `[true]` lines in `tests/golden/listhead.expected:2-4` correspond, in order,
to the three tests at `examples/listhead.metta:7-10` (the `let`-destructuring test,
`len`, then the `(cons 42 ())` test). The bare-list rendering convention is visible in
`tests/golden/spaces2.expected:2`, `[(bar 42)]`, for the bare call at
`examples/spaces2.metta:6`. There is no golden with a bare `cons` result line.

---

## STATUS

STATUS: DONE

FILES CHANGED:
- `plans/wam-core/specs/R10c-metta-survey.md` (created; no other file touched;
  `plans/` is gitignored per `.gitignore:21`, so `git status` stays clean)

COMMANDS RUN:
- `ls`/`grep`/`sed`/`awk`/`sort`/`uniq` over `src/`, `examples/`, `tests/golden/`
- `grep -oP '\(\s*\K[^\s()]+'` head-symbol census over the 103 golden `.metta` inputs
- `grep -o '!('` runnable-form count
- `git status --porcelain` before writing (clean tree)

TESTS: none

BLOCKERS:
- Literal `!(fib 10)` does not exist in any golden, so its exact golden output cannot
  be quoted. Nearest evidence is `examples/fib.metta:7` (`fib 30`) plus the
  `[<sexpr>]` runnable format at `tests/golden/spaces2.expected:2`.
- Literal capital-C `Cons` does not occur in the goldens; the constructor used is
  lowercase `cons` (`examples/listhead.metta:3`, `examples/nestedcons.metta:1`).

NEXT ACTION:
- Consume this survey in the WAM translator work. If an exact `!(fib 10)` golden line
  is required, add a new golden case (out of scope for this read-only task).
