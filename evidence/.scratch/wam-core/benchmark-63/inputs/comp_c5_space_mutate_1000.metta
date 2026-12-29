(= (ins $k) (if (== $k 0) done (let $t (add-atom &self (node $k)) (ins (- $k 1)))))
(= (del $k) (if (== $k 0) done (let $t (remove-atom &self (node $k)) (del (- $k 1)))))
!(let* (($a (ins 1000)) ($b (del 500))) (length (collapse (match &self (node $x) $x))))
