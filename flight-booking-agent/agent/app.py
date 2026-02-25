from __future__ import annotations

from fastapi import FastAPI

from agent.models import ChatRequest, ChatResponse
from agent.orchestrator import FlightBookingOrchestrator
from agent.telemetry import configure_logging, init_telemetry

app = FastAPI(title="flight-booking-agent", version="1.0.0")
orchestrator = FlightBookingOrchestrator()


@app.on_event("startup")
async def startup_event() -> None:
    configure_logging()
    init_telemetry(app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    return await orchestrator.run(req)
