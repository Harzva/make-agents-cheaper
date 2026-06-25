#!/usr/bin/env python3
"""Anthropic provider wrapper for Cheapdoc model-loop prompt execution.

Reads one prompt JSON object from stdin, calls the Anthropic Messages API,
and prints a response JSON object to stdout.

Requires:
  pip install anthropic
  Set ANTHROPIC_API_KEY in your shell before running live provider calls.

Usage with the runner:
  python3 cheapdoc/benchmarks/minidoc/scripts/run_model_provider_export.py \
    --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
    --mode command \
    --command "python3 cheapdoc/benchmarks/minidoc/model-loop/examples/provider_wrapper_anthropic.py" \
    --run-id 2026-06-04-anthropic-run \
    --model anthropic/claude-sonnet-4-20250514 \
    --output-dir private/cheapdoc-model-loop
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any


def _load_prompt() -> dict[str, Any]:
    try:
        prompt = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid prompt JSON on stdin: {exc}") from exc
    if not isinstance(prompt, dict):
        raise SystemExit("expected prompt JSON object on stdin")
    return prompt


def _call_anthropic(prompt: dict[str, Any], model: str) -> dict[str, Any]:
    try:
        import anthropic
    except ImportError:
        raise SystemExit(
            "anthropic package not installed. Run: pip install anthropic"
        )

    api_key = (
        os.environ.get("ANTHROPIC_API_KEY")
        or os.environ.get("ANTHROPIC_AUTH_TOKEN")
    )
    if not api_key:
        raise SystemExit(
            "Set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN"
        )

    base_url = os.environ.get("ANTHROPIC_BASE_URL")
    kwargs: dict[str, Any] = {"api_key": api_key}
    if base_url:
        kwargs["base_url"] = base_url

    client = anthropic.Anthropic(**kwargs)

    system_text = prompt.get("system", "")
    user_text = prompt.get("user", "")

    started = time.perf_counter()
    response = client.messages.create(
        model=model,
        max_tokens=2048,
        system=system_text,
        messages=[{"role": "user", "content": user_text}],
    )
    latency_ms = round((time.perf_counter() - started) * 1000, 2)

    output_text = ""
    for block in response.content:
        if block.type == "text":
            output_text += block.text

    return {
        "model": f"anthropic/{response.model}",
        "output_text": output_text,
        "usage": {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
        },
        "latency_ms": latency_ms,
        "metadata": {
            "prompt_id": prompt.get("prompt_id", ""),
            "mode": "anthropic_live",
            "stop_reason": response.stop_reason,
        },
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model",
        default="claude-sonnet-4-20250514",
        help="Anthropic model ID",
    )
    parser.add_argument(
        "--offline-echo",
        action="store_true",
        help="Return the expected patch for contract testing; not model evidence.",
    )
    args = parser.parse_args()

    prompt = _load_prompt()

    if args.offline_echo:
        tp = prompt.get("token_proxy") if isinstance(prompt.get("token_proxy"), dict) else {}
        input_tokens = tp.get("system", 0) + tp.get("user", 0)
        output_tokens = tp.get("expected_patch", 0)
        result = {
            "model": args.model,
            "output_text": prompt.get("expected_patch", ""),
            "usage": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
            },
            "latency_ms": 0.0,
            "metadata": {
                "prompt_id": prompt.get("prompt_id", ""),
                "mode": "offline_echo",
            },
        }
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return

    result = _call_anthropic(prompt, args.model)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
