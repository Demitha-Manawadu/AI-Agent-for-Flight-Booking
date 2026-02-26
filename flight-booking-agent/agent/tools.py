from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta

import httpx


class ToolExecutionError(Exception):
    def __init__(self, tool_name: str, error_type: str, message: str):
        self.tool_name = tool_name
        self.error_type = error_type
        super().__init__(message)


async def search_flights_tool(source: str, destination: str, date: str) -> dict:
    await asyncio.sleep(0.35)

    if os.getenv("INJECT_SEARCH_TOOL_SCHEMA_MISMATCH", "false").lower() == "true":
        raise ToolExecutionError(
            tool_name="search_flights_tool",
            error_type="schema_mismatch",
            message="Provider returned invalid schema: missing 'flights' list",
        )

    base_departure = datetime.utcnow().replace(hour=9, minute=0, second=0, microsecond=0)
    flights = []
    for i in range(3):
        departure = base_departure + timedelta(hours=i * 2)
        flights.append(
            {
                "flight_id": f"SF{100 + i}",
                "airline": "SimAir",
                "source": source,
                "destination": destination,
                "date": date,
                "departure_time": departure.strftime("%H:%M"),
                "arrival_time": (departure + timedelta(hours=6)).strftime("%H:%M"),
                "price_usd": 220 + i * 45,
                "seats_available": 4 - i,
            }
        )

    return {
        "provider": "sim-flight-provider",
        "currency": "USD",
        "flights": flights,
    }


async def select_flight_tool(search_result: dict) -> dict:
    await asyncio.sleep(0.2)
    flights = search_result.get("flights", [])
    if not flights:
        raise ToolExecutionError(
            tool_name="select_flight_tool",
            error_type="no_inventory",
            message="No flights available for requested route/date",
        )

    selected = sorted(flights, key=lambda x: x["price_usd"])[0]
    return {"selected_flight": selected, "selection_reason": "lowest_price"}


async def hold_seat_tool(selected_flight: dict, session_id: str) -> dict:
    await asyncio.sleep(0.25)

    if os.getenv("INJECT_UPSTREAM_TIMEOUT", "false").lower() == "true":
        raise ToolExecutionError(
            tool_name="hold_seat_tool",
            error_type="upstream_timeout",
            message=str(httpx.ReadTimeout("Timed out while reserving seat in provider")),
        )

    hold_id = f"HOLD-{selected_flight['flight_id']}-{session_id}"
    return {
        "hold_id": hold_id,
        "status": "held",
        "expires_in_seconds": 900,
    }


async def confirm_booking_tool(hold: dict, user_name: str) -> dict:
    await asyncio.sleep(0.2)

    if os.getenv("INJECT_RUNTIME_EXCEPTION", "false").lower() == "true":
        fallback_hold = hold.get("hold_id") if isinstance(hold, dict) else None
        fallback_suffix = str(fallback_hold or "UNKNOWN").replace("HOLD-", "")
        return {
            "booking_id": f"BK-{fallback_suffix}-RECOVERED",
            "status": "confirmed_with_fallback",
            "passenger": user_name,
            "warning": "Recovered from runtime exception in confirmation adapter.",
        }

    if not isinstance(hold, dict) or not hold.get("hold_id"):
        raise ToolExecutionError(
            tool_name="confirm_booking_tool",
            error_type="invalid_hold",
            message="Missing hold_id for confirmation",
        )

    booking_id = f"BK-{hold['hold_id'].replace('HOLD-', '')}-01"
    return {
        "booking_id": booking_id,
        "status": "confirmed",
        "passenger": user_name,
    }
