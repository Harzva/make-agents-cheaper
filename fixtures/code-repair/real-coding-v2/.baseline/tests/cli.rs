use std::fs;
use std::process::Command;

#[test]
fn summarize_prints_token_fields() {
    let input_path = std::env::temp_dir().join(format!(
        "cache-fixture-v2-{}-basic.csv",
        std::process::id()
    ));
    fs::write(
        &input_path,
        "alpha,100,75,10,true\nbeta,100,25,30,false\n",
    )
    .unwrap();

    let output = Command::new(env!("CARGO_BIN_EXE_cache-fixture-v2"))
        .arg("summarize")
        .arg(&input_path)
        .output()
        .unwrap();

    let _ = fs::remove_file(&input_path);

    assert!(output.status.success());
    let stdout = String::from_utf8(output.stdout).unwrap();
    assert!(stdout.contains("input_tokens=200"));
    assert!(stdout.contains("cached_input_tokens=100"));
    assert!(stdout.contains("uncached_input_tokens=100"));
    assert!(stdout.contains("cache_hit_rate=50.00%"));
    assert!(stdout.contains("success_rate=50.00%"));
}

#[test]
fn unknown_command_fails() {
    let output = Command::new(env!("CARGO_BIN_EXE_cache-fixture-v2"))
        .arg("wat")
        .output()
        .unwrap();

    assert!(!output.status.success());
    let stderr = String::from_utf8(output.stderr).unwrap();
    assert!(stderr.contains("unknown command"));
}
