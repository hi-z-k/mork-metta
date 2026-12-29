(= (countdown $n $acc) (if (== $n 0) $acc (countdown (- $n 1) (+ $acc 1))))
!(countdown 5000 0)
