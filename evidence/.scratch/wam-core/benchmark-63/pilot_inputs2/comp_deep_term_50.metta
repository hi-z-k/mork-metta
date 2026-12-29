(= (mk $n) (if (== $n 0) z (s (mk (- $n 1)))))
!(mk 50)
