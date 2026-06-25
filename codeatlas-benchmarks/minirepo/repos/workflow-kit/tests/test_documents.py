import pytest

from workflow_kit.documents import compact_block_window, replace_block


def test_replace_block_rejects_unknown_id():
    with pytest.raises(KeyError):
        replace_block({"intro": "old"}, "missing", "new")


def test_compact_block_window_keeps_neighbors():
    blocks = {"a": "A", "b": "B", "c": "C"}
    assert compact_block_window(blocks, "b") == [("a", "A"), ("b", "B"), ("c", "C")]
