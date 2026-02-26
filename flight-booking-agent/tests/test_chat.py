from __future__ import annotations

import os

from fastapi.testclient import TestClient

from agent.app import app


class DummyResponse:
    def raise_for_status(self) -> None:
        return None


def clear_injection_env() -> None:
    os.environ["INJECT_SEARCH_TOOL_SCHEMA_MISMATCH"] = "false"
    os.environ["INJECT_UPSTREAM_TIMEOUT"] = "false"
    os.environ["INJECT_RUNTIME_EXCEPTION"] = "false"


def test_chat_success() -> None:
    clear_injection_env()

    with TestClient(app) as client:
        response = client.post(
            "/chat",
            json={
                "message": "book me a flight from NYC to SFO tomorrow morning",
                "session_id": "demo-1",
                "user_id": "u-1",
                "user_name": "Demo User",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["parsed_intent"]["source"] == "NYC"
    assert body["parsed_intent"]["destination"] == "SFO"
    assert len(body["plan"]) == 4
    assert len(body["step_results"]) == 4
    assert body["final_outcome"]["status"] == "success"
    assert body["final_outcome"]["booking_id"].startswith("BK-")


def test_chat_injected_failure_emits_rca_event(monkeypatch) -> None:
    clear_injection_env()
    os.environ["INJECT_UPSTREAM_TIMEOUT"] = "true"

    captured = {}

    async def fake_post(self, url, json=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return DummyResponse()

    monkeypatch.setattr("httpx.AsyncClient.post", fake_post)

    with TestClient(app) as client:
        response = client.post(
            "/chat",
            json={
                "message": "book me a flight from NYC to SFO tomorrow morning",
                "session_id": "demo-2",
                "user_id": "u-2",
                "user_name": "Fail User",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["final_outcome"]["status"] == "failure"
    assert "hold_seat" in body["final_outcome"]["message"]

    assert captured["url"] == "http://localhost:8088/v1/incidents/events"
    assert captured["json"]["environment"] == "local"
    assert captured["json"]["service"] == "flight-booking-agent"
    assert captured["json"]["event_type"] == "tool_call_error"
    assert captured["json"]["severity"] == "error"
    assert captured["json"]["tags"] == ["agent", "runtime", "flight-booking"]
    assert captured["json"]["payload"]["tool_name"] == "hold_seat_tool"
    assert captured["json"]["payload"]["error_type"] == "upstream_timeout"
    assert "Timed out while reserving seat" in captured["json"]["payload"]["error"]
    assert captured["json"]["payload"]["dependencies"] == ["sim-flight-provider"]
    assert captured["json"]["payload"]["code_symbol"] == "agent/tools.py:hold_seat_tool"
    assert captured["json"]["payload"]["repo_path"] == "/work/target-repos/flight-booking-agent"
    assert "repo_id" in captured["json"]["payload"]
