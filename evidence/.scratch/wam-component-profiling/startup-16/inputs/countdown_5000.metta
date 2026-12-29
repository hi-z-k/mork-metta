(= (countdown $n) (if (<= $n 0) 0 (countdown (- $n 1))))
!(countdown 5000)
