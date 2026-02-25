from __future__ import annotations

import logging
import os
import uuid

import httpx

logger = logging.getLogger(__name__)


async def emit_tool_error_event(
    *,
    tool_name: str,
    error_type: str,
    error: str,
    trace_id: str | None,
    span_id: str | None,
    session_id: str,
    thread_id: str,
    user_id: str,
    step: str,
) -> str:
    incident_id = str(uuid.uuid4())
    endpoint = os.getenv("RCA_EVENTS_URL", "http://localhost:8088/v1/incidents/events")
    payload = {
        "incident_id": incident_id,
        "environment": "local",
        "service": "flight-booking-agent",
        "event_type": "tool_call_error",
        "severity": "error",
        "trace_id": trace_id,
        "span_id": span_id,
        "tags": ["agent", "runtime", "flight-booking"],
        "payload": {
            "tool_name": tool_name,
            "error_type": error_type,
            "error": error,
            "dependencies": ["sim-flight-provider"],
            "code_symbol": f"agent/tools.py:{tool_name}",
            "repo_path": "/work/target-repos/flight-booking-agent",
            "repo_id": os.getenv("REPO_ID", "your-github-owner/flight-booking-agent"),
        },
    }

    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.post(endpoint, json=payload)
            response.raise_for_status()
            logger.info(
                "rca_incident_event_emitted",
                extra={
                    "incident_id": incident_id,
                    "session_id": session_id,
                    "thread_id": thread_id,
                    "user_id": user_id,
                    "tool_name": tool_name,
                    "step": step,
                },
            )
    except Exception as exc:
        logger.exception(
            "rca_incident_event_failed",
            extra={
                "incident_id": incident_id,
                "session_id": session_id,
                "thread_id": thread_id,
                "user_id": user_id,
                "tool_name": tool_name,
                "step": step,
            },
        )
        logger.error("rca_error=%s", str(exc))

    return incident_id
