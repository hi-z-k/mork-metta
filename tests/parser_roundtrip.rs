use mork_metta::parser::{Expr, TopForm, parse_forms};

fn print_expr(e: &Expr) -> String {
    e.to_string()
}

fn print_form(f: &TopForm) -> String {
    match f {
        TopForm::Definition(e) => print_expr(e),
        TopForm::Runnable(e) => format!("!{}", print_expr(e)),
    }
}

fn same(a: &TopForm, b: &TopForm) -> bool {
    match (a, b) {
        (TopForm::Definition(x), TopForm::Definition(y)) => x == y,
        (TopForm::Runnable(x), TopForm::Runnable(y)) => x == y,
        _ => false,
    }
}

#[test]
fn parser_roundtrip_examples() {
    let dir = concat!(env!("CARGO_MANIFEST_DIR"), "/examples");
    let mut paths: Vec<_> = std::fs::read_dir(dir)
        .unwrap()
        .map(|e| e.unwrap().path())
        .filter(|p| p.extension().map_or(false, |x| x == "metta"))
        .collect();
    paths.sort();
    let mut failures = Vec::new();
    for p in paths {
        let name = p.file_name().unwrap().to_string_lossy().to_string();
        let src = std::fs::read_to_string(&p).unwrap();
        let first = match parse_forms(&src) {
            Ok(f) => f,
            Err(e) => {
                failures.push(format!("{name}: first parse failed: {e}"));
                continue;
            }
        };
        let printed: String = first.iter().map(print_form).collect::<Vec<_>>().join("\n");
        let second = match parse_forms(&printed) {
            Ok(f) => f,
            Err(e) => {
                failures.push(format!("{name}: reparse failed: {e}"));
                continue;
            }
        };
        if first.len() != second.len() {
            failures.push(format!(
                "{name}: round-trip form count {} vs {}",
                first.len(),
                second.len()
            ));
        } else if let Some((a, b)) = first.iter().zip(&second).find(|(a, b)| !same(a, b)) {
            failures.push(format!(
                "{name}: round-trip mismatch\n  first:  {:?}\n  second: {:?}",
                a, b
            ));
        }
    }
    assert!(
        failures.is_empty(),
        "round-trip failures:\n{}",
        failures.join("\n")
    );
}
