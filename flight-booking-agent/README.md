# flight-booking-agent

Production-style FastAPI agent that creates an explicit flight-booking plan, executes tools step-by-step, and emits RCA healer-compatible incident events on failures.

## Project structure

```text
flight-booking-agent/
  agent/
    __init__.py
    app.py
    models.py
    orchestrator.py
    rca_client.py
    telemetry.py
    tools.py
  tests/
    test_chat.py
  .env.example
  requirements.txt
  README.md
```

## Requirements

- Python 3.11+
- Optional local RCA listener at `http://localhost:8088`
- Optional OTEL collector at `http://localhost:4317`

## Setup

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

```bash
uvicorn agent.app:app --host 0.0.0.0 --port 8000 --reload
```

## API

### `POST /chat`

Request body:

```json
{
  "message": "book me a flight from NYC to SFO tomorrow morning",
  "session_id": "demo-1",
  "user_id": "u-1",
  "user_name": "Demo User"
}
```

Response includes:

- `parsed_intent`
- `plan` (explicit array of steps)
- `step_results` (one result per executed step)
- `final_outcome` (`success` or `failure`)

## Fault injection flags

Set as env vars:

- `INJECT_SEARCH_TOOL_SCHEMA_MISMATCH=true|false`
- `INJECT_UPSTREAM_TIMEOUT=true|false`
- `INJECT_RUNTIME_EXCEPTION=true|false`

## Example: success

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "book me a flight from NYC to SFO tomorrow morning",
    "session_id": "demo-1",
    "user_id": "u-1",
    "user_name": "Demo User"
  }'
```

## Example: injected failure + RCA incident

```bash
# PowerShell
$env:INJECT_UPSTREAM_TIMEOUT="true"

curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "book me a flight from NYC to SFO tomorrow morning",
    "session_id": "demo-fail",
    "user_id": "u-9",
    "user_name": "Failure Demo"
  }'
```

On failure, the agent posts incident events to:

- `POST http://localhost:8088/v1/incidents/events`

## Test

```bash
pytest -q
```
