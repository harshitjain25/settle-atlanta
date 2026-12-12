"""Settle Atlanta web server.

Run:
    uv run uvicorn app.server:app --reload --port 8000
"""

from __future__ import annotations

import json
import os
import queue
import re
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.agent import LAST_PLAN, TMP_PLAN, new_session, run_turn
try:
    from app.booker import PAUSE_EVENTS, Booking
except ImportError:  # hosted copy without Playwright: booking is switched off there
    PAUSE_EVENTS, Booking = set(), None

load_dotenv(find_dotenv())

STATIC = Path(__file__).resolve().parent / "static"
SESSIONS: dict[str, dict] = {}

app = FastAPI(title="Settle Atlanta")
app.mount("/static", StaticFiles(directory=STATIC), name="static")  # daisyUI and Tailwind, served locally so the demo works offline


class ChatRequest(BaseModel):
    session_id: str
    message: str
    # The conversation so far, as the browser last received it. Serverless hosts keep no
    # memory between requests, so the browser carries the state and sends it back each turn.
    state: dict | None = None


class CalendarRequest(BaseModel):
    tasks: list[dict]


class BookRequest(BaseModel):
    session_id: str
    task_index: int  # position in the plan's task list; -1 is the practice page


PRACTICE_TASK = {
    "title": "Practice appointment at the Practice Tag Office",
    "what": "A practice booking on a page served by this app. Nothing real is booked.",
    "where": "Practice Tag Office",
}


def _missing_keys() -> list[str]:
    load_dotenv(find_dotenv(), override=True)  # pick up keys pasted in after startup
    return [k for k in ("ANTHROPIC_API_KEY", "TAVILY_API_KEY") if not os.getenv(k)]


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


def _sse(events) -> StreamingResponse:
    """Stream event dicts to the page, after checking the API keys are there."""

    def lines():
        missing = _missing_keys()
        if missing:
            text = f"Setup needed: add {' and '.join(missing)} to the .env file, then send your message again."
            yield f"data: {json.dumps({'type': 'error', 'text': text})}\n\n"
            return
        for event in events():
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        lines(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/chat")
def chat(req: ChatRequest) -> StreamingResponse:
    def events():
        session = SESSIONS.get(req.session_id)
        if session is None:  # no memory of this conversation here: rebuild it from what the browser sent
            session = new_session()
            if req.state and isinstance(req.state.get("messages"), list):
                session.update({k: req.state.get(k, session[k]) for k in session})
            SESSIONS[req.session_id] = session
        for event in run_turn(session, req.message):
            if event["type"] == "state":  # send only what the browser needs to carry
                event = {"type": "state", "state": {k: session[k] for k in ("messages", "profile", "jurisdiction", "plan")}}
            yield event

    return _sse(events)


def _booking_events(booking: Booking):
    """Pass on the booking agent's events until it needs the user or is done."""
    while True:
        try:
            event = booking.events.get(timeout=180)
        except queue.Empty:
            event = {"type": "error", "text": "The booking stopped responding. The browser window is still open."}
        yield event
        if event["type"] in PAUSE_EVENTS:
            return


@app.post("/api/book")
def book(req: BookRequest, request: Request) -> StreamingResponse:
    def events():
        if Booking is None:
            yield {"type": "error", "text": "Booking for you only works in the copy running on your own computer."}
            return
        session = SESSIONS.setdefault(req.session_id, new_session())
        plan = session["plan"] or (json.loads(LAST_PLAN.read_text()).get("plan") if LAST_PLAN.exists() else None)
        tasks = (plan or {}).get("tasks", [])
        if req.task_index == -1:  # the practice page, safe to submit
            task = {**PRACTICE_TASK, "booking_url": f"{request.base_url}static/demo-booking.html"}
        else:
            task = tasks[req.task_index] if 0 <= req.task_index < len(tasks) else {}
        if not task.get("booking_url"):
            yield {"type": "error", "text": "That task has no booking page to open."}
            return
        if session.get("booking"):
            session["booking"].close()
        session["booking"] = Booking(task, session["profile"])
        yield from _booking_events(session["booking"])

    return _sse(events)


@app.post("/api/book/reply")
def book_reply(req: ChatRequest) -> StreamingResponse:
    def events():
        booking = (SESSIONS.get(req.session_id) or {}).get("booking")
        if booking is None or booking.finished:
            yield {"type": "error", "text": "That booking has ended. Click “Book it for me” to start again."}
            return
        booking.replies.put(req.message)
        yield from _booking_events(booking)

    return _sse(events)


@app.get("/api/last_plan")
def last_plan() -> JSONResponse:
    """The most recent finished plan, used by ?demo=1 when the network is down."""
    for path in (TMP_PLAN, LAST_PLAN):
        if path.exists():
            return JSONResponse(json.loads(path.read_text()))
    return JSONResponse({"error": "No saved plan yet."}, status_code=404)


def _ics_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def build_ics(tasks: list[dict]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Settle Atlanta//EN", "CALSCALE:GREGORIAN"]
    for i, task in enumerate(tasks):
        day = re.sub(r"\D", "", task.get("due_date", ""))[:8]
        if len(day) != 8:
            continue
        details = [task.get("what", ""), f"Where: {task.get('where', '')}"]
        if task.get("documents"):
            details.append("Bring: " + "; ".join(task["documents"]))
        if task.get("cost"):
            details.append(f"Cost: {task['cost']}")
        if task.get("phone"):
            details.append(f"Phone: {task['phone']}")
        if task.get("appointment"):
            details.append(f"Visit: {task['appointment']}")
        if task.get("booking_url"):
            details.append(f"Book or start online: {task['booking_url']}")
        details.append(f"Source: {task.get('source_url', '')}")
        lines += [
            "BEGIN:VEVENT",
            f"UID:settle-atlanta-{day}-{i}@settle-atlanta",
            f"DTSTAMP:{day}T000000Z",
            f"DTSTART;VALUE=DATE:{day}",
            f"SUMMARY:{_ics_text(task.get('title', 'Move-in task'))}",
            f"DESCRIPTION:{_ics_text(chr(10).join(d for d in details if d))}",
            f"URL:{task.get('source_url', '')}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


@app.post("/api/plan.ics")
def plan_ics_from_tasks(req: CalendarRequest) -> Response:
    """Build the calendar file from the tasks the browser is showing (works without server memory)."""
    return Response(
        build_ics(req.tasks),
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="settle-atlanta.ics"'},
    )


@app.get("/api/plan.ics")
def plan_ics(session_id: str = "") -> Response:
    plan = (SESSIONS.get(session_id) or {}).get("plan")
    if plan is None and LAST_PLAN.exists():
        plan = json.loads(LAST_PLAN.read_text()).get("plan")
    if not plan:
        return JSONResponse({"error": "No plan yet."}, status_code=404)
    return Response(
        build_ics(plan.get("tasks", [])),
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="settle-atlanta.ics"'},
    )
