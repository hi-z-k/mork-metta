(= (imp $n) (py-call (importlib.import_module $n)))
(= (ga $o $a) (py-call (getattr $o $a)))
(= (ap1 $f $x) (py-call ($f $x)))
!(ap1 (ga (imp math) sqrt) 16)
