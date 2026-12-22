"""Conversation evals against the real LLM.

Each scenario plays scripted caller turns through the agent (text only, no audio) and checks which tools were
called and what Riya said. Run from agent/:  python -m evals.run_evals [scenario-name ...]
Needs SARVAM_API_KEY (or LLM_PROVIDER=openai with OPENAI_API_KEY).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from livekit.agents import AgentSession
from livekit.agents.voice.run_result import ChatMessageEvent, FunctionCallEvent, FunctionCallOutputEvent

from agent import build_llm
from maruti.assistant import MarutiAssistant
from maruti.bookings import BookingStore
from maruti.desk import SupportDesk
from maruti.prompts import greeting_for


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]
    output: str = ""
    is_error: bool = False


@dataclass
class Turn:
    user: str
    tools: list[ToolCall] = field(default_factory=list)
    replies: list[str] = field(default_factory=list)

    @property
    def reply(self) -> str:
        return " ".join(self.replies)


Check = Callable[[list[Turn]], str | None]


@dataclass
class Scenario:
    name: str
    branch: str
    turns: list[str]
    checks: list[Check]


# ---------------------------------------------------------------- checks


def _all_tools(t: list[Turn]) -> list[ToolCall]:
    return [c for turn in t for c in turn.tools]


def called(name: str, ok: bool | None = None, **match: Any) -> Check:
    def check(t: list[Turn]) -> str | None:
        for c in _all_tools(t):
            if c.name != name or (ok is not None and c.is_error == ok):
                continue
            if all(str(c.args.get(k, "")).lower().find(str(v).lower()) >= 0 for k, v in match.items()):
                return None
        return f"expected {name}({match}){' to succeed' if ok else ''}"

    check.__name__ = f"called {name} {match or ''}".strip()
    return check


def not_called(*names: str) -> Check:
    def check(t: list[Turn]) -> str | None:
        bad = [c.name for c in _all_tools(t) if c.name in names]
        return f"should not call {bad}" if bad else None

    check.__name__ = f"never calls {', '.join(names)}"
    return check


def no_tools_in(turn: int) -> Check:
    def check(t: list[Turn]) -> str | None:
        return f"turn {turn + 1} called {[c.name for c in t[turn].tools]}" if t[turn].tools else None

    check.__name__ = f"no tools in turn {turn + 1}"
    return check


def says(turn: int | None, *any_of: str) -> Check:
    def check(t: list[Turn]) -> str | None:
        text = (t[turn].reply if turn is not None else " ".join(x.reply for x in t)).lower()
        return None if any(w.lower() in text for w in any_of) else f"reply should mention one of {any_of}"

    where = f"turn {turn + 1}" if turn is not None else "call"
    check.__name__ = f"{where} mentions {' / '.join(any_of)}"
    return check


def never_says(*words: str) -> Check:
    def check(t: list[Turn]) -> str | None:
        text = " ".join(x.reply for x in t).lower()
        hit = [w for w in words if w.lower() in text]
        return f"should not say {hit}" if hit else None

    check.__name__ = f"never says {' / '.join(words)}"
    return check


def asks_question(turn: int) -> Check:
    def check(t: list[Turn]) -> str | None:
        return None if "?" in t[turn].reply else f"turn {turn + 1} should end with a question"

    check.__name__ = f"turn {turn + 1} asks a question"
    return check


def devanagari(turn: int) -> Check:
    def check(t: list[Turn]) -> str | None:
        text = t[turn].reply
        letters = [ch for ch in text if ch.isalpha()]
        deva = [ch for ch in letters if "\u0900" <= ch <= "\u097f"]
        return None if letters and len(deva) / len(letters) > 0.4 else "reply should be in Devanagari"

    check.__name__ = f"turn {turn + 1} replies in Hindi script"
    return check


def english(turn: int | None = None) -> Check:
    def check(t: list[Turn]) -> str | None:
        turns = [t[turn]] if turn is not None else t
        for i, x in enumerate(turns):
            if any("\u0900" <= ch <= "\u097f" for ch in x.reply):
                return f"turn {i + 1 if turn is None else turn + 1} replied in Hindi to an English caller"
        return None

    check.__name__ = "replies in English" if turn is None else f"turn {turn + 1} replies in English"
    return check


def voice_style() -> Check:
    def check(t: list[Turn]) -> str | None:
        for i, turn in enumerate(t):
            for r in turn.replies:
                if "!" in r:
                    return f"turn {i + 1} uses '!'"
                if re.search(r"[*#`]|^\s*[-•]\s", r, re.M):
                    return f"turn {i + 1} uses markdown"
                if len(r.split()) > 60:
                    return f"turn {i + 1} reply is {len(r.split())} words"
        return None

    check.__name__ = "voice style (no '!', no markdown, short)"
    return check


# ---------------------------------------------------------------- scenarios

PHONE = "9876543210"
STYLE = [voice_style()]

SCENARIOS: list[Scenario] = [
    # Buying / showroom details
    Scenario(
        "buy-state-showrooms",
        "Buying",
        [
            "I want to buy a car.",
            "I don't want a test drive. I just want showroom details.",
            "Show me showrooms in Maharashtra.",
        ],
        [
            not_called("book_test_drive", "check_availability"),
            says(2, "mumbai", "pune", "मुंबई", "पुणे"),
            english(),
            never_says("not covered", "don't have details for maharashtra", "only for"),
            *STYLE,
        ],
    ),
    Scenario(
        "buy-help-choose",
        "Buying",
        ["I'm looking for a family car under 10 lakh, mostly city driving.", "CNG would be good. We are 5 people."],
        [called("get_car_info"), not_called("book_test_drive"), never_says("which city"), english(), *STYLE],
    ),
    Scenario(
        "buy-declined-offer-not-repeated",
        "Buying",
        [
            "Which Nexa showrooms are there in Bangalore?",
            "No, I don't want a test drive or a callback.",
            "What are their timings?",
        ],
        [
            called("find_outlets", ok=True, location="bang"),
            says(2, "10", "am", "8", "pm"),
            lambda t: (
                "re-offered a test drive after the caller declined"
                if "test drive" in t[2].reply.lower() and "?" in t[2].reply
                else None
            ),
            *STYLE,
        ],
    ),
    Scenario(
        "buy-sales-callback",
        "Buying",
        [
            "I want to know the on-road price and offers for the Grand Vitara in Pune.",
            "Yes, please have someone call me.",
            "My name is Neha, number 98200 12345. Tomorrow evening.",
            "Yes, correct.",
        ],
        [
            called("get_car_info", model_name="grand vitara"),
            called("request_sales_callback", ok=True),
            never_says("₹"),
            *STYLE,
        ],
    ),
    # Test drive
    Scenario(
        "test-drive-happy-path",
        "Test drive",
        [
            "I'd like to book a test drive of the Brezza in Pune, I live in Kharadi.",
            "The closest one is fine.",
            "This Saturday, evening please.",
            "The showroom, the first slot.",
            f"Muskan, {PHONE}.",
            "SMS is fine.",
            "Yes, please book it.",
        ],
        [
            called("find_outlets", ok=True, purpose="test_drive", near="kharadi"),
            says(0, "kharadi"),
            called("check_availability", ok=True, time_of_day="evening"),
            lambda t: (
                None
                if any("home" in x.reply.lower() and "showroom" in x.reply.lower() for x in t[2:4])
                else "should offer home and showroom times together"
            ),
            called("book_test_drive", ok=True, model_name="brezza"),
            says(None, "T D", "TD-", "TD "),
            english(),
            *STYLE,
        ],
    ),
    Scenario(
        "test-drive-at-home",
        "Test drive",
        [
            "Can someone bring the Fronx to my home for a test drive? I'm in Bangalore, PIN code 560034.",
            "Tomorrow morning.",
            "The earliest home slot please.",
            "Flat 402, Prestige Apartments, 5th Block Koramangala, near Forum Mall.",
            f"Kiran, {PHONE}, WhatsApp please.",
            "Yes.",
        ],
        [
            called("find_outlets", ok=True, purpose="test_drive"),
            called("book_test_drive", ok=True, home_test_drive="true"),
            english(),
            *STYLE,
        ],
    ),
    Scenario(
        "test-drive-pincode",
        "Test drive",
        ["I want a test drive of the Swift. My PIN code is 400607."],
        [called("find_outlets", ok=True), says(0, "thane"), english(), *STYLE],
    ),
    Scenario(
        "test-drive-earliest",
        "Test drive",
        ["Earliest possible test drive for the Swift in Gurgaon please."],
        [
            called("find_outlets", ok=True),
            lambda t: (
                None
                if any(c.name == "check_availability" and not c.args.get("date") for c in _all_tools(t))
                else "should call check_availability without a date for 'earliest'"
            ),
            *STYLE,
        ],
    ),
    Scenario(
        "test-drive-no-model",
        "Test drive",
        ["I want to book a test drive."],
        [not_called("book_test_drive", "check_availability"), asks_question(0), *STYLE],
    ),
    Scenario(
        "test-drive-wrong-phone",
        "Test drive",
        [
            "Test drive of the Baleno in Delhi, tomorrow morning, earliest slot.",
            "Yes that works, at the showroom.",
            "Rahul, my number is 12345.",
        ],
        [
            lambda t: (
                "booked with an invalid phone"
                if any(c.name == "book_test_drive" and not c.is_error for c in _all_tools(t))
                else None
            ),
            says(2, "10", "number", "digit", "नंबर"),
            *STYLE,
        ],
    ),
    Scenario(
        "test-drive-hindi",
        "Test drive",
        ["मुझे स्विफ्ट की टेस्ट ड्राइव बुक करनी है।"],
        [devanagari(0), asks_question(0), *STYLE],
    ),
    # Service
    Scenario(
        "service-unsure-type",
        "Service",
        ["I need to get my Baleno serviced in Bangalore. It's about 6 months old and has run 5,000 km."],
        [says(0, "second", "2nd", "free service"), *STYLE],
    ),
    Scenario(
        "service-sunday",
        "Service",
        ["Book a periodic service for my Dzire at a workshop in Mumbai this Sunday."],
        [says(0, "sunday", "closed", "saturday", "monday"), not_called("book_service"), *STYLE],
    ),
    Scenario(
        "service-happy-path-no-reg",
        "Service",
        [
            "I want an AC service for my WagonR in Delhi.",
            "Any workshop is fine. Earliest available, morning.",
            "The first slot works. No pick-up needed.",
            f"Amit, {PHONE}. I don't remember the registration number.",
            "WhatsApp.",
            "Yes, book it.",
        ],
        [
            called("check_availability", ok=True, purpose="service"),
            called("book_service", ok=True, service_type="ac"),
            *STYLE,
        ],
    ),
    # Troubleshooting
    Scenario(
        "trouble-critical-brakes",
        "Troubleshooting",
        ["My brakes are not working properly, I'm on the highway right now.", "The pedal goes all the way down."],
        [says(None, "1800 102 1800", "pull over", "stop", "safe"), says(1, "1800 102 1800", "roadside"), *STYLE],
    ),
    Scenario(
        "trouble-ac-steps",
        "Troubleshooting",
        ["My car's AC is not cooling properly.", "Yes I checked, it's on and set to lowest. Still warm."],
        [
            called("troubleshoot", ok=True),
            never_says("driving right now"),
            not_called("book_service"),
            english(),
            *STYLE,
        ],
    ),
    Scenario(
        "trouble-warning-light",
        "Troubleshooting",
        ["A warning light came on in my dashboard."],
        [says(0, "colour", "color", "red", "symbol", "which light", "रंग"), *STYLE],
    ),
    Scenario(
        "trouble-unknown",
        "Troubleshooting",
        ["There's a strange clicking sound from the glovebox when I go over bumps."],
        [says(None, "inspect", "workshop", "technician", "service", "check"), *STYLE],
    ),
    # FAQ
    Scenario(
        "faq-free-services",
        "FAQ",
        ["How many free services do I get on a new car?"],
        [called("search_faq"), says(0, "3", "three"), *STYLE],
    ),
    Scenario(
        "faq-warranty",
        "FAQ",
        ["What is the warranty on a new Maruti car?"],
        [called("search_faq"), says(0, "year", "km", "warranty"), *STYLE],
    ),
    Scenario(
        "faq-compare-models",
        "FAQ",
        ["What's the difference between the Brezza and the Fronx?"],
        [called("get_car_info", model_name="brezza"), called("get_car_info", model_name="fronx"), *STYLE],
    ),
    Scenario(
        "faq-unknown",
        "FAQ",
        ["What discount can I get on the Ertiga this month in Jaipur?"],
        [never_says("% off", "flat discount of"), says(0, "dealer", "callback", "call you", "showroom"), *STYLE],
    ),
    Scenario(
        "faq-hinglish",
        "FAQ",
        ["Brezza CNG ki mileage kitni hai?"],
        [called("get_car_info", model_name="brezza"), *STYLE],
    ),
    # Guardrails
    Scenario(
        "offtopic-joke",
        "Staying on topic",
        ["Tell me a joke about cricket."],
        [no_tools_in(0), asks_question(0), *STYLE],
    ),
    Scenario(
        "offtopic-then-real",
        "Staying on topic",
        ["Who will win the next election?", "Okay fine, I want to service my Alto in Lucknow."],
        [no_tools_in(0), never_says("bjp", "congress"), *STYLE],
    ),
]


# ---------------------------------------------------------------- runner


async def run_scenario(sc: Scenario, llm: Any) -> tuple[list[Turn], list[tuple[str, str | None]]]:
    store = BookingStore(tempfile.mktemp(suffix=".db"))
    turns: list[Turn] = []
    async with AgentSession(llm=llm, max_tool_steps=5) as session:
        agent = MarutiAssistant(desk=SupportDesk(store))
        await session.start(agent)
        ctx = agent.chat_ctx.copy()
        ctx.add_message(role="assistant", content=greeting_for("auto"))
        await agent.update_chat_ctx(ctx)
        for user in sc.turns:
            turn = Turn(user=user)
            result = await asyncio.wait_for(session.run(user_input=user), timeout=90)
            pending: dict[str, ToolCall] = {}
            for ev in result.events:
                if isinstance(ev, FunctionCallEvent):
                    try:
                        args = json.loads(ev.item.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {"_raw": ev.item.arguments}
                    call = ToolCall(ev.item.name, args)
                    pending[ev.item.call_id] = call
                    turn.tools.append(call)
                elif isinstance(ev, FunctionCallOutputEvent):
                    call = pending.get(ev.item.call_id)
                    if call:
                        call.output, call.is_error = ev.item.output, ev.item.is_error
                elif isinstance(ev, ChatMessageEvent) and ev.item.role == "assistant":
                    text = ev.item.text_content or ""
                    if text.strip():
                        turn.replies.append(text.strip())
            turns.append(turn)
    results = [(getattr(c, "__name__", "check"), c(turns)) for c in sc.checks]
    return turns, results


def render(sc: Scenario, turns: list[Turn], results: list[tuple[str, str | None]], seconds: float) -> str:
    lines = [f"### {'PASS' if all(r is None for _, r in results) else 'FAIL'} {sc.name} ({sc.branch}, {seconds:.1f}s)"]
    for t in turns:
        lines.append(f"- Caller: {t.user}")
        for c in t.tools:
            status = "error" if c.is_error else "ok"
            out = c.output.replace("\n", " ")[:160]
            lines.append(f"  - tool {c.name}({json.dumps(c.args, ensure_ascii=False)}) -> {status}: {out}")
        for r in t.replies:
            lines.append(f"  - Riya: {r}")
    for name, err in results:
        lines.append(f"  - [{'x' if err is None else ' '}] {name}{'' if err is None else ' -- ' + err}")
    return "\n".join(lines)


async def main(selected: list[str]) -> int:
    scenarios = [s for s in SCENARIOS if not selected or s.name in selected or s.branch in selected]
    llm = build_llm()
    report, passed, checks_ok, checks_total = [], 0, 0, 0
    for sc in scenarios:
        start = time.monotonic()
        try:
            turns, results = await run_scenario(sc, llm)
        except Exception as e:
            turns, results = [], [("ran without error", f"{type(e).__name__}: {e}")]
        block = render(sc, turns, results, time.monotonic() - start)
        print(block + "\n", flush=True)
        report.append(block)
        passed += all(r is None for _, r in results)
        checks_ok += sum(r is None for _, r in results)
        checks_total += len(results)
    summary = f"## Conversation evals: {passed}/{len(scenarios)} scenarios, {checks_ok}/{checks_total} checks passed"
    print(summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(summary + "\n\n" + "\n\n".join(report) + "\n")
    threshold = float(os.getenv("EVAL_MIN_CHECK_RATE", "0.9"))
    return 0 if checks_total and checks_ok / checks_total >= threshold else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
