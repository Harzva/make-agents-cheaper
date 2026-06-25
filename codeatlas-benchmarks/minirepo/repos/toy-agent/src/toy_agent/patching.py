"""Patch validation for id-based document edits."""

from __future__ import annotations


def validate_patch(block_ids: set[str], patch: dict) -> tuple[bool, str]:
    """Validate a replace_text patch against known block ids."""
    if patch.get("op") != "replace_text":
        return False, "unsupported_op"
    target_id = patch.get("id")
    if target_id not in block_ids:
        return False, "missing_block"
    if not isinstance(patch.get("text"), str):
        return False, "missing_text"
    return True, "ok"


def apply_patch(blocks: dict[str, str], patch: dict) -> dict[str, str]:
    """Apply a patch after validation."""
    ok, reason = validate_patch(set(blocks), patch)
    if not ok:
        raise ValueError(reason)
    changed = dict(blocks)
    changed[str(patch["id"])] = str(patch["text"])
    return changed
