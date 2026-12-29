(= (bench-sum $n) (if (== $n 0) 0 (+ $n (bench-sum (- $n 1)))))
(bench-seed 4)
(bench-seed 5)
!(collapse (match &self (bench-seed $n) (bench-sum $n)))
