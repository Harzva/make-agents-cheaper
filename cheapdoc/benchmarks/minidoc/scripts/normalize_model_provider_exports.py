#!/usr/bin/env python3
"""Normalize provider model exports into Cheapdoc evaluator JSONL."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


TEXT_KEYS = ("response_text", "output_text", "content", "text")
RAW_KEYS = ("response", "raw_response", "raw", "provider_response", "completion")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{line_no}: invalid JSONL row: {exc}") from exc
            if not isinstance(value, dict):
                raise SystemExit(f"{path}:{line_no}: expected a JSON object")
            rows.append(value)
    return rows


def _load_prompt_ids(path: Path | None) -> set[str]:
    if path is None:
        return set()
    return {row["prompt_id"] for row in _read_jsonl(path)}


def _raw_payload(row: dict[str, Any]) -> dict[str, Any]:
    for key in RAW_KEYS:
        value = row.get(key)
        if isinstance(value, dict):
            return value
    return row


def _dig(obj: Any, path: tuple[str, ...]) -> Any:
    cur = obj
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _first_str(*values: Any) -> str | None:
    for value in values:
        if isinstance(value, str) and value:
            return value
    return None


def _coerce_number(value: Any) -> int | float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        try:
            if "." in value:
                return float(value)
            return int(value)
        except ValueError:
            return None
    return None


def _prompt_id(row: dict[str, Any], raw: dict[str, Any]) -> str | None:
    return _first_str(
        row.get("prompt_id"),
        raw.get("prompt_id"),
        row.get("custom_id"),
        raw.get("custom_id"),
        _dig(row, ("metadata", "prompt_id")),
        _dig(raw, ("metadata", "prompt_id")),
    )


def _model(row: dict[str, Any], raw: dict[str, Any], default_model: str | None) -> str:
    return _first_str(row.get("model"), raw.get("model"), default_model) or "unknown"


def _text_from_content_list(items: Any) -> str | None:
    if not isinstance(items, list):
        return None
    parts: list[str] = []
    for item in items:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict):
            text = _first_str(item.get("text"), item.get("content"), item.get("value"))
            if text:
                parts.append(text)
    return "\n".join(parts) if parts else None


def _text_from_openai_output(output: Any) -> str | None:
    if not isinstance(output, list):
        return None
    parts: list[str] = []
    for item in output:
        if not isinstance(item, dict):
            continue
        content_text = _text_from_content_list(item.get("content"))
        if content_text:
            parts.append(content_text)
    return "\n".join(parts) if parts else None


def _response_text(row: dict[str, Any], raw: dict[str, Any]) -> str | None:
    for source in (row, raw):
        for key in TEXT_KEYS:
            value = source.get(key)
            if isinstance(value, str) and value:
                return value

    chat_message = _dig(raw, ("choices",))
    if isinstance(chat_message, list) and chat_message:
        first = chat_message[0]
        if isinstance(first, dict):
            message_content = _dig(first, ("message", "content"))
            if isinstance(message_content, str):
                return message_content
            text = _first_str(first.get("text"))
            if text:
                return text

    output_text = _first_str(raw.get("output_text"))
    if output_text:
        return output_text

    openai_output = _text_from_openai_output(raw.get("output"))
    if openai_output:
        return openai_output

    content_list = _text_from_content_list(raw.get("content"))
    if content_list:
        return content_list

    message_content = _dig(raw, ("message", "content"))
    if isinstance(message_content, str):
        return message_content
    return None


def _usage(row: dict[str, Any], raw: dict[str, Any]) -> dict[str, int | float | None]:
    usage = raw.get("usage") if isinstance(raw.get("usage"), dict) else {}
    prompt_tokens = _coerce_number(
        row.get("prompt_tokens")
        if row.get("prompt_tokens") is not None
        else usage.get("prompt_tokens", usage.get("input_tokens"))
    )
    completion_tokens = _coerce_number(
        row.get("completion_tokens")
        if row.get("completion_tokens") is not None
        else usage.get("completion_tokens", usage.get("output_tokens"))
    )
    total_tokens = _coerce_number(
        row.get("total_tokens")
        if row.get("total_tokens") is not None
        else usage.get("total_tokens")
    )
    if total_tokens is None and prompt_tokens is not None and completion_tokens is not None:
        total_tokens = prompt_tokens + completion_tokens
    latency_ms = _coerce_number(
        row.get("latency_ms")
        if row.get("latency_ms") is not None
        else raw.get("latency_ms", raw.get("elapsed_ms"))
    )
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "latency_ms": latency_ms,
    }


def _normalize_row(
    row: dict[str, Any],
    prompt_ids: set[str],
    default_model: str | None,
    run_id: str | None,
    row_no: int,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    raw = _raw_payload(row)
    prompt_id = _prompt_id(row, raw)
    response_text = _response_text(row, raw)
    if not prompt_id:
        return None, {"row": row_no, "reason": "missing_prompt_id"}
    if prompt_ids and prompt_id not in prompt_ids:
        return None, {"row": row_no, "prompt_id": prompt_id, "reason": "unknown_prompt_id"}
    if response_text is None:
        return None, {"row": row_no, "prompt_id": prompt_id, "reason": "missing_response_text"}

    usage = _usage(row, raw)
    normalized = {
        "prompt_id": prompt_id,
        "model": _model(row, raw, default_model),
        "run_id": _first_str(row.get("run_id"), raw.get("run_id"), run_id),
        "response_text": response_text,
    }
    for key, value in usage.items():
        if value is not None:
            normalized[key] = value
    return normalized, None


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _write_summary(path: Path, summary: dict[str, Any]) -> None:
    json_path = path.with_suffix(".summary.json")
    md_path = path.with_suffix(".summary.md")
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "# Cheapdoc Provider Export Normalization",
        "",
        f"Schema: `{summary['schema']}`",
        f"Input: `{summary['input']}`",
        f"Output: `{summary['output']}`",
        f"Rows read: {summary['rows_read']}",
        f"Rows written: {summary['rows_written']}",
        f"Rows skipped: {summary['rows_skipped']}",
        f"Prompt validation: {summary['prompt_validation']}",
        "",
        "## Boundary",
        "",
        summary["boundary"],
        "",
    ]
    if summary["skipped"]:
        lines.extend(["## Skipped Rows", ""])
        for item in summary["skipped"]:
            detail = f"row {item['row']}: {item['reason']}"
            if "prompt_id" in item:
                detail += f" ({item['prompt_id']})"
            lines.append(f"- {detail}")
        lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--prompt-pack",
        type=Path,
        default=Path("cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl"),
    )
    parser.add_argument("--default-model")
    parser.add_argument("--run-id")
    parser.add_argument("--allow-skips", action="store_true")
    args = parser.parse_args()

    rows = _read_jsonl(args.input)
    prompt_ids = _load_prompt_ids(args.prompt_pack if args.prompt_pack.exists() else None)
    normalized: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for row_no, row in enumerate(rows, start=1):
        item, problem = _normalize_row(row, prompt_ids, args.default_model, args.run_id, row_no)
        if item is not None:
            normalized.append(item)
        elif problem is not None:
            skipped.append(problem)

    if skipped and not args.allow_skips:
        for item in skipped:
            print(f"skipped row {item['row']}: {item['reason']}", file=sys.stderr)
        raise SystemExit("normalization failed; rerun with --allow-skips to write partial output")

    _write_jsonl(args.output, normalized)
    summary = {
        "schema": "agentcheaper.cheapdoc_provider_export_normalization.v1",
        "input": args.input.as_posix(),
        "output": args.output.as_posix(),
        "prompt_pack": args.prompt_pack.as_posix() if args.prompt_pack else None,
        "prompt_validation": bool(prompt_ids),
        "rows_read": len(rows),
        "rows_written": len(normalized),
        "rows_skipped": len(skipped),
        "skipped": skipped,
        "boundary": (
            "The normalized JSONL preserves only prompt id, model id, model text, "
            "optional token counts, optional latency, and run id. Keep raw provider "
            "exports private unless separately reviewed and redacted."
        ),
    }
    _write_summary(args.output, summary)
    print(f"wrote {args.output}")
    print(f"rows={len(normalized)} skipped={len(skipped)}")
    print(f"wrote {args.output.with_suffix('.summary.json')}")
    print(f"wrote {args.output.with_suffix('.summary.md')}")


if __name__ == "__main__":
    main()
