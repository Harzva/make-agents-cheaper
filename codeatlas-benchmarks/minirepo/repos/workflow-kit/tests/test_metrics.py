import json

from workflow_kit.metrics import export_metric_rows, failure_categories


def test_export_metric_rows_preserves_failure_category():
    text = export_metric_rows([
        {"task": "q1", "status": "error", "tokens": 9, "latency_ms": 4, "failure_category": "semantic_miss"}
    ])
    row = json.loads(text)
    assert row["failure_category"] == "semantic_miss"


def test_failure_categories_ignores_ok_rows():
    rows = [
        {"status": "ok", "failure_category": "ignored"},
        {"status": "error", "failure_category": "over_retrieval"},
    ]
    assert failure_categories(rows) == {"over_retrieval"}
