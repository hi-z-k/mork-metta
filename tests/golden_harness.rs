//! Backend-agnostic golden harness. Backend chosen by env MORK_BACKEND (vm|wam).
use std::fs;
use std::io::Read;
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[derive(Clone, Debug)]
enum Outcome {
    Pass,
    Fail(String),
    Timeout,
    Crash(String),
}

fn cut(s: &str) -> String {
    s.chars().take(200).collect()
}

fn split_items(line: &str) -> Vec<String> {
    let t = line.trim();
    let inner = t
        .strip_prefix('[')
        .map(|r| r.strip_suffix(']').unwrap_or(r))
        .unwrap_or(t);
    let mut items = Vec::new();
    let mut cur = String::new();
    let (mut depth, mut in_str, mut esc) = (0i32, false, false);
    for c in inner.chars() {
        if in_str {
            cur.push(c);
            if esc {
                esc = false;
            } else if c == '\\' {
                esc = true;
            } else if c == '"' {
                in_str = false;
            }
            continue;
        }
        match c {
            '"' => {
                in_str = true;
                cur.push(c);
            }
            '(' => {
                depth += 1;
                cur.push(c);
            }
            ')' => {
                depth -= 1;
                cur.push(c);
            }
            ',' if depth == 0 => {
                items.push(cur.trim().to_string());
                cur.clear();
            }
            _ => cur.push(c),
        }
    }
    items.push(cur.trim().to_string());
    items.sort();
    items
}

fn run_one(extra: &[&str], name: &str, timeout: Duration) -> Outcome {
    let exp_path = format!("tests/golden/{name}.expected");
    let expected: Vec<String> = fs::read_to_string(&exp_path)
        .unwrap_or_default()
        .lines()
        .filter(|l| !l.starts_with('#'))
        .map(|l| l.to_string())
        .collect();
    let mut child = match Command::new(env!("CARGO_BIN_EXE_mork-metta"))
        .args(extra)
        .arg(format!("examples/{name}.metta"))
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
    {
        Ok(c) => c,
        Err(e) => return Outcome::Crash(cut(&format!("spawn failed: {e}"))),
    };
    let mut so = child.stdout.take().unwrap();
    let mut se = child.stderr.take().unwrap();
    let h_out = std::thread::spawn(move || {
        let mut b = Vec::new();
        let _ = so.read_to_end(&mut b);
        b
    });
    let h_err = std::thread::spawn(move || {
        let mut b = Vec::new();
        let _ = se.read_to_end(&mut b);
        b
    });
    let start = Instant::now();
    let status = loop {
        match child.try_wait() {
            Ok(Some(s)) => break s,
            Ok(None) => {
                if start.elapsed() > timeout {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Outcome::Timeout;
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            Err(e) => return Outcome::Crash(cut(&format!("wait failed: {e}"))),
        }
    };
    let out = String::from_utf8_lossy(&h_out.join().unwrap_or_default()).to_string();
    let err = String::from_utf8_lossy(&h_err.join().unwrap_or_default()).to_string();
    if !status.success() {
        return Outcome::Crash(cut(&err));
    }
    let actual: Vec<String> = out
        .lines()
        .filter_map(|l| {
            // The VM prints bare results (`true`), not `[true]`; wrap them.
            // Skip test commentary (`is X, should Y. ...`) and diagnostics.
            if l.starts_with('[') {
                Some(l.to_string())
            } else if l.trim().is_empty()
                || l.starts_with("is ")
                || l.contains(", should ")
                || l.starts_with("Error")
                || l.starts_with("thread ")
                || l.starts_with("note:")
            {
                None
            } else {
                Some(format!("[{}]", l.trim()))
            }
        })
        .collect();
    if expected.len() != actual.len() {
        let e = expected.first().cloned().unwrap_or_default();
        let a = actual.first().cloned().unwrap_or_default();
        return Outcome::Fail(format!(
            "line count expected {} actual {}; first exp `{}` act `{}`",
            expected.len(),
            actual.len(),
            cut(&e),
            cut(&a)
        ));
    }
    for (e, a) in expected.iter().zip(actual.iter()) {
        if split_items(e) != split_items(a) {
            return Outcome::Fail(format!("exp `{}` act `{}`", cut(e), cut(a)));
        }
    }
    Outcome::Pass
}

fn tag(o: &Outcome) -> &'static str {
    match o {
        Outcome::Pass => "PASS",
        Outcome::Fail(_) => "FAIL",
        Outcome::Timeout => "TIMEOUT",
        Outcome::Crash(_) => "CRASH",
    }
}

#[test]
fn golden() {
    let backend = std::env::var("MORK_BACKEND").unwrap_or_else(|_| "vm".to_string());
    let extra: Vec<&'static str> = match backend.as_str() {
        "vm" => vec![],
        "wam" => vec!["--wam", "--all-answers"],
        other => panic!("unknown MORK_BACKEND `{other}` (expected `vm` or `wam`)"),
    };
    let timeout_s: u64 = std::env::var("MORK_GOLDEN_TIMEOUT_S")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(10);
    let mut names: Vec<String> = fs::read_dir("tests/golden")
        .unwrap()
        .filter_map(|e| e.ok())
        .filter_map(|e| {
            let n = e.file_name().to_string_lossy().to_string();
            n.strip_suffix(".expected").map(|s| s.to_string())
        })
        .collect();
    names.sort();

    let queue = Arc::new(Mutex::new(
        names.clone().into_iter().rev().collect::<Vec<_>>(),
    ));
    let (tx, rx) = mpsc::channel::<(String, Outcome)>();
    let mut handles = Vec::new();
    for _ in 0..4 {
        let q = Arc::clone(&queue);
        let tx = tx.clone();
        let extra = extra.clone();
        handles.push(std::thread::spawn(move || {
            loop {
                let next = q.lock().unwrap().pop();
                let Some(name) = next else { break };
                let r = run_one(&extra, &name, Duration::from_secs(timeout_s));
                let _ = tx.send((name, r));
            }
        }));
    }
    drop(tx);
    let mut results: Vec<(String, Outcome)> = rx.iter().collect();
    for h in handles {
        let _ = h.join();
    }
    results.sort_by(|a, b| a.0.cmp(&b.0));

    let count = |t: &str| results.iter().filter(|(_, o)| tag(o) == t).count();
    let (pass, fail, to, crash) = (
        count("PASS"),
        count("FAIL"),
        count("TIMEOUT"),
        count("CRASH"),
    );

    let status_path = PathBuf::from(format!("tests/golden/STATUS-{backend}.md"));
    let prev: Vec<String> = fs::read_to_string(&status_path)
        .map(|s| s.lines().map(|l| l.to_string()).collect())
        .unwrap_or_default();

    let mut md = format!(
        "# Golden status: {backend}\n\nTotal {} | PASS {pass} | FAIL {fail} | TIMEOUT {to} | CRASH {crash}\n\n",
        results.len()
    );
    for (n, o) in &results {
        let detail = match o {
            Outcome::Fail(d) | Outcome::Crash(d) => format!(" {}", d.replace('\n', " ")),
            _ => String::new(),
        };
        md.push_str(&format!("{n}: {}{detail}\n", tag(o)));
    }
    fs::write(&status_path, md).unwrap();
    eprintln!(
        "golden[{backend}] total={} PASS={pass} FAIL={fail} TIMEOUT={to} CRASH={crash}",
        results.len()
    );

    let baseline: usize = fs::read_to_string(format!("tests/golden/baseline-{backend}.txt"))
        .ok()
        .and_then(|s| s.trim().parse().ok())
        .unwrap_or(0);
    let regressed: Vec<&str> = results
        .iter()
        .filter(|(n, o)| {
            tag(o) != "PASS" && prev.iter().any(|l| l.starts_with(&format!("{n}: PASS")))
        })
        .map(|(n, _)| n.as_str())
        .collect();
    // Per-file ratchet: every golden file listed in `passing-{backend}.txt` must still pass.
    // New passes are added to the list; names are never removed by the harness.
    let list_path = PathBuf::from(format!("tests/golden/passing-{backend}.txt"));
    let listed: Vec<String> = fs::read_to_string(&list_path)
        .map(|s| {
            s.lines()
                .map(str::trim)
                .filter(|l| !l.is_empty())
                .map(String::from)
                .collect()
        })
        .unwrap_or_default();
    let broken: Vec<&str> = listed
        .iter()
        .filter(|n| !results.iter().any(|(r, o)| r == *n && tag(o) == "PASS"))
        .map(String::as_str)
        .collect();
    if broken.is_empty() {
        let mut now: Vec<&str> = listed.iter().map(String::as_str).collect();
        now.extend(
            results
                .iter()
                .filter(|(_, o)| tag(o) == "PASS")
                .map(|(n, _)| n.as_str()),
        );
        now.sort_unstable();
        now.dedup();
        let mut text = now.join("\n");
        text.push('\n');
        fs::write(&list_path, text).unwrap();
    }
    assert!(
        broken.is_empty(),
        "golden[{backend}] ratchet: previously passing golden files now fail: {broken:?}"
    );
    assert!(
        pass >= baseline,
        "golden[{backend}] regression: pass {pass} < baseline {baseline}; regressed vs previous STATUS: {regressed:?}"
    );
}

#[test]
fn quoted_cons_matches_vm_oracle() {
    let source = "!(== (quote (cons c4701 ())) (quote (c4701)))\n";
    let path = std::env::temp_dir().join(format!("mork-cons-oracle-{}.metta", std::process::id()));
    fs::write(&path, source).unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_mork-metta"));
    if std::env::var("MORK_BACKEND").as_deref() == Ok("wam") {
        command.arg("--wam");
    }
    let output = command.arg(&path).output().unwrap();
    fs::remove_file(path).unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let stdout = String::from_utf8_lossy(&output.stdout);
    assert_eq!(stdout.trim().trim_matches(&['[', ']'][..]).to_ascii_lowercase(), "false");
}

#[test]
fn stored_cons_patterns_match_vm_oracle() {
    let source = "(x (cons c4701 ()))\n!(match &self (x (c4701)) incorrect)\n!(match &self (x (cons c4701 ())) correct)\n";
    let path = std::env::temp_dir().join(format!("mork-stored-cons-oracle-{}.metta", std::process::id()));
    fs::write(&path, source).unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_mork-metta"));
    if std::env::var("MORK_BACKEND").as_deref() == Ok("wam") {
        command.arg("--wam");
    }
    let output = command.arg(&path).output().unwrap();
    fs::remove_file(path).unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let stdout = String::from_utf8_lossy(&output.stdout);
    assert!(!stdout.contains("incorrect"), "{stdout}");
    assert!(stdout.contains("correct"), "{stdout}");
}


#[test]
fn file_results_and_effects_match_vm_oracle() {
    // Archived VM evaluates both alternatives, returns the first result, and
    // retains side effects from both alternatives.
    let source = "(edge a)\n(edge b)\n!(let $x (match &self (edge $x) $x) (let $_ (add-atom &self (seen $x)) $x))\n!(match &self (seen b) bad)\n!(match &self (seen a) good)\n";
    let path = std::env::temp_dir().join(format!("mork-file-oracle-{}.metta", std::process::id()));
    fs::write(&path, source).unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_mork-metta"));
    if std::env::var("MORK_BACKEND").as_deref() == Ok("wam") {
        command.arg("--wam");
    }
    let output = command.arg(&path).output().unwrap();
    fs::remove_file(path).unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    assert_eq!(String::from_utf8_lossy(&output.stdout), "a\nbad\ngood\n");
}

#[test]
fn file_empty_result_matches_vm_oracle() {
    let source = "!(match &self (missing $x) $x)\n!(+ 1 2)\n";
    let path = std::env::temp_dir().join(format!("mork-empty-oracle-{}.metta", std::process::id()));
    fs::write(&path, source).unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_mork-metta"));
    if std::env::var("MORK_BACKEND").as_deref() == Ok("wam") {
        command.arg("--wam");
    }
    let output = command.arg(&path).output().unwrap();
    fs::remove_file(path).unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    assert_eq!(String::from_utf8_lossy(&output.stdout), "3\n");
}
