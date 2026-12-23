use super::resolve_python_import;
use std::fs;

#[test]
fn python_import_search_order_and_fallbacks() {
    let name = format!("wam_import_resolution_{}", std::process::id());
    let base = std::env::temp_dir().join(&name);
    fs::create_dir_all(&base).unwrap();
    let local = format!("{name}.py");
    let local_path = std::path::Path::new(&local);
    let nested = base.join(&name);
    let nested_py = base.join(&local);
    assert_eq!(resolve_python_import(&name, &base), None);
    fs::write(&nested_py, "nested extension").unwrap();
    assert_eq!(resolve_python_import(&name, &base), Some(nested_py.clone()));
    fs::write(&nested, "nested direct").unwrap();
    assert_eq!(resolve_python_import(&name, &base), Some(nested));
    fs::write(local_path, "local extension").unwrap();
    assert_eq!(
        resolve_python_import(&name, &base),
        Some(local_path.to_path_buf())
    );
    fs::write(&name, "local direct").unwrap();
    assert_eq!(
        resolve_python_import(&name, &base),
        Some(name.clone().into())
    );
    fs::remove_file(&name).unwrap();
    fs::remove_file(local_path).unwrap();
    fs::remove_dir_all(base).unwrap();
}
