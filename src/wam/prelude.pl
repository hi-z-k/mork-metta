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
    ;   O = [['|->',Ps,B]|As] ).
apply_p([F|As], O) :- atom(F), rt_value_(F), !, rt_(F, As, O).
apply_p([F|As], O) :-
    atom(F),
    length(As, N), N1 is N + 1,
    current_predicate(F/N1), !,
    append(As, [O], Args), G =.. [F|Args], call(G).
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
