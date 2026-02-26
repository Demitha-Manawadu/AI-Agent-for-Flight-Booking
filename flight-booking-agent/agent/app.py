from __future__ import annotations

import uuid
from datetime import date

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from agent.models import ChatRequest, ChatResponse
from agent.orchestrator import FlightBookingOrchestrator
from agent.telemetry import configure_logging, init_telemetry
from agent.tools import confirm_booking_tool, hold_seat_tool, search_flights_tool

app = FastAPI(title="flight-booking-agent", version="1.2.0")
orchestrator = FlightBookingOrchestrator()

# In-memory cache for UI search -> booking flow.
search_cache: dict[str, dict] = {}


class SearchRequest(BaseModel):
    source: str = Field(min_length=3, max_length=3)
    destination: str = Field(min_length=3, max_length=3)
    date: date
    passenger_name: str = Field(min_length=1)


class BookRequest(BaseModel):
    search_id: str
    flight_id: str


@app.on_event("startup")
async def startup_event() -> None:
    configure_logging()
    init_telemetry(app)


@app.get("/", response_class=HTMLResponse)
async def home() -> str:
    return """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Flight Booking Agent</title>
  <style>
    :root {
      --bg: #f4f6fb;
      --card: #ffffff;
      --text: #0f172a;
      --muted: #475569;
      --primary: #0f766e;
      --primary-dark: #115e59;
      --border: #dbe4ef;
      --ok-bg: #ecfeff;
      --ok-border: #99f6e4;
    }
    body {
      font-family: "Segoe UI", Arial, sans-serif;
      margin: 0;
      background: radial-gradient(circle at top right, #e2f5ff 0%, var(--bg) 45%, #eef7ff 100%);
      color: var(--text);
    }
    .wrap {
      max-width: 980px;
      margin: 22px auto;
      padding: 0 14px;
    }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: 0 10px 35px rgba(2, 6, 23, 0.08);
      padding: 20px;
    }
    h1 { margin: 0; font-size: 28px; }
    .sub { margin: 8px 0 16px 0; color: var(--muted); }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    label { display: block; font-size: 13px; margin-bottom: 5px; color: #1e293b; }
    input {
      width: 100%; box-sizing: border-box; padding: 10px;
      border: 1px solid #cbd5e1; border-radius: 8px; font-size: 14px;
      background: #fff;
    }
    .actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
    button {
      padding: 10px 14px; border: 0; border-radius: 9px;
      background: var(--primary); color: #fff; cursor: pointer; font-weight: 600;
    }
    button:hover { background: var(--primary-dark); }
    button.alt { background: #1f2937; }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    .flights {
      margin-top: 16px;
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      display: none;
    }
    .flight-head { background: #f8fbff; padding: 10px 12px; font-weight: 600; border-bottom: 1px solid var(--border); }
    .flight-item {
      display: flex; gap: 9px; align-items: center;
      padding: 10px 12px; border-bottom: 1px solid #eef2f7;
    }
    .flight-item:last-child { border-bottom: 0; }
    .mono { font-family: Consolas, monospace; font-size: 12px; color: #334155; }
    .summary {
      display: none;
      margin-top: 16px;
      border: 1px solid var(--ok-border);
      background: var(--ok-bg);
      border-radius: 10px;
      padding: 12px;
    }
    .summary h3 { margin: 0 0 8px 0; }
    .summary-line { margin: 4px 0; }
    pre {
      margin-top: 16px;
      background: #0b1220;
      color: #e2e8f0;
      padding: 14px;
      border-radius: 10px;
      overflow: auto;
      max-height: 360px;
    }
    .hint { margin-top: 10px; color: var(--muted); font-size: 13px; }
    @media (max-width: 760px) {
      .grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>Flight Booking Agent</h1>
      <div class="sub">Search options, pick one flight, then confirm booking.</div>

      <div class="grid">
        <div>
          <label for="source">Source (3-letter code)</label>
          <input id="source" value="NYC" maxlength="3" />
        </div>
        <div>
          <label for="destination">Destination (3-letter code)</label>
          <input id="destination" value="SFO" maxlength="3" />
        </div>
        <div>
          <label for="date">Date (YYYY-MM-DD)</label>
          <input id="date" type="date" value="2026-02-26" />
        </div>
        <div>
          <label for="name">Passenger Name</label>
          <input id="name" value="Passenger One" />
        </div>
      </div>

      <div class="actions">
        <button id="searchBtn">1) Search Flights</button>
        <button id="bookBtn" class="alt" style="display:none;">2) Confirm Booking</button>
        <button id="agentBtn" class="alt">Run Agent Flow (/chat)</button>
      </div>

      <div id="flights" class="flights"></div>

      <div id="summary" class="summary">
        <h3>Booking Confirmed</h3>
        <div id="sumFlight" class="summary-line"></div>
        <div id="sumHold" class="summary-line"></div>
        <div id="sumBooking" class="summary-line"></div>
      </div>

      <div class="hint">API docs: <a href="/docs" target="_blank">/docs</a>. Raw response is shown below.</div>
      <pre id="result">Ready.</pre>
    </div>
  </div>

<script>
  const resultEl = document.getElementById('result');
  const flightsEl = document.getElementById('flights');
  const summaryEl = document.getElementById('summary');
  const sumFlight = document.getElementById('sumFlight');
  const sumHold = document.getElementById('sumHold');
  const sumBooking = document.getElementById('sumBooking');
  const searchBtn = document.getElementById('searchBtn');
  const bookBtn = document.getElementById('bookBtn');
  const agentBtn = document.getElementById('agentBtn');

  let lastSearchId = null;
  let selectedFlightId = null;

  function renderFlights(data) {
    const flights = data.flights || [];
    summaryEl.style.display = 'none';

    if (!flights.length) {
      flightsEl.style.display = 'block';
      flightsEl.innerHTML = '<div class="flight-head">Available Flights</div><div class="flight-item"><b>No flights found</b></div>';
      bookBtn.style.display = 'none';
      return;
    }

    const rows = flights.map((f, idx) => `
      <label class="flight-item">
        <input type="radio" name="flight" value="${f.flight_id}" ${idx === 0 ? 'checked' : ''} />
        <div>
          <div><b>${f.flight_id}</b> | ${f.airline} | ${f.source} -> ${f.destination}</div>
          <div class="mono">${f.date} | ${f.departure_time}-${f.arrival_time} | $${f.price_usd} | seats: ${f.seats_available}</div>
        </div>
      </label>
    `).join('');

    flightsEl.style.display = 'block';
    flightsEl.innerHTML = `<div class="flight-head">Available Flights</div>${rows}`;
    selectedFlightId = flights[0].flight_id;

    document.querySelectorAll('input[name="flight"]').forEach((r) => {
      r.addEventListener('change', (e) => { selectedFlightId = e.target.value; });
    });

    bookBtn.style.display = 'inline-block';
  }

  searchBtn.addEventListener('click', async () => {
    searchBtn.disabled = true;
    resultEl.textContent = 'Searching flights...';

    const payload = {
      source: document.getElementById('source').value.trim().toUpperCase(),
      destination: document.getElementById('destination').value.trim().toUpperCase(),
      date: document.getElementById('date').value,
      passenger_name: document.getElementById('name').value.trim(),
    };

    try {
      const resp = await fetch('/search/options', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(JSON.stringify(data));

      lastSearchId = data.search_id;
      renderFlights(data);
      resultEl.textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      flightsEl.style.display = 'none';
      bookBtn.style.display = 'none';
      summaryEl.style.display = 'none';
      resultEl.textContent = 'Search failed: ' + err;
    } finally {
      searchBtn.disabled = false;
    }
  });

  bookBtn.addEventListener('click', async () => {
    if (!lastSearchId || !selectedFlightId) {
      resultEl.textContent = 'Search and select a flight first.';
      return;
    }

    bookBtn.disabled = true;
    resultEl.textContent = 'Confirming booking...';

    try {
      const resp = await fetch('/book/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ search_id: lastSearchId, flight_id: selectedFlightId })
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(JSON.stringify(data));

      sumFlight.textContent = `Flight: ${data.selected_flight.flight_id} (${data.selected_flight.source} -> ${data.selected_flight.destination})`;
      sumHold.textContent = `Seat Hold: ${data.hold.hold_id} (${data.hold.status})`;
      sumBooking.textContent = `Booking ID: ${data.booking.booking_id}`;
      summaryEl.style.display = 'block';

      resultEl.textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      summaryEl.style.display = 'none';
      resultEl.textContent = 'Booking failed: ' + err;
    } finally {
      bookBtn.disabled = false;
    }
  });

  agentBtn.addEventListener('click', async () => {
    agentBtn.disabled = true;
    resultEl.textContent = 'Running /chat agent flow...';

    const source = document.getElementById('source').value.trim().toUpperCase();
    const destination = document.getElementById('destination').value.trim().toUpperCase();
    const date = document.getElementById('date').value.trim();
    const passenger = document.getElementById('name').value.trim() || 'Passenger';
    const sessionId = 'ui-' + Date.now();

    const body = {
      message: `book me a flight from ${source} to ${destination} on ${date} morning`,
      session_id: sessionId,
      user_id: 'ui-user-1',
      user_name: passenger
    };

    try {
      const resp = await fetch('/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      });
      const data = await resp.json();
      resultEl.textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      resultEl.textContent = 'Agent flow failed: ' + err;
    } finally {
      agentBtn.disabled = false;
    }
  });
</script>
</body>
</html>
"""


@app.post("/search/options")
async def search_options(req: SearchRequest) -> dict:
    source = req.source.upper()
    destination = req.destination.upper()
    date_text = req.date.isoformat()

    search_result = await search_flights_tool(source, destination, date_text)
    search_id = str(uuid.uuid4())
    search_cache[search_id] = {
        "flights": search_result.get("flights", []),
        "passenger_name": req.passenger_name,
    }

    return {
        "search_id": search_id,
        "provider": search_result.get("provider"),
        "currency": search_result.get("currency"),
        "flights": search_result.get("flights", []),
    }


@app.post("/book/confirm")
async def book_confirm(req: BookRequest) -> dict:
    cached = search_cache.get(req.search_id)
    if not cached:
        raise HTTPException(status_code=404, detail="search_id not found or expired")

    flights = cached.get("flights", [])
    selected = next((f for f in flights if f.get("flight_id") == req.flight_id), None)
    if not selected:
        raise HTTPException(status_code=400, detail="flight_id not found in search results")

    hold = await hold_seat_tool(selected, req.search_id[:8])
    confirm = await confirm_booking_tool(hold, cached.get("passenger_name", "Passenger"))

    return {
        "status": "success",
        "selected_flight": selected,
        "hold": hold,
        "booking": confirm,
    }


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    return await orchestrator.run(req)
