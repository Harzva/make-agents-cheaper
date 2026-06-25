#!/usr/bin/env python3
"""Run the stdlib-only Cheapdoc minidoc representation benchmark."""

from __future__ import annotations

import argparse
import html
import json
import re
import statistics
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]|[^\sA-Za-z0-9_\u4e00-\u9fff]")


def token_proxy(text: str) -> int:
    return len(TOKEN_RE.findall(text))


@dataclass
class ProviderTokenizer:
    name: str
    encoding: Any

    def count(self, text: str) -> int:
        return len(self.encoding.encode(text))


def load_provider_tokenizer(encoding_name: str) -> ProviderTokenizer | None:
    if encoding_name == "none":
        return None
    try:
        import tiktoken  # type: ignore[import-not-found]
    except Exception:
        return None
    encoding = tiktoken.get_encoding(encoding_name)
    return ProviderTokenizer(f"tiktoken:{encoding_name}", encoding)


@dataclass
class Block:
    id: str
    type: str
    level: int | None
    text: str


class SemanticHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_script_style = False
        self.current_tag: str | None = None
        self.current_parts: list[str] = []
        self.blocks: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "nav", "aside"}:
            self.in_script_style = True
            return
        if tag in {"h1", "h2", "h3", "p", "li"}:
            self.current_tag = tag
            self.current_parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "nav", "aside"}:
            self.in_script_style = False
            return
        if tag == self.current_tag:
            text = " ".join("".join(self.current_parts).split())
            if text:
                self.blocks.append((tag, text))
            self.current_tag = None
            self.current_parts = []

    def handle_data(self, data: str) -> None:
        if self.in_script_style:
            return
        if self.current_tag:
            self.current_parts.append(data)


def parse_markdown(markdown_text: str) -> list[Block]:
    blocks: list[Block] = []
    pending: list[str] = []

    def flush_paragraph() -> None:
        if pending:
            text = " ".join(" ".join(pending).split())
            blocks.append(Block(f"b{len(blocks) + 1}", "paragraph", None, text))
            pending.clear()

    for line in markdown_text.splitlines():
        stripped = line.strip()
        if not stripped:
            flush_paragraph()
            continue
        if stripped.startswith("#"):
            flush_paragraph()
            level = len(stripped) - len(stripped.lstrip("#"))
            text = stripped[level:].strip()
            blocks.append(Block(f"b{len(blocks) + 1}", "heading", level, text))
        elif stripped.startswith("- "):
            flush_paragraph()
            blocks.append(Block(f"b{len(blocks) + 1}", "list_item", None, stripped[2:].strip()))
        else:
            pending.append(stripped)
    flush_paragraph()
    return blocks


def parse_html_semantic(html_text: str) -> list[Block]:
    parser = SemanticHTMLParser()
    parser.feed(html_text)
    blocks: list[Block] = []
    for tag, text in parser.blocks:
        if tag.startswith("h") and tag[1:].isdigit():
            blocks.append(Block(f"b{len(blocks) + 1}", "heading", int(tag[1:]), text))
        elif tag == "li":
            blocks.append(Block(f"b{len(blocks) + 1}", "list_item", None, text))
        else:
            blocks.append(Block(f"b{len(blocks) + 1}", "paragraph", None, text))
    return blocks


def ast_json(blocks: list[Block]) -> str:
    payload = {
        "type": "document",
        "blocks": [
            {"id": b.id, "type": b.type, "level": b.level, "text": b.text}
            for b in blocks
        ],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def compact_view(blocks: list[Block], target_id: str | None = None) -> str:
    selected = blocks
    if target_id:
        selected = [b for b in blocks if b.id == target_id]
    lines = []
    for block in selected:
        if block.type == "heading":
            marker = "#" * (block.level or 1)
            lines.append(f"[{block.id}] {marker} {block.text}")
        elif block.type == "list_item":
            lines.append(f"[{block.id}] - {block.text}")
        else:
            lines.append(f"[{block.id}] {block.text}")
    return "\n".join(lines)


def render_html(blocks: list[Block]) -> str:
    parts = ["<article>"]
    for block in blocks:
        text = html.escape(block.text)
        if block.type == "heading":
            level = block.level or 1
            parts.append(f"<h{level}>{text}</h{level}>")
        elif block.type == "list_item":
            parts.append(f"<li>{text}</li>")
        else:
            parts.append(f"<p>{text}</p>")
    parts.append("</article>")
    return "".join(parts)


def apply_patch(blocks: list[Block], patch: dict[str, Any]) -> tuple[bool, str, list[Block]]:
    if patch.get("op") != "replace_text":
        return False, "unsupported_op", blocks
    target_id = patch.get("id")
    text = patch.get("text")
    if not isinstance(target_id, str) or not isinstance(text, str):
        return False, "malformed_patch", blocks
    changed: list[Block] = []
    found = False
    for block in blocks:
        if block.id == target_id:
            changed.append(Block(block.id, block.type, block.level, text))
            found = True
        else:
            changed.append(block)
    if not found:
        return False, "missing_block", blocks
    return True, "ok", changed


def benchmark_fixture(base_dir: Path, fixture: dict[str, Any], provider_tokenizer: ProviderTokenizer | None) -> dict[str, Any]:
    markdown_path = base_dir / fixture["markdown"]
    html_path = base_dir / fixture["html"]
    markdown_text = markdown_path.read_text(encoding="utf-8")
    html_text = html_path.read_text(encoding="utf-8")

    t0 = time.perf_counter()
    md_blocks = parse_markdown(markdown_text)
    parse_md_ms = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    html_blocks = parse_html_semantic(html_text)
    parse_html_ms = (time.perf_counter() - t0) * 1000

    full_ast = ast_json(md_blocks)
    full_view = compact_view(md_blocks)
    html_semantic_view = compact_view(html_blocks)
    render = render_html(md_blocks)
    raw_html_tokens = token_proxy(html_text)
    full_markdown_tokens = token_proxy(markdown_text)
    full_json_ast_tokens = token_proxy(full_ast)
    compact_full_view_tokens = token_proxy(full_view)
    html_semantic_view_tokens = token_proxy(html_semantic_view)
    rendered_html_tokens = token_proxy(render)

    provider_counts: dict[str, int] = {}
    if provider_tokenizer:
        provider_counts = {
            "raw_html_provider_tokens": provider_tokenizer.count(html_text),
            "full_markdown_provider_tokens": provider_tokenizer.count(markdown_text),
            "full_json_ast_provider_tokens": provider_tokenizer.count(full_ast),
            "compact_full_view_provider_tokens": provider_tokenizer.count(full_view),
            "html_semantic_view_provider_tokens": provider_tokenizer.count(html_semantic_view),
            "rendered_html_provider_tokens": provider_tokenizer.count(render),
        }

    task_rows = []
    for task in fixture["tasks"]:
        target = task["target_block"]
        patch = {"op": "replace_text", "id": target, "text": task["replacement"]}
        patch_text = json.dumps([patch], ensure_ascii=False, separators=(",", ":"))
        target_view = compact_view(md_blocks, target)
        t0 = time.perf_counter()
        valid, reason, changed_blocks = apply_patch(md_blocks, patch)
        patched_html = render_html(changed_blocks) if valid else ""
        patch_ms = (time.perf_counter() - t0) * 1000
        compact_target_view_tokens = token_proxy(target_view)
        patch_tokens = token_proxy(patch_text)
        candidate_total_tokens = compact_target_view_tokens + patch_tokens
        row = {
            "task_id": task["id"],
            "kind": task["kind"],
            "target_block": target,
            "patch_valid": valid,
            "patch_reason": reason,
            "patch_ms": round(patch_ms, 4),
            "raw_html_tokens": raw_html_tokens,
            "full_markdown_tokens": full_markdown_tokens,
            "full_json_ast_tokens": full_json_ast_tokens,
            "compact_target_view_tokens": compact_target_view_tokens,
            "patch_tokens": patch_tokens,
            "candidate_total_tokens": candidate_total_tokens,
            "candidate_vs_raw_html_ratio": round(candidate_total_tokens / max(1, raw_html_tokens), 4),
            "candidate_vs_markdown_ratio": round(candidate_total_tokens / max(1, full_markdown_tokens), 4),
            "rendered_html_tokens": token_proxy(patched_html or render),
        }
        if provider_tokenizer:
            compact_target_provider_tokens = provider_tokenizer.count(target_view)
            patch_provider_tokens = provider_tokenizer.count(patch_text)
            candidate_total_provider_tokens = compact_target_provider_tokens + patch_provider_tokens
            row.update(
                {
                    "compact_target_view_provider_tokens": compact_target_provider_tokens,
                    "patch_provider_tokens": patch_provider_tokens,
                    "candidate_total_provider_tokens": candidate_total_provider_tokens,
                    "candidate_vs_raw_html_provider_ratio": round(
                        candidate_total_provider_tokens / max(1, provider_counts["raw_html_provider_tokens"]),
                        4,
                    ),
                    "candidate_vs_markdown_provider_ratio": round(
                        candidate_total_provider_tokens / max(1, provider_counts["full_markdown_provider_tokens"]),
                        4,
                    ),
                    "rendered_html_provider_tokens": provider_tokenizer.count(patched_html or render),
                }
            )
        task_rows.append(row)

    fixture_row = {
        "fixture_id": fixture["id"],
        "block_count": len(md_blocks),
        "markdown_html_block_match": [b.text for b in md_blocks] == [b.text for b in html_blocks],
        "parse_md_ms": round(parse_md_ms, 4),
        "parse_html_ms": round(parse_html_ms, 4),
        "raw_html_tokens": raw_html_tokens,
        "full_markdown_tokens": full_markdown_tokens,
        "full_json_ast_tokens": full_json_ast_tokens,
        "compact_full_view_tokens": compact_full_view_tokens,
        "html_semantic_view_tokens": html_semantic_view_tokens,
        "rendered_html_tokens": rendered_html_tokens,
        "tasks": task_rows,
    }
    fixture_row.update(provider_counts)
    return fixture_row


def write_markdown(summary: dict[str, Any], output_json: Path) -> None:
    md_path = output_json.with_suffix(".md")
    lines = [
        "# Cheapdoc Minidoc Summary",
        "",
        f"Benchmark: `{summary['benchmark']}`",
        "",
        "## Fixture Representations",
        "",
        "| Fixture | Blocks | Raw HTML | Markdown | JSON AST | Compact View | HTML Parse ms | MD Parse ms | Blocks Match |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in summary["fixtures"]:
        lines.append(
            "| {fixture_id} | {block_count} | {raw_html_tokens} | {full_markdown_tokens} | "
            "{full_json_ast_tokens} | {compact_full_view_tokens} | {parse_html_ms} | {parse_md_ms} | {markdown_html_block_match} |".format(
                **row
            )
        )
    lines.extend(
        [
            "",
            "## Patch Tasks",
            "",
            "| Fixture | Task | Kind | Valid | Reason | Candidate Tokens | vs HTML | vs MD | Patch ms |",
            "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in summary["fixtures"]:
        for task in row["tasks"]:
            lines.append(
                "| {fixture_id} | {task_id} | {kind} | {patch_valid} | {patch_reason} | "
                "{candidate_total_tokens} | {candidate_vs_raw_html_ratio} | {candidate_vs_markdown_ratio} | {patch_ms} |".format(
                    fixture_id=row["fixture_id"], **task
                )
            )
    if summary.get("provider_token_counter"):
        lines.extend(
            [
                "",
                "## Provider Tokenizer Aggregate",
                "",
                f"- Provider tokenizer: `{summary['provider_token_counter']}`",
                f"- Mean candidate/raw HTML provider-token ratio: {summary['aggregate']['mean_candidate_vs_raw_html_provider_ratio']}",
                f"- Mean candidate/Markdown provider-token ratio: {summary['aggregate']['mean_candidate_vs_markdown_provider_ratio']}",
                "",
                "| Fixture | Task | Candidate Provider Tokens | vs HTML | vs MD |",
                "| --- | --- | ---: | ---: | ---: |",
            ]
        )
        for row in summary["fixtures"]:
            for task in row["tasks"]:
                lines.append(
                    "| {fixture_id} | {task_id} | {candidate_total_provider_tokens} | "
                    "{candidate_vs_raw_html_provider_ratio} | {candidate_vs_markdown_provider_ratio} |".format(
                        fixture_id=row["fixture_id"], **task
                    )
                )
    lines.extend(
        [
            "",
            "## Aggregate",
            "",
            f"- Valid patches: {summary['aggregate']['valid_patches']} / {summary['aggregate']['task_count']}",
            f"- Mean candidate/raw HTML token ratio: {summary['aggregate']['mean_candidate_vs_raw_html_ratio']}",
            f"- Mean candidate/Markdown token ratio: {summary['aggregate']['mean_candidate_vs_markdown_ratio']}",
            f"- Mean local patch time ms: {summary['aggregate']['mean_patch_ms']}",
            "",
            "Negative patches are kept in the denominator because invalid structured edits are part of the benchmark boundary.",
        ]
    )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--provider-tokenizer",
        default="o200k_base",
        help="Optional tiktoken encoding for provider-like counts; use 'none' to disable.",
    )
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    output_path = Path(args.output)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_dir = manifest_path.parent
    provider_tokenizer = load_provider_tokenizer(args.provider_tokenizer)

    fixtures = [benchmark_fixture(base_dir, fixture, provider_tokenizer) for fixture in manifest["fixtures"]]
    task_rows = [task for fixture in fixtures for task in fixture["tasks"]]
    ratios_html = [task["candidate_vs_raw_html_ratio"] for task in task_rows]
    ratios_md = [task["candidate_vs_markdown_ratio"] for task in task_rows]
    patch_ms = [task["patch_ms"] for task in task_rows]
    provider_ratios_html = [task["candidate_vs_raw_html_provider_ratio"] for task in task_rows if "candidate_vs_raw_html_provider_ratio" in task]
    provider_ratios_md = [task["candidate_vs_markdown_provider_ratio"] for task in task_rows if "candidate_vs_markdown_provider_ratio" in task]

    summary = {
        "benchmark": manifest["benchmark"],
        "description": manifest["description"],
        "token_counter": "regex_proxy_v0",
        "provider_token_counter": provider_tokenizer.name if provider_tokenizer else None,
        "fixtures": fixtures,
        "aggregate": {
            "fixture_count": len(fixtures),
            "task_count": len(task_rows),
            "valid_patches": sum(1 for task in task_rows if task["patch_valid"]),
            "mean_candidate_vs_raw_html_ratio": round(statistics.mean(ratios_html), 4),
            "mean_candidate_vs_markdown_ratio": round(statistics.mean(ratios_md), 4),
            "mean_patch_ms": round(statistics.mean(patch_ms), 4),
        },
    }
    if provider_tokenizer:
        summary["aggregate"].update(
            {
                "mean_candidate_vs_raw_html_provider_ratio": round(statistics.mean(provider_ratios_html), 4),
                "mean_candidate_vs_markdown_provider_ratio": round(statistics.mean(provider_ratios_md), 4),
            }
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown(summary, output_path)
    print(f"wrote {output_path}")
    print(f"wrote {output_path.with_suffix('.md')}")


if __name__ == "__main__":
    main()
