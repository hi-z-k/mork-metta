# Golden status: wam

Total 103 | PASS 21 | FAIL 60 | TIMEOUT 1 | CRASH 21

and_or: PASS
atomops: FAIL exp `[true]` act `[false]`
booleansolver: FAIL exp `[true]` act `[false]`
callquoteevalreduce: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
callquoteevalreduce2: FAIL exp `[true]` act `[false]`
case: PASS
case2: FAIL exp `[true]` act `[false]`
caseconstrain: FAIL exp `[true]` act `[]`
caseempty: FAIL exp `[true]` act `[]`
casenew: PASS
chain: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
collapse: PASS
comments: PASS
constanthead: PASS
curry: CRASH Error: Compound("error", [Compound("existence_error", [Atom("procedure"), Compound("/", [Atom("f"), Integer(2)])]), Compound("/", [Atom("f"), Integer(2)])]) 
cut: FAIL exp `[(), ()]` act `[(add-atom &self (bar (match &self (foo $_) $_)))]`
empty: PASS
eval: CRASH Error: decimal numbers are not supported yet 
factorial: PASS
fib: PASS
fibsmart: CRASH Error: integer out of range 
foldall: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
foldallmatch: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
foldallspacecount: FAIL exp `[true]` act `[false]`
forall: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
functionhead: FAIL exp `[true]` act `[]`
functionhead2: FAIL exp `[true]` act `[false]`
functionhead3: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
functionremoval: FAIL exp `[true]` act `[false]`
functionremovalspec: FAIL exp `[true]` act `[false]`
functiontypes: FAIL exp `[true]` act `[false]`
he_math: CRASH Error: decimal numbers are not supported yet 
holbenchmark: CRASH Error: Compound("error", [Compound("type_error", [Atom("evaluable"), Compound("/", [Atom("$tuple"), Integer(2)])]), Compound("/", [Atom("is"), Integer(2)])]) 
holfunctions_intrinsicop: FAIL exp `[true]` act `[]`
hyperpose_primes: TIMEOUT
identity: PASS
if: PASS
if2: PASS
if3: FAIL exp `[true]` act `[false]`
if4: PASS
ifcasenondet: FAIL exp `[true]` act `[false]`
ifsimple: FAIL exp `[true]` act `[false]`
invertfunction: FAIL exp `[true]` act `[]`
invertpeanoplus: FAIL exp `[true]` act `[]`
iter: PASS
lambda: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
let_superpose_if_case: FAIL exp `[true]` act `[false]`
letext: CRASH Error: Compound("error", [Compound("type_error", [Atom("evaluable"), Compound("/", [Atom("=="), Integer(2)])]), Compound("/", [Atom("is"), Integer(2)])]) 
letlet: PASS
letstar: PASS
listhead: FAIL exp `[true]` act `[]`
logicprog: FAIL exp `[true]` act `[false]`
logicprogset: FAIL exp `[true]` act `[false]`
matchnested: FAIL exp `[true]` act `[false]`
matchnested2: FAIL exp `[true]` act `[false]`
matchsingle: FAIL exp `[true]` act `[false]`
matchtypes: FAIL exp `["Matched!", "Matched!"]` act `["Matched!"]`
matespace: FAIL exp `[true]` act `[false]`
matespace2: FAIL exp `[true]` act `[false]`
matespace_small: FAIL exp `[true]` act `[false]`
matespacefast: FAIL exp `[true]` act `[false]`
math: CRASH Error: decimal numbers are not supported yet 
meta_types: FAIL exp `[true]` act `[false]`
metta4_prog: FAIL exp `[true]` act `[false]`
mettaset: FAIL exp `[(), (), (), (), (), (), (), ()]` act `[(add-atom &self (cons set (1 a))), (add-atom &self (cons set (1 b))), (add-atom &self (cons set (1 c))), (add-atom &self (cons set (2 d))), (add-atom &self (cons set (2 e))), (add-atom &self (cons se`
multicall: PASS
multiset_operations: FAIL exp `[true]` act `[false]`
myinterpreter: FAIL exp `[true]` act `[false]`
nestedcons: FAIL exp `[true]` act `[]`
once: FAIL exp `[(), ()]` act `[(add-atom &self (bar (match &self (foo $_) $_)))]`
parametric_types: FAIL exp `[True]` act `[(not false)]`
parse: FAIL exp `[true]` act `[false]`
partialdef: CRASH Error: Compound("error", [Compound("existence_error", [Atom("procedure"), Compound("/", [Atom("mp"), Integer(3)])]), Compound("/", [Atom("mp"), Integer(3)])]) 
peano: FAIL exp `[true]` act `[false]`
permutations: CRASH Error: CompilationError(ExceededMaxArity) 
plntest: CRASH Error: decimal numbers are not supported yet 
plntestdirect: CRASH Error: decimal numbers are not supported yet 
python: CRASH Error: decimal numbers are not supported yet 
recursive_types: FAIL exp `[true]` act `[false]`
recursive_types2: FAIL exp `[true]` act `[false]`
repr: FAIL exp `[true]` act `[false]`
scale: FAIL exp `[true]` act `[false]`
selfprog: FAIL exp `[()]` act `[(remove-atom &self (= OK OK))]`
smartdispatch: FAIL exp `[true]` act `[false]`
spacefunction: CRASH Error: Compound("error", [Atom("instantiation_error"), Compound("/", [Atom("is"), Integer(2)])]) 
spaces: FAIL exp `[true]` act `[false]`
spaces2: FAIL exp `[true]` act `[false]`
specialize: CRASH Error: Compound("error", [Compound("type_error", [Atom("evaluable"), Compound("/", [Atom("$tuple"), Integer(2)])]), Compound("/", [Atom("is"), Integer(2)])]) 
specializecyclic: PASS
specializefunctiontypes: FAIL exp `[true]` act `[false]`
state: FAIL exp `[()]` act `[(bind! state (new-state rest))]`
streamops: FAIL exp `[true]` act `[false]`
string: PASS
supercollapse: FAIL exp `[true]` act `[false]`
superpose_nested: FAIL exp `[true]` act `[false]`
superpose_primes: FAIL exp `[true]` act `[false]`
test_alpha_unique_atom: FAIL exp `[true]` act `[false]`
test_string_comments: PASS
tests: FAIL exp `[true]` act `[false]`
torch: FAIL exp `[true]` act `[false]`
translatepredicate: FAIL exp `[true]` act `[false]`
twostage: PASS
xor: FAIL exp `[true]` act `[false]`
