#!/usr/bin/env python3
"""Build provider-agnostic prompt packs for Cheapdoc model edit runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from run_minidoc_benchmark import (  # noqa: E402
    ast_json,
    compact_view,
    parse_markdown,
    token_proxy,
)


SYSTEM_PROMPT_PATCH = (
    "You edit documents by returning only a JSON array of structured patches. "
    "Do not return Markdown, prose, or fenced code."
)

SYSTEM_PROMPT_REWRITE = (
    "You edit documents by returning only the complete rewritten document. "
    "Do not add commentary, explanations, or fenced code blocks."
)


def _load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _json_patch(task: dict[str, Any]) -> str:
    patch = [
        {
            "op": "replace_text",
            "id": task["target_block"],
            "text": task["replacement"],
        }
    ]
    return json.dumps(patch, ensure_ascii=False, separators=(",", ":"))


def _candidate_prompt(fixture_id: str, task: dict[str, Any], target_view: str) -> str:
    return "\n".join(
        [
            "You are editing a harness-managed document.",
            "",
            "Visible block:",
            target_view,
            "",
            "Task:",
            f"Replace block {task['target_block']} with this exact text:",
            task["replacement"],
            "",
            "Return exactly one JSON array patch with this schema:",
            '[{"op":"replace_text","id":"BLOCK_ID","text":"NEW_TEXT"}]',
            "",
            f"Fixture id: {fixture_id}",
            f"Task id: {task['id']}",
        ]
    )


def _raw_html_rewrite_prompt(fixture_id: str, task: dict[str, Any], html_text: str) -> str:
    return "\n".join(
        [
            "You are editing the following HTML document.",
            "",
            "Document HTML:",
            html_text,
            "",
            "Task:",
            f"Find the paragraph that currently reads:",
            _find_original_text_for_block(task),
            "",
            "Replace it with this exact text:",
            task["replacement"],
            "",
            "Return the complete rewritten HTML document.",
            "",
            f"Fixture id: {fixture_id}",
            f"Task id: {task['id']}",
        ]
    )


def _markdown_rewrite_prompt(fixture_id: str, task: dict[str, Any], markdown_text: str) -> str:
    return "\n".join(
        [
            "You are editing the following Markdown document.",
            "",
            "Document:",
            markdown_text,
            "",
            "Task:",
            f"Find the paragraph that currently reads:",
            _find_original_text_for_block(task),
            "",
            "Replace it with this exact text:",
            task["replacement"],
            "",
            "Return the complete rewritten Markdown document.",
            "",
            f"Fixture id: {fixture_id}",
            f"Task id: {task['id']}",
        ]
    )


def _find_original_text_for_block(task: dict[str, Any]) -> str:
    return task.get("original_text", "(see document above)")


def _full_ast_prompt(fixture_id: str, task: dict[str, Any], full_ast: str) -> str:
    return "\n".join(
        [
            "You are editing a harness-managed document represented as JSON AST.",
            "",
            "Document JSON AST:",
            full_ast,
            "",
            "Task:",
            f"Replace block {task['target_block']} with this exact text:",
            task["replacement"],
            "",
            "Return exactly one JSON array patch with this schema:",
            '[{"op":"replace_text","id":"BLOCK_ID","text":"NEW_TEXT"}]',
            "",
            f"Fixture id: {fixture_id}",
            f"Task id: {task['id']}",
        ]
    )


def _prompt_rows(manifest_path: Path) -> list[dict[str, Any]]:
    manifest = _load_manifest(manifest_path)
    base_dir = manifest_path.parent
    rows: list[dict[str, Any]] = []

    for fixture in manifest["fixtures"]:
        markdown_text = (base_dir / fixture["markdown"]).read_text(encoding="utf-8")
        html_text = (base_dir / fixture["html"]).read_text(encoding="utf-8")
        blocks = parse_markdown(markdown_text)
        full_ast = ast_json(blocks)

        for task in fixture["tasks"]:
            if task["kind"] != "edit_paragraph":
                continue

            target_block = [b for b in blocks if b.id == task["target_block"]]
            task_with_orig = dict(task)
            if target_block:
                task_with_orig["original_text"] = target_block[0].text

            target_view = compact_view(blocks, task["target_block"])
            expected_patch = _json_patch(task)

            patch_variants = [
                (
                    "candidate_patch",
                    SYSTEM_PROMPT_PATCH,
                    _candidate_prompt(fixture["id"], task, target_view),
                    target_view,
                    "json_patch_array",
                    expected_patch,
                ),
                (
                    "full_json_ast_patch",
                    SYSTEM_PROMPT_PATCH,
                    _full_ast_prompt(fixture["id"], task, full_ast),
                    full_ast,
                    "json_patch_array",
                    expected_patch,
                ),
                (
                    "raw_html_rewrite",
                    SYSTEM_PROMPT_REWRITE,
                    _raw_html_rewrite_prompt(fixture["id"], task_with_orig, html_text),
                    html_text,
                    "full_document",
                    None,
                ),
                (
                    "markdown_rewrite",
                    SYSTEM_PROMPT_REWRITE,
                    _markdown_rewrite_prompt(fixture["id"], task_with_orig, markdown_text),
                    markdown_text,
                    "full_document",
                    None,
                ),
            ]

            for representation, system, user_prompt, visible_context, expected_output, exp_patch in patch_variants:
                prompt_id = f"{fixture['id']}__{task['id']}__{representation}"
                row: dict[str, Any] = {
                    "schema": "agentcheaper.cheapdoc_model_edit_prompt.v1",
                    "prompt_id": prompt_id,
                    "benchmark": manifest["benchmark"],
                    "fixture_id": fixture["id"],
                    "task_id": task["id"],
                    "representation": representation,
                    "expected_output": expected_output,
                    "system": system,
                    "user": user_prompt,
                    "target_block": task["target_block"],
                    "expected_replacement": task["replacement"],
                    "token_proxy": {
                        "system": token_proxy(system),
                        "user": token_proxy(user_prompt),
                        "visible_context": token_proxy(visible_context),
                    },
                }
                if exp_patch is not None:
                    row["expected_patch"] = exp_patch
                    row["token_proxy"]["expected_patch"] = token_proxy(exp_patch)
                rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("cheapdoc/benchmarks/minidoc/manifest.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl"),
    )
    args = parser.parse_args()

    rows = _prompt_rows(args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    print(f"wrote {args.output}")
    print(f"prompts={len(rows)}")


if __name__ == "__main__":
    main()
