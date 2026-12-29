#!/usr/bin/env python3
"""Read-only differential repro runner for Ticket 21 (baseline vs a_only/b_only/a_plus_b)."""
import os
import subprocess
import tempfile

BIN_DIR = "/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket21/benchmark/bin"
BINS = {
    "baseline": os.path.join(BIN_DIR, "mork-metta-baseline"),
    "a_only": os.path.join(BIN_DIR, "mork-metta-a_only"),
    "b_only": os.path.join(BIN_DIR, "mork-metta-b_only"),
    "a_plus_b": os.path.join(BIN_DIR, "mork-metta-a_plus_b"),
}

BIG63 = "1" + "0" * 62
BIG64 = "1" + "0" * 63
NEG_BIG63 = "-" + "1" + "0" * 61
NEG_BIG64 = "-" + "1" + "0" * 62

CASES = [
    ("01_char_lists_vs_term_string", """
        (num Z)
        (num (S Z))
        (num (S (S Z)))
        (α β)
        (🦀 ✨)
        (a)
        (a b)
        ()
        (str_box "SZ")
        (str_empty "")
        !(add-atom &self "hello")
        !(add-atom &self "")
        (= (exists $s $a) (once (match $s $a $a)))
        !(exists &self (num Z))
        !(exists &self (num (S Z)))
        !(exists &self (num (S (S Z))))
        !(exists &self (num (S (S (S Z)))))
        !(exists &self (α β))
        !(exists &self (α γ))
        !(exists &self (🦀 ✨))
        !(exists &self (a))
        !(exists &self (a b))
        !(exists &self ())
        !(exists &self "SZ")
        !(exists &self (str_box "SZ"))
        !(exists &self (str_box (S Z)))
        !(exists &self "hello")
        !(exists &self "")
        !(exists &self (str_empty ""))
    """),
    ("02_prolog_char_lists_pstr_and_digits", """
        (S Z)
        (a b)
        (a b c)
        (a 5)
        (= (exists $s $a) (once (match $s $a $a)))
        !(let $ok (callPredicate (atom_chars SZ $cs)) (exists &self $cs))
        !(let $ok (callPredicate (atom_chars ab $cs)) (exists &self $cs))
        !(let $ok (callPredicate (atom_chars abc $cs)) (exists &self $cs))
        !(let $ok (callPredicate (atom_chars ac $cs)) (exists &self $cs))
        !(let $ok (callPredicate (atom_chars a5 $cs)) (exists &self $cs))
        !(let $ok (callPredicate (atom_chars a5 $cs)) (let $_ (add-atom &self $cs) (exists &self $cs)))
        !(let $ok (callPredicate (atom_codes $d (36))) (let $_ (add-atom &self (a $d)) (exists &self (a $d))))
        !(let $ok (callPredicate (atom_codes $z (0))) (let $_ (add-atom &self (a $z b)) (exists &self (a $z b))))
        !(let $ok (callPredicate (= $p (cons S Z))) (exists &self $p))
    """),
    ("03_symbol_encoding_specials_and_lengths", f"""
        (+42)
        (1_000)
        (007)
        (-0)
        (+0)
        (True)
        (False)
        (a$b)
        ([ ])
        ({"a" * 63})
        ({"a" * 64})
        ({"α" * 31}a)
        ({"α" * 32})
        !(add-atom &self "hello")
        (= (exists $s $a) (once (match $s $a $a)))
        !(exists &self (+42))
        !(exists &self (1_000))
        !(exists &self (007))
        !(exists &self (-0))
        !(exists &self (+0))
        !(exists &self (True))
        !(exists &self (False))
        !(exists &self (a$b))
        !(exists &self ([ ]))
        !(exists &self ({"a" * 63}))
        !(exists &self ({"a" * 64}))
        !(exists &self ({"a" * 63}X))
        !(exists &self ({"α" * 31}a))
        !(exists &self ({"α" * 32}))
        !(let $ok (callPredicate (atom_codes $q (34 104 101 108 108 111 34))) (exists &self $q))
        !(let $ok (callPredicate (atom_codes $t (116 114 117 101))) (exists &self $t))
        !(let $ok (callPredicate (atom_codes $u (84 114 117 101))) (exists &self $u))
        !(let $ok (callPredicate (atom_codes $lb (91 93))) (let $_ (add-atom &self (wrap $lb)) (exists &self (wrap $lb))))
        !(let $ok (callPredicate (atom_codes $d (36 120))) (let $_ (add-atom &self (wrap $d)) (exists &self (wrap $d))))
    """),
    ("04_empty_atom_mork_newvar_aliasing", """
        !(add-atom &self $stored_var)
        (= (exists $s $a) (once (match $s $a $a)))
        !(let $ok (callPredicate (atom_codes $e ()))
              (let $_ (exists &self $e)
                   (callPredicate (atom $e))))
        !(let $ok (callPredicate (atom_codes $e ()))
              (let $r (exists &self $e)
                   (callPredicate (== $r $e))))
    """),
    ("05_numeric_equivalence_and_bigints", f"""
        (n 0)
        (n 1)
        (n -1)
        (n 9223372036854775807)
        (n -9223372036854775808)
        (d 1.5)
        (d 1.50)
        (d 0.0)
        !(add-atom &self (n 1267650600228229401496703205376))
        !(add-atom &self (n -1267650600228229401496703205376))
        !(add-atom &self (b63 {BIG63}))
        !(add-atom &self (b64 {BIG64}))
        !(add-atom &self (nb63 {NEG_BIG63}))
        !(add-atom &self (nb64 {NEG_BIG64}))
        (= (exists $s $a) (once (match $s $a $a)))
        !(exists &self (n 0))
        !(exists &self (n 1))
        !(exists &self (n 1.0))
        !(exists &self (n (+ 0.5 0.5)))
        !(exists &self (n 9223372036854775807))
        !(exists &self (n -9223372036854775808))
        !(exists &self (n 1267650600228229401496703205376))
        !(exists &self (n -1267650600228229401496703205376))
        !(exists &self (b63 {BIG63}))
        !(exists &self (b64 {BIG64}))
        !(exists &self (b64 {BIG63}9))
        !(exists &self (nb63 {NEG_BIG63}))
        !(exists &self (nb64 {NEG_BIG64}))
        !(exists &self (nb64 {NEG_BIG63}9))
        !(exists &self (d 1.50))
        !(exists &self (d (+ 1.0 0.5)))
        !(exists &self (d 0.0))
        !(exists &self (d -0.0))
    """),
    ("06_variables_compounds_0arity", """
        (pair a b)
        (pair c c)
        (open_fact $v)
        (dup_fact $x $x)
        (foo 1 2)
        (unit)
        (= (exists $s $a) (once (match $s $a $a)))
        !(exists &self $u)
        !(let $p (pair $x $x) (exists &self $p))
        !(let $p (pair $x $y) (exists &self $p))
        !(exists &self (open_fact hello))
        !(let $p (open_fact $z) (exists &self $p))
        !(exists &self (dup_fact 1 1))
        !(let $p (dup_fact $a $a) (exists &self $p))
        !(let $ok (callPredicate (=.. $c (foo 1 2))) (exists &self $c))
        !(let $ok (callPredicate (functor $c unit 0)) (let $_ (add-atom &self $c) (exists &self $c)))
        !(let $ok (callPredicate (atom_codes $dot (46)))
              (let $ok2 (callPredicate (=.. $c ($dot a b)))
                   (let $_ (add-atom &self $c) (exists &self $c))))
    """),
    ("07_missing_spaces_aliases_mutations_bound_output", """
        (base 1)
        (num 1.50)
        !(bind! &alias (new-space))
        !(bind! self_alias &self)
        !(bind! bad_alias not_a_space)
        (= (exists $s $a) (once (match $s $a $a)))
        !(exists &missing (base 1))
        !(exists &missing $u)
        !(exists &missing 1.5)
        !(exists bogus (base 1))
        !(exists bad_alias (base 1))
        !(exists 123 (base 1))
        !(exists &alias (x 1))
        !(add-atom &alias (x 1))
        !(exists &alias (x 1))
        !(remove-atom &alias (x 1))
        !(exists &alias (x 1))
        !(exists self_alias (base 1))
        !(exists (superpose (&missing &alias &self)) (base 1))
        !(let (base 1) (exists &self (base 1)) ok_bound)
        !(let (base 2) (exists &self (base 1)) ok_fail)
        !(let $f (+ 1.0 0.5) (let (num $f) (exists &self (num 1.50)) ok_float_dec))
        !(let $f (+ 1.0 0.5) (let (num 1.50) (exists &self (num $f)) ok_dec_float))
    """),
    ("08_fallback_error_ordering_missing_vs_existing", """
        (base 1)
        (= (exists $s $a) (once (match $s $a $a)))
        !(let $ok (callPredicate (atom_codes $h (36 100 101 99)))
              (let $ok2 (callPredicate (=.. $c ($h bogus)))
                   (exists &missing $c)))
        !(let $ok (callPredicate (atom_codes $h (36 115 116 114)))
              (let $ok2 (callPredicate (=.. $c ($h 1 2)))
                   (exists &missing $c)))
        !(let $ok (callPredicate (atom_codes $h (36 100 101 99)))
              (let $ok2 (callPredicate (=.. $c ($h bogus)))
                   (exists bogus_space $c)))
    """),
    ("09_fallback_error_existing_dec_throws", """
        (base 1)
        (= (exists $s $a) (once (match $s $a $a)))
        !(let $ok (callPredicate (atom_codes $h (36 100 101 99)))
              (let $ok2 (callPredicate (=.. $c ($h bogus)))
                   (exists &self $c)))
    """),
    ("10_fallback_error_existing_str_throws", """
        (base 1)
        (= (exists $s $a) (once (match $s $a $a)))
        !(let $ok (callPredicate (atom_codes $h (36 115 116 114)))
              (let $ok2 (callPredicate (=.. $c ($h 1 2)))
                   (exists &self $c)))
    """),
    ("11_depth_255_256_257_and_arity_255_256", f"""
        (= (nest 0 $x) $x)
        (= (nest $n $x) (if (> $n 0) (S (nest (- $n 1) $x)) $x))
        (= (exists $s $a) (once (match $s $a $a)))
        !(let $t255 (nest 255 Z) (add-atom &self $t255))
        !(let $t256 (nest 256 Z) (add-atom &self $t256))
        !(let $t257 (nest 257 Z) (add-atom &self $t257))
        !(let $t255 (nest 255 Z) (let $r (exists &self $t255) (== $r $t255)))
        !(let $t256 (nest 256 Z) (let $r (exists &self $t256) (== $r $t256)))
        !(let $t257 (nest 257 Z) (let $r (exists &self $t257) (== $r $t257)))
        (ok {" ".join(f"a{i}" for i in range(255))})
        !(exists &self (ok {" ".join(f"a{i}" for i in range(255))}))
        !(exists &self (ok {" ".join(f"a{i}" for i in range(256))}))
    """),
    ("12_cyclic_term_shared_panic", """
        (= (exists $s $a) (once (match $s $a $a)))
        !(let $x (cons a $x) (exists &self $x))
    """),
    ("13_stage_b_snapshot_vars_dups_rollback_large", """
        (ord 1)
        (ord 2)
        (ord 3)
        (vpair $x $x)
        (vpair $x $y)
        (mix 18446744073709551615 -1267650600228229401496703205376 1.25)
        !(collapse (match &self (ord $x) (let $_ (add-atom &self (ord 99)) $x)))
        !(collapse (match &self (ord $x) $x))
        !(collapse (let $r (match &self (vpair $a $b) ($a $b)) (if (== $a $b) same diff)))
        !(collapse (match &self (mix $u $v $w) ($u $v $w)))
        !(collapse (match &self (ord $x) (let $_ (remove-atom &self (ord 2)) (if (== $x 99) ok (empty)))))
        !(collapse (match &self (ord $x) $x))
    """),
]


def main():
    with tempfile.TemporaryDirectory() as tmpdir:
        for name, src in CASES:
            path = os.path.join(tmpdir, f"{name}.metta")
            with open(path, "w") as f:
                f.write(src.strip() + "\n")
            results = {}
            for bname, bpath in BINS.items():
                proc = subprocess.run(
                    [bpath, "--wam", path],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                results[bname] = (proc.returncode, proc.stdout, proc.stderr)
            base = results["baseline"]
            diffs = [k for k, v in results.items() if v != base]
            status = "MATCH" if not diffs else f"DIFF({','.join(diffs)})"
            print(f"=== {name}: {status} ===")
            if diffs:
                for k in ["baseline", "a_only", "b_only", "a_plus_b"]:
                    rc, out, err = results[k]
                    print(f"  [{k}] rc={rc} stdout={out.strip()!r} stderr={err.strip()!r}")
            else:
                rc, out, err = base
                print(f"  [all] rc={rc} stdout={out.strip()!r} stderr={err.strip()!r}")


if __name__ == "__main__":
    main()
