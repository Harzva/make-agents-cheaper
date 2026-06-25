#!/usr/bin/env python3
"""Run Cheapdoc model-edit prompts into a private raw provider export."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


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


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _now_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _echo_sanity_row(prompt: dict[str, Any], run_id: str, model: str) -> dict[str, Any]:
    expected_output = prompt.get("expected_output", "json_patch_array")
    if expected_output == "full_document":
        echo_text = f"[echo] rewrite not available in echo mode for {prompt['prompt_id']}"
        output_tokens = 10
    else:
        echo_text = prompt.get("expected_patch", "")
        output_tokens = prompt["token_proxy"].get("expected_patch", 0)
    return {
        "prompt_id": prompt["prompt_id"],
        "model": model,
        "run_id": run_id,
        "response": {
            "model": model,
            "output_text": echo_text,
            "usage": {
                "input_tokens": prompt["token_proxy"]["system"] + prompt["token_proxy"]["user"],
                "output_tokens": output_tokens,
            },
            "latency_ms": 0.0,
        },
    }


def _command_row(prompt: dict[str, Any], command: str, run_id: str, default_model: str | None) -> dict[str, Any]:
    started = time.perf_counter()
    completed = subprocess.run(
        shlex.split(command),
        input=json.dumps(prompt, ensure_ascii=False),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    elapsed_ms = round((time.perf_counter() - started) * 1000, 4)
    if completed.returncode != 0:
        return {
            "prompt_id": prompt["prompt_id"],
            "model": default_model or "command-provider",
            "run_id": run_id,
            "error": {
                "returncode": completed.returncode,
                "stderr_excerpt": completed.stderr[:1000],
            },
            "latency_ms": elapsed_ms,
        }

    stdout = completed.stdout.strip()
    try:
        parsed: Any = json.loads(stdout)
    except json.JSONDecodeError:
        parsed = {"response_text": stdout}
    if isinstance(parsed, str):
        parsed = {"response_text": parsed}
    if not isinstance(parsed, dict):
        parsed = {"response_text": stdout}

    return {
        "prompt_id": prompt["prompt_id"],
        "model": parsed.get("model") or default_model or "command-provider",
        "run_id": parsed.get("run_id") or run_id,
        "response": parsed,
        "latency_ms": parsed.get("latency_ms", elapsed_ms),
    }


def _summary(
    mode: str,
    prompt_pack: Path,
    raw_output: Path,
    request_output: Path,
    run_id: str,
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    errors = sum(1 for row in rows if "error" in row)
    return {
        "schema": "agentcheaper.cheapdoc_provider_export_run.v1",
        "mode": mode,
        "run_id": run_id,
        "prompt_pack": prompt_pack.as_posix(),
        "raw_output": raw_output.as_posix(),
        "request_output": request_output.as_posix(),
        "prompts": len(rows),
        "errors": errors,
        "boundary": (
            "Raw provider exports are written under an ignored/private path by default. "
            "Normalize them with normalize_model_provider_exports.py before using them "
            "as public-safe artifacts."
        ),
    }


def _write_summary(path: Path, summary: dict[str, Any]) -> None:
    json_path = path.with_suffix(".summary.json")
    md_path = path.with_suffix(".summary.md")
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "# Cheapdoc Provider Export Run",
        "",
        f"Schema: `{summary['schema']}`",
        f"Mode: `{summary['mode']}`",
        f"Run id: `{summary['run_id']}`",
        f"Prompt pack: `{summary['prompt_pack']}`",
        f"Request output: `{summary['request_output']}`",
        f"Raw output: `{summary['raw_output']}`",
        f"Prompts: {summary['prompts']}",
        f"Errors: {summary['errors']}",
        "",
        "## Boundary",
        "",
        summary["boundary"],
        "",
    ]
    md_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prompt-pack",
        type=Path,
        default=Path("cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl"),
    )
    parser.add_argument("--mode", choices=["echo_sanity", "command"], default="echo_sanity")
    parser.add_argument("--command", help="Command for mode=command. Receives one prompt JSON on stdin.")
    parser.add_argument("--run-id", default=_now_run_id())
    parser.add_argument("--model", default="runner-echo-sanity-not-a-model")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("private/cheapdoc-model-loop"),
        help="Ignored/private directory for raw provider exports.",
    )
    args = parser.parse_args()

    if args.mode == "command" and not args.command:
        raise SystemExit("--command is required for mode=command")

    prompts = _read_jsonl(args.prompt_pack)
    run_dir = args.output_dir / args.run_id
    request_output = run_dir / "requests.jsonl"
    raw_output = run_dir / "raw-provider-export.jsonl"

    request_rows = [
        {
            "prompt_id": prompt["prompt_id"],
            "model": args.model,
            "run_id": args.run_id,
            "system": prompt["system"],
            "user": prompt["user"],
            "representation": prompt["representation"],
            "expected_output": prompt["expected_output"],
        }
        for prompt in prompts
    ]
    _write_jsonl(request_output, request_rows)

    if args.mode == "echo_sanity":
        raw_rows = [_echo_sanity_row(prompt, args.run_id, args.model) for prompt in prompts]
    else:
        raw_rows = [_command_row(prompt, args.command or "", args.run_id, args.model) for prompt in prompts]
    _write_jsonl(raw_output, raw_rows)

    summary = _summary(args.mode, args.prompt_pack, raw_output, request_output, args.run_id, raw_rows)
    _write_summary(raw_output, summary)

    print(f"wrote {request_output}")
    print(f"wrote {raw_output}")
    print(f"wrote {raw_output.with_suffix('.summary.json')}")
    print(f"wrote {raw_output.with_suffix('.summary.md')}")


if __name__ == "__main__":
    main()
