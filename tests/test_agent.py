"""Unit tests for Anthropic agent layer and deterministic template fallback."""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from coldtwin.agent import AGENT_SYSTEM_PROMPT, DEFAULT_CLAUDE_MODEL, explain_and_draft
from coldtwin.api import app
from coldtwin.runtime import TwinRuntime


def _sample_state_and_recs() -> tuple[dict, dict]:
    rt = TwinRuntime()
    rt.start_demo()
    state = rt.trigger_demo_disruption()
    recs = rt.get_recommendations()
    return state, recs


def test_template_fallback_when_no_api_key(monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    state, recs = _sample_state_and_recs()
    out = explain_and_draft(state, recs)

    assert out["source"] == "template_fallback"
    assert out["model"] is None
    assert "CON_" in out["explanation"]
    assert "COLDTWIN" in out["field_message"]
    assert f"{state['sim_time_min']:.1f}" in out["explanation"]


def test_spoiled_without_recommendations_never_says_all_safe(monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    state, _ = _sample_state_and_recs()
    state["consignments"][0]["status"] = "spoiled"
    state["consignments"][0]["gauge_status"] = "red"
    state["consignments"][0]["internal_temp"] = 9.4321
    state["consignments"][0]["predicted_tte_min"] = 0.0
    state["metrics"]["spoilage_events"] = 1
    state["metrics"]["spoiled_doses"] = state["consignments"][0]["doses"]

    out = explain_and_draft(state, {"recommendations": []})
    lowered = out["explanation"].lower()
    assert "within the 2-8 c range" not in lowered
    assert "no route changes are needed" not in lowered
    assert "9.4" in out["explanation"]
    assert "no remaining route or hub action can recover them" in lowered


def test_mocked_anthropic_client_uses_env_model_and_strict_prompt(monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-dummy")
    monkeypatch.delenv("CLAUDE_MODEL", raising=False)
    captured: dict = {}

    class FakeMessages:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                content=[
                    SimpleNamespace(
                        type="text",
                        text='{"explanation": "Two shipments face delays. Recommended hub transfer saves 160 doses.", "field_message": "Transfer CON_03 to HUB_02 immediately."}',
                    )
                ]
            )

    fake_client = SimpleNamespace(messages=FakeMessages())
    state, recs = _sample_state_and_recs()
    out = explain_and_draft(state, recs, client=fake_client)

    assert out["source"] == "anthropic"
    assert out["model"] == DEFAULT_CLAUDE_MODEL
    assert captured["model"] == "claude-sonnet-5-5"
    assert "only the numbers" in captured["system"].lower()
    assert "never invent" in AGENT_SYSTEM_PROMPT.lower()
    assert "160 doses" in out["explanation"]


def test_api_error_gracefully_falls_back(monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-dummy")
    monkeypatch.setenv("CLAUDE_MODEL", "claude-sonnet-5-5")

    class FailingMessages:
        def create(self, **kwargs):
            raise RuntimeError("Simulated upstream timeout")

    fake_client = SimpleNamespace(messages=FailingMessages())
    state, recs = _sample_state_and_recs()
    out = explain_and_draft(state, recs, client=fake_client)

    assert out["source"] == "template_fallback"
    assert len(out["explanation"]) > 20
    assert len(out["field_message"]) > 10


def test_api_agent_explain_endpoint_non_blocking(monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    client = TestClient(app)
    client.post("/demo/start")
    client.post("/demo/disrupt")
    res = client.post("/agent/explain", json={})
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "template_fallback"
    assert "explanation" in body
    assert "field_message" in body
