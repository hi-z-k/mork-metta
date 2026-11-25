# Golden status: wam

Total 103 | PASS 82 | FAIL 11 | TIMEOUT 9 | CRASH 1

and_or: PASS
atomops: PASS
booleansolver: PASS
callquoteevalreduce: PASS
callquoteevalreduce2: PASS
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
eval: PASS
factorial: PASS
fib: PASS
fibsmart: PASS
foldall: PASS
foldallmatch: PASS
foldallspacecount: PASS
forall: PASS
functionhead: PASS
functionhead2: PASS
functionhead3: PASS
functionremoval: PASS
functionremovalspec: PASS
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
invertfunction: PASS
invertpeanoplus: TIMEOUT
iter: PASS
lambda: PASS
let_superpose_if_case: PASS
letext: PASS
letlet: PASS
letstar: PASS
listhead: PASS
logicprog: PASS
logicprogset: PASS
matchnested: PASS
matchnested2: PASS
matchsingle: PASS
matchtypes: PASS
matespace: TIMEOUT
matespace2: TIMEOUT
matespace_small: FAIL exp `[true]` act `[false]`
matespacefast: TIMEOUT
math: PASS
meta_types: FAIL exp `[true]` act `[false]`
metta4_prog: PASS
mettaset: PASS
multicall: PASS
multiset_operations: PASS
myinterpreter: PASS
nestedcons: PASS
once: FAIL exp `[(), ()]` act `[()]`
parametric_types: FAIL exp `[True]` act `[true]`
parse: PASS
partialdef: PASS
peano: TIMEOUT
permutations: TIMEOUT
plntest: PASS
plntestdirect: PASS
python: FAIL exp `[true]` act `[false]`
recursive_types: FAIL exp `[true]` act `[false]`
recursive_types2: PASS
repr: PASS
scale: TIMEOUT
selfprog: PASS
smartdispatch: PASS
spacefunction: PASS
spaces: PASS
spaces2: PASS
specialize: CRASH Error: Compound("error", [Compound("type_error", [Atom("evaluable"), Compound("/", [List([]), Integer(0)])]), Compound("/", [Atom("is"), Integer(2)])]) 
specializecyclic: PASS
specializefunctiontypes: FAIL exp `[(repra (g 42))]` act `[(repra 42)]`
state: PASS
streamops: PASS
string: PASS
supercollapse: PASS
superpose_nested: PASS
superpose_primes: PASS
test_alpha_unique_atom: PASS
test_string_comments: PASS
tests: PASS
torch: FAIL exp `[true]` act `[false]`
translatepredicate: FAIL exp `[true]` act `[false]`
twostage: PASS
xor: PASS
