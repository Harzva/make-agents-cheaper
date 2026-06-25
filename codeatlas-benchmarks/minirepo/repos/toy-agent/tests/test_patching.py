from toy_agent.patching import apply_patch, validate_patch


def test_validate_patch_accepts_known_block():
    ok, reason = validate_patch({"b1"}, {"op": "replace_text", "id": "b1", "text": "new"})
    assert ok
    assert reason == "ok"


def test_validate_patch_rejects_missing_block():
    ok, reason = validate_patch({"b1"}, {"op": "replace_text", "id": "b2", "text": "new"})
    assert not ok
    assert reason == "missing_block"


def test_apply_patch_replaces_text():
    assert apply_patch({"b1": "old"}, {"op": "replace_text", "id": "b1", "text": "new"}) == {"b1": "new"}
