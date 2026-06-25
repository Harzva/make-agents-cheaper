"""Deterministic document block patching."""

from __future__ import annotations


def replace_block(blocks: dict[str, str], block_id: str, text: str) -> dict[str, str]:
    """Replace one known block and reject unknown ids."""
    if block_id not in blocks:
        raise KeyError(f"unknown block id: {block_id}")
    changed = dict(blocks)
    changed[block_id] = text
    return changed


def compact_block_window(blocks: dict[str, str], focus_id: str, radius: int = 1) -> list[tuple[str, str]]:
    """Return a compact neighborhood around a selected block id."""
    keys = list(blocks)
    if focus_id not in blocks:
        return []
    idx = keys.index(focus_id)
    start = max(0, idx - radius)
    end = min(len(keys), idx + radius + 1)
    return [(key, blocks[key]) for key in keys[start:end]]
