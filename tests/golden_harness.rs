//! Backend-agnostic golden harness. Backend chosen by env MORK_BACKEND (vm|wam).
use std::fs;
use std::io::Read;
use std::path::Path;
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

fn backend_command(backend: &str, all_answers: bool) -> Command {
    if backend == "wam" {
        let mut command = Command::new(std::env::current_exe().unwrap());
        command.arg(if all_answers {
            "--wam-all"
        } else {
            "--wam-first"
        });
        command
    } else {
        Command::new(env!("CARGO_BIN_EXE_mork-metta"))
    }
}

fn selected_backend() -> String {
    std::env::var("MORK_BACKEND").unwrap_or_else(|_| "vm".to_string())
}

#[cfg(feature = "wam")]
fn run_wam_child(mode: &str, path: &Path) -> Result<(), String> {
    let lines = if mode == "--wam-all" {
        mork_metta::wam::run_file_all(path)
    } else {
        mork_metta::wam::run_file_cli(path)
    };
    for line in lines.map_err(|err| err.to_string())? {
        println!("{line}");
    }
    Ok(())
}

#[cfg(not(feature = "wam"))]
fn run_wam_child(_mode: &str, _path: &Path) -> Result<(), String> {
    Err("Build the golden test with the wam feature to test WAM".to_string())
}

fn main() {
    let mut args = std::env::args_os().skip(1);
    if let Some(mode) = args.next().and_then(|arg| arg.into_string().ok())
        && matches!(mode.as_str(), "--wam-all" | "--wam-first")
    {
        let path = args.next().expect("golden test input path");
        if let Err(err) = run_wam_child(&mode, Path::new(&path)) {
            eprintln!("Error: {err}");
            std::process::exit(1);
        }
        return;
    }

    golden();
    quoted_cons_matches_vm_oracle();
    stored_cons_patterns_match_vm_oracle();
    file_results_and_effects_match_vm_oracle();
    file_empty_result_matches_vm_oracle();
}

fn run_one(backend: &str, name: &str, timeout: Duration) -> Outcome {
    let exp_path = format!("tests/golden/{name}.expected");
    let expected: Vec<String> = fs::read_to_string(&exp_path)
        .unwrap_or_default()
        .lines()
        .filter(|l| !l.starts_with('#'))
        .map(|l| l.to_string())
        .collect();
    let mut child = match backend_command(backend, true)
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

fn golden() {
    let backend = selected_backend();
    assert!(
        matches!(backend.as_str(), "vm" | "wam"),
        "unknown MORK_BACKEND `{backend}` (expected `vm` or `wam`)"
    );
    assert!(
        backend != "wam" || cfg!(feature = "wam"),
        "Build the golden test with the wam feature to test WAM"
    );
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
        let backend = backend.clone();
        handles.push(std::thread::spawn(move || {
            loop {
                let next = q.lock().unwrap().pop();
                let Some(name) = next else { break };
                let r = run_one(&backend, &name, Duration::from_secs(timeout_s));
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

    eprintln!(
        "golden[{backend}] total={} PASS={pass} FAIL={fail} TIMEOUT={to} CRASH={crash}",
        results.len()
    );

    let baseline: usize = fs::read_to_string(format!("tests/golden/baseline-{backend}.txt"))
        .ok()
        .and_then(|s| s.trim().parse().ok())
        .unwrap_or(0);
    // Protect all passing fixtures listed in the baseline.
    let list_path = format!("tests/golden/passing-{backend}.txt");
    let listed: Vec<String> = fs::read_to_string(&list_path)
        .map(|s| {
            s.lines()
                .map(str::trim)
                .filter(|l| !l.is_empty())
                .map(String::from)
                .collect()
        })
        .unwrap_or_default();
    let broken: Vec<String> = listed
        .iter()
        .filter_map(|name| {
            let outcome = results.iter().find(|(fixture, _)| fixture == name);
            match outcome.map(|(_, outcome)| outcome) {
                Some(Outcome::Pass) => None,
                Some(Outcome::Fail(reason) | Outcome::Crash(reason)) => {
                    Some(format!("{name}: {reason}"))
                }
                Some(Outcome::Timeout) => Some(format!("{name}: timeout")),
                None => Some(format!("{name}: missing fixture")),
            }
        })
        .collect();
    assert!(
        broken.is_empty(),
        "golden[{backend}] ratchet: previously passing golden files now fail: {broken:?}"
    );
    assert!(
        pass >= baseline,
        "golden[{backend}] regression: pass {pass} < baseline {baseline}"
    );
}

fn quoted_cons_matches_vm_oracle() {
    let source = "!(== (quote (cons c4701 ())) (quote (c4701)))\n";
    let path = std::env::temp_dir().join(format!("mork-cons-oracle-{}.metta", std::process::id()));
    fs::write(&path, source).unwrap();
    let output = backend_command(&selected_backend(), false)
        .arg(&path)
        .output()
        .unwrap();
    fs::remove_file(path).unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8_lossy(&output.stdout);
    assert_eq!(
        stdout
            .trim()
            .trim_matches(&['[', ']'][..])
            .to_ascii_lowercase(),
        "false"
    );
}

fn stored_cons_patterns_match_vm_oracle() {
    let source = "(x (cons c4701 ()))\n!(match &self (x (c4701)) incorrect)\n!(match &self (x (cons c4701 ())) correct)\n";
    let path = std::env::temp_dir().join(format!(
        "mork-stored-cons-oracle-{}.metta",
        std::process::id()
    ));
    fs::write(&path, source).unwrap();
    let output = backend_command(&selected_backend(), false)
        .arg(&path)
        .output()
        .unwrap();
    fs::remove_file(path).unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8_lossy(&output.stdout);
    assert!(!stdout.contains("incorrect"), "{stdout}");
    assert!(stdout.contains("correct"), "{stdout}");
}

fn file_results_and_effects_match_vm_oracle() {
    // Archived VM evaluates both alternatives, returns the first result, and
    // retains side effects from both alternatives.
    let source = "(edge a)\n(edge b)\n!(let $x (match &self (edge $x) $x) (let $_ (add-atom &self (seen $x)) $x))\n!(match &self (seen b) bad)\n!(match &self (seen a) good)\n";
    let path = std::env::temp_dir().join(format!("mork-file-oracle-{}.metta", std::process::id()));
    fs::write(&path, source).unwrap();
    let output = backend_command(&selected_backend(), false)
        .arg(&path)
        .output()
        .unwrap();
    fs::remove_file(path).unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(String::from_utf8_lossy(&output.stdout), "a\nbad\ngood\n");
}

fn file_empty_result_matches_vm_oracle() {
    let source = "!(match &self (missing $x) $x)\n!(+ 1 2)\n";
    let path = std::env::temp_dir().join(format!("mork-empty-oracle-{}.metta", std::process::id()));
    fs::write(&path, source).unwrap();
    let output = backend_command(&selected_backend(), false)
        .arg(&path)
        .output()
        .unwrap();
    fs::remove_file(path).unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(String::from_utf8_lossy(&output.stdout), "3\n");
}
