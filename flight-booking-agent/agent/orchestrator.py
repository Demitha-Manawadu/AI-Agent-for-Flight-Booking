from __future__ import annotations

import logging
import re
from typing import Any

from agent.models import ChatRequest, ChatResponse, FinalOutcome, Intent, PlanStep, StepResult
from agent.rca_client import emit_tool_error_event
from agent.telemetry import get_trace_context_ids
from agent.tools import (
    ToolExecutionError,
    confirm_booking_tool,
    hold_seat_tool,
    search_flights_tool,
    select_flight_tool,
)

logger = logging.getLogger(__name__)


def parse_intent(message: str) -> Intent:
    src_match = re.search(r"from\s+([A-Za-z]{3,})", message, flags=re.IGNORECASE)
    dst_match = re.search(r"to\s+([A-Za-z]{3,})", message, flags=re.IGNORECASE)

    source = (src_match.group(1) if src_match else "NYC").upper()
    destination = (dst_match.group(1) if dst_match else "SFO").upper()

    lowered = message.lower()
    date = "tomorrow" if "tomorrow" in lowered else "next available day"
    time_preference = "morning" if "morning" in lowered else "any"

    return Intent(source=source, destination=destination, date=date, time_preference=time_preference)


class FlightBookingOrchestrator:
    def build_plan(self) -> list[PlanStep]:
        return [
            PlanStep(step="search_flights", tool_name="search_flights_tool"),
            PlanStep(step="select_flight", tool_name="select_flight_tool"),
            PlanStep(step="hold_seat", tool_name="hold_seat_tool"),
            PlanStep(step="confirm_booking", tool_name="confirm_booking_tool"),
        ]

    async def run(self, req: ChatRequest) -> ChatResponse:
        parsed_intent = parse_intent(req.message)
        plan = self.build_plan()
        step_results: list[StepResult] = []
        state: dict[str, Any] = {}
        thread_id = f"thread-{req.session_id}"

        for step in plan:
            try:
                output = await self._run_step(step=step, state=state, parsed_intent=parsed_intent, req=req)
                state[step.step] = output
                step_results.append(
                    StepResult(
                        step=step.step,
                        tool_name=step.tool_name,
                        status="success",
                        output=output,
                    )
                )
                logger.info(
                    "step_success",
                    extra={
                        "session_id": req.session_id,
                        "thread_id": thread_id,
                        "user_id": req.user_id,
                        "tool_name": step.tool_name,
                        "step": step.step,
                    },
                )
            except ToolExecutionError as exc:
                trace_id, span_id = get_trace_context_ids()
                incident_id = await emit_tool_error_event(
                    tool_name=exc.tool_name,
                    error_type=exc.error_type,
                    error=str(exc),
                    trace_id=trace_id,
                    span_id=span_id,
                    session_id=req.session_id,
                    thread_id=thread_id,
                    user_id=req.user_id,
                    step=step.step,
                )
                step_results.append(
                    StepResult(
                        step=step.step,
                        tool_name=step.tool_name,
                        status="failure",
                        output={},
                        error=str(exc),
                    )
                )
                logger.error(
                    "step_failure",
                    extra={
                        "incident_id": incident_id,
                        "session_id": req.session_id,
                        "thread_id": thread_id,
                        "user_id": req.user_id,
                        "tool_name": step.tool_name,
                        "step": step.step,
                    },
                )
                return ChatResponse(
                    parsed_intent=parsed_intent,
                    plan=plan,
                    step_results=step_results,
                    final_outcome=FinalOutcome(
                        status="failure",
                        message=f"Booking failed at step '{step.step}': {exc}",
                    ),
                )

        booking_id = state["confirm_booking"]["booking_id"]
        return ChatResponse(
            parsed_intent=parsed_intent,
            plan=plan,
            step_results=step_results,
            final_outcome=FinalOutcome(
                status="success",
                booking_id=booking_id,
                message="Flight booked successfully",
            ),
        )

    async def _run_step(
        self,
        *,
        step: PlanStep,
        state: dict[str, Any],
        parsed_intent: Intent,
        req: ChatRequest,
    ) -> dict[str, Any]:
        if step.step == "search_flights":
            return await search_flights_tool(parsed_intent.source, parsed_intent.destination, parsed_intent.date)
        if step.step == "select_flight":
            return await select_flight_tool(state["search_flights"])
        if step.step == "hold_seat":
            selected = state["select_flight"]["selected_flight"]
            return await hold_seat_tool(selected, req.session_id)
        if step.step == "confirm_booking":
            return await confirm_booking_tool(state["hold_seat"], req.user_name)
        raise ToolExecutionError(step.tool_name, "unknown_step", f"Unsupported step: {step.step}")
