
(= (find-divisor $n $test-divisor)
   (if (> (* $test-divisor $test-divisor) $n)
       $n
       (if (== 0 (% $n $test-divisor)) 
           $test-divisor
           (find-divisor $n (+ $test-divisor 1)))))

(= (prime? $n)
   (== $n (find-divisor $n 2)))

;hyperpose should work with a list passed through a variable
!(test (collapse (hyperpose ((prime? 101) (prime? 103) (prime? 107) (prime? 109)))) (True True True True))
