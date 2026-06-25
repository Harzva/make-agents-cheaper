# CodeAtlas CLI Contract v1 (Agent-facing JSON Outputs)

Last update: 2026-05-28  
Schema version: `1`

> Machine constraint file（可直接用于校验脚本或 CI）：
> `docs/contracts/cli_json_schema_v1.json`

> 范围：`codeatlas` / `semble` 命令行（Agent/Friendly JSON）  
> 目标：给 `codeatlas`、`codex`、`claude` 等工具消费端统一可机读输出。

## 通用 Envelope（通用字段）

所有 `--json` 输出必须返回一个 JSON 对象，包含以下根字段：

- `schema_version` (number, required): 合同版本号。固定为 `1`。
- `command` (string, required): 当前命令名，例如 `map` / `search` / `diff` / `find-related`。
- `status` (string, required): `ok` 或 `error`。
- `elapsed_ms` (number, required): 该命令执行耗时（毫秒）。
- `error` (object, optional): 仅当 `status = "error"` 时存在。
- `data` (object, required when `status = "ok"`): 命令特定 payload。

`error` 对象：

- `code` (string, required): 错误码，例如 `map_failed`, `search_failed`, `diff_failed`, `unexpected_error`。
- `message` (string, required): 人类可读错误信息。

### 根级字段示例

```json
{
  "schema_version": 1,
  "command": "search",
  "status": "ok",
  "elapsed_ms": 7,
  "data": { "...": "..." }
}
```

## map --json

返回 `data` 对象：

- `file_count` (number, required)
- `symbol_count` (number, required)
- `cache_path` (string, required): `.../.codeatlas/cache/map.json`
- `stale_files` (array<string>, required)
- `stale` (boolean, required)
- `repo_root` (string, required)

示例：

```json
{
  "schema_version": 1,
  "command": "map",
  "status": "ok",
  "elapsed_ms": 42,
  "data": {
    "file_count": 12,
    "symbol_count": 18,
    "cache_path": "/repo/.codeatlas/cache/map.json",
    "stale_files": [],
    "stale": false,
    "repo_root": "/repo"
  }
}
```

## search --json

返回 `data` 对象：

- `query` (string, required)
- `repo` (string, required)
- `content_types` (array<string>, required): 例如 `["code"]`
- `top_k` (number, required)
- `result_count` (number, required)
- `map_used` (boolean, required): 是否命中 map 通道。
- `stale_map` (boolean, required): map 存在且是否过期。
- `hits` (array<SearchHit>, required)

`SearchHit`：

- `file_path` (string, required)
- `start_line` (number, required)
- `end_line` (number, required)
- `score` (number, required)
- `chunk` (string, required)
- `query` (string, required)
- `content_type` (string, required): `code|docs|config|all`

示例：

```json
{
  "schema_version": 1,
  "command": "search",
  "status": "ok",
  "elapsed_ms": 12,
  "data": {
    "query": "compute_score",
    "repo": "/repo",
    "content_types": ["code"],
    "top_k": 3,
    "result_count": 1,
    "map_used": true,
    "stale_map": false,
    "hits": [
      {
        "file_path": "src/main.py",
        "start_line": 1,
        "end_line": 2,
        "score": 1.8,
        "chunk": "      ...",
        "query": "compute_score",
        "content_type": "code"
      }
    ]
  }
}
```

## diff --json

返回 `data` 对象：

- `repo` (string, required)
- `base` (string, required)
- `cached` (boolean, required)
- `content_types` (array<string>, required)
- `top_k` (number, required)
- `changes` (object, required)
  - `added|modified|deleted|renamed|copied` 均为 number
- `rows` (array<DiffRow>, required)

`DiffRow`：

- `status` (string, required): `added|modified|deleted|renamed|copied`
- `path` (string, required)
- `base_path` (string, required): 重命名/拷贝时有原始路径，否则可为空字符串
- `symbols` (array<string>, required): 文件内命中的 symbol 名称摘要
- `suggestions` (array<SearchHit>, required)

示例：

```json
{
  "schema_version": 1,
  "command": "diff",
  "status": "ok",
  "elapsed_ms": 18,
  "data": {
    "repo": "/repo",
    "base": "HEAD~1",
    "cached": false,
    "content_types": ["code"],
    "top_k": 3,
    "changes": {
      "added": 0,
      "modified": 2,
      "deleted": 0,
      "renamed": 0,
      "copied": 0
    },
    "rows": [
      {
        "status": "modified",
        "path": "src/main.py",
        "base_path": "",
        "symbols": ["compute_score(2-2)"],
        "suggestions": []
      }
    ]
  }
}
```

## find-related --json（扩展）

当前版本仍保持兼容，返回：

- `file_path`, `line`, `repo`, `content_types`, `top_k`, `result_count`, `hits`

其中 `hits` 与 `search` 的 `SearchHit` 同构。
