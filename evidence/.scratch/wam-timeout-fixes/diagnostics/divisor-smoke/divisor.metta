(= (find-divisor $n $d)
  (if (> (* $d $d) $n) $n
      (if (== 0 (% $n $d)) $d (find-divisor $n (+ $d 1)))))
!(test (find-divisor 10403 2) 101)
