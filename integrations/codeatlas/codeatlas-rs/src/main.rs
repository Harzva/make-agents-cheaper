use std::collections::{HashMap, HashSet};
use std::fs;
use std::io::{Read};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{SystemTime, UNIX_EPOCH, Instant};

use clap::{ArgAction, Parser, Subcommand};
use regex::Regex;
use serde::Serialize;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const CLI_SCHEMA_VERSION: u8 = 1;
const DEFAULT_MAX_FILE_BYTES: u64 = 2_000_000;
const DEFAULT_TOP_K: usize = 6;
const CHUNK_SIZE: usize = 48;
const CHUNK_TEXT_LIMIT: usize = 800;

#[derive(Parser, Debug)]
#[command(
    name = "codeatlas-rs",
    version,
    about = "CodeAtlas minimal Rust CLI (map/search PoC)",
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand, Debug)]
enum Commands {
    Map {
        repo: Option<String>,
        #[arg(long, action = ArgAction::SetTrue)]
        rebuild: bool,
        #[arg(long, action = ArgAction::SetTrue)]
        json: bool,
        #[arg(long, default_value_t = DEFAULT_MAX_FILE_BYTES)]
        max_file_bytes: u64,
    },
    Search {
        query: String,
        repo: Option<String>,
        #[arg(long, default_value_t = DEFAULT_TOP_K)]
        top_k: usize,
        #[arg(long, action = ArgAction::Append, default_value = "code")]
        content: Vec<String>,
        #[arg(long, action = ArgAction::SetTrue)]
        json: bool,
    },
    Diff {
        #[arg(long, default_value = "HEAD~1")]
        base: String,
        #[arg(long, action = ArgAction::SetTrue)]
        cached: bool,
        #[arg(long)]
        max_files: Option<usize>,
        #[arg(long, action = ArgAction::Append, default_value = "code")]
        content: Vec<String>,
        #[arg(long, action = ArgAction::SetTrue)]
        json: bool,
        #[arg(long, default_value = "3")]
        top_k: usize,
        #[arg()]
        repo: Option<String>,
    },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize)]
enum ContentType {
    Code,
    Docs,
    Config,
    All,
}

impl ContentType {
    fn parse(value: &str) -> Option<Self> {
        match value {
            "code" => Some(Self::Code),
            "docs" => Some(Self::Docs),
            "config" => Some(Self::Config),
            "all" => Some(Self::All),
            _ => None,
        }
    }

    fn as_str(&self) -> &'static str {
        match self {
            Self::Code => "code",
            Self::Docs => "docs",
            Self::Config => "config",
            Self::All => "all",
        }
    }
}

#[derive(Serialize)]
struct Envelope {
    schema_version: u8,
    command: String,
    status: String,
    elapsed_ms: u64,
}

#[derive(Serialize)]
struct ErrorEnvelope {
    code: String,
    message: String,
}

#[derive(Serialize)]
struct SearchHit {
    file_path: String,
    start_line: usize,
    end_line: usize,
    score: f64,
    chunk: String,
    query: String,
    content_type: String,
}

#[derive(Serialize)]
struct SearchData {
    query: String,
    repo: String,
    content_types: Vec<String>,
    top_k: usize,
    result_count: usize,
    map_used: bool,
    stale_map: bool,
    hits: Vec<SearchHit>,
}

#[derive(Serialize)]
struct MapData {
    file_count: usize,
    symbol_count: usize,
    cache_path: String,
    stale_files: Vec<String>,
    stale: bool,
    repo_root: String,
}

#[derive(Serialize)]
struct DiffFileRow {
    status: String,
    path: String,
    base_path: String,
    symbols: Vec<String>,
    suggestions: Vec<SearchHit>,
}

#[derive(Serialize)]
struct DiffChanges {
    added: usize,
    modified: usize,
    deleted: usize,
    renamed: usize,
    copied: usize,
}

#[derive(Serialize)]
struct DiffData {
    repo: String,
    base: String,
    cached: bool,
    content_types: Vec<String>,
    top_k: usize,
    changes: DiffChanges,
    rows: Vec<DiffFileRow>,
}

#[derive(Serialize)]
struct DiffJson {
    #[serde(flatten)]
    envelope: Envelope,
    data: DiffData,
}

#[derive(Serialize)]
struct SearchJson {
    #[serde(flatten)]
    envelope: Envelope,
    data: SearchData,
}

#[derive(Serialize)]
struct MapJson {
    #[serde(flatten)]
    envelope: Envelope,
    data: MapData,
}

#[derive(Serialize)]
struct ErrorJson {
    #[serde(flatten)]
    envelope: Envelope,
    error: ErrorEnvelope,
}

#[derive(Clone, Serialize)]
struct CacheChunk {
    start_line: usize,
    end_line: usize,
    tokens: Vec<String>,
    text: String,
}

#[derive(Clone, Serialize)]
struct CacheSymbol {
    name: String,
    kind: String,
    file: String,
    start_line: usize,
    end_line: usize,
    signature: String,
}

#[derive(Clone, Serialize)]
struct FileEntry {
    path: String,
    sha256: String,
    mtime_ns: u128,
    size: u64,
    lines: usize,
    content_type: String,
    top_tokens: Vec<String>,
    chunks: Vec<CacheChunk>,
    symbols: Vec<CacheSymbol>,
}

#[derive(Clone)]
struct MapBuildResult {
    file_count: usize,
    symbol_count: usize,
    stale_files: Vec<String>,
    stale: bool,
    cache_path: PathBuf,
}

fn main() {
    let cli = Cli::parse();
    let exit_code = match cli.command {
        Commands::Map {
            repo,
            rebuild,
            json: want_json,
            max_file_bytes,
        } => run_map(repo, rebuild, want_json, max_file_bytes),
        Commands::Search {
            query,
            repo,
            top_k,
            content,
            json: want_json,
        } => run_search(query, repo, top_k, content, want_json),
        Commands::Diff {
            base,
            cached,
            max_files,
            content,
            json: want_json,
            top_k,
            repo,
        } => run_diff(base, cached, max_files, content, want_json, top_k, repo),
    };
    if let Err(err) = exit_code {
        eprintln!("{err}");
        std::process::exit(1);
    }
}

fn run_map(repo: Option<String>, rebuild: bool, want_json: bool, max_file_bytes: u64) -> Result<(), String> {
    let start = Instant::now();
    let repo_root = resolve_repo(repo)?;
    let result = build_repo_map(&repo_root, rebuild, max_file_bytes)?;
    let elapsed_ms = start.elapsed().as_millis() as u64;
    if !want_json {
        println!("Map refreshed.");
        println!("files={}", result.file_count);
        println!("symbols={}", result.symbol_count);
        println!("elapsed_ms={}", elapsed_ms);
        if !result.stale_files.is_empty() {
            println!("stale_files={}", result.stale_files.len());
            for stale in result.stale_files.iter().take(20) {
                println!("  - {stale}");
            }
        }
        return Ok(());
    }
    let payload = MapJson {
        envelope: Envelope {
            schema_version: CLI_SCHEMA_VERSION,
            command: "map".to_string(),
            status: "ok".to_string(),
            elapsed_ms,
        },
        data: MapData {
            file_count: result.file_count,
            symbol_count: result.symbol_count,
            cache_path: result.cache_path.to_string_lossy().to_string(),
            stale_files: result.stale_files,
            stale: result.stale,
            repo_root: repo_root.to_string_lossy().to_string(),
        },
    };
    println!("{}", serde_json::to_string_pretty(&payload).map_err(|err| err.to_string())?);
    Ok(())
}

fn run_search(
    query: String,
    repo: Option<String>,
    top_k: usize,
    content: Vec<String>,
    want_json: bool,
) -> Result<(), String> {
    let start = Instant::now();
    let repo_root = resolve_repo(repo)?;
    let content_types = normalize_content_types(&content)?;
    let cache_payload = load_cache_payload(&repo_root);
    let stale_map = cache_payload
        .as_ref()
        .and_then(|payload| payload.get("stale"))
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let cache_repo_match = cache_payload.as_ref().is_some_and(|payload| {
        payload
            .get("repo_root")
            .and_then(Value::as_str)
            == Some(repo_root.to_string_lossy().as_ref())
    });
    let mut map_used = false;
    let hits = if cache_repo_match {
        let found = search_from_cache(&cache_payload.unwrap(), &query, top_k, &content_types)?;
        if !found.is_empty() {
            map_used = !stale_map;
            found
        } else {
            search_fallback_scan(&repo_root, &query, top_k, &content_types)?
        }
    } else {
        search_fallback_scan(&repo_root, &query, top_k, &content_types)?
    };

    let elapsed_ms = start.elapsed().as_millis() as u64;
    if want_json {
        let payload = SearchJson {
            envelope: Envelope {
                schema_version: CLI_SCHEMA_VERSION,
                command: "search".to_string(),
                status: "ok".to_string(),
                elapsed_ms,
            },
            data: SearchData {
                query,
                repo: repo_root.to_string_lossy().to_string(),
                content_types: content_types.iter().map(ContentType::as_str).map(str::to_string).collect(),
                top_k,
                result_count: hits.len(),
                map_used,
                stale_map,
                hits,
            },
        };
        println!("{}", serde_json::to_string_pretty(&payload).map_err(|err| err.to_string())?);
    } else {
        for (idx, hit) in hits.iter().enumerate() {
            println!(
                "{}. {}:{}-{} [{}] score={:.3}",
                idx + 1,
                hit.file_path,
                hit.start_line,
                hit.end_line,
                hit.content_type,
                hit.score
            );
            println!("{}", hit.chunk);
            println!();
        }
        if !map_used {
            println!("Search result used fallback scan because map was not used.");
        }
    }
    Ok(())
}

#[derive(Clone)]
struct ChangeFile {
    status: String,
    path: String,
    base_path: String,
}

#[derive(Default, Clone)]
struct ChangeSet {
    added: Vec<ChangeFile>,
    modified: Vec<ChangeFile>,
    deleted: Vec<ChangeFile>,
    renamed: Vec<ChangeFile>,
    copied: Vec<ChangeFile>,
}

fn run_diff(
    base: String,
    cached: bool,
    max_files: Option<usize>,
    content: Vec<String>,
    want_json: bool,
    top_k: usize,
    repo: Option<String>,
) -> Result<(), String> {
    let start = Instant::now();
    let repo_root = resolve_repo(repo)?;
    let content_types = normalize_content_types(&content)?;
    let change_set = compute_git_change_set(&repo_root, &base, cached, max_files)?;
    let cache_payload = load_cache_payload(&repo_root);
    let rows = summarize_changes(&change_set, &repo_root, &cache_payload, &content_types, top_k)?;
    let elapsed_ms = start.elapsed().as_millis() as u64;
    if want_json {
        let changes = DiffChanges {
            added: change_set.added.len(),
            modified: change_set.modified.len(),
            deleted: change_set.deleted.len(),
            renamed: change_set.renamed.len(),
            copied: change_set.copied.len(),
        };
        let payload = DiffJson {
            envelope: Envelope {
                schema_version: CLI_SCHEMA_VERSION,
                command: "diff".to_string(),
                status: "ok".to_string(),
                elapsed_ms,
            },
            data: DiffData {
                repo: repo_root.to_string_lossy().to_string(),
                base,
                cached,
                content_types: content_types.iter().map(ContentType::as_str).map(str::to_string).collect(),
                top_k,
                changes,
                rows,
            },
        };
        println!("{}", serde_json::to_string_pretty(&payload).map_err(|err| err.to_string())?);
        return Ok(());
    }

    println!("=== change summary ===");
    println!("added={}", change_set.added.len());
    println!("modified={}", change_set.modified.len());
    println!("deleted={}", change_set.deleted.len());
    println!("renamed={}", change_set.renamed.len());
    println!("copied={}", change_set.copied.len());
    println!();
    for row in &rows {
        if row.base_path.is_empty() {
            println!("[{}] {}", row.status, row.path);
        } else {
            println!("[{}] {} -> {}", row.status, row.base_path, row.path);
        }
    }
    Ok(())
}

fn compute_git_change_set(
    repo_root: &Path,
    base: &str,
    cached: bool,
    max_files: Option<usize>,
) -> Result<ChangeSet, String> {
    let mut args = vec!["diff".to_string(), "--name-status".to_string()];
    if cached {
        args.push("--cached".to_string());
        if base != "HEAD~1" {
            args.push(base.to_string());
        }
    } else {
        args.push(base.to_string());
    }

    let output = Command::new("git")
        .arg("-C")
        .arg(repo_root.to_string_lossy().to_string())
        .args(&args)
        .output();

    let stdout = match output {
        Ok(out) if out.status.success() => String::from_utf8_lossy(&out.stdout).to_string(),
        Ok(_) if cached && base != "HEAD~1" => {
            return Err("git diff --cached failed".to_string());
        }
        _ if !cached => {
            let fallback = Command::new("git")
                .arg("-C")
                .arg(repo_root.to_string_lossy().to_string())
                .args(["diff", "--name-status"])
                .output();
            match fallback {
                Ok(fb) if fb.status.success() => String::from_utf8_lossy(&fb.stdout).to_string(),
                _ => {
                    return fallback_non_git_change_set(repo_root, max_files);
                }
            }
        }
        _ => {
            if !repo_root.join(".git").exists() {
                return fallback_non_git_change_set(repo_root, max_files);
            }
            return Err("git diff command failed".to_string());
        }
    };
    let mut change_set = ChangeSet::default();
    for line in stdout.lines().filter(|item| !item.trim().is_empty()) {
        let mut parts = line.split('\t');
        let status = parts.next().unwrap_or_default();
        match status.chars().next().unwrap_or('\0') {
            'A' => {
                if let Some(path) = parts.next() {
                    change_set
                        .added
                        .push(ChangeFile {
                            status: "added".to_string(),
                            path: path.to_string(),
                            base_path: String::new(),
                        });
                }
            }
            'M' => {
                if let Some(path) = parts.next() {
                    change_set
                        .modified
                        .push(ChangeFile {
                            status: "modified".to_string(),
                            path: path.to_string(),
                            base_path: String::new(),
                        });
                }
            }
            'D' => {
                if let Some(path) = parts.next() {
                    change_set
                        .deleted
                        .push(ChangeFile {
                            status: "deleted".to_string(),
                            path: path.to_string(),
                            base_path: String::new(),
                        });
                }
            }
            'R' => {
                let from = parts.next().unwrap_or("");
                let to = parts.next().unwrap_or("");
                change_set
                    .renamed
                    .push(ChangeFile {
                        status: "renamed".to_string(),
                        path: to.to_string(),
                        base_path: from.to_string(),
                    });
            }
            'C' => {
                let from = parts.next().unwrap_or("");
                let to = parts.next().unwrap_or("");
                change_set
                    .copied
                    .push(ChangeFile {
                        status: "copied".to_string(),
                        path: to.to_string(),
                        base_path: from.to_string(),
                    });
            }
            _ => {
                if status.starts_with("AM") || status.starts_with("AD") {
                    if let Some(path) = parts.next() {
                        change_set
                            .added
                            .push(ChangeFile {
                                status: "added".to_string(),
                                path: path.to_string(),
                                base_path: String::new(),
                            });
                    }
                }
            }
        }
    }
    if let Some(limit) = max_files {
        if limit > 0 {
            change_set.added.truncate(limit);
            change_set.modified.truncate(limit);
            change_set.deleted.truncate(limit);
            change_set.renamed.truncate(limit);
            change_set.copied.truncate(limit);
        }
    }
    Ok(change_set)
}

fn fallback_non_git_change_set(repo_root: &Path, max_files: Option<usize>) -> Result<ChangeSet, String> {
    if !repo_root.join(".git").exists() {
        let mut set = ChangeSet::default();
        let files = collect_files(repo_root, &[ContentType::Code, ContentType::Docs, ContentType::Config], &load_ignore_patterns(repo_root));
        let mut added: Vec<ChangeFile> = files
            .into_iter()
            .filter_map(|path| {
                path.strip_prefix(repo_root).ok().map(|rel| ChangeFile {
                    status: "added".to_string(),
                    path: rel.to_string_lossy().to_string(),
                    base_path: String::new(),
                })
            })
            .collect();
        added.sort_by(|a, b| a.path.cmp(&b.path));
        if let Some(limit) = max_files {
            if limit > 0 {
                added.truncate(limit);
            }
        }
        set.added = added;
        return Ok(set);
    }
    Err("git diff failed without fallback".to_string())
}

fn summarize_changes(
    change_set: &ChangeSet,
    repo_root: &Path,
    cache_payload: &Option<Value>,
    content_types: &[ContentType],
    top_k: usize,
) -> Result<Vec<DiffFileRow>, String> {
    let mut rows = Vec::new();
    let mut groups = Vec::new();
    groups.extend(change_set.added.iter().map(|item| item.clone()));
    groups.extend(change_set.modified.iter().map(|item| item.clone()));
    groups.extend(change_set.deleted.iter().map(|item| item.clone()));
    groups.extend(change_set.renamed.iter().map(|item| item.clone()));
    groups.extend(change_set.copied.iter().map(|item| item.clone()));

    for change in groups {
        let symbol_names = cache_payload
            .as_ref()
            .and_then(|payload| payload.get("symbols"))
            .and_then(Value::as_array)
            .map(|symbols| {
                symbols
                    .iter()
                    .filter_map(|item| {
                        let file = item.get("file").and_then(Value::as_str)?;
                        if file != change.path {
                            return None;
                        }
                        let name = item.get("name").and_then(Value::as_str)?;
                        let start_line = item.get("start_line").and_then(Value::as_u64).unwrap_or(1);
                        let end_line = item.get("end_line").and_then(Value::as_u64).unwrap_or(1);
                        Some(format!("{name}({start_line}-{end_line})"))
                    })
                    .take(3)
                    .collect()
            })
            .unwrap_or_default();

        let file_path_query = Path::new(&change.path)
            .file_name()
            .and_then(|name| name.to_str())
            .unwrap_or(&change.path)
            .to_string();
        let suggestions = match cache_payload {
            Some(payload) => search_from_cache(payload, &file_path_query, top_k, content_types).unwrap_or_default(),
            None => search_fallback_scan(repo_root, &file_path_query, top_k, content_types).unwrap_or_default(),
        };

        rows.push(DiffFileRow {
            status: change.status,
            path: change.path,
            base_path: change.base_path,
            symbols: symbol_names,
            suggestions,
        });
    }
    Ok(rows)
}

fn fail(command: &str, code: &str, message: &str, elapsed_ms: u64) -> String {
    let payload = ErrorJson {
        envelope: Envelope {
            schema_version: CLI_SCHEMA_VERSION,
            command: command.to_string(),
            status: "error".to_string(),
            elapsed_ms,
        },
        error: ErrorEnvelope {
            code: code.to_string(),
            message: message.to_string(),
        },
    };
    serde_json::to_string_pretty(&payload).unwrap_or_else(|_| "{}".to_string())
}

fn resolve_repo(repo: Option<String>) -> Result<PathBuf, String> {
    let repo_path = repo.unwrap_or_else(|| ".".to_string());
    let path = Path::new(&repo_path).to_path_buf();
    let abs = fs::canonicalize(&path).map_err(|_| format!("repository not found: {repo_path}"))?;
    if !abs.is_dir() {
        return Err(fail("map", "command_failed", &format!("repository not found: {repo_path}"), 0));
    }
    Ok(abs)
}

fn normalize_content_types(values: &[String]) -> Result<Vec<ContentType>, String> {
    let mut out: Vec<ContentType> = Vec::new();
    for value in values {
        let item = ContentType::parse(&value.to_lowercase())
            .ok_or_else(|| format!("unsupported content type: {value}"))?;
        if !out.contains(&item) {
            out.push(item);
        }
    }
    if out.is_empty() {
        Ok(vec![ContentType::Code])
    } else {
        Ok(out)
    }
}

fn classify_content_type(path: &Path) -> ContentType {
    match path.extension().and_then(|x| x.to_str()).unwrap_or("").to_ascii_lowercase().as_str() {
        "md" | "markdown" | "rst" | "txt" | "text" | "tex" => ContentType::Docs,
        "json" | "toml" | "yaml" | "yml" | "ini" | "cfg" | "env" => ContentType::Config,
        _ => ContentType::Code,
    }
}

fn load_ignore_patterns(repo_root: &Path) -> Vec<String> {
    let mut patterns = Vec::new();
    for name in [".gitignore", ".codeatlasignore"] {
        let path = repo_root.join(name);
        if let Ok(raw) = fs::read_to_string(path) {
            for line in raw.lines() {
                let raw = line.trim();
                if raw.is_empty() || raw.starts_with('#') {
                    continue;
                }
                patterns.push(raw.to_string());
            }
        }
    }
    patterns
}

fn should_ignore_path(path: &Path, repo_root: &Path, patterns: &[String]) -> bool {
    let mut relative = String::new();
    if let Ok(rel) = path.strip_prefix(repo_root) {
        relative = rel.to_string_lossy().replace('\\', "/");
    }

    let lower_parts = path.components().map(|c| c.as_os_str().to_string_lossy().to_ascii_lowercase());
    for part in lower_parts {
        if matches!(
            part.as_str(),
            ".git" | ".codeatlas" | "__pycache__" | "node_modules" | ".venv" | "dist" | "build" | "vendor"
        ) {
            return true;
        }
    }

    for pattern in patterns {
        if pattern.starts_with('!') {
            continue;
        }
        if is_match_pattern(pattern, &relative) {
            return true;
        }
    }
    false
}

fn is_match_pattern(pattern: &str, path: &str) -> bool {
    if pattern.is_empty() {
        return false;
    }
    let pat = pattern.trim_end_matches('/');
    if pat.is_empty() {
        return false;
    }

    if pat.starts_with('/') {
        let normalized = path.strip_prefix("/").unwrap_or(path);
        return wildcard_match(pat.trim_start_matches('/'), normalized);
    }

    if wildcard_match(pat, path) {
        return true;
    }

    for segment in path.split('/') {
        if wildcard_match(pat, segment) {
            return true;
        }
    }
    false
}

fn wildcard_match(pattern: &str, candidate: &str) -> bool {
    use glob::Pattern;
    Pattern::new(pattern).is_ok_and(|p| p.matches(candidate))
}

fn collect_files(repo_root: &Path, content_types: &[ContentType], patterns: &[String]) -> Vec<PathBuf> {
    let mut out = Vec::new();
    let mut stack = vec![repo_root.to_path_buf()];
    while let Some(dir) = stack.pop() {
        let entries = match fs::read_dir(&dir) {
            Ok(d) => d,
            Err(_) => continue,
        };
        for entry in entries.flatten() {
            let path = entry.path();
            if should_ignore_path(&path, repo_root, patterns) {
                continue;
            }
            if path.is_dir() {
                stack.push(path);
                continue;
            }
            if content_types.iter().any(|it| matches!(it, ContentType::All)) || should_index_file(&path, content_types) {
                out.push(path);
            }
        }
    }
    out
}

fn should_index_file(path: &Path, content_types: &[ContentType]) -> bool {
    let ctype = classify_content_type(path);
    content_types.iter().any(|item| item == &ctype || matches!(item, ContentType::All))
}

fn mtime_ns(metadata: &fs::Metadata) -> u128 {
    metadata
        .modified()
        .ok()
        .and_then(|time| time.duration_since(UNIX_EPOCH).ok())
        .map(|d| d.as_nanos())
        .unwrap_or(0)
}

fn sha256_hex(path: &Path) -> Result<String, String> {
    let mut file = fs::File::open(path).map_err(|err| err.to_string())?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; 1 << 16];
    loop {
        let size = file.read(&mut buf).map_err(|err| err.to_string())?;
        if size == 0 {
            break;
        }
        hasher.update(&buf[..size]);
    }
    Ok(format!("{:x}", hasher.finalize()))
}

fn read_text_or_none(path: &Path) -> Option<String> {
    let data = fs::read(path).ok()?;
    if data.iter().take(200).any(|byte| *byte == 0) {
        return None;
    }
    String::from_utf8(data.clone()).ok().or_else(|| {
        String::from_utf8_lossy(&data)
            .into_owned()
            .into()
    })
}

fn tokenize(text: &str) -> Vec<String> {
    let re = Regex::new(r"[A-Za-z0-9_]+").expect("token regex");
    re.find_iter(text).map(|m| m.as_str().to_ascii_lowercase()).collect()
}

fn top_tokens(text: &str, limit: usize) -> Vec<String> {
    let mut counts = HashMap::new();
    for token in tokenize(text) {
        *counts.entry(token).or_insert(0usize) += 1;
    }
    let mut items: Vec<_> = counts.into_iter().collect();
    items.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    items.into_iter().take(limit).map(|item| item.0).collect()
}

fn build_chunks(lines: &[&str]) -> Vec<CacheChunk> {
    let mut chunks = Vec::new();
    for idx in (0..lines.len()).step_by(CHUNK_SIZE) {
        let end = std::cmp::min(lines.len(), idx + CHUNK_SIZE);
        let raw = lines[idx..end].join("");
        if raw.trim().is_empty() {
            continue;
        }
        chunks.push(CacheChunk {
            start_line: idx + 1,
            end_line: end,
            tokens: top_tokens(&raw, 12),
            text: raw.chars().take(CHUNK_TEXT_LIMIT).collect(),
        });
    }
    chunks
}

fn build_symbol_hints(text: &str) -> Vec<CacheSymbol> {
    let re = Regex::new(r"^\s*(?:(async)\s+)?(def|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b.*")
        .expect("symbol regex");
    let mut symbols = Vec::new();
    for (line_idx, line) in text.lines().enumerate() {
        if let Some(captures) = re.captures(line) {
            let kind = captures.get(2).map(|m| m.as_str()).unwrap_or_default();
            let name = captures.get(3).map(|m| m.as_str()).unwrap_or_default().to_string();
            symbols.push(CacheSymbol {
                name,
                kind: if kind == "def" { "function" } else { "class" }.to_string(),
                file: String::new(),
                start_line: line_idx + 1,
                end_line: line_idx + 1,
                signature: line.trim().to_string(),
            });
        }
    }
    symbols
}

fn build_repo_map(repo_root: &Path, rebuild: bool, max_file_bytes: u64) -> Result<MapBuildResult, String> {
    let cache_path = repo_root.join(".codeatlas").join("cache").join("map.json");
    let ignore_patterns = load_ignore_patterns(repo_root);
    let all_ctype = vec![ContentType::Code, ContentType::Docs, ContentType::Config];
    let files = collect_files(repo_root, &all_ctype, &ignore_patterns);

    let existing_payload = fs::read_to_string(&cache_path).ok().and_then(|raw| serde_json::from_str(&raw).ok());
    let existing_repo_root = existing_payload
        .as_ref()
        .and_then(|payload: &Value| payload.get("repo_root").and_then(Value::as_str))
        .unwrap_or("");

    let mut existing_files = HashMap::new();
    if existing_repo_root == repo_root.to_string_lossy().as_ref() {
        if let Some(items) = existing_payload
            .as_ref()
            .and_then(|payload| payload.get("files"))
            .and_then(Value::as_array)
        {
            for item in items {
                if let Some(path) = item.get("path").and_then(Value::as_str) {
                    existing_files.insert(path.to_string(), item.clone());
                }
            }
        }
    }

    let mut current_files = HashSet::new();
    let mut entries = Vec::new();
    let mut all_symbols = Vec::new();
    let mut stale_files = Vec::new();

    for file_path in files {
        let rel = file_path
            .strip_prefix(repo_root)
            .ok()
            .map(|p| p.to_string_lossy().to_string())
            .unwrap_or_else(|| file_path.to_string_lossy().to_string());

        if rel.ends_with(".DS_Store") {
            continue;
        }
        let metadata = match fs::metadata(&file_path) {
            Ok(v) => v,
            Err(_) => continue,
        };
        current_files.insert(rel.clone());

        let mut use_cached = false;
        if !rebuild {
            if let Some(prev) = existing_files.get(&rel) {
                let same_size = prev.get("size").and_then(Value::as_u64) == Some(metadata.len());
                let prev_mtime = prev.get("mtime_ns").and_then(Value::as_u64).map(|v| v as u128);
                let same_mtime = prev_mtime == Some(mtime_ns(&metadata));
                if same_size && same_mtime {
                    if let Ok(entry) = file_entry_from_json(prev) {
                        entries.push(entry.clone());
                        all_symbols.extend(entry.symbols.clone());
                        use_cached = true;
                    }
                }
            }
        }
        if use_cached {
            continue;
        }

        if metadata.len() > max_file_bytes {
            continue;
        }
        let content = match read_text_or_none(&file_path) {
            Some(v) => v,
            None => continue,
        };
        let lines: Vec<&str> = content.lines().collect();
        let mut symbols = build_symbol_hints(&content);
        for symbol in symbols.iter_mut() {
            symbol.file = rel.clone();
        }
        let entry = FileEntry {
            path: rel.clone(),
            sha256: sha256_hex(&file_path)?,
            mtime_ns: mtime_ns(&metadata),
            size: metadata.len(),
            lines: lines.len(),
            content_type: classify_content_type(&file_path).as_str().to_string(),
            top_tokens: top_tokens(&content, 16),
            chunks: build_chunks(&lines),
            symbols: symbols.clone(),
        };
        all_symbols.extend(symbols);
        entries.push(entry);
    }

    for prev in existing_files.keys() {
        if !current_files.contains(prev) {
            stale_files.push(prev.clone());
        }
    }

    entries.sort_by(|a, b| a.path.cmp(&b.path));
    all_symbols.sort_by_key(|item| (item.file.clone(), item.start_line, item.name.clone()));
    let symbol_count = all_symbols.len();
    let file_count = entries.len();

    let content_types: Vec<String> = {
        let mut v = Vec::new();
        let mut s = HashSet::new();
        for item in &entries {
            s.insert(item.content_type.clone());
        }
        for item in s {
            v.push(item);
        }
        v.sort();
        v
    };

    let inverted_index = build_inverted_index(&entries);

    let repo_fingerprint = repo_fingerprint(repo_root);
    let payload = json!({
        "schema_version": CLI_SCHEMA_VERSION,
        "generated_at": now_unix_ms(),
        "repo_root": repo_root.to_string_lossy(),
        "repo_fingerprint": repo_fingerprint,
        "files": &entries,
        "symbols": &all_symbols,
        "inverted_index": inverted_index,
        "content_types": content_types,
        "stale": !stale_files.is_empty(),
        "stale_files": &stale_files,
    });
    cache_path.parent().map(|d| fs::create_dir_all(d));
    fs::write(&cache_path, serde_json::to_vec_pretty(&payload).map_err(|err| err.to_string())?)
        .map_err(|err| err.to_string())?;

    Ok(MapBuildResult {
        file_count,
        symbol_count,
        stale_files: stale_files.clone(),
        stale: !stale_files.is_empty(),
        cache_path,
    })
}

fn file_entry_from_json(value: &Value) -> Result<FileEntry, String> {
    let path = value.get("path").and_then(Value::as_str).unwrap_or("").to_string();
    let sha256 = value.get("sha256").and_then(Value::as_str).unwrap_or("").to_string();
    let mtime_ns = value.get("mtime_ns").and_then(Value::as_u64).unwrap_or(0) as u128;
    let size = value.get("size").and_then(Value::as_u64).unwrap_or(0);
    let lines = value.get("lines").and_then(Value::as_u64).unwrap_or(0) as usize;
    let content_type = value.get("content_type").and_then(Value::as_str).unwrap_or("code").to_string();
    let top_tokens = value
        .get("top_tokens")
        .and_then(Value::as_array)
        .map(|tokens| tokens.iter().filter_map(Value::as_str).map(ToString::to_string).collect())
        .unwrap_or_default();
    let chunks = value
        .get("chunks")
        .and_then(Value::as_array)
        .map(|values| {
            values
                .iter()
                .map(|chunk| CacheChunk {
                    start_line: chunk.get("start_line").and_then(Value::as_u64).unwrap_or(1) as usize,
                    end_line: chunk.get("end_line").and_then(Value::as_u64).unwrap_or(1) as usize,
                    tokens: chunk
                        .get("tokens")
                        .and_then(Value::as_array)
                        .map(|items| items.iter().filter_map(Value::as_str).map(ToString::to_string).collect())
                        .unwrap_or_default(),
                    text: chunk.get("text").and_then(Value::as_str).unwrap_or("").to_string(),
                })
                .collect()
        })
        .unwrap_or_default();
    let symbols = value
        .get("symbols")
        .and_then(Value::as_array)
        .map(|values| {
            values
                .iter()
                .map(|item| CacheSymbol {
                    name: item.get("name").and_then(Value::as_str).unwrap_or("").to_string(),
                    kind: item.get("kind").and_then(Value::as_str).unwrap_or("function").to_string(),
                    file: item.get("file").and_then(Value::as_str).unwrap_or("").to_string(),
                    start_line: item.get("start_line").and_then(Value::as_u64).unwrap_or(1) as usize,
                    end_line: item.get("end_line").and_then(Value::as_u64).unwrap_or(1) as usize,
                    signature: item.get("signature").and_then(Value::as_str).unwrap_or("").to_string(),
                })
                .collect()
        })
        .unwrap_or_default();

    Ok(FileEntry {
        path,
        sha256,
        mtime_ns,
        size,
        lines,
        content_type,
        top_tokens,
        chunks,
        symbols,
    })
}

fn build_inverted_index(entries: &[FileEntry]) -> HashMap<String, Vec<String>> {
    let mut index = HashMap::new();
    for entry in entries {
        for token in &entry.top_tokens {
            index
                .entry(token.to_string())
                .or_insert_with(Vec::new)
                .push(entry.path.clone());
        }
        for chunk in &entry.chunks {
            for token in &chunk.tokens {
                let bucket = index.entry(token.to_string()).or_insert_with(Vec::new);
                if !bucket.contains(&entry.path) {
                    bucket.push(entry.path.clone());
                }
            }
        }
        for symbol in &entry.symbols {
            let key = symbol.name.to_ascii_lowercase();
            if key.is_empty() {
                continue;
            }
            let bucket = index.entry(key).or_insert_with(Vec::new);
            if !bucket.contains(&entry.path) {
                bucket.push(entry.path.clone());
            }
        }
    }
    index
}

fn load_cache_payload(repo_root: &Path) -> Option<Value> {
    let cache_path = repo_root.join(".codeatlas").join("cache").join("map.json");
    let raw = fs::read_to_string(cache_path).ok()?;
    let payload: Value = serde_json::from_str(&raw).ok()?;
    if payload.get("schema_version").and_then(Value::as_u64) != Some(CLI_SCHEMA_VERSION as u64) {
        return None;
    }
    Some(payload)
}

fn search_from_cache(
    cache_payload: &Value,
    query: &str,
    top_k: usize,
    content_types: &[ContentType],
) -> Result<Vec<SearchHit>, String> {
    let files = cache_payload
        .get("files")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let symbols = cache_payload
        .get("symbols")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let index = cache_payload
        .get("inverted_index")
        .and_then(Value::as_object)
        .cloned()
        .unwrap_or_default();
    let file_map: HashMap<String, &Value> = files.iter().filter_map(|item| {
        item.get("path")
            .and_then(Value::as_str)
            .map(|path| (path.to_string(), item))
    }).collect();

    let query_tokens: HashSet<String> = tokenize(query).into_iter().collect();
    if query_tokens.is_empty() {
        return Ok(Vec::new());
    }

    let mut candidate_paths: HashSet<String> = HashSet::new();
    for token in &query_tokens {
        if let Some(paths_value) = index.get(token) {
            if let Some(paths_arr) = paths_value.as_array() {
                for item in paths_arr {
                    if let Some(path) = item.as_str() {
                        candidate_paths.insert(path.to_string());
                    }
                }
            }
        }
    }
    if candidate_paths.is_empty() {
        candidate_paths.extend(file_map.keys().cloned());
    }

    if !content_types.iter().any(|it| matches!(it, ContentType::All)) {
        candidate_paths.retain(|path| {
            file_map.get(path).and_then(|value| value.get("content_type").and_then(Value::as_str)).is_some_and(|raw| {
                content_types.iter().any(|item| item.as_str() == raw)
            })
        });
    }

    let mut hits = Vec::new();
    for rel_path in candidate_paths {
        let item = match file_map.get(&rel_path) {
            Some(v) => *v,
            None => continue,
        };
        let file_content_type = item.get("content_type").and_then(Value::as_str).unwrap_or("code");
        let entry_top_tokens: HashSet<String> = item
            .get("top_tokens")
            .and_then(Value::as_array)
            .map(|values| {
                values.iter().filter_map(Value::as_str).map(ToString::to_string).collect()
            })
            .unwrap_or_default();
        let base_score = entry_top_tokens.intersection(&query_tokens).count() as f64;

        let chunks = item.get("chunks").and_then(Value::as_array).cloned().unwrap_or_default();
        let mut best_chunk: Option<&Value> = None;
        let mut best_score = 0f64;
        for chunk in &chunks {
            let chunk_tokens: HashSet<String> = chunk
                .get("tokens")
                .and_then(Value::as_array)
                .map(|values| {
                    values
                        .iter()
                        .filter_map(Value::as_str)
                        .map(ToString::to_string)
                        .collect()
                })
                .unwrap_or_default();
            let overlap = chunk_tokens.intersection(&query_tokens).count() as f64;
            let score = if query_tokens.is_empty() {
                0.0
            } else {
                overlap / query_tokens.len() as f64
            };
            if score > best_score {
                best_score = score;
                best_chunk = Some(chunk);
            }
        }
        let chunk = match best_chunk {
            Some(chunk) => chunk,
            None => continue,
        };

        let mut symbol_bonus = 0f64;
        for symbol in &symbols {
            if symbol.get("file").and_then(Value::as_str) == Some(rel_path.as_str()) {
                if let Some(signature) = symbol.get("signature").and_then(Value::as_str) {
                    for token in tokenize(signature) {
                        if query_tokens.contains(&token) {
                            symbol_bonus += 0.1;
                            break;
                        }
                    }
                }
            }
        }

        let final_score = base_score + best_score + symbol_bonus;
        if final_score <= 0.0 {
            continue;
        }

        let start_line = chunk.get("start_line").and_then(Value::as_u64).unwrap_or(1) as usize;
        let end_line = chunk.get("end_line").and_then(Value::as_u64).unwrap_or(start_line as u64) as usize;
        let chunk_text = chunk.get("text").and_then(Value::as_str).unwrap_or("");
        let formatted_chunk = chunk_to_lines(chunk_text, start_line);
        hits.push(SearchHit {
            file_path: rel_path,
            start_line,
            end_line,
            score: final_score,
            chunk: formatted_chunk,
            query: query.to_string(),
            content_type: file_content_type.to_string(),
        });
    }

    hits.sort_by(|a, b| b.score.total_cmp(&a.score).then(a.file_path.cmp(&b.file_path)));
    hits.truncate(top_k);
    Ok(hits)
}

fn search_fallback_scan(
    repo_root: &Path,
    query: &str,
    top_k: usize,
    content_types: &[ContentType],
) -> Result<Vec<SearchHit>, String> {
    let patterns = load_ignore_patterns(repo_root);
    let files = collect_files(repo_root, content_types, &patterns);
    let query_tokens: HashSet<String> = tokenize(query).into_iter().collect();

    let mut hits = Vec::new();
    for file_path in files {
        let text = match read_text_or_none(&file_path) {
            Some(v) => v,
            None => continue,
        };
        let rel = file_path
            .strip_prefix(repo_root)
            .map(|p| p.to_string_lossy().to_string())
            .unwrap_or_else(|_| file_path.to_string_lossy().to_string());
        let lines: Vec<&str> = text.lines().collect();
        for (idx, line) in lines.iter().enumerate() {
            let lower = line.to_lowercase();
            if !lower.contains(&query.to_lowercase())
                && !tokenize(line).iter().any(|item| query_tokens.contains(item))
            {
                continue;
            }
            let start = idx.saturating_sub(6);
            let end = std::cmp::min(lines.len().saturating_sub(1), idx + 6);
            let chunk = lines[start..=end].join("\n");
            let score = query_tokens.iter().filter(|t| lower.contains(*t)).count() as f64;
            hits.push(SearchHit {
                file_path: rel.clone(),
                start_line: start + 1,
                end_line: end + 1,
                score,
                chunk: chunk_to_lines(&chunk, start + 1),
                query: query.to_string(),
                content_type: classify_content_type(&file_path).as_str().to_string(),
            });
        }
    }
    hits.sort_by(|a, b| b.score.total_cmp(&a.score).then(a.file_path.cmp(&b.file_path)));
    hits.truncate(top_k);
    Ok(hits)
}

fn chunk_to_lines(chunk: &str, start_line: usize) -> String {
    chunk
        .lines()
        .enumerate()
        .map(|(idx, line)| format!("{:>5}: {}\n", start_line + idx, line))
        .collect::<String>()
}

fn now_unix_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_millis() as u64)
}

fn repo_fingerprint(repo_root: &Path) -> String {
    let output = Command::new("git")
        .args(["-C", repo_root.to_string_lossy().as_ref(), "rev-parse", "HEAD"])
        .output();
    if let Ok(out) = output {
        if out.status.success() {
            let head = String::from_utf8_lossy(&out.stdout).trim().to_string();
            if !head.is_empty() {
                return format!("git:{head}");
            }
        }
    }
    "git:unknown".to_string()
}
