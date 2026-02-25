from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str
    session_id: str
    user_id: str
    user_name: str


class Intent(BaseModel):
    action: Literal["book_flight"] = "book_flight"
    source: str
    destination: str
    date: str
    time_preference: str = "any"


class PlanStep(BaseModel):
    step: str
    tool_name: str


class StepResult(BaseModel):
    step: str
    tool_name: str
    status: Literal["success", "failure"]
    output: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class FinalOutcome(BaseModel):
    status: Literal["success", "failure"]
    booking_id: str | None = None
    message: str


class ChatResponse(BaseModel):
    parsed_intent: Intent
    plan: list[PlanStep]
    step_results: list[StepResult]
    final_outcome: FinalOutcome
