# Golden status: wam

Total 103 | PASS 7 | FAIL 14 | TIMEOUT 1 | CRASH 81

and_or: FAIL exp `[true]` act `[false]`
atomops: CRASH Error: expression head must be a plain symbol: (1 2 3) 
booleansolver: CRASH Error: expression head must be a plain symbol: ($x $y) 
callquoteevalreduce: CRASH Error: expression head must be a plain symbol: ((within (fib 5)) (call-within (call (fib 5))) (quote-within (quote (fib 5))) (eval-within (eval (fib 5))) (reduce-within (reduce (fib 5)))) 
callquoteevalreduce2: FAIL exp `[true]` act `[false]`
case: CRASH Error: expression head must be a plain symbol: ((4 42) ($otherpattern 44) ($otherother $45)) 
case2: CRASH Error: expression head must be a plain symbol: (($stmt (superpose (what what2)))) 
caseconstrain: CRASH Error: expression head must be a plain symbol: (1 2 3) 
caseempty: CRASH Error: expression head must be a plain symbol: ((1 2) (Empty 42)) 
casenew: CRASH Error: expression head must be a plain symbol: ((wu1) (wu2)) 
chain: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
collapse: CRASH Error: expression head must be a plain symbol: (1 2 3) 
comments: PASS
constanthead: PASS
curry: CRASH Error: expression head must be a plain symbol: ($A) 
cut: CRASH Error: definition must be (= (f ..) body): (foo 1) 
empty: FAIL exp `[true]` act `[false]`
eval: CRASH Error: expression head must be a plain symbol: ($result) 
factorial: PASS
fib: PASS
fibsmart: CRASH Error: integer out of range 
foldall: CRASH Error: expression head must be a plain symbol: ($x $y) 
foldallmatch: CRASH Error: definition must be (= (f ..) body): (kb 1) 
foldallspacecount: CRASH Error: definition must be (= (f ..) body): (foo 1) 
forall: CRASH Error: expression head must be a plain symbol: ($x) 
functionhead: CRASH Error: expression head must be a plain symbol: (42) 
functionhead2: CRASH Error: expression head must be a plain symbol: ((living $X) (being $X)) 
functionhead3: CRASH Error: expression head must be a plain symbol: (1 2 3) 
functionremoval: CRASH Error: expression head must be a plain symbol: ($g 1) 
functionremovalspec: CRASH Error: expression head must be a plain symbol: ($g 1) 
functiontypes: CRASH Error: definition must be (= (f ..) body): (: wu1 (-> Number Expression Expression)) 
he_math: CRASH Error: decimal numbers are not supported yet 
holbenchmark: CRASH Error: expression head must be a plain symbol: ($f $x) 
holfunctions_intrinsicop: CRASH Error: expression head must be a plain symbol: ($f $x) 
hyperpose_primes: CRASH Error: expression head must be a plain symbol: (3 1 2) 
identity: PASS
if: CRASH Error: expression head must be a plain symbol: (3 4) 
if2: CRASH Error: expression head must be a plain symbol: (() (+ 1 1)) 
if3: FAIL exp `[true]` act `[false]`
if4: PASS
ifcasenondet: CRASH Error: expression head must be a plain symbol: ((true a) (false b)) 
ifsimple: FAIL exp `[true]` act `[false]`
invertfunction: CRASH Error: expression head must be a plain symbol: ($X) 
invertpeanoplus: TIMEOUT
iter: CRASH Error: expression head must be a plain symbol: (($X $N) ($Next (+ $N 1))) 
lambda: CRASH Error: definition must be (= (f ..) body): (: apply (-> Expression %Undefined% %Undefined%)) 
let_superpose_if_case: CRASH Error: expression head must be a plain symbol: (2 3 4 5) 
letext: CRASH Error: expression head must be a plain symbol: ($x (42 (if (== $x 2) 43 44))) 
letlet: CRASH Error: expression head must be a plain symbol: ((($f1 $c1 3) (1 2 $d1))) 
letstar: CRASH Error: expression head must be a plain symbol: (($x 1) ($y 2)) 
listhead: CRASH Error: expression head must be a plain symbol: (1 2 3 4 5 6) 
logicprog: CRASH Error: expression head must be a plain symbol: ((later-in-alphabet d $1) $1) 
logicprogset: FAIL exp `[true]` act `[false]`
matchnested: CRASH Error: expression head must be a plain symbol: ((add-atom &self (friend tim tom)) (add-atom &self (friend tom tam)) (add-atom &self (friend sim som)) (add-atom &self (friend som sam))) 
matchnested2: CRASH Error: expression head must be a plain symbol: ((add-atom &self (friend tim tom)) (add-atom &self (friend tom tam)) (add-atom &self (friend sim som)) (add-atom &self (friend som sam))) 
matchsingle: CRASH Error: definition must be (= (f ..) body): (a b) 
matchtypes: CRASH Error: strings are not supported yet 
matespace: CRASH Error: expression head must be a plain symbol: (($t ((add-atom-no-duplicate &self (num (M $t))) (add-atom-no-duplicate &self (num (W $t)))))) 
matespace2: CRASH Error: expression head must be a plain symbol: (($t ((add-atom-no-duplicate &self (num (M $t))) (add-atom-no-duplicate &self (num (W $t)))))) 
matespace_small: CRASH Error: expression head must be a plain symbol: (($t ((add-atom-no-duplicate &self (num (M $t))) (add-atom-no-duplicate &self (num (W $t)))))) 
matespacefast: CRASH Error: expression head must be a plain symbol: (($_1 (add-atom &self (num (M $t)))) ($_2 (add-atom &self (num (W $t)))) ($_3 (add-atom &self (num (C $t))))) 
math: CRASH Error: decimal numbers are not supported yet 
meta_types: FAIL exp `[true]` act `[false]`
metta4_prog: FAIL exp `[true]` act `[false]`
mettaset: CRASH Error: expression head must be a plain symbol: ((1 (superpose (a b c))) (2 (superpose (d e f))) (3 (superpose (a b)))) 
multicall: CRASH Error: expression head must be a plain symbol: (3 -1) 
multiset_operations: FAIL exp `[true]` act `[false]`
myinterpreter: CRASH Error: definition must be (= (f ..) body): (: myinterpreter (-> Expression %Undefined%)) 
nestedcons: FAIL exp `[true]` act `[]`
once: CRASH Error: definition must be (= (f ..) body): (foo 1) 
parametric_types: CRASH Error: definition must be (= (f ..) body): (: apply (-> (-> $tx $ty) $tx $ty)) 
parse: CRASH Error: strings are not supported yet 
partialdef: CRASH Error: expression head must be a plain symbol: ($f1 ($f2 $arg)) 
peano: CRASH Error: expression head must be a plain symbol: (($x (add-atom-no-duplicate &self (num (S $x))))) 
permutations: CRASH Error: definition must be (= (f ..) body): (1 != 2) 
plntest: CRASH Error: definition must be (= (f ..) body): (: smallest-intersection-probability (-> Number Number Number)) 
plntestdirect: CRASH Error: definition must be (= (f ..) body): (: smallest-intersection-probability (-> Number Number Number)) 
python: CRASH Error: expression head must be a plain symbol: (($obj (make-object)) ($temp (set-attribute $obj foo (math.pi)))) 
recursive_types: CRASH Error: definition must be (= (f ..) body): (: blacksmith (-> Metal Sword)) 
recursive_types2: CRASH Error: definition must be (= (f ..) body): (: Z Nat) 
repr: CRASH Error: strings are not supported yet 
scale: CRASH Error: expression head must be a plain symbol: (($K10 (% $K 10)) ($t (add-atom &self (r $K $K10)))) 
selfprog: CRASH Error: strings are not supported yet 
smartdispatch: CRASH Error: expression head must be a plain symbol: ($f $x) 
spacefunction: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
spaces: CRASH Error: expression head must be a plain symbol: (($t1 (add-atom &self (foo a))) ($t2 (add-atom &self (foo b)))) 
spaces2: CRASH Error: definition must be (= (f ..) body): (foo 1) 
specialize: CRASH Error: expression head must be a plain symbol: ($f $x) 
specializecyclic: CRASH Error: expression head must be a plain symbol: ($f nevercalled 42) 
specializefunctiontypes: CRASH Error: definition must be (= (f ..) body): (: f (-> Atom Number Atom)) 
state: FAIL exp `[()]` act `[(bind! state (new-state rest))]`
streamops: FAIL exp `[true]` act `[false]`
string: CRASH Error: strings are not supported yet 
supercollapse: CRASH Error: expression head must be a plain symbol: ((superpose $Ev1) (superpose $Ev2)) 
superpose_nested: CRASH Error: expression head must be a plain symbol: ((collapse (superpose ((superpose (a b c)) (superpose (x y z))))) (collapse (superpose (a b c))) (collapse (superpose ((superpose (a b c))))) (collapse (
superpose_primes: CRASH Error: expression head must be a plain symbol: ((prime? 53537257) (prime? 53781811) (prime? 54218443) (prime? 54734431)) 
test_alpha_unique_atom: CRASH Error: expression head must be a plain symbol: ((link $x human) (link $y human) (link $z human)) 
test_string_comments: CRASH Error: strings are not supported yet 
tests: CRASH Error: expression head must be a plain symbol: (12 (+ $X 4)) 
torch: CRASH Error: expression head must be a plain symbol: (($A (tensor ((1 2 3) (4 5 6)))) ($B (tensor ((7 8 9 10) (11 12 13 14) (15 16 17 18)))) ($C (mul $A $B)) ($S (shape $C)) ($L (tensor2list $C))) 
translatepredicate: FAIL exp `[true]` act `[false]`
twostage: PASS
xor: FAIL exp `[true]` act `[false]`
