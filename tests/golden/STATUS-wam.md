# Golden status: wam

Total 103 | PASS 54 | FAIL 40 | TIMEOUT 8 | CRASH 1

and_or: PASS
atomops: FAIL exp `[true]` act `[false]`
booleansolver: FAIL exp `[true]` act `[]`
callquoteevalreduce: FAIL exp `[true]` act `[false]`
callquoteevalreduce2: FAIL exp `[true]` act `[false]`
case: PASS
case2: PASS
caseconstrain: PASS
caseempty: PASS
casenew: PASS
chain: PASS
collapse: PASS
comments: PASS
constanthead: PASS
curry: PASS
cut: FAIL exp `[(), ()]` act `[()]`
empty: PASS
eval: FAIL exp `[true]` act `[]`
factorial: PASS
fib: PASS
fibsmart: PASS
foldall: FAIL exp `[true]` act `[false, false]`
foldallmatch: FAIL exp `[true]` act `[false, false]`
foldallspacecount: FAIL exp `[true]` act `[false, false, false]`
forall: FAIL exp `[true]` act `[false, false]`
functionhead: FAIL exp `[true]` act `[]`
functionhead2: PASS
functionhead3: FAIL exp `[true]` act `[false]`
functionremoval: FAIL exp `[true]` act `[false]`
functionremovalspec: FAIL exp `[true]` act `[false, true]`
functiontypes: FAIL exp `[true]` act `[false]`
he_math: PASS
holbenchmark: TIMEOUT
holfunctions_intrinsicop: PASS
hyperpose_primes: TIMEOUT
identity: PASS
if: PASS
if2: PASS
if3: PASS
if4: PASS
ifcasenondet: PASS
ifsimple: PASS
invertfunction: FAIL exp `[true]` act `[]`
invertpeanoplus: TIMEOUT
iter: PASS
lambda: PASS
let_superpose_if_case: PASS
letext: PASS
letlet: PASS
letstar: PASS
listhead: PASS
logicprog: PASS
logicprogset: FAIL exp `[true]` act `[]`
matchnested: PASS
matchnested2: FAIL exp `[true]` act `[false]`
matchsingle: PASS
matchtypes: FAIL exp `["Matched!", "Matched!"]` act `["Matched!"]`
matespace: TIMEOUT
matespace2: TIMEOUT
matespace_small: FAIL exp `[true]` act `[false]`
matespacefast: TIMEOUT
math: PASS
meta_types: FAIL exp `[true]` act `[false]`
metta4_prog: FAIL exp `[true]` act `[false]`
mettaset: PASS
multicall: PASS
multiset_operations: FAIL exp `[true]` act `[false]`
myinterpreter: PASS
nestedcons: PASS
once: FAIL exp `[(), ()]` act `[()]`
parametric_types: FAIL exp `[True]` act `[true]`
parse: FAIL exp `[true]` act `[false]`
partialdef: PASS
peano: TIMEOUT
permutations: FAIL exp `[true]` act `[false]`
plntest: PASS
plntestdirect: FAIL exp `[true]` act `[false]`
python: FAIL exp `[true]` act `[false]`
recursive_types: FAIL exp `[true]` act `[false]`
recursive_types2: FAIL exp `[true]` act `[false]`
repr: FAIL exp `[true]` act `[false]`
scale: TIMEOUT
selfprog: FAIL exp `[true]` act `[false]`
smartdispatch: PASS
spacefunction: FAIL exp `[true]` act `[false]`
spaces: PASS
spaces2: PASS
specialize: CRASH Error: Compound("error", [Compound("type_error", [Atom("evaluable"), Compound("/", [List([]), Integer(0)])]), Compound("/", [Atom("is"), Integer(2)])]) 
specializecyclic: PASS
specializefunctiontypes: FAIL exp `[(repra (g 42))]` act `[(repra 42)]`
state: PASS
streamops: FAIL exp `[true]` act `[false]`
string: PASS
supercollapse: PASS
superpose_nested: PASS
superpose_primes: PASS
test_alpha_unique_atom: FAIL exp `[true]` act `[false]`
test_string_comments: PASS
tests: PASS
torch: FAIL exp `[true]` act `[false]`
translatepredicate: FAIL exp `[true]` act `[false]`
twostage: PASS
xor: FAIL exp `[true]` act `[false]`
