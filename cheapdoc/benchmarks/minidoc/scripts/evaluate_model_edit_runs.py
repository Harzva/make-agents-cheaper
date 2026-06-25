#!/usr/bin/env python3
"""Evaluate provider-exported Cheapdoc model edit responses."""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from run_minidoc_benchmark import apply_patch, parse_html_semantic, parse_markdown, render_html, token_proxy  # noqa: E402


FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                rows.append(json.loads(stripped))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{line_no}: invalid JSONL row: {exc}") from exc
    return rows


def _prompt_index(path: Path) -> dict[str, dict[str, Any]]:
    return {row["prompt_id"]: row for row in _read_jsonl(path)}


def _manifest_index(path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    base_dir = path.parent
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for fixture in manifest["fixtures"]:
        markdown_text = (base_dir / fixture["markdown"]).read_text(encoding="utf-8")
        blocks = parse_markdown(markdown_text)
        for task in fixture["tasks"]:
            rows[(fixture["id"], task["id"])] = {
                "fixture": fixture,
                "task": task,
                "blocks": blocks,
            }
    return rows


def _candidate_json_text(text: str) -> str:
    match = FENCE_RE.search(text)
    if match:
        return match.group(1).strip()
    stripped = text.strip()
    first_array = stripped.find("[")
    last_array = stripped.rfind("]")
    if first_array >= 0 and last_array > first_array:
        return stripped[first_array : last_array + 1]
    first_obj = stripped.find("{")
    last_obj = stripped.rfind("}")
    if first_obj >= 0 and last_obj > first_obj:
        return stripped[first_obj : last_obj + 1]
    return stripped


def _extract_patch(text: str) -> tuple[bool, str, dict[str, Any] | None]:
    candidate = _candidate_json_text(text)
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        return False, "invalid_json", None
    if isinstance(parsed, list):
        if len(parsed) != 1:
            return False, "patch_array_length_not_one", None
        patch = parsed[0]
    elif isinstance(parsed, dict):
        patch = parsed
    else:
        return False, "patch_not_object", None
    if not isinstance(patch, dict):
        return False, "patch_not_object", None
    return True, "ok", patch


def _response_text(row: dict[str, Any]) -> str:
    for key in ("response_text", "output_text", "content", "text"):
        value = row.get(key)
        if isinstance(value, str):
            return value
    return ""


def _mean_or_none(values: list[float]) -> float | None:
    if not values:
        return None
    return round(statistics.mean(values), 4)


def _evaluate_rewrite(
    response_text: str,
    representation: str,
    task: dict[str, Any],
) -> tuple[bool, str, str]:
    replacement = task["replacement"]
    if representation == "raw_html_rewrite":
        rewritten_blocks = parse_html_semantic(response_text)
    else:
        rewritten_blocks = parse_markdown(response_text)
    for block in rewritten_blocks:
        if block.text.strip() == replacement.strip():
            rendered = render_html(rewritten_blocks) if rewritten_blocks else ""
            return True, "ok", rendered
    return False, "replacement_not_found_in_rewrite", ""


def _evaluate_row(
    response: dict[str, Any],
    prompts: dict[str, dict[str, Any]],
    manifest_rows: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    prompt_id = response.get("prompt_id")
    if prompt_id not in prompts:
        return {
            "prompt_id": prompt_id,
            "model": response.get("model", "unknown"),
            "edit_success": False,
            "failure_reason": "unknown_prompt_id",
        }

    prompt = prompts[prompt_id]
    fixture_id = prompt["fixture_id"]
    task_id = prompt["task_id"]
    representation = prompt["representation"]
    manifest_row = manifest_rows[(fixture_id, task_id)]
    blocks = manifest_row["blocks"]
    task = manifest_row["task"]
    expected_output = prompt.get("expected_output", "json_patch_array")
    resp_text = _response_text(response)

    started = time.perf_counter()

    if expected_output == "full_document":
        edit_success, failure_reason, rendered_html = _evaluate_rewrite(
            resp_text, representation, task,
        )
        parsed_ok = True
        patch_valid = edit_success
    else:
        parsed_ok, parse_reason, patch = _extract_patch(resp_text)
        if parsed_ok and patch is not None:
            patch_valid, patch_reason, changed_blocks = apply_patch(blocks, patch)
            rendered_html = render_html(changed_blocks) if patch_valid else ""
        else:
            patch_valid = False
            patch_reason = parse_reason
            changed_blocks = blocks
            rendered_html = ""

        replacement = task["replacement"]
        target_block = task["target_block"]
        changed_target = next((block for block in changed_blocks if block.id == target_block), None)
        edit_success = bool(
            parsed_ok
            and patch_valid
            and patch is not None
            and patch.get("id") == target_block
            and changed_target is not None
            and changed_target.text == replacement
        )
        if edit_success:
            failure_reason = "ok"
        elif not parsed_ok:
            failure_reason = parse_reason
        elif not patch_valid:
            failure_reason = patch_reason
        elif patch is not None and patch.get("id") != target_block:
            failure_reason = "wrong_target"
        else:
            failure_reason = "wrong_replacement"

    local_eval_ms = (time.perf_counter() - started) * 1000

    prompt_tokens = response.get("prompt_tokens")
    completion_tokens = response.get("completion_tokens")
    total_tokens = response.get("total_tokens")
    if total_tokens is None and isinstance(prompt_tokens, int) and isinstance(completion_tokens, int):
        total_tokens = prompt_tokens + completion_tokens

    return {
        "prompt_id": prompt_id,
        "fixture_id": fixture_id,
        "task_id": task_id,
        "representation": representation,
        "model": response.get("model", "unknown"),
        "run_id": response.get("run_id"),
        "json_parse_ok": parsed_ok,
        "patch_valid": patch_valid,
        "edit_success": edit_success,
        "failure_reason": failure_reason,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "latency_ms": response.get("latency_ms"),
        "response_token_proxy": token_proxy(resp_text),
        "local_eval_ms": round(local_eval_ms, 4),
        "rendered_html_token_proxy": token_proxy(rendered_html),
        "expected_patch_token_proxy": prompt["token_proxy"].get("expected_patch"),
        "visible_context_token_proxy": prompt["token_proxy"]["visible_context"],
    }


def _aggregate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row.get("model", "unknown"), row.get("representation", "unknown"))].append(row)

    aggregates = []
    for (model, representation), items in sorted(grouped.items()):
        success_count = sum(1 for item in items if item.get("edit_success"))
        aggregates.append(
            {
                "model": model,
                "representation": representation,
                "responses": len(items),
                "edit_successes": success_count,
                "success_rate": round(success_count / max(1, len(items)), 4),
                "json_parse_rate": round(
                    sum(1 for item in items if item.get("json_parse_ok")) / max(1, len(items)),
                    4,
                ),
                "patch_valid_rate": round(
                    sum(1 for item in items if item.get("patch_valid")) / max(1, len(items)),
                    4,
                ),
                "mean_prompt_tokens": _mean_or_none(
                    [item["prompt_tokens"] for item in items if isinstance(item.get("prompt_tokens"), (int, float))]
                ),
                "mean_completion_tokens": _mean_or_none(
                    [item["completion_tokens"] for item in items if isinstance(item.get("completion_tokens"), (int, float))]
                ),
                "mean_total_tokens": _mean_or_none(
                    [item["total_tokens"] for item in items if isinstance(item.get("total_tokens"), (int, float))]
                ),
                "mean_latency_ms": _mean_or_none(
                    [item["latency_ms"] for item in items if isinstance(item.get("latency_ms"), (int, float))]
                ),
                "mean_response_token_proxy": _mean_or_none(
                    [item["response_token_proxy"] for item in items if isinstance(item.get("response_token_proxy"), (int, float))]
                ),
                "mean_local_eval_ms": _mean_or_none(
                    [item["local_eval_ms"] for item in items if isinstance(item.get("local_eval_ms"), (int, float))]
                ),
            }
        )
    return aggregates


def _evidence_level(rows: list[dict[str, Any]], run_type: str) -> str:
    models = {str(row.get("model", "")).lower() for row in rows}
    if run_type != "external_model":
        return "sanity_only_not_model_evidence"
    if not rows:
        return "empty"
    if all(
        "oracle" in model
        or "sanity" in model
        or "not-a-model" in model
        or "template" in model
        or model.startswith("sample-")
        for model in models
    ):
        return "sanity_only_not_model_evidence"
    return "provider_model_evidence"


def _write_markdown(summary: dict[str, Any], output_path: Path) -> None:
    lines = [
        "# Cheapdoc Model Edit Evaluation",
        "",
        f"Schema: `{summary['schema']}`",
        f"Run type: `{summary['run_type']}`",
        f"Evidence level: `{summary['evidence_level']}`",
        f"Prompt pack: `{summary['prompt_pack']}`",
        f"Responses: `{summary['responses_path']}`",
        "",
        "## Aggregate",
        "",
        "| Model | Representation | Responses | Edit success | Success rate | JSON parse | Patch valid | Mean total tokens | Mean latency ms |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in summary["aggregate"]:
        lines.append(
            "| {model} | {representation} | {responses} | {edit_successes} | {success_rate} | "
            "{json_parse_rate} | {patch_valid_rate} | {mean_total_tokens} | {mean_latency_ms} |".format(
                **item
            )
        )

    lines.extend(
        [
            "",
            "## Rows",
            "",
            "| Prompt | Model | Representation | Success | Failure | Prompt tokens | Completion tokens | Latency ms |",
            "| --- | --- | --- | --- | --- | ---: | ---: | ---: |",
        ]
    )
    for row in summary["rows"]:
        lines.append(
            "| {prompt_id} | {model} | {representation} | {edit_success} | {failure_reason} | "
            "{prompt_tokens} | {completion_tokens} | {latency_ms} |".format(**row)
        )

    lines.extend(["", "## Interpretation", ""])
    lines.append(summary["interpretation"])
    lines.append("")
    output_path.with_suffix(".md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("cheapdoc/benchmarks/minidoc/manifest.json"),
    )
    parser.add_argument(
        "--prompt-pack",
        type=Path,
        default=Path("cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl"),
    )
    parser.add_argument("--responses", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--run-type",
        choices=["external_model", "oracle_sanity"],
        default="external_model",
    )
    args = parser.parse_args()

    prompts = _prompt_index(args.prompt_pack)
    manifest_rows = _manifest_index(args.manifest)
    responses = _read_jsonl(args.responses)
    rows = [_evaluate_row(response, prompts, manifest_rows) for response in responses]
    evidence_level = _evidence_level(rows, args.run_type)
    interpretation = (
        "This file is evaluator sanity evidence only; it validates patch extraction, "
        "application, and scoring, but it is not a model-in-the-loop result."
        if evidence_level == "sanity_only_not_model_evidence"
        else "This file contains provider-exported model responses scored by the deterministic harness."
    )
    summary = {
        "schema": "agentcheaper.cheapdoc_model_edit_eval.v1",
        "run_type": args.run_type,
        "evidence_level": evidence_level,
        "manifest": args.manifest.as_posix(),
        "prompt_pack": args.prompt_pack.as_posix(),
        "responses_path": args.responses.as_posix(),
        "rows": rows,
        "aggregate": _aggregate(rows),
        "interpretation": interpretation,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_markdown(summary, args.output)
    print(f"wrote {args.output}")
    print(f"wrote {args.output.with_suffix('.md')}")


if __name__ == "__main__":
    main()
