!(assertzPredicate (:- (wam_probe_late x) (member 1 (1))))
!(assertzPredicate (:- (wam_probe_late x) (throw probe_late)))
!(succeedsPredicate (Predicate (wam_probe_late x)))
