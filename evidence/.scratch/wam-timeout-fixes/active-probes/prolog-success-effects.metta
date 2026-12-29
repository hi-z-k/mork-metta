!(assertzPredicate (:- (probe_mark a) true))
!(succeedsPredicate (Predicate (; true (retract (probe_mark a)))))
!(succeedsPredicate (Predicate (probe_mark a)))
