"""Stable-prefix accounting helpers."""

from __future__ import annotations


def estimate_cache_window(messages: list[dict[str, str]]) -> dict[str, int]:
    """Estimate stable prefix and dynamic tail token proxies."""
    stable = 0
    dynamic = 0
    for message in messages:
        role = message.get("role", "")
        text = message.get("content", "")
        proxy_tokens = len(text.split())
        if role in {"system", "tool"}:
            stable += proxy_tokens
        else:
            dynamic += proxy_tokens
    return {"stable_prefix_tokens": stable, "dynamic_tail_tokens": dynamic}


def cache_hit_possible(window: dict[str, int]) -> bool:
    """Return whether the stable prefix is large enough to be worth caching."""
    return int(window.get("stable_prefix_tokens", 0)) >= 8
