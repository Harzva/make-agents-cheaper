from workflow_kit.planner import choose_execution_lane, plan_batch


def test_choose_execution_lane_uses_harness_for_local_validation():
    policy = {"local_validation": True, "deterministic_budget_ms": 40, "default_lane": "model"}
    assert choose_execution_lane({"kind": "validate"}, policy) == "harness"


def test_plan_batch_preserves_order():
    policy = {"local_validation": True, "deterministic_budget_ms": 40, "default_lane": "model"}
    assert plan_batch([{"kind": "validate"}, {"kind": "chat"}], policy) == ["harness", "model"]
