# Riya: architecture brief

A real-time, multilingual voice agent for Maruti Suzuki customer support, built on Sarvam AI.

- **Live app:** [maruti-sarvam.vercel.app](https://maruti-sarvam.vercel.app/)
- **Two-page PDF:** [Riya_Architecture_Brief.pdf](Riya_Architecture_Brief.pdf) (source: [architecture-brief.html](architecture-brief.html))

Callers tap the mic and talk in any of 11 languages, switching freely. Riya books test drives and services,
troubleshoots car problems, answers FAQs and finds the nearest real outlet, running on four Sarvam AI models.

| 4 | 11 | 14 | 8,228 | 101 | 202 |
|---|---|---|---|---|---|
| Sarvam AI models in the loop | languages, auto-detected | tools the LLM can call | real outlets in 2,872 cities | caller evals vs Sarvam-105B | unit tests in CI |

## 1. How Riya works

![Riya architecture](architecture-diagram.png)

The same flow as a diagram GitHub can render. Sarvam AI models are orange; the numbers match the steps below.

```mermaid
flowchart TB
    UI["Caller's browser<br/>Next.js on Vercel<br/>mic · transcript · live cards"]
    API["Token API on Vercel<br/>15-min token + agent dispatch"]
    Room(("LiveKit Cloud<br/>room per call<br/>WebRTC SFU"))
    subgraph Worker["Agent worker on LiveKit Cloud (Python, LiveKit Agents)"]
        VAD["Silero VAD + BVC<br/>LiveKit turn detector"]
        STT["Sarvam Saaras v3<br/>saaras:v3-realtime"]
        Hints["Per-turn hints<br/>language · length · tool · mood"]
        LLM["Sarvam-105B<br/>sarvam-105b · reasoning off"]
        Tools[["14 tools<br/>inputs checked in Python"]]
        Gate["Speech gate<br/>first sentence now"]
        Voice["Auto-switch<br/>script → language"]
        TTS["Sarvam Bulbul v3<br/>bulbul:v3 · ritu"]
    end
    KB[("Knowledge<br/>models · FAQs · guides · outlets")]
    DB[("Neon Postgres<br/>bookings · customers · calls · leads")]
    Prism["Sarvam Prism<br/>after the call:<br/>P(buys in 3 months)"]

    UI -- "1 token" --> API -- "dispatch" --> Room
    UI <-- "audio · transcript · UI cards" --> Room
    Room -- "2" --> VAD -- "3" --> STT --> LLM
    Hints -- "4" --> LLM
    LLM <-- "5" --> Tools
    Tools --> KB
    Tools --> DB
    LLM -- "6" --> Gate --> Voice --> TTS -- "7 voice" --> Room
    Tools -. "8 UI events" .-> Room
    Worker -. "9 call ends:<br/>reason + outcome" .-> DB
    Worker -. "9" .-> Prism -- "leads" --> DB

    classDef sarvam fill:#fff3e9,stroke:#e8620c,stroke-width:2px,color:#a8440a
    classDef data fill:#ebf0fb,stroke:#1f3c93,color:#1f3c93
    class STT,LLM,TTS,Prism sarvam
    class KB,DB data
```

## 2. Which model does what, and why

Model IDs as set in [`agent/agent.py`](../../agent/agent.py) and [`agent/maruti/leads.py`](../../agent/maruti/leads.py).

| Stage | Model / component | Why this choice |
|---|---|---|
| Speech to text (STT) | **Sarvam Saaras v3** `saaras:v3-realtime`; streamed, `language=auto`, `mode=codemix` | Built for Indian languages and code-mixed speech ("मेरी Swift की service book करनी है"); it detects the language itself, so callers never pick one. |
| Reasoning + tools | **Sarvam-105B** `sarvam-105b`; reasoning off, 400-token cap, temperature 0.3 | Sarvam's flagship multilingual LLM with OpenAI-style tool calling. Reasoning off cuts the time to first token, which matters most in voice. |
| Text to speech (TTS) | **Sarvam Bulbul v3** `bulbul:v3`; speaker `ritu`, 24 kHz, streamed | Natural Indian voices in 11 languages; one speaker keeps one "Riya" in all of them. Pace and expressiveness follow the caller's mood. |
| Lead scoring | **Sarvam Prism** `sarvam-prism`; after the call, numbers masked first | A calibrated probability of buying within 3 months, plus a timeline, with no text generated: cheap, and it never adds to call time. |
| Turn-taking | **Silero VAD** + **LiveKit turn detector** (`turn-detector-v1` on LiveKit Cloud, local `v1-mini` fallback; waits 0.4 to 3 s) + **LiveKit BVC** noise cancellation | VAD (voice activity detection) hears speech and allows barge-in; the detector tells a pause from a finished thought; BVC removes road noise. |
| Transport | **LiveKit Cloud** + LiveKit Agents; WebRTC SFU (selective forwarding unit) | Low-latency audio both ways, a data channel for live UI cards, managed agent dispatch and hosting. |
| Retrieval | **BM25**, written in code; distance in km for outlets | 43 FAQs and 22 guides is a small base: lexical search is instant, deterministic and testable. The LLM rewrites questions into English queries. |

## 3. One turn, step by step

Steps marked ⚡ are latency levers in the code.

1. **Connect.** The browser gets a token; LiveKit puts Riya in a fresh room and she greets the caller.
2. **Listen** ⚡. Noise removed; VAD and the turn detector judge when the caller is done. Barge-in stops Riya.
3. **Transcribe** ⚡. Saaras streams text as the caller speaks; the LLM starts on the likely-final words (preemptive generation).
4. **Hint.** Python adds a reminder (language and script, at most 30 words, which tool to call, mood, who is calling) to a copy of the caller's last message, so the stored history stays clean.
5. **Think and act** ⚡. Sarvam-105B streams; tools check inputs and read the knowledge base or database. Up to 5 tool steps a turn; lookups retry once, bookings never.
6. **Gate** ⚡. The first sentence is spoken as soon as it is complete; a figure written before a lookup waits for the result, and text written alongside a lookup is dropped.
7. **Speak** ⚡. The reply's script picks Bulbul's language (Devanagari → Hindi or Marathi, Tamil script → Tamil, ...); mood sets pace and expressiveness; audio streams back over WebSocket.
8. **Show.** Tools push cards (booking, outlets, car, guide, FAQ, handover) over the `maruti.ui` data channel; each turn logs end-to-end, LLM first-token and TTS first-byte latency.
9. **After the call.** Reason and outcome are logged, Prism scores buyers, and the transcript is uploaded to LiveKit Cloud with mobile numbers masked (audio and traces are not uploaded).

## 4. Capabilities and the tools behind them

| Capability | What it does | Tools |
|---|---|---|
| Test drive booking | Model → nearest showroom that sells it → live slots, at the showroom or at home → one read-back → ID like `TD-7F3A21`. | `get_car_info` `find_outlets` `check_availability` `book_test_drive` |
| Service booking | 9 service types; tells which free service is due from age or km; workshops closed Sundays; registration number checked (BH series too); pick-up and drop. | `find_outlets` `check_availability` `book_service` |
| Troubleshooting | 22 guides with a severity (7 critical). Critical ones open with a word-for-word safety line and roadside help, 1800 102 1800; 112 if someone is hurt. | `troubleshoot`, `search_faq` for warranty |
| FAQ answers | 43 answers: warranty, service schedule, EMI, insurance, CNG, EV charging, documents. Only these are used; otherwise a person is offered. | `search_faq` |
| Buying help | 18 models (10 Arena, 8 Nexa) matched on budget, fuel, seats and mileage; compares two; indicative ex-showroom prices only; sales callback. | `get_car_info` `request_sales_callback` |
| Outlet finder | 3,859 showrooms and 4,369 workshops from Maruti's own locator. Any city, state, area, landmark or PIN code; nearest first, in km. | `find_outlets` |
| Manage bookings | Look up, reschedule or cancel. Nothing is shared or changed unless the caller gives the mobile number used to book. | `get_booking` `reschedule_booking` `cancel_booking` |
| Caller identification | Reads caller ID (the SIP number on phone calls) and greets returning customers by name. New callers give name and number once, before a booking. | `identify_caller` |
| Human handover | A calm first ask hears what Riya can do. Upset callers, emergencies or a second ask get an advisor callback; the call log marks it handed over. | `transfer_to_human` `end_call` |

## 5. Reliability and guardrails

- **Python checks tool inputs.** Mobile numbers however they are said (spoken digits, "double five", Hindi number words, Devanagari digits, +91); dates not past and at most 30 days out; slot capacity and opening hours; Arena models only at Arena showrooms. Errors return to the LLM as instructions, so Riya re-asks naturally.
- **Facts come only from tools.** Per-turn hints force a lookup before any price, outlet or car-problem answer; a 14-day calendar in the prompt means the model never works out a weekday; outlet phone numbers and hours are sent only when asked for.
- **No spoken guesses.** The speech gate holds a figure written before a tool result, and drops text written alongside a lookup.
- **Safety first.** Smoke or fire gets the safety line before any tool; 112 if someone is hurt; after an emergency, roadside help and an urgent callback, never a booking slot.
- **Privacy.** Numbers are masked (`98XXXXXX33`) in browser cards, call logs, saved transcripts and Prism's input. Riya never asks for an OTP, Aadhaar or card, and declines prompt injection.
- **Sounds human.** Six moods read from the caller's words (anxious, frustrated, confused, disappointed, happy, neutral) change what Riya says and how Bulbul sounds. Replies mirror the caller's language and script; Marathi is told apart from Hindi.
- **Call discipline.** 12 s of silence → "are you still there?", twice → goodbye; 10-minute cap with a 1-minute warning; 3 off-topic redirects end the call; 400-token reply cap; 15-minute tokens and 20 calls an hour per IP.
- **Fails soft.** Lookups retry once, bookings never; if Postgres is down a local SQLite file takes over; if Prism is down the lead is kept unscored.

## 6. Data and analytics

Postgres on Neon when `DATABASE_URL` is set, otherwise a local SQLite file ([`agent/maruti/bookings.py`](../../agent/maruti/bookings.py)).

| Table | What it holds | Mobile number |
|---|---|---|
| `bookings` | test drives, services, sales callbacks, status | full (to verify changes) |
| `customers` | registered callers: name, since when | full (to match caller ID) |
| `calls` | one row a call: reason(s), outcome, tools used, language, mood, length, turns, new or returning | masked |
| `leads` | Prism buying probability, timeline, tier, models asked about | full (for the sales callback) |
| `callback_shortlist` (view) | hot (≥ 70%) and warm (40 to 70%) buyers, likeliest first, unscored last | from `leads` |

- 10 call reasons (`roadside_emergency`, `service_booking`, `test_drive`, `sales_enquiry`, `car_problem`, `manage_booking`, `question`, `complaint_or_person`, `other`, `no_request`) and 7 outcomes (`booked`, `rescheduled`, `cancelled`, `sales_callback`, `handed_over`, `answered`, `no_request`) are worked out from the caller's words and the tools used ([`call_log.py`](../../agent/maruti/call_log.py)), so logging costs no model call.
- Prism runs only for test-drive or sales calls where the caller gave a number ([`leads.py`](../../agent/maruti/leads.py)).
- Row level security is on for all four tables with no policies, so only the agent's own connection can read them; the view uses `security_invoker`.

## 7. Quality loop and delivery

```mermaid
flowchart LR
    PR["Pull request"] --> CI["CI: ruff + 202 pytest tests<br/>(real Postgres 16) · web lint + build"]
    PR --> Evals["Evals vs Sarvam-105B<br/>101 scripted callers, real tools<br/>pass ≥ 90% of checks + Prism check"]
    CI --> Main["merge to main"]
    Evals --> Main
    Main --> Agent["Agent → LiveKit Cloud<br/>lk agent deploy"]
    Main --> Web["Web → Vercel"]
    Agent --> Neon[("Neon: tables made on first call")]
    classDef sarvam fill:#fff3e9,stroke:#e8620c,stroke-width:2px,color:#a8440a
    class Evals sarvam
```

- **Evals** ([`agent/evals/run_evals.py`](../../agent/evals/run_evals.py)): 27 core flows, 20 tough callers and 54 edge cases (any location, privacy, prompt injection, Marathi, Bengali, Kannada, Tanglish, language switches). Each checks the right tools and arguments, safety advice, the caller's language, no re-asking or repeats, and at most 40 words with one question. Recent CI runs: 98–99% of checks pass (gate: 90%).
- **Deploy** ([`deploy-agent.yml`](../../.github/workflows/deploy-agent.yml)): the first run creates the agent in the LiveKit region nearest India and commits its ID to `agent/livekit.toml`; each later merge touching `agent/` ships a new version. The Docker image bakes in the VAD and turn-detector weights and the places database; Postgres opens lazily, so a sleeping Neon database never delays the greeting.
- **Outlet data** ([`refresh-dealers.yml`](../../.github/workflows/refresh-dealers.yml)): rebuilds the 8,228 outlets from Maruti Suzuki's public dealer locator, with India Post PIN codes and GeoNames places.

## Production next steps

- **Phone lines:** LiveKit SIP trunk to the call-centre numbers; caller ID is already read from SIP.
- **Real systems:** dealer DMS and CRM for slots and bookings; send the SMS and WhatsApp confirmations.
- **Retrieval at scale:** hybrid embeddings + vector DB over official manuals and policies.
- **Operations:** dashboards on calls and leads, latency alerts, OTP before booking changes.

---

To rebuild the PDF from the HTML source:

```bash
google-chrome --headless=new --no-sandbox --disable-gpu --no-pdf-header-footer \
  --print-to-pdf=docs/architecture/Riya_Architecture_Brief.pdf \
  "file://$PWD/docs/architecture/architecture-brief.html"
```
