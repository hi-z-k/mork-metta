!(callPredicate (Predicate (member 2 (1 2 3))))
!(collapse (callPredicate (Predicate (member $x (1 2 3)))))
!(succeedsPredicate (Predicate (member 9 (1 2 3))))
!(if (succeedsPredicate (Predicate (member $x (a b)))) $x none)
