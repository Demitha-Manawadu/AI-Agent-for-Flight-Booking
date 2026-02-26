# flight-booking-agent

FastAPI flight-booking agent with explicit plan execution and RCA healer-compatible incident emission.

## What is implemented

- `POST /chat` request format:
  - `message`, `session_id`, `user_id`, `user_name`
- Plan and step execution:
  - `search_flights -> select_flight -> hold_seat -> confirm_booking`
- Deterministic fault injection via env vars:
  - `INJECT_SEARCH_TOOL_SCHEMA_MISMATCH`
  - `INJECT_UPSTREAM_TIMEOUT`
  - `INJECT_RUNTIME_EXCEPTION`
- RCA incident event emission to:
  - `http://localhost:8088/v1/incidents/events`
- Structured JSON logs with:
  - `trace_id`, `span_id`, `incident_id`, `session_id`, `user_id`, `step`, `tool_name`
- OTel tracing:
  - `service.name=flight-booking-agent`
  - exporter endpoint from `OTEL_EXPORTER_OTLP_ENDPOINT` (default `http://localhost:14317`)

## Setup (PowerShell)

```powershell
cd C:\Users\demit\Desktop\AI-Agent-for-Flight-Booking\flight-booking-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run with RCA stack settings (PowerShell)

```powershell
$env:OTEL_EXPORTER_OTLP_ENDPOINT="http://localhost:14317"
$env:RCA_EVENTS_URL="http://localhost:8088/v1/incidents/events"
$env:REPO_ID="your-github-owner/flight-booking-agent"

$env:INJECT_SEARCH_TOOL_SCHEMA_MISMATCH="false"
$env:INJECT_UPSTREAM_TIMEOUT="false"
$env:INJECT_RUNTIME_EXCEPTION="false"

python -m uvicorn agent.app:app --host 0.0.0.0 --port 9099
```

## Trigger success (PowerShell)

```powershell
curl -X POST http://localhost:9099/chat `
  -H "Content-Type: application/json" `
  -d '{"message":"book me a flight from NYC to SFO tomorrow morning","session_id":"demo-1","user_id":"u1","user_name":"Demo"}'
```

## Trigger failure for RCA diagnose (PowerShell)

In the server terminal, stop and restart with one injector enabled:

```powershell
$env:INJECT_RUNTIME_EXCEPTION="true"
python -m uvicorn agent.app:app --host 0.0.0.0 --port 9099
```

Then call:

```powershell
curl -X POST http://localhost:9099/chat `
  -H "Content-Type: application/json" `
  -d '{"message":"book me a flight from NYC to SFO tomorrow morning","session_id":"fail-1","user_id":"u1","user_name":"Demo"}'
```

## Quick integration check command (PowerShell)

This command posts one synthetic incident directly to RCA ingestion. `2xx` means ingestion endpoint is reachable.

```powershell
curl -X POST http://localhost:8088/v1/incidents/events `
  -H "Content-Type: application/json" `
  -d '{"incident_id":"ping-rca-1","environment":"local","service":"flight-booking-agent","event_type":"tool_call_error","severity":"error","trace_id":"00000000000000000000000000000000","span_id":"0000000000000000","tags":["agent","runtime","flight-booking"],"payload":{"tool_name":"health_check","error_type":"synthetic","error":"connectivity check","dependencies":["sim-flight-provider"],"code_symbol":"agent/tools.py:search_flights_tool","repo_path":"/work/target-repos/flight-booking-agent","repo_id":"your-github-owner/flight-booking-agent"}}'
```

RCA UI:

- `http://localhost:8093/ui/healing`

## Tests

```powershell
python -m pytest -q
```
