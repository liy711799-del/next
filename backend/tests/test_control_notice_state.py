import json

from app.agentbase.control_notice_state import dumps_control_notice_state


def test_dumps_control_notice_state_schema():
    raw = dumps_control_notice_state(
        notice_kind="plan_confirm",
        finish_reason="waiting_for_plan_confirm",
    )
    d = json.loads(raw)
    assert d == {"notice_kind": "plan_confirm", "finish_reason": "waiting_for_plan_confirm"}


def test_dumps_control_notice_state_extra():
    raw = dumps_control_notice_state(
        notice_kind="tool_limit",
        finish_reason="tool_limit_reached",
        continuable=True,
    )
    d = json.loads(raw)
    assert d["notice_kind"] == "tool_limit"
    assert d["finish_reason"] == "tool_limit_reached"
    assert d["continuable"] is True


def test_dumps_control_notice_state_skips_none_extra():
    raw = dumps_control_notice_state(
        notice_kind="runner_error",
        finish_reason="error",
        error_type="ValueError",
        extra_omit=None,
    )
    d = json.loads(raw)
    assert "extra_omit" not in d
    assert d["error_type"] == "ValueError"
