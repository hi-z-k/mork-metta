(= (q 1) (r a))
(= (q 1) (r b))
(= (q 2) (r c))
!(collapse (match &self (= (q 1) $v) $v))
