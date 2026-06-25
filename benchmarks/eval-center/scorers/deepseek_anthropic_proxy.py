#!/usr/bin/env python3
"""Tiny local Anthropic-compatible proxy for DeepSeek eval runs.

The proxy injects ``thinking: {"type": "disabled"}`` and adapts non-streaming
DeepSeek Anthropic responses into the SSE events expected by Claude Code.
Secrets are supplied by environment variables, never stored in this file.
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"missing env: {name}")
    return value


class Proxy(BaseHTTPRequestHandler):
    upstream_base = ""
    api_key = ""

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"{self.address_string()} - {fmt % args}")

    def do_GET(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        if path in {"/v1/models", "/models"}:
            self._json(200, {"data": [{"id": "deepseek-chat"}, {"id": "deepseek-v4-flash"}, {"id": "deepseek-v4-pro"}]})
            return
        if path.startswith(("/v1/models/", "/models/")):
            model = path.split("/")[-1]
            self._json(200, {"id": model, "type": "model", "display_name": model})
            return
        self._json(404, {"error": {"message": "not found"}})

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.end_headers()

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        if path in {"/v1/messages/count_tokens", "/messages/count_tokens"}:
            length = int(self.headers.get("content-length", "0"))
            body = self.rfile.read(length)
            try:
                payload = json.loads(body.decode("utf-8"))
            except json.JSONDecodeError:
                payload = {}
            text = json.dumps(payload.get("messages", []), ensure_ascii=False)
            self._json(200, {"input_tokens": max(1, len(text) // 4)})
            return
        if path not in {"/v1/messages", "/messages"}:
            self._json(404, {"error": {"message": "not found"}})
            return
        length = int(self.headers.get("content-length", "0"))
        body = self.rfile.read(length)
        try:
            payload = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError:
            self._json(400, {"error": {"message": "invalid json"}})
            return
        wants_stream = bool(payload.get("stream"))
        payload["thinking"] = {"type": "disabled"}
        payload["stream"] = False
        response, status = self._upstream(payload)
        if status >= 400:
            self._json(status, response)
            return
        if wants_stream:
            self._sse(response)
        else:
            self._json(200, response)

    def _upstream(self, payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
        url = self.upstream_base.rstrip("/")
        if not url.endswith("/v1"):
            url += "/v1"
        req = urllib.request.Request(
            url + "/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": self.headers.get("anthropic-version", "2023-06-01"),
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8")), int(resp.status)
        except urllib.error.HTTPError as exc:
            try:
                return json.loads(exc.read().decode("utf-8")), int(exc.code)
            except json.JSONDecodeError:
                return {"error": {"message": "upstream http error"}}, int(exc.code)

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _event(self, name: str, payload: dict[str, Any]) -> None:
        self.wfile.write(f"event: {name}\n".encode("utf-8"))
        self.wfile.write(f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8"))
        self.wfile.flush()

    def _sse(self, payload: dict[str, Any]) -> None:
        content = payload.get("content", [])
        usage = payload.get("usage", {})
        message = {
            "id": payload.get("id", f"msg_proxy_{int(time.time())}"),
            "type": "message",
            "role": "assistant",
            "model": payload.get("model"),
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {
                "input_tokens": usage.get("input_tokens", 0),
                "cache_creation_input_tokens": usage.get("cache_creation_input_tokens", 0),
                "cache_read_input_tokens": usage.get("cache_read_input_tokens", 0),
                "output_tokens": 0,
            },
        }
        self.send_response(200)
        self.send_header("content-type", "text/event-stream; charset=utf-8")
        self.send_header("cache-control", "no-cache")
        self.end_headers()
        self._event("message_start", {"type": "message_start", "message": message})
        if not content:
            content = [{"type": "text", "text": ""}]
        for index, block in enumerate(content):
            block_type = block.get("type")
            if block_type == "tool_use":
                tool_input = block.get("input", {})
                self._event("content_block_start", {
                    "type": "content_block_start",
                    "index": index,
                    "content_block": {
                        "type": "tool_use",
                        "id": block.get("id", f"toolu_proxy_{index}_{int(time.time())}"),
                        "name": block.get("name", ""),
                        "input": {},
                    },
                })
                self._event("content_block_delta", {
                    "type": "content_block_delta",
                    "index": index,
                    "delta": {
                        "type": "input_json_delta",
                        "partial_json": json.dumps(tool_input, ensure_ascii=False),
                    },
                })
            elif block_type == "thinking":
                self._event("content_block_start", {
                    "type": "content_block_start",
                    "index": index,
                    "content_block": {"type": "thinking", "thinking": ""},
                })
                thinking = block.get("thinking", "")
                if thinking:
                    self._event("content_block_delta", {
                        "type": "content_block_delta",
                        "index": index,
                        "delta": {"type": "thinking_delta", "thinking": thinking},
                    })
            else:
                text = block.get("text", "") if block_type == "text" else json.dumps(block, ensure_ascii=False)
                self._event("content_block_start", {
                    "type": "content_block_start",
                    "index": index,
                    "content_block": {"type": "text", "text": ""},
                })
                if text:
                    self._event("content_block_delta", {
                        "type": "content_block_delta",
                        "index": index,
                        "delta": {"type": "text_delta", "text": text},
                    })
            self._event("content_block_stop", {"type": "content_block_stop", "index": index})
        self._event("message_delta", {
            "type": "message_delta",
            "delta": {"stop_reason": payload.get("stop_reason", "end_turn"), "stop_sequence": payload.get("stop_sequence")},
            "usage": {"output_tokens": usage.get("output_tokens", 0)},
        })
        self._event("message_stop", {"type": "message_stop"})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18787)
    args = parser.parse_args()
    Proxy.upstream_base = _env("DEEPSEEK_ANTHROPIC_BASE_URL")
    Proxy.api_key = _env("DEEPSEEK_API_KEY")
    server = ThreadingHTTPServer((args.host, args.port), Proxy)
    print(json.dumps({"listening": f"http://{args.host}:{args.port}", "thinking": "disabled"}), flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
