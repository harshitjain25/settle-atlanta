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

## Architecture

```mermaid
flowchart LR
    B["Browser<br/>app/static/index.html<br/>chat, governments card, timeline"]

    subgraph APP["Settle Atlanta server (FastAPI, on Vercel or localhost)"]
        direction TB
        S["app/server.py<br/>chat stream, calendar file"]
        A["app/agent.py<br/>agent loop"]
        S <--> A
    end

    C["Claude API<br/>claude-sonnet-5-5"]

    subgraph TAV["Tavily API"]
        direction TB
        TR["research<br/>which governments"]
        TS["search<br/>find official pages"]
        TE["extract<br/>read full pages"]
    end

    W[("Official city, county, state<br/>and school-district websites")]

    B <-->|"message and conversation in,<br/>live events out"| S
    A <-->|"messages and tool calls"| C
    A -->|"lookups"| TAV
    TAV --> W
```

How one request flows:

1. The page sends the user's message, plus the conversation so far, to `/api/chat`. The browser carries the conversation because the hosted server keeps no memory between requests.
2. `app/agent.py` runs a loop with Claude. Claude either replies to the user or asks for a tool.
3. Tavily tools do the web work. Research runs once, to work out the governments; search and extract run many times, several at once.
4. Three app tools turn Claude's findings into structured data: `update_profile`, `set_jurisdiction` and `publish_plan`.
5. The server streams each step to the page as it happens, so the user sees progress, then the governments card, then the timeline.

## Install and run locally

### What you need

| Requirement | Notes |
|---|---|
| [uv](https://docs.astral.sh/uv/) | Installs Python 3.11+ and the dependencies for you. On macOS: `brew install uv` |
| Claude API key | From the [Anthropic Console](https://console.anthropic.com/) |
| Tavily API key | From [app.tavily.com](https://app.tavily.com/) |
| Google Chrome | Optional. Only the experimental booking agent uses it |

### Steps

1. **Get the code.**

   ```bash
   git clone https://github.com/harshitjain25/welcome-desk-atl.git
   cd welcome-desk-atl
   ```

2. **Install the dependencies.** This creates a `.venv` folder inside the project.

   ```bash
   uv sync
   ```

3. **Add your keys.** Copy the example file, then open `.env` and paste a value after `ANTHROPIC_API_KEY=` and `TAVILY_API_KEY=`. Leave `NEBIUS_API_KEY` empty. `.env` is ignored by Git.

   ```bash
   cp .env.example .env
   ```

4. **Start the server.**

   ```bash
   uv run uvicorn app.server:app --reload --port 8000
   ```

5. **Open the app** at http://localhost:8000 and click one of the examples, or describe your own move.

### Check it works

- The landing page shows the headline and a message box.
- After you send a message with a move date, address and household, the plan area shows "Your governments" and then "Your first 30 days". A full plan takes about 90 seconds.
- [TESTING.md](TESTING.md) has a complete end-to-end test script.

### Troubleshooting

| What you see | Fix |
|---|---|
| "Setup needed: add ANTHROPIC_API_KEY…" in the chat | A key is missing from `.env`. Paste it in and send the message again; no restart is needed |
| "Claude rejected ANTHROPIC_API_KEY" or "Tavily rejected TAVILY_API_KEY" | The key is wrong or was copied with extra characters. Copy it again |
| "This Claude API account has no credits yet" | Add credits in the Anthropic Console, or use a key from an account that has them |
| `Address already in use` when starting | Something else is on port 8000. Use `--port 8001` and open http://localhost:8001 |
| `uv: command not found` | Install uv, then open a new terminal window |

### Deploy your own copy to Vercel

The repo includes `vercel.json`, `api/index.py` and a slim `requirements.txt`.

```bash
npx vercel deploy --prod
npx vercel env add ANTHROPIC_API_KEY production
npx vercel env add TAVILY_API_KEY production
npx vercel deploy --prod
```

Anyone with the link can then use the app on your API credits, so remove the keys when you no longer need it public.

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
