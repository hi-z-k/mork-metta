:- use_module(library(charsio)).
:- use_module(library(between)).
:- use_module(library(iso_ext)).
% MeTTa prelude: Prolog helpers loaded once by Wam::new.

min_atom_p([X|Xs], M) :- foldl(min_atom_step_, Xs, X, M).
max_atom_p([X|Xs], M) :- foldl(max_atom_step_, Xs, X, M).
min_atom_step_(X, A, M) :- ( X < A -> M = X ; M = A ).
max_atom_step_(X, A, M) :- ( X > A -> M = X ; M = A ).

% ---- Runtime evaluator: expressions built at run time (higher-order calls, lambdas). ----
% eval_p(+Expr, -Out): evaluate a MeTTa expression held as data.
eval_p(E, O) :- var(E), !, O = E.
eval_p([F|As], O) :- var(F), !, eval_args_(As, Vs), apply_p([F|Vs], O).
eval_p([F|As], O) :- atom(F), rt_special_(F), !, rt_(F, As, O).
eval_p([F|As], O) :- !, eval_args_([F|As], Vs), apply_p(Vs, O).
eval_p(E, E).

eval_args_(As, Vs) :- maplist(eval_p, As, Vs).

% apply_p(+[Head|EvaluatedArgs], -Out): call Head on already evaluated arguments.
apply_p([F|As], O) :- var(F), !, O = [F|As].
apply_p([['|->',Ps,B]|As], O) :- !,
    copy_term(['|->',Ps,B], ['|->',Ps1,B1]),
    (   Ps1 = As -> eval_p(B1, O)
    ;   length(Ps1, NP), length(As, NA), NA < NP -> O = [partial,['|->',Ps,B],As]
    ;   O = [['|->',Ps,B]|As] ).
apply_p([[partial,F,Bs]|As], O) :- !, append(Bs, As, All), apply_p([F|All], O).
apply_p([[H|Bs]|As], O) :- atom(H), H \== partial, H \== '|->', ( rt_value_(H) ; current_predicate(H/_) ), !, append(Bs, As, All), apply_p([H|All], O).
apply_p([F|As], O) :- atom(F), rt_value_(F), !, rt_(F, As, O).
apply_p([F|As], O) :-
    atom(F),
    length(As, N), N1 is N + 1,
    current_predicate(F/N1), !,
    append(As, [O], Args), G =.. [F|Args], call(G).
apply_p([F|As], [partial,F,As]) :-
    atom(F), length(As, N), N1 is N + 1,
    current_predicate(F/M), M > N1, !.
apply_p(L, L).

rt_special_(quote). rt_special_(if). rt_special_(let). rt_special_(chain).
rt_special_(superpose). rt_special_(collapse). rt_special_(empty). rt_special_('|->').

rt_value_('+'). rt_value_('-'). rt_value_('*'). rt_value_('/'). rt_value_('%').
rt_value_('<'). rt_value_('>'). rt_value_('<='). rt_value_('>='). rt_value_('==').
rt_value_(and). rt_value_(or). rt_value_(not). rt_value_(min). rt_value_(max).

rt_(quote, [X], X).
rt_(empty, _, _) :- fail.
rt_('|->', [Ps,B], ['|->',Ps,B]).
rt_(if, [C,T,E], O) :- eval_p(C, V), ( V == 'True' -> eval_p(T, O) ; eval_p(E, O) ).
rt_(if, [C,T], O) :- eval_p(C, V), V == 'True', eval_p(T, O).
rt_(let, [P,V,B], O) :- eval_p(V, X), P = X, eval_p(B, O).
rt_(chain, [V,P,B], O) :- eval_p(V, X), P = X, eval_p(B, O).
rt_(superpose, [L], O) :- eval_p(L, Vs), member(X, Vs), eval_p(X, O).
rt_(collapse, [E], O) :- findall(X, eval_p(E, X), O).
rt_('+', [A,B], O) :- O is A + B.
rt_('-', [A,B], O) :- O is A - B.
rt_('*', [A,B], O) :- O is A * B.
rt_('/', [A,B], O) :- O is A / B.
rt_('%', [A,B], O) :- O is A mod B.
rt_(min, [A,B], O) :- O is min(A, B).
rt_(max, [A,B], O) :- O is max(A, B).
rt_('<', [A,B], O) :- rt_bool_(A < B, O).
rt_('>', [A,B], O) :- rt_bool_(A > B, O).
rt_('<=', [A,B], O) :- rt_bool_(A =< B, O).
rt_('>=', [A,B], O) :- rt_bool_(A >= B, O).
rt_('==', [A,B], O) :- ( A == B -> O = 'True' ; O = 'False' ).
rt_(and, [A,B], O) :- ( A == 'True', B == 'True' -> O = 'True' ; O = 'False' ).
rt_(or, [A,B], O) :- ( ( A == 'True' ; B == 'True' ) -> O = 'True' ; O = 'False' ).
rt_(not, [A], O) :- ( A == 'True' -> O = 'False' ; O = 'True' ).
rt_bool_(G, O) :- ( call(G) -> O = 'True' ; O = 'False' ).

% repr_p(+Value, -Str): MeTTa text of a value as a string term.
repr_p(V, '$str'(A)) :- repr_cs_(V, Cs), atom_chars(A, Cs).
repr_cs_(V, "$_") :- var(V), !.
repr_cs_(V, Cs) :- number(V), !, number_chars(V, Cs).
repr_cs_('$str'(A), Cs) :- !, atom_chars(A, Inner), append(["\"", Inner, "\""], Cs).
repr_cs_([], "()") :- !.
repr_cs_(A, Cs) :- atom(A), !, atom_chars(A, Cs).
repr_cs_(L, Cs) :- L = [_|_], !, repr_items_(L, Parts), append(Parts, Body), append(["(", Body, ")"], Cs).
repr_cs_(_, "?").
repr_items_([], []).
repr_items_([X], [Cs]) :- !, repr_cs_(X, Cs).
repr_items_([X|Xs], [Cs, " "|Rest]) :- repr_cs_(X, Cs), repr_items_(Xs, Rest).

% map_atom_p(+List, +F, -Out) / maplist_p(+F, +List, -Out)
map_atom_p(L, F, O) :- maplist(call_f_(F), L, O).
maplist_p(F, L, O) :- maplist(call_f_(F), L, O).
call_f_(F, X, O) :- F = [H|_], atom(H), H \== partial, H \== '|->', !,
    append(F, [X], L), apply_p(L, O).
call_f_(F, X, O) :- apply_p([F, X], O).



% Spaces and state. '$space'(Name, Atom) holds atoms; '$bind'(Name, Value) holds bind! tokens.
:- dynamic('$space'/2).
:- dynamic('$bind'/2).
:- dynamic('$nspaces'/1).

space_resolve_(X, V) :- ( atom(X), '$bind'(X, V0) -> V = V0 ; V = X ).
% Atoms live in the native store ('$sp_*' builtins), bucketed by head-symbol key.
sp_key_(A, K) :- ( A = [H|_], atom(H) -> K = H ; K = '$v' ).
sp_bucket_(S, K, A) :- '$sp_nb'(S, K, N), N > 0, N1 is N - 1, between(0, N1, I), '$sp_bget'(S, K, I, A).
sp_all_(S, A) :- '$sp_nall'(S, N), N > 0, N1 is N - 1, between(0, N1, I), '$sp_aget'(S, I, A).
space_put_(S, A) :- sp_key_(A, K), '$sp_add'(S, K, A).
space_add_(S0, A, []) :- space_resolve_(S0, S), rule_add_(S, A), space_put_(S, A).
space_remove_(S0, A, []) :-
    space_resolve_(S0, S), rule_remove_(S, A),
    sp_key_(A, K), '$sp_nb'(S, K, N), N1 is N - 1,
    (   N > 0, between(0, N1, I), '$sp_bget'(S, K, I, A0), A0 = A
    ->  '$sp_bdel'(S, K, I)
    ;   true ).
space_match_(S0, P) :-
    space_resolve_(S0, S),
    sp_key_(P, K),
    (   K == '$v' -> sp_all_(S, A), A = P
    ;   ( sp_bucket_(S, K, A) ; sp_bucket_(S, '$v', A) ), A = P ).
space_atoms_(S0, A) :- space_resolve_(S0, S), sp_all_(S, A).
new_space_(S) :-
    ( retract('$nspaces'(N0)) -> true ; N0 = 0 ),
    N is N0 + 1, assertz('$nspaces'(N)),
    number_chars(N, Cs), atom_chars(A, Cs), atom_concat('&space', A, S).
bind_(N, V0, []) :-
    ( V0 = ['new-state', X] -> V = ['State', X] ; V = V0 ),
    retractall('$bind'(N, _)), assertz('$bind'(N, V)).
get_state_p(S0, V) :- space_resolve_(S0, ['State', V]).
change_state_p(S0, New, O) :-
    O = ['State', New],
    ( atom(S0), '$bind'(S0, _) -> retractall('$bind'(S0, _)), assertz('$bind'(S0, O)) ; true ).

msort_p(L, O) :- msort_ins_(L, [], O).
msort_ins_([], Acc, Acc).
msort_ins_([X|Xs], Acc, O) :- msort_put_(Acc, X, Acc1), msort_ins_(Xs, Acc1, O).
msort_put_([], X, [X]).
msort_put_([Y|Ys], X, O) :-
    msort_cmp_(Ord, X, Y),
    ( Ord == (<) -> O = [X,Y|Ys] ; O = [Y|Zs], msort_put_(Ys, X, Zs) ).
% Expressions sort before atoms, shorter before longer, then item by item.
msort_cmp_(O, A, B) :- msort_list_(A), msort_list_(B), !,
    length(A, LA), length(B, LB),
    ( LA < LB -> O = (<) ; LA > LB -> O = (>) ; msort_items_(A, B, O) ).
msort_cmp_(<, A, _) :- msort_list_(A), !.
msort_cmp_(>, _, B) :- msort_list_(B), !.
msort_cmp_(O, A, B) :- compare(O, A, B).
msort_list_(L) :- nonvar(L), ( L = [] ; L = [_|_] ).
msort_items_([], [], =).
msort_items_([X|Xs], [Y|Ys], O) :-
    msort_cmp_(O0, X, Y),
    ( O0 == (=) -> msort_items_(Xs, Ys, O) ; O = O0 ).
foldall_(_, [], A, A).
foldall_(F, [X|Xs], A, O) :- apply_p([F,A,X], A1), foldall_(F, Xs, A1, O).
forall_(_, [], 'True').
forall_(P, [X|Xs], O) :- apply_p([P,X], R), ( R == 'True' -> forall_(P, Xs, O) ; O = 'False' ).
cons_atom_p(H, T, [H|T]).
car_atom_p([H|_], H).
cdr_atom_p([_|T], T).
index_atom_p(L, I, X) :- nth0(I, L, X).
id_p(X, X).
'=alpha_p'(A, B, O) :- ( variant_(A, B) -> O = 'True' ; O = 'False' ).
variant_(A, B) :- \+ \+ ( copy_term(A, A1), copy_term(B, B1), term_variables(A1, VA), term_variables(B1, VB), numvars_(VA, 0), numvars_(VB, 0), A1 == B1 ).
numvars_([], _).
numvars_(['$VAR'(N)|Vs], N) :- N1 is N+1, numvars_(Vs, N1).
xor_p(A, B, O) :- ( A == B -> O = 'False' ; O = 'True' ).
first_from_pair_p([X|_], X).
second_from_pair_p([_,X|_], X).
bool_enum_(X) :- ( var(X) -> member(X, ['True','False']) ; true ).

% Multiset operations on lists.
unique_atom_p(L,U) :- uniq_(L,[],U).
uniq_([],_,[]).
uniq_([X|Xs],Seen,U) :- ( memberchk_eq_(X,Seen) -> U=U1 ; U=[X|U1] ), uniq_(Xs,[X|Seen],U1).
memberchk_eq_(X,[Y|Ys]) :- ( X == Y -> true ; memberchk_eq_(X,Ys) ).
union_atom_p(A,B,O) :- append(A,B,O).
intersection_atom_p([],_,[]).
intersection_atom_p([X|Xs],B,O) :- ( del_eq_(X,B,B1) -> O=[X|O1], intersection_atom_p(Xs,B1,O1) ; intersection_atom_p(Xs,B,O) ).
subtraction_atom_p([],_,[]).
subtraction_atom_p([X|Xs],B,O) :- ( del_eq_(X,B,B1) -> O=O1, subtraction_atom_p(Xs,B1,O1) ; O=[X|O1], subtraction_atom_p(Xs,B,O1) ).
del_eq_(X,[Y|Ys],R) :- ( X == Y -> R=Ys ; R=[Y|R1], del_eq_(X,Ys,R1) ).
alpha_unique_atom_p(L,U) :- auniq_(L,[],U).
auniq_([],_,[]).
auniq_([X|Xs],Seen,U) :- ( avariant_in_(X,Seen) -> U=U1 ; U=[X|U1] ), auniq_(Xs,[X|Seen],U1).
avariant_in_(X,[Y|Ys]) :- ( variant_(X,Y) -> true ; avariant_in_(X,Ys) ).

size_atom_p(L,N) :- length(L,N).
member_p(X,L,'True') :- member(X,L).
member_p(X,L,'False') :- \+ member(X,L).
is_member_p(X,L,R) :- member_p(X,L,R).

% Rules added or removed at run time: '$rule'(Name, ArgPatterns, Body).
:- dynamic('$rule'/3).
rule_add_('&self', ['=',[N|Ps],B]) :- atom(N), !, assertz('$rule'(N,Ps,B)).
rule_add_(_, _).
rule_remove_('&self', ['=',[N|Ps],B]) :- atom(N), !, ( retract('$rule'(N,Ps,B)) -> true ; true ).
rule_remove_(_, _).
% dyn_apply_(+Name, +Args, -Out): try every stored rule; no match returns the expression itself.
dyn_apply_(N, As, O) :-
    findall(P-B, '$rule'(N,P,B), Rs),
    ( member(P-_, Rs), \+ \+ P = As -> member(P1-B1, Rs), P1 = As, eval_p(B1, O)
    ; O = [N|As] ).

% parse_p(+Str, -Expr): read MeTTa text into a value.
parse_p('$str'(A), O) :- atom_chars(A, Cs), ptoks_(Cs, Ts), pexpr_(Ts, O, []).
ptoks_([], []).
ptoks_([C|Cs], Ts) :- ( C = ' ' ; C = '\n' ; C = '\t' ), !, ptoks_(Cs, Ts).
ptoks_(['('|Cs], ['('|Ts]) :- !, ptoks_(Cs, Ts).
ptoks_([')'|Cs], [')'|Ts]) :- !, ptoks_(Cs, Ts).
ptoks_(['"'|Cs], [str(A)|Ts]) :- !, pstr_(Cs, Inner, Rest), atom_chars(A, Inner), ptoks_(Rest, Ts).
ptoks_(Cs, [sym(V)|Ts]) :- psym_(Cs, Sym, Rest), Sym \== [], patom_(Sym, V), ptoks_(Rest, Ts).
pstr_([], [], []).
pstr_(['\\', C|Cs], [C|Is], R) :- !, pstr_(Cs, Is, R).
pstr_(['"'|Cs], [], Cs) :- !.
pstr_([C|Cs], [C|Is], R) :- pstr_(Cs, Is, R).
psym_([C|Cs], [], [C|Cs]) :- ( C = ' ' ; C = '\n' ; C = '\t' ; C = '(' ; C = ')' ), !.
psym_([C|Cs], [C|S], R) :- !, psym_(Cs, S, R).
psym_([], [], []).
patom_(Cs, N) :- catch(number_chars(N, Cs), _, fail), !.
patom_(Cs, A) :- atom_chars(A, Cs).
pexpr_([sym(V)|Ts], V, Ts) :- !.
pexpr_([str(A)|Ts], '$str'(A), Ts) :- !.
pexpr_(['('|Ts], L, R) :- pitems_(Ts, L, R).
pitems_([')'|R], [], R) :- !.
pitems_(Ts, [X|Xs], R) :- pexpr_(Ts, X, T1), pitems_(T1, Xs, R).

std_match_types_(A,B,T,_,O) :- ( (A == B ; A == 'Atom' ; B == 'Atom' ; A == '%Undefined%' ; B == '%Undefined%') -> eval_p(T,O) ; fail ).

% Types: `(: name type)` facts live in &self; builtin function types are listed here.
builtin_type_(not, ['->','Bool','Bool']).
builtin_type_(and, ['->','Bool','Bool','Bool']).
builtin_type_(or, ['->','Bool','Bool','Bool']).
builtin_type_(+, ['->','Number','Number','Number']).
builtin_type_(-, ['->','Number','Number','Number']).
builtin_type_(*, ['->','Number','Number','Number']).
builtin_type_(<, ['->','Number','Number','Bool']).
builtin_type_(>, ['->','Number','Number','Bool']).

get_type_p(X, T) :- gt_(X, T).

gt_(X, '%Undefined%') :- var(X), !.
gt_(X, 'Number') :- number(X), !.
gt_('$str'(_), 'String') :- !.
gt_(X, 'Bool') :- atom(X), memberchk(X, ['True','False',true,false]), !.
gt_(X, T) :- atom(X), X \== [], !,
    findall(Ty, ( space_match_('&self', [':', X, Ty]) ; builtin_type_(X, Ty) ), Tys),
    ( Tys == [] -> T = '%Undefined%' ; member(T, Tys) ).
gt_([H|As], T) :- !,
    findall(HT, gt_(H, HT), HTs),
    member(HT, HTs),
    (   HT = ['->'|Sig], atom(H), append(Ps, [R], Sig)
    ->  length(Ps, N), length(As, N), gt_args_(Ps, As), T = R
    ;   gt_tuple_(As, ATs), T = [HT|ATs]
    ).
gt_([], '()').

gt_args_([], []).
gt_args_([P|Ps], [A|As]) :- gt_(A, AT), gt_arg_ok_(P, AT), gt_args_(Ps, As).
gt_arg_ok_(P, _) :- nonvar(P), memberchk(P, ['Atom','Expression','%Undefined%']), !.
gt_arg_ok_(_, AT) :- AT == '%Undefined%', !.
gt_arg_ok_(P, AT) :- P = AT.

gt_tuple_([], []).
gt_tuple_([A|As], [T|Ts]) :- gt_(A, T), gt_tuple_(As, Ts).

get_metatype_p(X, 'Variable') :- var(X), !.
get_metatype_p(X, 'Grounded') :- number(X), !.
get_metatype_p('$str'(_), 'Grounded') :- !.
get_metatype_p(X, 'Grounded') :- atom(X), memberchk(X, ['True','False',true,false,+,-,*,/,<,>,<=,>=,==,and,or,not]), !.
get_metatype_p(X, 'Expression') :- ( X == [] ; X = [_|_] ), !.
get_metatype_p(_, 'Symbol').

is_expr_p(X, 'True') :- nonvar(X), ( X == [] ; X = [_|_] ), !.
is_expr_p(_, 'False').
length_p(L,N) :- size_atom_p(L,N).

% hyperpose: rotate over branches with growing inference budgets.
hyperpose_(Ps, O) :- hp_(Ps, 100000, O).
hp_(Ps, B, O) :-
    hp_try_(Ps, B, Done, Left),
    (   member(Rs, Done), member(O, Rs)
    ;   Left \== [], B2 is B * 4, hp_(Left, B2, O)
    ).
hp_try_([], _, [], []).
hp_try_([p(T,G)|Ps], B, Done, Left) :-
    (   call_with_inference_limit(findall(T, G, Rs), B, R), R \== inference_limit_exceeded
    ->  Done = [Rs|D1], Left = L1
    ;   Done = D1, Left = [p(T,G)|L1]
    ),
    hp_try_(Ps, B, D1, L1).
