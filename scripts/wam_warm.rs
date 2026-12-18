//! Compile this probe against each release rlib. See the benchmark report for commands.
//! Inputs must contain definitions followed by one read-only, single-result query.
use mork_metta::parser::{TopForm, parse_forms};
use std::time::Instant;

fn main() {
    let mut args = std::env::args().skip(1);
    let definitions = std::fs::read_to_string(args.next().unwrap()).unwrap();
    let query = args.next().unwrap();
    let iterations: usize = args.next().unwrap().parse().unwrap();
    assert!(iterations > 0);
    let mut forms = parse_forms(&query).unwrap();
    assert_eq!(forms.len(), 1);
    let TopForm::Runnable(expr) = forms.pop().unwrap() else {
        panic!("expected a runnable");
    };

    let start = Instant::now();
    #[cfg(wam)]
    let mut engine = mork_metta::wam::Wam::new();
    #[cfg(not(wam))]
    let mut engine = mork_metta::Runtime::with_space(Box::new(mork_metta::space::MorkSpace::new()));
    let initialized = Instant::now();
    #[cfg(wam)]
    engine.load(&definitions).unwrap();
    #[cfg(not(wam))]
    for form in parse_forms(&definitions).unwrap() {
        assert!(engine.load_form(form).unwrap().is_none());
    }
    let loaded = Instant::now();

    let mut run = || {
        #[cfg(wam)]
        {
            let answers = engine.eval(&expr).unwrap();
            assert_eq!(answers.len(), 1);
            mork_metta::wam::show(&answers[0])
        }
        #[cfg(not(wam))]
        {
            engine
                .load_form(TopForm::Runnable(expr.clone()))
                .unwrap()
                .unwrap()
                .to_sexpr_string()
        }
    };
    let first = run();
    let warmed = Instant::now();
    for _ in 0..iterations {
        assert_eq!(run(), first);
    }
    let end = Instant::now();
    eprintln!(
        "{} {} {} {} {}",
        (initialized - start).as_nanos(),
        (loaded - initialized).as_nanos(),
        (warmed - loaded).as_nanos(),
        (end - warmed).as_nanos(),
        iterations
    );
    println!("{first}");
}
