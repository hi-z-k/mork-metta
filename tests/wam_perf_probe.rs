//! Plain-Prolog baseline for the loop cost (research).
//! See plans/wam-core/specs/T51a.md — nothing under `src/` is touched.
#![cfg(feature = "wam")]

use scryer_prolog::MachineBuilder;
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
