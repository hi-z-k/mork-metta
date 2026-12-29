!(bind! &self (new-space))
!(add-atom &self (fact 1))
!(collapse (match &self (fact $x) $x))
