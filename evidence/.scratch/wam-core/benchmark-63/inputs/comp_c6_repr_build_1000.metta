(= (mk $n $acc) (if (== $n 0) $acc (mk (- $n 1) (s $acc))))
(= (depth $x) (if (== $x z) 0 (let (s $p) $x (+ 1 (depth $p)))))
!(depth (mk 1000 z))
