% MeTTa prelude: Prolog helpers loaded once by Wam::new.

min_atom_p([X|Xs], M) :- foldl(min_atom_step_, Xs, X, M).
max_atom_p([X|Xs], M) :- foldl(max_atom_step_, Xs, X, M).
min_atom_step_(X, A, M) :- ( X < A -> M = X ; M = A ).
max_atom_step_(X, A, M) :- ( X > A -> M = X ; M = A ).
