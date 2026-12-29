(= (put-fact) (add-atom &self (side-effect 1)))
!(bind! &self 123)
!(succeedsPredicate (quote (put-fact 1)))
!(succeedsPredicate (quote (put-fact ())))
