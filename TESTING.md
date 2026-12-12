# Settle Atlanta — end-to-end test workflow

About 15 minutes for two people. Tick each box; anything that fails, note the step number.

## 0. Start

```bash
uv run uvicorn app.server:app --reload --port 8000
```

Open http://localhost:8000

- [ ] Page loads with the Settle Atlanta logo in the header, a welcome message on the left, and the "An “Atlanta” address doesn't always mean the City of Atlanta" headline on the right.

## 1. The interview asks follow-up questions

Click the first **Try an example** button (or type: `We're moving to Atlanta on January 15 — me, my partner and our 6-year-old, with one car.`)

- [ ] Chips appear top-right: move date, household, vehicles.
- [ ] The reply **asks** for the address and where you're moving from. It does not start searching yet.

## 2. Family A — inside the City of Atlanta, DeKalb side

Type: `We'll be renting in Kirkwood, ZIP 30317. Moving from Ohio.`

- [ ] The status line under the chat changes as it works ("Searching: …", "Reading: …"). Takes about 90 seconds.
- [ ] **Your governments** shows City of Atlanta · DeKalb County · Atlanta Public Schools.
- [ ] The note says the answer is approximate (only a ZIP was given) and names an official lookup.
- [ ] **Your first 30 days** lists six tasks in date order: water, trash, school enrollment, driver's license, car title and tag, voter registration.
- [ ] License and car tag are due 30 days after the move date (February 14).
- [ ] Every task has a **Visit** line and a **Source** link.
- [ ] The final chat reply is short and names the most urgent task. It does not repeat the whole list.

## 3. Links

- [ ] Click every **Source** link: each opens a real official page about that task.
- [ ] Click every **Book or start online** button: each opens a booking or application page, not a dead link.
- [ ] Spot-check three facts against their source page (a fee, a document list, a phone number). Write down any mismatch.

## 4. Follow-up question

Type: `What documents does the school need, and can I use my lease as proof of address?`

- [ ] It answers specifically and cites a page.
- [ ] The plan on the right stays in place.

## 5. Calendar

Click **Add to calendar**.

- [ ] A file `settle-atlanta.ics` downloads.
- [ ] Opening it in Calendar shows six all-day events on the right dates, with the details and links in the notes.

## 6. Family B — an "Atlanta" address that isn't in Atlanta

Reload the page (this starts a new conversation). Type:

`Moving February 1 with my wife and our 8-year-old daughter, two cars, coming from Texas. Our new address is 6100 Roswell Rd NE, Atlanta, GA 30328.`

- [ ] No follow-up questions needed: it goes straight to lookups.
- [ ] **Your governments** shows Sandy Springs · Fulton County · Fulton County Schools, with "Not in the City of Atlanta."
- [ ] Tasks point to **Fulton** offices, not DeKalb's.

## 7. Tasks only appear when relevant

Reload. Type: `I'm moving alone on March 1 from Florida to Midtown Atlanta, ZIP 30308. No car, no kids.`

- [ ] No school task and no driver's license or car tag task.
- [ ] Water, trash and voter registration are still there.

## 8. It stays on topic

Type: `Write me a poem about the Falcons.`

- [ ] It politely declines and steers back to the move.

## 9. Failure handling

- [ ] **Offline fallback:** open http://localhost:8000/?demo=1 — the last finished plan appears instantly. Turn Wi-Fi off and reload to confirm it still shows.
- [ ] **Missing key:** in `.env`, temporarily blank out `ANTHROPIC_API_KEY`, send a message. A plain "Setup needed" message appears in the chat, not a crash. Put the key back.
- [ ] **Narrow screen:** shrink the window to phone width. Chat sits above the plan and nothing scrolls sideways.

## 10. Book it for me

Open http://localhost:8000/?demo=1 and click **Try a practice booking** (a practice page served by the app, so nothing real is booked).

- [ ] A Chrome window opens on the practice page, and the status line shows what the agent is doing.
- [ ] It asks in the chat for the details it lacks (day, time, name, email). It does not make any up.
- [ ] It shows a summary with **Confirm booking** and **Cancel** before submitting. **Cancel** closes the window with nothing submitted.
- [ ] Run it again and click **Confirm booking**: the page shows "Appointment confirmed" and the chat reports the time and confirmation number.
- [ ] On a real plan, click **Book it for me** on a task, go as far as the summary, then **Cancel**.

## Known limits (say these in the demo if asked)

- "Book it for me" drives a Chrome window on the computer running the server, and always asks before submitting. Sites that need a sign-in, a CAPTCHA or an ID number are handed to you in that window; some sites block automated browsers.
- With only a ZIP or neighborhood, the governments card is approximate and says so.
- A plan takes about a minute and a half because every fact is read from a live page.
- Conversations are kept in memory: restarting the server clears them.
