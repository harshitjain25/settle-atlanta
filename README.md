# Settle Atlanta

**The move-in desk for new Atlanta residents.** Tell it about your move and it works out which city, county and school district are yours, then builds a dated, sourced to-do list for your first 30 days.

Built by Team Boomers (Amith Kumar Madhusoodhanan and Harshit Jain) at the Claude Community x Tavily Build Day, Atlanta. Track 1: City Hall Decoded.

- **Live app:** https://settle-atlanta.vercel.app
- **Demo video:** [demo/settle-atlanta-demo.mp4](demo/settle-atlanta-demo.mp4)

## The local problem

In metro Atlanta, an "Atlanta" mailing address often isn't in the City of Atlanta. A newcomer can't easily tell which city, county and school district they belong to, yet those three decide where they transfer a license, register a car, enroll a child, start water service and register to vote, and some of those have 30-day deadlines.

## What it does

1. **Interviews you.** Describe your move in plain words. It asks follow-up questions until it knows the move date, address, household and vehicles.
2. **Finds your governments.** City, county and school district, with a clear flag when the address is not in the City of Atlanta.
3. **Builds your first 30 days.** Each task has the office, documents to bring, cost, deadline, a link to the official booking page, and the source it came from. Tasks appear only when they apply.
4. **Exports to your calendar** and lets you tick tasks off.

## How Claude and Tavily power it

| | Role |
|---|---|
| **Claude** (`claude-sonnet-5-5`) | Runs the interview, decides what to look up, reads the pages, works out dates and order, writes the plan |
| **Tavily research** | Weighs several sources to work out the city, county and school district for an address |
| **Tavily search** | Finds the official pages for each task |
| **Tavily extract** | Returns the full page text, so fees, documents and deadlines come from the source |

Claude never answers a local fact from memory. Every task must cite a page read through Tavily in that conversation; if a page doesn't state something, the task says "Not stated on the source".

## Run it locally

You need [uv](https://docs.astral.sh/uv/), a Claude API key and a Tavily API key.

```bash
uv sync
cp .env.example .env    # paste ANTHROPIC_API_KEY and TAVILY_API_KEY
uv run uvicorn app.server:app --reload --port 8000
```

Open http://localhost:8000. See [TESTING.md](TESTING.md) for an end-to-end test script.

## Layout

| Path | What it is |
|---|---|
| `app/agent.py` | The prompt, the Tavily tools and the loop that turns Claude's work into page updates |
| `app/server.py` | FastAPI server: chat stream, calendar file, booking routes |
| `app/static/index.html` | The single page (daisyUI, styled after shadcn/ui, light and dark mode) |
| `app/booker.py` | Experimental booking agent that drives a local Chrome window; off in the hosted copy |
| `api/index.py`, `vercel.json`, `requirements.txt` | Vercel hosting |
| `quickstart/` | From the Tavily starter; the app reuses its Tavily tool definitions |

## Limits

- It links to booking pages. The hosted app does not book for you or see open time slots.
- With only a ZIP code or neighborhood, the governments answer is approximate and says so.
- A plan takes about 90 seconds because every fact is read from a live page.
- Facts come from the pages it read; confirm fees and deadlines with the office before relying on them.

## Credits

Started from the [Tavily hackathon starter](https://github.com/lakshyaag-tavily/tavily-hackathon-starter). [MIT](LICENSE).
