#!/usr/bin/env python3
"""Template provider wrapper for Cheapdoc model-loop prompt execution.

This script is intentionally offline by default. It demonstrates the stdin/stdout
contract expected by run_model_provider_export.py --mode command without
embedding provider credentials or calling a network service.
"""

from __future__ import annotations

import argparse
import json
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


def _offline_echo(prompt: dict[str, Any], model: str, started: float) -> dict[str, Any]:
    token_proxy = prompt.get("token_proxy") if isinstance(prompt.get("token_proxy"), dict) else {}
    input_tokens = token_proxy.get("system", 0) + token_proxy.get("user", 0)
    output_tokens = token_proxy.get("expected_patch", 0)
    return {
        "model": model,
        "output_text": prompt["expected_patch"],
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        },
        "latency_ms": round((time.perf_counter() - started) * 1000, 4),
        "metadata": {
            "prompt_id": prompt["prompt_id"],
            "mode": "offline_echo_template",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline-echo",
        action="store_true",
        help="Return the expected patch for contract testing; not model evidence.",
    )
    parser.add_argument("--model", default="template-wrapper-not-a-model")
    args = parser.parse_args()

    prompt = _load_prompt()
    started = time.perf_counter()

    if args.offline_echo:
        print(json.dumps(_offline_echo(prompt, args.model, started), ensure_ascii=False, sort_keys=True))
        return

    raise SystemExit(
        "No provider call is implemented in this public template. "
        "Copy this file outside the public repo, add provider credentials via "
        "environment variables, and print a JSON object with output_text."
    )


if __name__ == "__main__":
    main()
