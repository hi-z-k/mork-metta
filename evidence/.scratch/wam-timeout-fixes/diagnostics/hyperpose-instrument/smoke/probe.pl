:- use_module(library(iso_ext)).
:- use_module(library(lists)).
:- use_module(library(between)).
probe_hyperpose_(Ps, O) :- iso_ext:bb_put(hp_round, 0), probe_hp_(Ps, 100000, O).
probe_hp_(Ps, B, O) :-
    iso_ext:bb_get(hp_round, N0), N is N0 + 1, iso_ext:bb_put(hp_round, N),
    probe_hp_try_(Ps, B, Done, Left),
    length(Ps, Attempts), length(Left, Retries),
    write(user_error, hp_round(N, B, Attempts, Retries)), nl(user_error),
    (   member(Rs, Done), member(O, Rs)
    ;   Left \== [], B2 is B * 4, probe_hp_(Left, B2, O)
    ).
probe_hp_try_([], _, [], []).
probe_hp_try_([p(T,G)|Ps], B, Done, Left) :-
    (   call_with_inference_limit(findall(T, G, Rs), B, R), R \== inference_limit_exceeded
    ->  Done = [Rs|D1], Left = L1
    ;   Done = D1, Left = [p(T,G)|L1]
    ),
    probe_hp_try_(Ps, B, D1, L1).

verify_hp_diag :- findall(O, probe_hyperpose_([p(cheap,true),p(two,between(1,2,_))], O), [cheap,two,two]), iso_ext:bb_get(hp_round, 1).
