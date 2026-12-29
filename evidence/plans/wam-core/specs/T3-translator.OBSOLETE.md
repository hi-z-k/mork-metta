# T3: MeTTa → Prolog translator + WAM runner (stage 1: text consult)

Repo: /home/hi-z-k/Projects/mork-metta, branch `feat/wam-core`.
Build: `RUSTC_BOOTSTRAP=1 cargo ... --features wam` (MORK needs this on stable). Use `herdr-heavy` for builds/tests.
Scryer API (dependency `scryer_prolog`, local path ../scryer-prolog): `MachineBuilder::default().build()`,
`m.consult_module_string("user", text)`, `m.run_query("Goal.")` → iterator of `Result<LeafAnswer, Term>`;
`LeafAnswer::LeafAnswer { bindings: BTreeMap<String, Term>, .. }`. `Term` variants: Integer, Rational, Float, Atom, String, List, Compound, Var. Read `../scryer-prolog/src/machine/lib_machine/mod.rs` lines 25–160 for exact shapes.
Stage 1 sends Prolog *text*. Stage 2 (later, fork hook H1) will send terms. So keep "build clause" separate from "render text".

## Files (create all, all behind `#[cfg(feature = "wam")]`)
1. `src/lib.rs`: add `#[cfg(feature = "wam")] pub mod wam;` after `pub mod trace;`. Nothing else.
2. `src/wam/mod.rs`: `pub mod translate; pub mod print;` plus `WamRuntime`.
3. `src/wam/translate.rs`: the translator.
4. `src/wam/prelude.pl`: runtime support, loaded with `include_str!`.
5. `src/wam/print.rs`: `scryer_prolog::Term` → MeTTa text.
6. `src/main.rs`: `--wam` flag.
7. `tests/wam_golden.rs`: golden comparison.

## Naming rules (exact)
- MeTTa function `f` with n args → Prolog predicate `'m_f'/(n+1)`, last arg = result. ALWAYS add the `m_` prefix (avoids clashes with Prolog builtins like `append`).
- MeTTa variable `$x` → Prolog var `V<k>`, k from a per-clause `HashMap<String, usize>` in first-seen order. Temps → `T<k>` from a per-clause counter. The head result var is `R`.
- Symbol → atom, ALWAYS single-quoted: `'fib'`. Escape `\` → `\\`, `'` → `\'`, newline → `\n`.
- Integer → decimal text (e.g. `-5`, `354224848179261915075`). Decimal (`Numeric::Dec`) → its text, and add `.0` if it has no `.`.
- MeTTa string `"ab"` → `'$str'("ab")`. Escape `\` and `"`. (This wrapper stops `(a b)` and `"ab"` from looking the same as char lists.)
- Expression `(e1 .. en)` → Prolog list `[e1,..,en]`. `()` → `[]`.
- `enc(e)` = the data encoding above, applied recursively. Use it for patterns and unevaluated data.

## Translator API (translate.rs)
```rust
pub struct Program { pub clauses_text: String, pub queries: Vec<String> } // each query = one goal text, no final '.'
pub fn translate_source(src: &str) -> Result<Program, String>;
```
Steps in `translate_source`:
1. `crate::parser::parse_forms(src)` (check the real signature in src/parser.rs; map its error to String).
2. Pass 1: set `F: HashSet<(String, usize)>`. For each `TopForm::Definition(Expr::List([Symbol("="), List([Symbol(f), args..]), _body]))` insert `(f, args.len())`. A 0-arity head `(= foo body)` with `foo` a Symbol inserts `(foo, 0)`.
3. Pass 2: for each `=` definition build one clause `'m_f'(enc(a1),..,enc(an),R) :- <goals>, R = <val>.` Group clauses by (name, arity) in first-appearance order. Keep file order inside a group. Emit all groups contiguously (no discontiguous warnings).
4. EVERY `TopForm::Definition` (including `=` ones) also emits a fact `'$space'(enc(form)).` All space facts go after the function clauses.
5. Each `TopForm::Runnable(e)`: query text = `findall(Q, (<goals for e>, Q = <val>), Rs)`. Use one fresh clause context for each query. The runner reads binding `Rs`.
6. Text order: prelude is NOT in `clauses_text`; the runner consults it separately first.

## Core: `fn val(&mut self, e: &Expr, out: &mut Vec<String>) -> String`
It returns a term text whose value is e's result, and it pushes the needed goals into `out`. A body is `goals.join(", ")`; an empty body is `true`.
Let `T` = a fresh temp. Rules, checked in this order (n = number of args, `a1..an` = args):
| e | goals pushed | returns |
|---|---|---|
| Var `$x` | — | `V<k>` |
| Number, Str | — | literal |
| Symbol `Empty` | `fail` | `[]` |
| Symbol s with (s,0) ∈ F | `'m_s'(T)` | T |
| other Symbol | — | `'s'` |
| `()` | — | `[]` |
| `(if c t e)` | `vc = val(c)`; then `( vc == 'True' -> G_t, T = v_t ; G_e, T = v_e )`, where G_x/v_x come from translating x into a *separate* goal list | T |
| `(if c t)` | same, else-branch = `fail` | T |
| `(let p v b)` | `vv = val(v)`; `enc(p) = vv`; then val(b) | val(b) |
| `(let* ((p1 v1) .. ) b)` | rewrite as nested `let`, then as above | |
| `(superpose (b1..bk))` | `( G1, T = v1 ; .. ; Gk, T = vk )`; k = 0 → `fail` | T |
| `(collapse x)` | `findall(X, (Gx, X = vx), T)` with X a fresh temp | T |
| `(case x ((p1 b1) .. (pk bk)))` | `vx = val(x)`; `( enc(p1) = vx -> G1, T = v1 ; .. ; fail )` | T |
| `(test a b)` | `findall(X,(Ga,X=va),L)`; `( L=[S] -> A=S ; A=L )`; `Gb`; `( A == vb -> T='true' ; T='False' )`; also `format(user_error, "is ~w, should ~w. ~w~n", ...)` is optional | T |
| `(quote x)` | — | `['quote',enc(x)]` |
| `(match s p t)` | `'$space'(enc(p))` (ignore s), then val(t) | val(t) |
| `(add-atom s x)` | `assertz('$space'(enc(x)))` | `[]` |
| `(remove-atom s x)` | `( retract('$space'(enc(x))) -> true ; true )` | `[]` |
| `(+ a b)` `-` `*` `/` | `A=val(a), B=val(b)`, `T is A op B` | T |
| `(% a b)` | `T is A mod B` | T |
| `(< a b)` `>` `<=` `>=` | `( A op B -> T='True' ; T='False' )`, with `<=` → `=<` | T |
| `(== a b)` | `( A == B -> T='True' ; T='False' )` | T |
| `(and a b)` | `( A=='True', B=='True' -> T='True' ; T='False' )` | T |
| `(or a b)` | `( (A=='True' ; B=='True') -> T='True' ; T='False' )` | T |
| `(not a)` | `( A=='True' -> T='False' ; T='True' )` | T |
| `(h a1..an)`, h Symbol, (h,n) ∈ F | `Xi = val(ai)` for each i; `'m_h'(X1..Xn, T)` | T |
| `(h a1..an)`, any other head (Symbol not in F, Var, or List) | `H = val(h)`; `Xi = val(ai)`; `'$apply'(H, [X1..Xn], T)` | T |
Special forms match only with the exact arg count shown. With another count they fall through to the generic rows.

## prelude.pl (exact)
```prolog
:- use_module(library(lists)).
:- dynamic('$space'/1).
'$apply'(F, Args, R) :-
    atom(F), length(Args, N), N1 is N + 1, atom_concat(m_, F, P),
    current_predicate(P/N1), !,
    append(Args, [R], All), G =.. [P|All], call(G).
'$apply'(F, Args, [F|Args]).
```

## print.rs
`pub fn metta_results(t: &Term) -> String`: t must be a `Term::List` of results → `[r1, r2]` joined by `", "`; empty list → `[]`.
`fn metta(t: &Term) -> String`:
- `Atom("[]")` or empty `List` → `()`
- Atom → its name, unquoted
- Integer → digits. Float → Rust `{}` format, add `.0` if it is a whole number. Rational → `n/d`.
- `Compound("$str", [s])` → `"` + text + `"`. Here s may be `Term::String` or a char list; handle both.
- List → `(` + items joined by space + `)`
- String → `"` + text + `"` (a fallback, should not happen)
- Var(name) → `$` + name
- other Compound(f, args) → `(f args..)`

## mod.rs: WamRuntime
```rust
pub struct WamRuntime { m: scryer_prolog::Machine }
impl WamRuntime {
  pub fn new() -> Self; // build Machine, consult_module_string("user", include_str!("prelude.pl"))
  pub fn run_source(&mut self, src: &str) -> Result<Vec<String>, String>;
  // translate_source → consult clauses_text → for each query: run_query(q + "."), take the FIRST answer,
  // binding "Rs" → print::metta_results. Ok(False) → "[]". Err(term)/Exception → "[(Error <printed term>)]".
  pub fn run_file(&mut self, path: &str) -> Result<Vec<String>, String>;
}
```
Fully consume or drop the QueryState before the next query.

## main.rs
If args contain `--wam`: under `#[cfg(feature="wam")]` run `WamRuntime::new().run_file(&path)` and print each line; on Err print it to stderr and exit 1. Without the feature: eprintln "built without --features wam" and exit 2. Put this branch BEFORE the existing runtime code, and leave the existing code unchanged.

## Golden harness: already exists, do NOT write it
`tests/golden_harness.rs` (from the test PR) runs every example with `MORK_BACKEND=wam`, which passes `--wam` to the binary.
It writes `tests/golden/STATUS-wam.md` and ratchets on `tests/golden/baseline-wam.txt`.

## Unit tests (in translate.rs `#[cfg(test)]`)
1. `(= (fib $N) (if (< $N 2) $N (+ (fib (- $N 1)) (fib (- $N 2)))))` translates without error, and its clause text starts with `'m_fib'(V0,R) :- `.
2. `!(superpose (1 2 3))` gives a query containing `;`.
And integration tests in `tests/wam_basic.rs` (feature wam), run through `WamRuntime::run_source`:
- `!(+ 1 2)` → `["[3]"]`
- fib def + `!(fib 10)` → `["[55]"]`
- `!(superpose (1 2 3))` → `["[1, 2, 3]"]`
- `!(collapse (superpose (1 2)))` → `["[(1 2)]"]`
- `!(Cons a (Cons b Nil))` → `["[(Cons a (Cons b Nil))]"]`
- `!(let $x (+ 1 1) (* $x 3))` → `["[6]"]`
- `!(quote (a b))` → `["[(quote (a b))]"]` and `!"ab"` → `["[\"ab\"]"]`  (checks that the string encoding is kept)
- `(foo 1) (foo 2)` + `!(match &self (foo $x) $x)` → `["[1, 2]"]`

## Run
`RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --features wam --test wam_basic 2>&1 | tail -n 40`, then `--lib wam`, then
`MORK_BACKEND=wam ... cargo test --features wam --test golden_harness`. Give the pass count. Then write that number to `tests/golden/baseline-wam.txt`.

## DO NOT
- Do not edit `src/eval/`, `src/parser.rs`, `src/builtins/`, `examples/`, `Cargo.toml`, or `tests/golden/*.expected`.
- Do not weaken tests to make them pass. If a wam_basic case fails, report the actual output.
- Do not commit.

## Report (at most 25 lines)
STATUS, FILES CHANGED, wam_basic results (actual output for each failure), wam_golden totals, and the top 5 failure causes grouped by kind.
