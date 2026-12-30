# Riya: a real-time, multilingual voice agent for Maruti Suzuki customer support

Open the web app, tap the mic, and talk. Riya books **test drives** and **service appointments**, walks you
through **troubleshooting**, and answers questions from a **FAQ knowledge base**, in English, Hindi, Hinglish, Tamil,
Telugu, Kannada, Marathi, Bengali and more. She switches language mid-call when you do.

> Prototype built on sample data for an interview assignment. Not an official Maruti Suzuki service.

- **Live demo:** https://maruti-sarvam.vercel.app
- **Preview the in-call UI without a mic:** https://maruti-sarvam.vercel.app/?preview
- **Architecture brief (2 pages):** [PDF](docs/architecture/Riya_Architecture_Brief.pdf) ·
  [read on GitHub](docs/architecture/architecture.md)
- **Board deck, Task 1 (AI transformation at Maruti):** [deck (PDF)](task1_deck/20263012_Maruti_AI_transformation_board_deck_vS2.pdf) ·
  [deck (PowerPoint)](task1_deck/20263012_Maruti_AI_transformation_board_deck_vS2.pptx) ·
  [ROI model](task1_deck/Maruti_Sarvam_ROI_model_v3.xlsx)

## Architecture

![Riya architecture: browser, LiveKit Cloud, the agent worker with Sarvam Saaras, Sarvam-105B and Bulbul v3, tools, knowledge, Neon Postgres and post-call Sarvam Prism scoring](docs/architecture/architecture-diagram.png)

The [architecture brief](docs/architecture/architecture.md) walks through every box, which model does what, and how
Riya is kept reliable.

**One turn of conversation**

1. The browser streams mic audio over WebRTC to a LiveKit room. The agent worker is dispatched into the room
   automatically (the token carries an agent dispatch), greets the caller and picks up their language from speech.
2. **Silero VAD** detects speech and the **LiveKit turn detector** decides when the caller has finished their thought,
   so the agent does not cut people off mid-sentence. Callers can interrupt the agent at any time (barge-in).
3. **Sarvam Saaras** (streaming, `language=auto`, `codemix` mode) transcribes Indian-language and code-mixed
   speech, e.g. "मेरी Swift की service book करनी है".
4. **Sarvam-105B** reasons over the conversation and calls tools: find outlets, check slots, book, look up the
   FAQ, get troubleshooting guides. Tool inputs are validated in Python (phone numbers, dates, registration numbers,
   slot capacity, Arena vs Nexa), and errors go back to the LLM so it can re-ask naturally.
5. Before each reply is spoken, the agent detects the **script** of the text (Devanagari, Tamil, Latin, ...) and
   switches **Sarvam Bulbul**'s language to match, so replies always sound native even when the caller switches
   language.
6. Structured events (booking confirmations, troubleshooting steps, FAQ answers, car info, outlets) are pushed to
   the browser over the LiveKit data channel and rendered as live cards beside the transcript.

## Which model does what, and why

| Stage | Model / tool | Why this choice |
|---|---|---|
| Speech-to-text | **Sarvam Saaras** (`saaras:v3-realtime`, streaming) | Built for Indian languages and code-mixing; auto language detection; streaming partials keep latency low. `saaras:v4` adds keyterm biasing for car names (set `SARVAM_STT_MODEL`). |
| Reasoning and tool calling | **Sarvam-105B** (`sarvam-105b`) | Sarvam's flagship, natively multilingual LLM with OpenAI-style tool calling. Reasoning is turned off for voice to cut time-to-first-token. Swappable to any OpenAI-compatible model with `LLM_PROVIDER=openai`. |
| Text-to-speech | **Sarvam Bulbul v3** (streaming WebSocket) | Natural Indian voices in 11 languages; the same speaker (`ritu`) across languages keeps one consistent "Riya" persona. Pace and expressiveness follow the caller's mood on every reply (`maruti/emotion.py`); `SARVAM_TTS_PACE` and `SARVAM_TTS_TEMPERATURE` set the neutral voice. |
| Voice activity detection | **Silero VAD** | Small, fast, runs on the worker CPU. |
| End-of-turn detection | **LiveKit turn detector** | An end-of-turn model that tells a pause from a finished thought, so long phone numbers and addresses aren't cut off. |
| Lead scoring (after the call) | **Sarvam Prism** (`sarvam-prism`) | Scores each sales call's buying probability and timeline from the masked transcript, giving sales a hot/warm callback shortlist. Runs after the call, so it never adds latency. |
| Noise cancellation | **LiveKit BVC** (on LiveKit Cloud) | Cleaner audio from noisy places such as roads and showrooms. |
| Transport | **LiveKit** (WebRTC) | Low-latency audio, barge-in, data channel for UI events, managed agent dispatch. |
| Knowledge retrieval | **BM25** over a curated JSON KB | The KB is small (43 FAQs, 22 guides), so lexical search is instant, deterministic and testable. The LLM rewrites any-language questions into English queries. At production scale, swap in embeddings + a vector DB. |

## What the agent can do

| Scenario | How it works |
|---|---|
| **Find an outlet** | Any city, state, neighbourhood, landmark or PIN code in India → the nearest real **Arena/Nexa** showrooms or workshops, with distance, phone and hours. A state gets its main towns, an area name found in several cities gets a "which city?", and a place far from any outlet gets the distance to the nearest one. |
| **Test drive booking** | Model → location → the nearest **Arena/Nexa** showroom that sells it → live slot availability → name and mobile → read-back confirmation → booking ID (e.g. `TD-7F3A21`). Supports test drives at home. |
| **Service booking** | Model, registration number (validated, incl. BH series), service type (free services, periodic maintenance, AC, alignment, body shop...), workshop, slot (closed Sundays), pick-up and drop, issue notes. |
| **Troubleshooting** | 22 guides (won't start, AC, check-engine light, overheating, brakes, flat tyre, CNG smell...) with **severity levels**. Critical issues lead with safety and roadside assistance, then offer a service booking. |
| **FAQ** | 43 Q&As on warranty, service schedule, finance/EMI, insurance, CNG, hybrids, EV charging, True Value, documents... The agent answers only from the KB and offers a human when it doesn't know. |
| **Manage bookings** | Look up a booking, or reschedule or cancel it after verifying the mobile number. Customers choose SMS, WhatsApp or both for reminders. |
| **Human handoff** | Escalates when the caller is upset or complaining, in an emergency, when Riya couldn't solve it, or when they ask for a person a second time; a calm first ask gets what Riya can do instead. |

Bookings and registered callers are stored in Postgres when `DATABASE_URL` is set (a free Neon or Supabase project works),
or else in a local SQLite file, with masked phone numbers in anything sent to the browser. Set
`BOOKINGS_WEBHOOK_URL` to mirror each booking to a Google Sheet, Zapier or a CRM.

## Repository layout

```
agent/                    Python voice agent (LiveKit Agents)
  agent.py                entrypoint: STT/LLM/TTS pipeline, turn handling, session wiring
  maruti/assistant.py     Agent persona + tools exposed to the LLM, script-based TTS language switching
  maruti/desk.py          business logic behind tools (pure Python, unit-tested)
  maruti/knowledge.py     BM25 search, fuzzy model matching, reading a location into a map point, nearest outlets
  maruti/bookings.py      slot availability + store (Neon Postgres, or local SQLite): bookings, customers, calls, leads
  maruti/call_log.py      each call's reason and outcome, for analytics
  maruti/leads.py         post-call Sarvam Prism scoring into the sales callback shortlist
  maruti/emotion.py       caller mood -> wording and Bulbul voice pace
  maruti/language.py      caller language and reply script -> TTS language
  maruti/call_guard.py    silence and call-length limits
  maruti/validation.py    phone / date / registration normalisation (handles spoken digits, Devanagari numerals)
  maruti/prompts.py       system prompt + greetings in 7 languages
  maruti/data/            FAQ, troubleshooting guides, car catalog; dealers.json (every showroom and workshop) and
                          places.json.gz (PIN codes and localities), built by scripts/build_dealers.py
  tests/                  202 tests, incl. full conversations through AgentSession with a scripted LLM
web/                      Next.js 15 web app (deploys to Vercel)
  app/api/connection-details/route.ts   issues LiveKit tokens + agent dispatch, per-IP rate limit
  components/VoiceApp.tsx               landing, call view, visualizer, data-channel cards
```

## Outlet data

`agent/maruti/data/dealers.json` holds every outlet listed by Maruti Suzuki's own dealer locator on
22 December 2026: 3,859 showrooms (3,150 Arena, 709 Nexa) and 4,369 workshops (3,794 Arena, 575 Nexa Service) in
2,872 cities and towns, with addresses, phone numbers, coordinates and showroom hours. Spare-parts shops,
accessory counters, warehouses and True Value (pre-owned) outlets, which the locator also lists, are left out.

- `scripts/fetch_dealers.py` and `scripts/fetch_workshops.py` call the two public endpoints behind
  marutisuzuki.com's and nexaexperience.com's dealer locator (`dealer-only-cities` and `nearest-dealers`, with
  dealer types S for sales, 2S for workshops and 3S for both) around every city in the locator's own list. They
  send browser-like headers at a gentle rate, and on a 403 or 429 they wait and give up after a few tries rather
  than working around it.
- `scripts/check_pins.py` cross-checks the snapshot by querying the locator at every Bengaluru PIN code: it found
  55 outlets, all already in the snapshot.
- `scripts/build_dealers.py` turns the snapshots into the agent's files: spoken-style names ("Nexa Varun Motors,
  White Field Road"), cleaned addresses and phones, and `places.json.gz`, which places a caller from a PIN code
  (India Post's All India Pincode Directory, data.gov.in, GODL-India) or a neighbourhood (post-office names, outlet
  addresses, and GeoNames neighbourhoods and landmarks, CC BY 4.0). It also repairs the locator's own slips:
  an outlet filed under the wrong town or given another branch's coordinates (a Mahim showroom at the Thane
  showroom's spot) is placed by its PIN code and area, cross-checked with post offices and GeoNames. India Post's
  PIN code boundaries (All India Pincode Boundary, data.gov.in, GODL-India) place each PIN code and catch outlets
  5 to 20 km off, such as a Wakad workshop at Shivajinagar: one more than 2 km outside its own PIN code moves into
  it when its address names one of that PIN code's post offices or it sits on its city's map point. One whose
  exact spot stays unknown is marked approximate, ranked behind measured ones and never quoted with a distance.
  A handful that the post offices can't correct (too few offices with coordinates) are placed by hand in `PLACED`,
  such as the OMR showroom that carried the Kilpauk showroom's spot. Names are cleaned for speech (Sector 18,
  RG Baruah Road, GT Road for G.t.road). A few slips remain, such as a Tripunithura workshop listed at Edappally.
- **Actions → Refresh dealer data → Run workflow** re-runs all of it in GitHub Actions and commits the result
  (the endpoints answer from GitHub's runners).

## Run it locally

Prerequisites: Python 3.12, Node 22, and free accounts at [LiveKit Cloud](https://cloud.livekit.io) and
[Sarvam AI](https://dashboard.sarvam.ai).

```bash
# 1. Agent
cd agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env.local        # fill in LIVEKIT_* and SARVAM_API_KEY
python agent.py download-files    # one-time: VAD + turn detector weights
python agent.py dev               # or: python agent.py console  (talk in the terminal, no browser)

# 2. Web app (new terminal)
cd web
npm install
cp .env.example .env.local        # same LIVEKIT_* values
npm run dev                        # open http://localhost:3000
```

Tests: `cd agent && pip install pytest pytest-asyncio && python -m pytest -q`

## Deploy (so anyone can open the link)

**Agent → LiveKit Cloud from GitHub Actions** (no local installs)

1. In the GitHub repo, open **Settings → Secrets and variables → Actions** and add 4 repository secrets:
   `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` and `SARVAM_API_KEY`.
2. Open **Actions → Deploy agent to LiveKit Cloud → Run workflow**.

The first run creates the agent in the region closest to India and commits `agent/livekit.toml` with its ID. After
that, every push to `main` that changes `agent/` deploys a new version automatically.

Optional `DATABASE_URL` secret: without it, bookings, registered callers and call reasons live in a file inside
the agent's container and are wiped by every deploy. To keep them, create a free Postgres project on
[neon.com](https://neon.com), click **Connect**, turn on **Connection pooling**, copy the connection string and add
it as the `DATABASE_URL` repository secret. The next deploy passes it to the agent, which creates its tables
(bookings, customers, calls and leads) on its first call and turns on row level security for them, so only its own
connection can read them. A free Neon database sleeps after 5 idle minutes and wakes by itself on the next query.
A Supabase project's **Session pooler** string works the same way, though Indian internet providers have blocked
Supabase before. If the database can't be reached, calls carry on with the local file.

**Agent → LiveKit Cloud from your terminal**

```bash
# install the LiveKit CLI: https://docs.livekit.io/home/cli/
cd agent
lk cloud auth
lk agent create --secrets-file secrets.env   # secrets.env holds SARVAM_API_KEY=... and, optionally, DATABASE_URL=...
```

Alternative: any Docker host (Render "Background Worker", Railway, Fly.io). Build from `agent/` and set the same
environment variables. The worker makes only outbound connections, so it needs no public port.

**Web app → Vercel**

1. Push this repo to GitHub, then on [vercel.com](https://vercel.com) choose **Add New → Project** and import it.
2. Set **Root Directory** to `web`.
3. Add environment variables `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `AGENT_NAME=maruti-assistant`
   and `NEXT_PUBLIC_REPO_URL`.
4. Deploy and share the URL.

**Registered callers.** The customer register (name and mobile number) lives in the same database as the
bookings. Riya reads a phone call's caller ID from the SIP participant's `sip.phoneNumber` attribute, or a
`caller_phone` field in the dispatch metadata.

**Call reasons for analytics.** When a call ends, one row goes into the `calls` table in the same database: why
they called (`reason`, the most urgent first, and every reason raised in `reasons`), how it ended (`outcome`:
booked, rescheduled, cancelled, sales_callback, handed_over, answered or no_request), the caller's first request in
their words, booking IDs, the tools Riya used, language, mood, duration, number of caller turns and whether the
caller was new or returning. Mobile numbers are masked. Reasons are roadside_emergency, service_booking,
test_drive, sales_enquiry, car_problem, manage_booking, question, complaint_or_person, other and no_request.
They are worked out from what the caller said and which tools ran, so logging adds nothing to the call. For
example, in the database's SQL editor:

```sql
select reason, outcome, count(*) as calls, round(avg(duration_seconds)) as avg_seconds
from calls group by reason, outcome order by calls desc;
```

**Callback shortlist for sales (Sarvam Prism).** After a call about buying a car or a test drive where the caller
gave a mobile number, [Sarvam Prism](https://github.com/sarvamai/skills/blob/main/prism/SKILL.md) reads the call
(numbers masked) and returns the probability that they buy within 3 months, and when (this month, within 3 months,
later or not buying). It writes no text and answers in milliseconds, so scoring costs a fraction of a paisa and
nothing during the call. Each lead goes into the `leads` table with the caller's name and number, the models
they asked about, the outcome and a tier: hot (70% or more), warm (40 to 70%) or cold. Sales consultants open the
`callback_shortlist` view: hot and warm buyers, most likely first, with any that Prism couldn't score at the end.

```sql
select tier, buying_probability, timeline, name, phone, models, outcome, called_at from callback_shortlist;
```

**Call transcripts.** When a call ends, its transcript (what the caller and Riya said, and each tool call and
result) is uploaded to the LiveKit Cloud project, where it shows among the agent's sessions. Mobile numbers are
masked first (98XXXXXX33), whether written, prefixed with +91 or spoken digit by digit; audio and traces aren't
uploaded, since they would carry numbers unmasked. LiveKit Cloud keeps them only while the project's recording
setting allows it.

## Evaluation

`agent/evals/run_evals.py` plays 101 scripted callers against the real Sarvam-105B model and the real tools: the
four required scenarios, buying, 20 tough callers (price traps, several requests at once, emergencies, a late office, a caller who keeps saying no, an excited new owner) and 54 edge
cases (every kind of location, privacy and prompt-injection attempts, Marathi, Bengali, Kannada, Tanglish and
mid-call language switches). Each conversation is checked for the right tool calls and arguments, safety advice,
replying in the caller's language, no re-asking, never repeating a reply, and a voice-friendly style (at most 40
words and one question).
Each scenario also states what a 10/10 answer looks like, printed beside its transcript for review, and the run fails
if fewer than 90% of checks pass. It runs on every pull request (GitHub Actions, "Conversation evals"), and the full transcripts
appear in the run summary. `docs/conversation-design.md` lists every conversation branch and the eval that covers
it. Plain unit tests (`pytest`, 202 tests, some with a scripted LLM) cover the booking engine, slot rules and tools.

## Latency

The agent logs measured **end-of-speech to first audio** latency for every turn (LiveKit Cloud logs). The main
levers already in use: streaming everywhere (STT partials, LLM tokens, TTS over WebSocket), preemptive generation (the LLM starts on
the likely-final transcript), LLM reasoning off, and a fast STT profile. For a phone deployment the same agent can
take SIP calls through LiveKit telephony.

## Keeping costs under control

A public demo link attracts chit-chat and people testing the bot, so model usage is capped in layers:

| Layer | What it does |
|---|---|
| Instructions | Small talk gets a few warm words, then a question back to cars. Off-topic requests (jokes, cricket, homework, coding and so on) get one friendly line and are not answered. After 3 redirects in a row, Riya says goodbye and ends the call. |
| Reply cap | Each LLM reply is limited to `LLM_MAX_TOKENS` (default 400) and reasoning is off. |
| Call length | Calls end after `MAX_CALL_SECONDS` (default 600). Riya warns 1 minute before, then recaps and says goodbye. |
| Silence | After 12 seconds of silence Riya asks if the caller is still there. On the second silence she ends the call. |
| Web app | Access tokens expire after 15 minutes and are rate-limited per IP address. |

## Production roadmap

- Integrate the real DMS/CRM for slot inventory and bookings; send SMS/WhatsApp confirmations.
- Authenticate callers by OTP; look up their vehicles and service history.
- Replace BM25 with hybrid vector search over official manuals and policy documents.
- Outbound campaigns (service reminders, lead follow-up), plus SIP/IVR integration for the call centre.
- Call analytics dashboards on the Neon `calls` and `leads` tables; latency alerts.
