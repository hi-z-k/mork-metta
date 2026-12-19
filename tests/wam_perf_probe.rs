//! Plain-Prolog baseline for the loop cost (research).
//! See plans/wam-core/specs/T51a.md — nothing under `src/` is touched.
#![cfg(feature = "wam")]

use scryer_prolog::{MachineBuilder, Term};
use std::time::Instant;

fn vmrss_kb() -> u64 {
    let Ok(status) = std::fs::read_to_string("/proc/self/status") else {
        return 0;
    };
    for line in status.lines() {
        if let Some(rest) = line.strip_prefix("VmRSS:") {
            let kb: u64 = rest
                .split_whitespace()
                .next()
                .and_then(|s| s.parse().ok())
                .unwrap_or(0);
            return kb;
        }
    }
    0
}

#[test]
#[ignore]
fn probe() {
    let mut m = MachineBuilder::default().build();

    let src = r#"cnt(0, 0) :- !.
cnt(N, R) :- N1 is N-1, cnt(N1, R).
cnt2(N, R) :- ( N =:= 0 -> R = 0 ; N1 is N-1, cnt2(N1, R) ).
cnt3(N, R) :- T = N, ( number(T), number(1) -> N1 is T-1 ; N1 = [-,T,1] ), ( N == 0 -> R = 0 ; cnt3(N1, R) )."#;
    m.consult_module_string("user", src);

    let n: u64 = 2300000;
    let queries = [
        ("cnt", format!("cnt({n}, R).")),
        ("cnt2", format!("cnt2({n}, R).")),
        ("cnt3", format!("cnt3({n}, R).")),
    ];

    for (name, q) in queries {
        let before_kb = vmrss_kb();
        let start = Instant::now();
        m.run_query(q).for_each(drop);
        let elapsed = start.elapsed();
        let after_kb = vmrss_kb();

        let ms = elapsed.as_millis();
        let ns_per_step = elapsed.as_nanos() / u128::from(n);
        let bytes_per_step = ((after_kb as i64 - before_kb as i64) * 1024) / n as i64;

        if elapsed.as_secs() >= 120 {
            println!("{name}: did not terminate in 120 s");
        } else {
            println!("{name}: {ms} ms, {ns_per_step} ns/step, {bytes_per_step} B/step");
        }
    }
}

fn time_case(m: &mut scryer_prolog::Machine, name: &str, q: &str, steps: u64) {
    let before_kb = vmrss_kb();
    let start = Instant::now();
    m.run_query(q).for_each(drop);
    let elapsed = start.elapsed();
    let after_kb = vmrss_kb();

    let ms = elapsed.as_millis();
    let ns_per_step = elapsed.as_nanos() / u128::from(steps);
    let bytes_per_step = ((after_kb as i64 - before_kb as i64) * 1024) / steps as i64;

    if elapsed.as_secs() >= 120 {
        println!("{name}: did not terminate in 120 s");
    } else {
        println!("{name}: {ms} ms, {ns_per_step} ns/step, {bytes_per_step} B/step");
    }
}

#[test]
#[ignore]
fn probe_fd() {
    let mut m = MachineBuilder::default().build();

    let src = r#"fd1(N, T, R) :- ( T*T > N -> R = N ; ( 0 =:= N mod T -> R = T ; T1 is T+1, fd1(N, T1, R) ) ).
fd2(N, T, R) :- ( number(T) -> X is T*T ; X = [*,T,T] ), ( X > N -> R = N ; ( number(T) -> M is N rem T ; M = ['%',N,T] ), ( M == 0 -> B = true ; B = false ), ( B == true -> R = T ; ( number(T) -> T1 is T+1 ; T1 = [+,T,1] ), fd2(N, T1, R) ) ).
fd3(N,T,R) :- ( number(T) -> X is T*T ; X = ['*',T,T] ), ( X > N -> R = N ; ( number(T) -> M is N rem T ; M = ['%',N,T] ), ( M == 0 -> R = T ; ( number(T) -> T1 is T+1 ; T1 = ['+',T,1] ), fd3(N,T1,R) ) ).
fd4(N,T,R) :- X is T*T, ( X > N -> R = N ; M is N rem T, ( M == 0 -> B = true ; B = false ), ( B == true -> R = T ; T1 is T+1, fd4(N,T1,R) ) ).
fd5(N,T,R) :- X is T*T, ( X > N -> R = N ; M is N rem T, ( M == 0 -> R = T ; T1 is T+1, fd5(N,T1,R) ) ).
fd6(N,T,R) :- X is T*T, ( X > N -> R = N ; ( 0 =:= N mod T -> R = T ; T1 is T+1, fd6(N,T1,R) ) )."#;
    m.consult_module_string("user", src);

    let steps: u64 = 2_313_811;
    let cases = [
        ("fd1", "fd1(5353725700019, 2, R)."),
        ("fd2", "fd2(5353725700019, 2, R)."),
        ("fd3", "fd3(5353725700019, 2, R)."),
        ("fd4", "fd4(5353725700019, 2, R)."),
        ("fd5", "fd5(5353725700019, 2, R)."),
        ("fd6", "fd6(5353725700019, 2, R)."),
    ];
    for (name, q) in cases {
        time_case(&mut m, name, q, steps);
    }
}

#[test]
#[ignore]
fn probe_fd_load() {
    let steps: u64 = 2_313_811;
    let v = |n: &str| Term::Var(n.into());

    // Case L1: consult wrapper clause (exact text), time `q1(R).`
    {
        let mut m = MachineBuilder::default().build();
        let src = r#"fd3(N,T,R) :- ( number(T) -> X is T*T ; X = ['*',T,T] ), ( X > N -> R = N ; ( number(T) -> M is N rem T ; M = ['%',N,T] ), ( 0 == M -> R = T ; ( number(T) -> T1 is T+1 ; T1 = ['+',T,1] ), fd3(N,T1,R) ) ).
q1(R) :- fd3(5353725700019, 2, R)."#;
        m.consult_module_string("user", src);
        time_case(&mut m, "L1", "q1(R).", steps);
    }

    // Case L2: same two clauses built as Term values, loaded via add_clauses.
    {
        let n = v("N");
        let t = v("T");
        let r = v("R");
        let x = v("X");
        let mm = v("M");
        let t1 = v("T1");
        let num_t = Term::Compound("number".into(), vec![t.clone()]);

        // partA: ;( ->(number(T), X is T*T), X = ['*',T,T] )
        let x_is_tt = Term::Compound(
            "is".into(),
            vec![
                x.clone(),
                Term::Compound("*".into(), vec![t.clone(), t.clone()]),
            ],
        );
        let x_eq_star = Term::Compound(
            "=".into(),
            vec![
                x.clone(),
                Term::List(vec![Term::Atom("*".into()), t.clone(), t.clone()]),
            ],
        );
        let part_a = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![num_t.clone(), x_is_tt]),
                x_eq_star,
            ],
        );

        // partB: ;( ->(X > N, R = N), ,(partB1, partB2) )
        let x_gt_n = Term::Compound(">".into(), vec![x.clone(), n.clone()]);
        let r_eq_n = Term::Compound("=".into(), vec![r.clone(), n.clone()]);

        // partB1: ;( ->(number(T), M is N rem T), M = ['%',N,T] )
        let m_is_n_rem_t = Term::Compound(
            "is".into(),
            vec![
                mm.clone(),
                Term::Compound("rem".into(), vec![n.clone(), t.clone()]),
            ],
        );
        let m_eq_pct = Term::Compound(
            "=".into(),
            vec![
                mm.clone(),
                Term::List(vec![Term::Atom("%".into()), n.clone(), t.clone()]),
            ],
        );
        let part_b1 = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![num_t.clone(), m_is_n_rem_t]),
                m_eq_pct,
            ],
        );

        // partB2a: ;( ->(number(T), T1 is T+1), T1 = ['+',T,1] )
        let t1_is_t_plus_1 = Term::Compound(
            "is".into(),
            vec![
                t1.clone(),
                Term::Compound("+".into(), vec![t.clone(), Term::integer(1)]),
            ],
        );
        let t1_eq_plus = Term::Compound(
            "=".into(),
            vec![
                t1.clone(),
                Term::List(vec![Term::Atom("+".into()), t.clone(), Term::integer(1)]),
            ],
        );
        let part_b2a = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![num_t.clone(), t1_is_t_plus_1]),
                t1_eq_plus,
            ],
        );
        // partB2: ;( ->(0 == M, R = T), ,(partB2a, fd3(N,T1,R)) )
        let zero_eq_m = Term::Compound("==".into(), vec![Term::integer(0), mm.clone()]);
        let r_eq_t = Term::Compound("=".into(), vec![r.clone(), t.clone()]);
        let fd3_recurse = Term::Compound("fd3".into(), vec![n.clone(), t1.clone(), r.clone()]);
        let part_b2 = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![zero_eq_m, r_eq_t]),
                Term::Compound(",".into(), vec![part_b2a, fd3_recurse]),
            ],
        );

        let part_b = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![x_gt_n, r_eq_n]),
                Term::Compound(",".into(), vec![part_b1, part_b2]),
            ],
        );

        let fd3_body = Term::Compound(",".into(), vec![part_a, part_b]);
        let fd3_head = Term::Compound("fd3".into(), vec![n.clone(), t.clone(), r.clone()]);
        let fd3_clause = Term::Compound(":-".into(), vec![fd3_head, fd3_body]);

        let q1_head = Term::Compound("q1".into(), vec![r.clone()]);
        let q1_body = Term::Compound(
            "fd3".into(),
            vec![
                Term::integer(5353725700019i64),
                Term::integer(2),
                r.clone(),
            ],
        );
        let q1_clause = Term::Compound(":-".into(), vec![q1_head, q1_body]);

        let mut m = MachineBuilder::default().build();
        m.add_clauses(vec![fd3_clause, q1_clause])
            .expect("L2 add_clauses");
        time_case(&mut m, "L2", "q1(R).", steps);
    }

    // Case L3: like L2 but predicate named `find-divisor` (hyphen).
    {
        let n = v("N");
        let t = v("T");
        let r = v("R");
        let x = v("X");
        let mm = v("M");
        let t1 = v("T1");
        let num_t = Term::Compound("number".into(), vec![t.clone()]);

        let x_is_tt = Term::Compound(
            "is".into(),
            vec![
                x.clone(),
                Term::Compound("*".into(), vec![t.clone(), t.clone()]),
            ],
        );
        let x_eq_star = Term::Compound(
            "=".into(),
            vec![
                x.clone(),
                Term::List(vec![Term::Atom("*".into()), t.clone(), t.clone()]),
            ],
        );
        let part_a = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![num_t.clone(), x_is_tt]),
                x_eq_star,
            ],
        );

        let x_gt_n = Term::Compound(">".into(), vec![x.clone(), n.clone()]);
        let r_eq_n = Term::Compound("=".into(), vec![r.clone(), n.clone()]);

        let m_is_n_rem_t = Term::Compound(
            "is".into(),
            vec![
                mm.clone(),
                Term::Compound("rem".into(), vec![n.clone(), t.clone()]),
            ],
        );
        let m_eq_pct = Term::Compound(
            "=".into(),
            vec![
                mm.clone(),
                Term::List(vec![Term::Atom("%".into()), n.clone(), t.clone()]),
            ],
        );
        let part_b1 = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![num_t.clone(), m_is_n_rem_t]),
                m_eq_pct,
            ],
        );

        let t1_is_t_plus_1 = Term::Compound(
            "is".into(),
            vec![
                t1.clone(),
                Term::Compound("+".into(), vec![t.clone(), Term::integer(1)]),
            ],
        );
        let t1_eq_plus = Term::Compound(
            "=".into(),
            vec![
                t1.clone(),
                Term::List(vec![Term::Atom("+".into()), t.clone(), Term::integer(1)]),
            ],
        );
        let part_b2a = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![num_t.clone(), t1_is_t_plus_1]),
                t1_eq_plus,
            ],
        );
        let zero_eq_m = Term::Compound("==".into(), vec![Term::integer(0), mm.clone()]);
        let r_eq_t = Term::Compound("=".into(), vec![r.clone(), t.clone()]);
        let fd_recurse = Term::Compound("find-divisor".into(), vec![n.clone(), t1.clone(), r.clone()]);
        let part_b2 = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![zero_eq_m, r_eq_t]),
                Term::Compound(",".into(), vec![part_b2a, fd_recurse]),
            ],
        );

        let part_b = Term::Compound(
            ";".into(),
            vec![
                Term::Compound("->".into(), vec![x_gt_n, r_eq_n]),
                Term::Compound(",".into(), vec![part_b1, part_b2]),
            ],
        );

        let fd_body = Term::Compound(",".into(), vec![part_a, part_b]);
        let fd_head = Term::Compound("find-divisor".into(), vec![n.clone(), t.clone(), r.clone()]);
        let fd_clause = Term::Compound(":-".into(), vec![fd_head, fd_body]);

        let q1_head = Term::Compound("q1".into(), vec![r.clone()]);
        let q1_body = Term::Compound(
            "find-divisor".into(),
            vec![
                Term::integer(5353725700019i64),
                Term::integer(2),
                r.clone(),
            ],
        );
        let q1_clause = Term::Compound(":-".into(), vec![q1_head, q1_body]);

        let mut m = MachineBuilder::default().build();
        m.add_clauses(vec![fd_clause, q1_clause])
            .expect("L3 add_clauses");
        time_case(&mut m, "L3", "q1(R).", steps);
    }
}

#[test]
#[ignore]
fn probe_fd_wrap() {
    let steps: u64 = 2_313_811;
    let src = r#"a1(N,T,R) :- ( number(T) -> X is T*T ; X = ['*',T,T] ), ( X > N -> R = N ; ( number(T) -> M is N rem T ; M = ['%',N,T] ), ( M == 0 -> R = T ; ( number(T) -> T1 is T+1 ; T1 = ['+',T,1] ), a1(N,T1,R) ) ).
a2(N,T,R) :- ( number(T) -> X is T*T ; X = ['*',T,T] ), ( X > N -> R = N ; ( number(T) -> M is N rem T ; M = ['%',N,T] ), ( 0 == M -> R = T ; ( number(T) -> T1 is T+1 ; T1 = ['+',T,1] ), a2(N,T1,R) ) ).
qa1(R) :- a1(5353725700019, 2, R).
qa2(R) :- a2(5353725700019, 2, R)."#;
    let cases = [
        ("A1", "a1(5353725700019,2,R)."),
        ("A2", "a2(5353725700019,2,R)."),
        ("A3", "qa1(R)."),
        ("A4", "qa2(R)."),
    ];
    for (name, q) in cases {
        let mut m = MachineBuilder::default().build();
        m.consult_module_string("user", src);
        time_case(&mut m, name, q, steps);
    }
}

#[test]
#[ignore]
fn probe_fd_alloc() {
    let steps: u64 = 1_000_000;
    let cases = [
        ("b1", "b1(N,T,R) :- ( T > N -> R = T ; T1 is T+1, b1(N,T1,R) )."),
        ("b2", "b2(N,T,R) :- ( T > N -> R = T ; X is T*T, X >= 0, T1 is T+1, b2(N,T1,R) )."),
        ("b3", "b3(N,T,R) :- ( T > N -> R = T ; ( number(T) -> T1 is T+1 ; T1 = ['+',T,1] ), b3(N,T1,R) )."),
        ("b4", "b4(N,T,R) :- ( T > N -> R = T ; M is N rem T, ( M == -1 -> R = T ; T1 is T+1, b4(N,T1,R) ) )."),
        ("b5", "b5(N,T,R) :- ( T > N -> R = T ; ( number(T) -> X is T*T ; X = ['*',T,T] ), ( X > 0 -> T1 is T+1, b5(N,T1,R) ; R = T ) )."),
        ("b6", "b6(N,T,R) :- ( T > N -> R = T ; number(T), T1 is T+1, b6(N,T1,R) )."),
        ("b7", "b7(N,T,R) :- ( T > N -> R = T ; ( true -> T1 is T+1 ; T1 = ['+',T,1] ), b7(N,T1,R) )."),
        ("b8", "b8(N,T,R) :- ( T > N -> R = T ; ( T >= 0 -> T1 is T+1 ; T1 = ['+',T,1] ), b8(N,T1,R) )."),
        ("b9", "b9(N,T,R) :- ( T > N -> R = T ; ( number(T) -> T1 is T+1 ; T1 = x ), b9(N,T1,R) )."),
        ("b10", "b10(N,T,R) :- T > N, !, R = T.\nb10(N,T,R) :- T1 is T+1, b10(N,T1,R)."),
    ];
    for (name, src) in cases {
        let mut m = MachineBuilder::default().build();
        m.consult_module_string("user", src);
        let q = format!("{}(1000001,2,R).", name);
        time_case(&mut m, name, &q, steps);
    }
}

#[test]
#[ignore]
fn probe_wam_dump() {
    let mut m = MachineBuilder::default().build();
    let src = r#":- use_module(library(diag)).
b1(N,T,R) :- ( T > N -> R = T ; T1 is T+1, b1(N,T1,R) ).
b3(N,T,R) :- ( T > N -> R = T ; ( number(T) -> T1 is T+1 ; T1 = ['+',T,1] ), b3(N,T1,R) ).
b6(N,T,R) :- ( T > N -> R = T ; number(T), T1 is T+1, b6(N,T1,R) ).
b7(N,T,R) :- ( T > N -> R = T ; ( true -> T1 is T+1 ; T1 = ['+',T,1] ), b7(N,T1,R) ).
b9(N,T,R) :- ( T > N -> R = T ; ( number(T) -> T1 is T+1 ; T1 = x ), b9(N,T1,R) ).
b10(N,T,R) :- T > N, !, R = T.
b10(N,T,R) :- T1 is T+1, b10(N,T1,R)."#;
    m.consult_module_string("user", src);
    for p in ["b1", "b3", "b6", "b7", "b9", "b10"] {
        println!("== {p}");
        for ans in m.run_query(format!("wam_instructions({p}/3, Is).")) {
            println!("{ans:?}");
        }
    }
}

#[test]
#[ignore]
fn probe_fd_num() {
    let steps: u64 = 2_313_811;
    let cases = [
        ("n1", "n1(N,T,Out) :- T1 is T*T, ( T1 > N -> Out = N ; ( 0 =:= N rem T -> Out = T ; T2 is T+1, n1(N,T2,Out) ) )."),
        ("n2", "n2(N,T,Out) :- T1 is T*T, T1 > N, !, Out = N.\nn2(N,T,Out) :- 0 =:= N rem T, !, Out = T.\nn2(N,T,Out) :- T2 is T+1, n2(N,T2,Out)."),
        ("n3", "n3(N,T,Out) :- ( T*T > N -> Out = N ; ( 0 =:= N rem T -> Out = T ; T2 is T+1, n3(N,T2,Out) ) )."),
    ];
    for (name, src) in cases {
        let mut m = MachineBuilder::default().build();
        m.consult_module_string("user", src);
        let q = format!("{}(5353725700019,2,R).", name);
        time_case(&mut m, name, &q, steps);
    }
}
