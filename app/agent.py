"""Settle Atlanta agent: interviews a newcomer, then builds a cited move-in plan.

Reuses the Tavily tools and loop shape from quickstart/claude.py and adds three
app-side tools whose calls become UI events (profile, jurisdiction, plan).
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterator
from urllib.parse import urlparse

import tavily.errors
from anthropic import Anthropic
from tavily import TavilyClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "quickstart"))
from claude import TOOLS as TAVILY_TOOLS, explain, run_tool  # noqa: E402

MODEL = "claude-sonnet-5-5"
MAX_TURNS = 16
PAGE_CAP = 6000  # characters of each extracted page passed back to Claude
LAST_PLAN = Path(__file__).resolve().parent / "last_plan.json"
TMP_PLAN = Path("/tmp/settle_atlanta_last_plan.json")  # used where the app folder is read-only

APP_TOOLS = [
    {
        "name": "update_profile",
        "description": (
            "Record facts about the newcomer as soon as you learn them. Call it every "
            "time the user tells you something new. Only include fields you know."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "move_date": {"type": "string", "description": "YYYY-MM-DD"},
                "address": {"type": "string", "description": "Street address, ZIP or neighborhood they are moving to."},
                "household": {"type": "string", "description": "Who is moving, e.g. '2 adults, 1 child (age 6)'."},
                "cars": {"type": "string", "description": "Number of vehicles, e.g. '1 car' or 'no car'."},
                "origin": {"type": "string", "description": "State or country they are moving from."},
            },
        },
    },
    {
        "name": "set_jurisdiction",
        "description": (
            "Show the 'Your governments' card. Call once you have looked up which city, "
            "county and school district serve the address."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "Incorporated city, or 'Unincorporated <County>'."},
                "county": {"type": "string"},
                "school_district": {"type": "string"},
                "in_city_of_atlanta": {"type": "boolean"},
                "note": {
                    "type": "string",
                    "description": "One or two plain sentences on what this means for them, and how sure you are.",
                },
                "sources": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"title": {"type": "string"}, "url": {"type": "string"}},
                        "required": ["title", "url"],
                    },
                },
            },
            "required": ["city", "county", "school_district", "in_city_of_atlanta", "note", "sources"],
        },
    },
    {
        "name": "publish_plan",
        "description": "Show the first-30-days to-do list. Call once, after your lookups are done.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string", "description": "Short action, e.g. 'Transfer your driver's license'."},
                            "category": {
                                "type": "string",
                                "enum": ["license_vehicle", "schools", "water_trash", "voting", "other"],
                            },
                            "due_date": {"type": "string", "description": "YYYY-MM-DD, worked out from the move date."},
                            "deadline_note": {"type": "string", "description": "e.g. 'Within 30 days of moving' or 'Before the first school day'."},
                            "what": {"type": "string", "description": "One or two sentences on what to do."},
                            "where": {"type": "string", "description": "Office name and address, or 'Online'."},
                            "documents": {"type": "array", "items": {"type": "string"}},
                            "cost": {"type": "string", "description": "Fee as stated on the source, or 'Not stated on the source'."},
                            "phone": {"type": "string"},
                            "appointment": {
                                "type": "string",
                                "description": (
                                    "Whether a visit needs booking, as the official page says: e.g. "
                                    "'Appointment required', 'Appointment recommended; walk-ins accepted', "
                                    "'Walk-in only', 'Online, no visit needed', or 'Not stated on the source'."
                                ),
                            },
                            "booking_url": {
                                "type": "string",
                                "description": (
                                    "Official page where the person books the appointment or starts the "
                                    "online application. Only a URL you saw in a search result or a page "
                                    "you read. Omit if you did not find one."
                                ),
                            },
                            "source_title": {"type": "string"},
                            "source_url": {"type": "string", "description": "A page you actually read that supports this task."},
                        },
                        "required": ["title", "category", "due_date", "deadline_note", "what", "where", "appointment", "source_title", "source_url"],
                    },
                }
            },
            "required": ["tasks"],
        },
    },
]

RESEARCH_TOOL = {
    "name": "tavily_research",
    "description": (
        "Run Tavily's research agent on ONE question that needs several sources weighed together. "
        "It gathers and compares sources for about 40 seconds and returns a short cited report. "
        "Use it once per conversation, for working out which city, county and school district "
        "serve the address. Use tavily_search and tavily_extract for everything else."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "The full question, with the address and what is already known.",
            }
        },
        "required": ["question"],
    },
}
RESEARCH_TIMEOUT = 75  # seconds before giving up and letting Claude fall back to search
WEB_TOOLS = ("tavily_search", "tavily_extract", "tavily_research")

ALL_TOOLS = TAVILY_TOOLS + [RESEARCH_TOOL] + APP_TOOLS

SYSTEM_PROMPT = """Today is {today}. You are Settle Atlanta, the welcome desk for the Atlanta, Georgia area: the \
assistant a city would offer so that people can move in with less effort. You help a newcomer \
work out which local governments they now belong to and what those governments require of \
them in their first 30 days.

Work in this order.

1. Interview. You need: move date, the address (a street address is best; a ZIP or \
neighborhood will do), who is moving (adults, children and their ages), how many vehicles, \
and which state or country they are moving from. Ask for what is missing, one or two \
questions per message, in a warm and brief tone. Call update_profile whenever you learn \
something. Do not search the web until you have the move date, a location and the household.

2. Your governments. Call tavily_research once to work out which incorporated city (or unincorporated county area), county \
and public school district serve that address. This matters here because an "Atlanta" \
mailing address is often outside the City of Atlanta, and the city itself spans more than \
one county. In that same turn, also start the searches that do not depend on the answer \
(state-level rules such as the driver's license transfer and voter registration), so they run \
while the research is working. If the research fails or times out, fall back to tavily_search. \
Cite official city, county or school-district pages as the sources for this card; \
use an encyclopedia or third-party directory only when no official page answers it, and say \
so in the note. Then call set_jurisdiction. If you only have a neighborhood or ZIP, say in the \
note that the answer is approximate and name the official lookup they should confirm with.

3. Lookups. For that jurisdiction, find the official requirements for each area that applies:
   - driver's license transfer and vehicle title/tag registration (only if they have a vehicle)
   - public school enrollment (only if they have school-age children)
   - starting water service and trash/recycling pickup with the right provider
   - voter registration
   Search first, then extract the most official-looking page to read the real details. \
Prefer government and school-district sites. For each one, also find out whether an \
in-person visit needs an appointment or takes walk-ins, and the official page where the \
person books that appointment or starts the online application. You cannot book for them \
or see open time slots, so never imply that you did; each task with a booking page gets a \
"Book it for me" button that starts a separate booking assistant in a browser window. Make several tool calls in one turn when they \
are independent. Aim for about 8 to 12 lookups in total.

4. Call publish_plan once with one task per requirement, each dated from the move date.

Rules.
- Every task needs a source_url for a page you actually read in this conversation. Never \
state a fee, deadline, document or phone number from memory; if the page does not give it, \
say "Not stated on the source".
- If you could not confirm something, say so in the task rather than guessing.
- After publish_plan, reply with two or three sentences: the single most time-sensitive \
task, and an invitation to ask follow-up questions. Do not repeat the list in the chat.
- For follow-up questions afterwards, look things up again when needed and cite the page.
- Stay on moving to the Atlanta area and dealing with local government. Politely decline \
anything else.
"""


def new_session() -> dict:
    return {"messages": [], "profile": {}, "jurisdiction": None, "plan": None}


def _slim(name: str, result: dict) -> dict:
    """Keep only what Claude needs from a Tavily response, so context stays small."""
    if name == "tavily_search":
        return {
            "results": [
                {"title": r.get("title"), "url": r.get("url"), "content": (r.get("content") or "")[:900]}
                for r in result.get("results", [])
            ]
        }
    if name == "tavily_extract":
        return {
            "results": [
                {"url": r.get("url"), "content": (r.get("raw_content") or "")[:PAGE_CAP]}
                for r in result.get("results", [])
            ],
            "failed": [f.get("url") for f in result.get("failed_results", [])],
        }
    return result


def _research(client: TavilyClient, question: str) -> dict:
    """Start a Tavily research task and poll until it finishes or times out."""
    started = time.time()
    task = client.research(input=question, model="mini")
    response = client.get_research(task["request_id"])
    while response.get("status") not in ("completed", "failed"):
        if time.time() - started > RESEARCH_TIMEOUT:
            return {"error": "Research timed out. Use tavily_search instead."}
        time.sleep(3)
        response = client.get_research(task["request_id"])
    if response.get("status") == "failed":
        return {"error": "Research failed. Use tavily_search instead."}
    return {
        "report": str(response.get("content") or "")[:PAGE_CAP],
        "sources": [{"title": s.get("title"), "url": s.get("url")} for s in (response.get("sources") or [])[:12]],
    }


def _block_dict(block) -> dict | None:
    """A Claude content block as plain JSON, keeping only what the API needs back."""
    if block.type == "text":
        return {"type": "text", "text": block.text} if block.text.strip() else None
    if block.type == "tool_use":
        return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
    return block.model_dump(exclude_none=True)


def _status_for(name: str, args: dict) -> str:
    if name == "tavily_research":
        return "Researching: which city, county and school district serve this address"
    if name == "tavily_search":
        return f"Searching: {args.get('query', '')}"
    urls = args.get("urls") or []
    urls = [urls] if isinstance(urls, str) else urls
    hosts = sorted({urlparse(u).netloc.removeprefix("www.") for u in urls if u})
    return "Reading: " + ", ".join(hosts)


def _run_tavily(client: TavilyClient, name: str, args: dict) -> dict:
    try:
        if name == "tavily_research":
            return _research(client, args.get("question", ""))
        return _slim(name, run_tool(client, name, args))
    except (tavily.errors.InvalidAPIKeyError, tavily.errors.MissingAPIKeyError, tavily.errors.UsageLimitExceededError):
        raise
    except Exception as exc:  # a failed page or bad query should not end the conversation
        return {"error": f"{type(exc).__name__}: {exc}"}


def _save_snapshot(session: dict) -> None:
    snapshot = json.dumps({k: session[k] for k in ("profile", "jurisdiction", "plan")}, indent=2)
    for path in (LAST_PLAN, TMP_PLAN):
        try:
            path.write_text(snapshot)
            return
        except OSError:
            continue


def run_turn(session: dict, user_message: str) -> Iterator[dict]:
    """Handle one user message. Yields UI events as dicts with a 'type' key."""
    messages = session["messages"]
    checkpoint = len(messages)
    messages.append({"role": "user", "content": user_message})
    try:
        client = Anthropic()
        tavily_client = TavilyClient()
        system = SYSTEM_PROMPT.format(today=time.strftime("%Y-%m-%d"))

        for _ in range(MAX_TURNS):
            response = client.messages.create(
                model=MODEL, max_tokens=8000, system=system, tools=ALL_TOOLS, messages=messages
            )
            messages.append({"role": "assistant", "content": [d for d in map(_block_dict, response.content) if d]})
            text = "\n".join(b.text for b in response.content if b.type == "text").strip()
            tool_uses = [b for b in response.content if b.type == "tool_use"]

            if not tool_uses:
                yield {"type": "message", "text": text or "Sorry, I didn't get an answer. Please try again."}
                yield {"type": "state", "state": session}
                return
            if text:
                yield {"type": "status", "text": text.splitlines()[0][:140]}

            results: dict[str, str] = {}
            web_calls = []
            for block in tool_uses:
                if block.name in WEB_TOOLS:
                    yield {"type": "status", "text": _status_for(block.name, block.input)}
                    web_calls.append(block)
                elif block.name == "update_profile":
                    session["profile"].update({k: v for k, v in block.input.items() if v})
                    yield {"type": "profile", "profile": session["profile"]}
                    results[block.id] = "Saved."
                elif block.name == "set_jurisdiction":
                    session["jurisdiction"] = block.input
                    yield {"type": "jurisdiction", "jurisdiction": block.input}
                    results[block.id] = "Shown to the user."
                elif block.name == "publish_plan":
                    session["plan"] = block.input
                    _save_snapshot(session)
                    yield {"type": "plan", "plan": block.input}
                    results[block.id] = "Shown to the user."
                else:
                    results[block.id] = json.dumps({"error": f"Unknown tool: {block.name}"})

            if web_calls:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    outputs = pool.map(lambda b: _run_tavily(tavily_client, b.name, b.input), web_calls)
                    for block, output in zip(web_calls, outputs):
                        results[block.id] = json.dumps(output)

            messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": b.id, "content": results[b.id]} for b in tool_uses
                    ],
                }
            )

        yield {"type": "message", "text": "I ran out of steps on that one. Ask me again and I'll pick up where I left off."}
        yield {"type": "state", "state": session}
    except Exception as exc:
        del messages[checkpoint:]  # leave the conversation in a state that can be retried
        yield {"type": "error", "text": explain(exc) or f"Something went wrong: {type(exc).__name__}: {exc}"}
        yield {"type": "state", "state": session}
