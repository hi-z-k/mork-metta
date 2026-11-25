# Golden status: vm

Total 103 | PASS 73 | FAIL 12 | TIMEOUT 11 | CRASH 7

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
cut: FAIL exp `[(), ()]` act `[true]`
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
functionhead3: CRASH is (), should (4). ❌  is (), should (). ✅  is (), should (). ✅  is (), should (4 5). ❌  Error: +: expected number, got () (in 'examples/functionhead3.metta' near line 18) 
functionremoval: FAIL exp `[()]` act `[true]`
functionremovalspec: CRASH is (2 3), should (2 3). ✅  is (f g), should 3. ❌   thread 'eval-worker' (983430) panicked at src/eval/forms/query.rs:135:9: assertion `left == right` failed: clause-lookup divergence (fn_cache vs spac
functiontypes: PASS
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
invertpeanoplus: PASS
iter: PASS
lambda: CRASH Error: +: expected number, got $__fresh_x_100000 (in 'examples/lambda.metta' near line 12) 
let_superpose_if_case: PASS
letext: PASS
letlet: PASS
letstar: PASS
listhead: PASS
logicprog: PASS
logicprogset: PASS
matchnested: FAIL line count expected 3 actual 1; first exp `[]` act `[true]`
matchnested2: FAIL line count expected 3 actual 1; first exp `[]` act `[true]`
matchsingle: PASS
matchtypes: FAIL exp `["Matched!", "Matched!"]` act `["Matched!"]`
matespace: TIMEOUT
matespace2: TIMEOUT
matespace_small: TIMEOUT
matespacefast: TIMEOUT
math: PASS
meta_types: PASS
metta4_prog: PASS
mettaset: FAIL exp `[(), (), (), (), (), (), (), ()]` act `[true]`
multicall: PASS
multiset_operations: PASS
myinterpreter: PASS
nestedcons: PASS
once: FAIL exp `[(), ()]` act `[true]`
parametric_types: FAIL exp `[True]` act `[true]`
parse: PASS
partialdef: PASS
peano: TIMEOUT
permutations: TIMEOUT
plntest: PASS
plntestdirect: TIMEOUT
python: CRASH Error: py-call: python-bridge feature not enabled. Rebuild with --features python-bridge (in 'examples/python.metta' near line 9) 
recursive_types: PASS
recursive_types2: PASS
repr: PASS
scale: TIMEOUT
selfprog: FAIL exp `[()]` act `[true]`
smartdispatch: PASS
spacefunction: FAIL exp `[()]` act `[true]`
spaces: PASS
spaces2: PASS
specialize: CRASH is (2 3 4), should (2 3 4). ✅  is (2 3 4), should (2 3 4). ✅  Error: +: expected number, got (1 2) (in 'examples/specialize.metta' near line 17) 
specializecyclic: PASS
specializefunctiontypes: FAIL exp `[(repra (g 42))]` act `[(repra 42)]`
state: FAIL exp `[()]` act `[true]`
streamops: PASS
string: PASS
supercollapse: PASS
superpose_nested: PASS
superpose_primes: TIMEOUT
test_alpha_unique_atom: PASS
test_string_comments: PASS
tests: PASS
torch: CRASH Error: py-call: python-bridge feature not enabled. Rebuild with --features python-bridge (in 'examples/torch.metta' near line 20) 
translatepredicate: CRASH Error: prolog-bridge feature not enabled (in 'examples/translatepredicate.metta' near line 1) 
twostage: PASS
xor: PASS
