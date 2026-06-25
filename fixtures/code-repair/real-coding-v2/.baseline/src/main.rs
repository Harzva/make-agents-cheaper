use std::env;
use std::fs;
use std::process;

#[derive(Debug, Clone, PartialEq, Eq)]
struct Record {
    project: String,
    input_tokens: u64,
    cached_input_tokens: u64,
    output_tokens: u64,
    success: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct Summary {
    records: usize,
    input_tokens: u64,
    cached_input_tokens: u64,
    uncached_input_tokens: u64,
    output_tokens: u64,
    successes: usize,
}

fn main() {
    if let Err(error) = run(env::args().skip(1).collect()) {
        eprintln!("error: {error}");
        process::exit(1);
    }
}

fn run(args: Vec<String>) -> Result<(), String> {
    match args.as_slice() {
        [] => {
            print_help();
            Ok(())
        }
        [flag] if flag == "--help" || flag == "-h" => {
            print_help();
            Ok(())
        }
        [command, path] if command == "summarize" => {
            let records = load_records(path)?;
            let summary = summarize(&records);
            print_summary(&summary);
            Ok(())
        }
        [command, ..] if command == "summarize" => {
            Err("usage: cache-fixture-v2 summarize <csv-path>".to_string())
        }
        [unknown, ..] => Err(format!("unknown command: {unknown}")),
    }
}

fn print_help() {
    println!("cache-fixture-v2");
    println!();
    println!("Usage:");
    println!("  cache-fixture-v2 summarize <csv-path>");
}

fn load_records(path: &str) -> Result<Vec<Record>, String> {
    let text = fs::read_to_string(path).map_err(|error| format!("{path}: {error}"))?;
    parse_records(&text)
}

fn parse_records(text: &str) -> Result<Vec<Record>, String> {
    let mut records = Vec::new();
    for (line_index, line) in text.lines().enumerate() {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        records.push(
            parse_record(trimmed).map_err(|error| format!("line {}: {error}", line_index + 1))?,
        );
    }
    if records.is_empty() {
        return Err("no records found".to_string());
    }
    Ok(records)
}

fn parse_record(line: &str) -> Result<Record, String> {
    let fields: Vec<_> = line.split(',').map(str::trim).collect();
    if fields.len() != 5 {
        return Err("expected 5 CSV fields".to_string());
    }
    Ok(Record {
        project: fields[0].to_string(),
        input_tokens: parse_u64(fields[1], "input_tokens")?,
        cached_input_tokens: parse_u64(fields[2], "cached_input_tokens")?,
        output_tokens: parse_u64(fields[3], "output_tokens")?,
        success: parse_bool(fields[4])?,
    })
}

fn parse_u64(value: &str, name: &str) -> Result<u64, String> {
    value
        .parse::<u64>()
        .map_err(|_| format!("{name} must be a non-negative integer"))
}

fn parse_bool(value: &str) -> Result<bool, String> {
    match value {
        "true" => Ok(true),
        "false" => Ok(false),
        _ => Err("success must be true or false".to_string()),
    }
}

fn summarize(records: &[Record]) -> Summary {
    let mut summary = Summary {
        records: records.len(),
        input_tokens: 0,
        cached_input_tokens: 0,
        uncached_input_tokens: 0,
        output_tokens: 0,
        successes: 0,
    };
    for record in records {
        summary.input_tokens += record.input_tokens;
        summary.cached_input_tokens += record.cached_input_tokens;
        summary.uncached_input_tokens += record.input_tokens - record.cached_input_tokens;
        summary.output_tokens += record.output_tokens;
        if record.success {
            summary.successes += 1;
        }
    }
    summary
}

fn print_summary(summary: &Summary) {
    let cache_hit_rate = percent(summary.cached_input_tokens, summary.input_tokens);
    let success_rate = percent(summary.successes as u64, summary.records as u64);

    println!("records={}", summary.records);
    println!("input_tokens={}", summary.input_tokens);
    println!("cached_input_tokens={}", summary.cached_input_tokens);
    println!("uncached_input_tokens={}", summary.uncached_input_tokens);
    println!("output_tokens={}", summary.output_tokens);
    println!("cache_hit_rate={cache_hit_rate:.2}%");
    println!("success_rate={success_rate:.2}%");
}

fn percent(part: u64, total: u64) -> f64 {
    if total == 0 {
        return 0.0;
    }
    part as f64 * 100.0 / total as f64
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_and_summarizes_records() {
        let records = parse_records("alpha,100,75,10,true\nbeta,100,25,30,false\n").unwrap();
        let summary = summarize(&records);

        assert_eq!(records[0].project, "alpha");
        assert_eq!(summary.records, 2);
        assert_eq!(summary.input_tokens, 200);
        assert_eq!(summary.cached_input_tokens, 100);
        assert_eq!(summary.uncached_input_tokens, 100);
        assert_eq!(summary.output_tokens, 40);
        assert_eq!(summary.successes, 1);
    }

    #[test]
    fn reports_bad_rows() {
        let error = parse_records("alpha,100,missing,10,true\n").unwrap_err();

        assert!(error.contains("line 1"));
        assert!(error.contains("cached_input_tokens"));
    }
}
