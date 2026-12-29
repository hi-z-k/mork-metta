!(let* (($s (new-space)) ($a (add-atom $s (k 1))) ($b (add-atom $s (k 2)))) (collapse (match $s (k $x) $x)))
