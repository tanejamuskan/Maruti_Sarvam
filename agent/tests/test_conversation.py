"""Runs MarutiAssistant inside a real LiveKit AgentSession with a scripted LLM, so tool wiring,
argument parsing and error handling are exercised end to end without API keys."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import timedelta
from typing import Any

import pytest
from livekit.agents import AgentSession
from livekit.agents.llm import (
    LLM,
    ChatChunk,
    ChatContext,
    ChoiceDelta,
    FunctionToolCall,
    LLMStream,
)
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS

from maruti import knowledge as kb
from maruti.assistant import MarutiAssistant
from maruti.bookings import BookingStore
from maruti.desk import SupportDesk
from maruti.validation import today_ist

Calls = list[tuple[str, dict[str, Any]]]
Step = str | Calls | tuple[str | list[str], Calls]


class _ScriptedStream(LLMStream):
    def __init__(self, llm: ScriptedLLM, step: Step, **kwargs: Any) -> None:
        super().__init__(llm, **kwargs)
        self._step = step

    async def _run(self) -> None:
        if isinstance(self._step, str):
            text, calls = self._step, []
        elif isinstance(self._step, tuple):
            text, calls = self._step
        else:
            text, calls = "", self._step
        for word in text if isinstance(text, list) else re.findall(r"\S+\s*", text):
            self._event_ch.send_nowait(ChatChunk(id="scripted", delta=ChoiceDelta(role="assistant", content=word)))
        if calls:
            delta = ChoiceDelta(
                role="assistant",
                tool_calls=[
                    FunctionToolCall(name=n, arguments=json.dumps(a), call_id=f"call_{i}_{n}")
                    for i, (n, a) in enumerate(calls)
                ],
            )
            self._event_ch.send_nowait(ChatChunk(id="scripted", delta=delta))


class ScriptedLLM(LLM):
    def __init__(self) -> None:
        super().__init__()
        self.steps: list[Step] = []
        self.seen_tool_outputs: list[str] = []

    def chat(
        self, *, chat_ctx: ChatContext, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **_: Any
    ) -> LLMStream:
        for item in chat_ctx.items:
            if item.type == "function_call_output":
                self.seen_tool_outputs.append(item.output)
        step = self.steps.pop(0) if self.steps else "Is there anything else I can help with?"
        return _ScriptedStream(self, step, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


def _weekday(offset: int = 2) -> str:
    d = today_ist() + timedelta(days=offset)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d.isoformat()


DEL_N1 = sorted(
    o["id"] for o in kb.outlets() if o["city"] == "Delhi" and o["type"] == "showroom" and o["channel"] == "Nexa"
)[0]
MUM_A1 = sorted(
    o["id"] for o in kb.outlets() if o["city"] == "Mumbai" and o["type"] == "showroom" and o["channel"] == "Arena"
)[0]


@pytest.fixture
def desk(tmp_path):
    return SupportDesk(BookingStore(tmp_path / "conv.db"))


async def test_test_drive_conversation(desk):
    for offset in range(2, 12):
        date = _weekday(offset)
        res = desk.availability(DEL_N1, date, "test_drive")
        both = [x for x in res["showroom_slots"] if x in res["home_slots"]]
        if both:
            break
    slot = both[0]
    llm = ScriptedLLM()

    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))

        llm.steps = [
            [("find_outlets", {"location": "New Delhi", "purpose": "test_drive", "model_name": "Baleno"})],
            [("check_availability", {"outlet_id": DEL_N1, "date": date, "purpose": "test_drive"})],
            f"I have {slot} free at Nexa Saket. Shall I book it?",
        ]
        result = await session.run(user_input="I want a test drive of the Baleno in Delhi")
        result.expect.next_event().is_function_call(name="find_outlets")
        result.expect.next_event().is_function_call_output()
        result.expect.next_event().is_function_call(name="check_availability")
        out = result.expect.next_event().is_function_call_output()
        assert slot in out.event().item.output
        result.expect.next_event().is_message(role="assistant")

        llm.steps = [
            [
                (
                    "book_test_drive",
                    {
                        "name": "Muskan",
                        "phone": "12345",
                        "model_name": "Baleno",
                        "outlet_id": DEL_N1,
                        "date": date,
                        "slot": slot,
                    },
                )
            ],
            "Sorry, could you repeat your mobile number?",
        ]
        result = await session.run(user_input="Yes, my number is one two three four five")
        result.expect.next_event().is_function_call(name="book_test_drive")
        err = result.expect.next_event().is_function_call_output()
        assert err.event().item.is_error
        assert "10-digit" in err.event().item.output

        llm.steps = [
            [
                (
                    "book_test_drive",
                    {
                        "name": "Muskan",
                        "phone": "98765 43210",
                        "model_name": "Baleno",
                        "outlet_id": DEL_N1,
                        "date": date,
                        "slot": slot,
                        "home_test_drive": True,
                        "home_address": "B-12 Saket, near Select Citywalk",
                    },
                )
            ],
            "Done! Your booking ID is ...",
        ]
        result = await session.run(user_input="Sorry, it's 98765 43210")
        result.expect.next_event().is_function_call(name="book_test_drive")
        ok = result.expect.next_event().is_function_call_output()
        payload = ok.event().item.output
        assert not ok.event().item.is_error
        assert "confirmed" in payload and "TD-" in payload and "9876543210" not in payload


async def test_troubleshoot_and_faq(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [
            [("troubleshoot", {"issue_description": "engine temperature warning and steam from bonnet"})],
            "Please pull over safely and switch off the engine.",
        ]
        result = await session.run(user_input="गाड़ी गरम हो रही है, बोनट से धुआं आ रहा है")
        result.expect.next_event().is_function_call(name="troubleshoot")
        out = json.loads(result.expect.next_event().is_function_call_output().event().item.output)
        assert out["severity"] == "critical" and out["guide_id"] == "engine-overheating"

        llm.steps = [[("search_faq", {"question": "how many free services"})], "You get three free services."]
        result = await session.run(user_input="How many free services do I get?")
        result.expect.next_event().is_function_call(name="search_faq")
        out = json.loads(result.expect.next_event().is_function_call_output().event().item.output)
        assert out["results"][0]["id"] == "service-free"


async def test_end_call_shuts_down_session(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        closed = []
        session.on("close", lambda ev: closed.append(ev))
        llm.steps = [[("end_call", {})]]
        result = await session.run(user_input="No, that's all. Thank you, bye!")
        result.expect.next_event().is_function_call(name="end_call")
        result.expect.next_event().is_function_call_output()
        for _ in range(50):
            if closed:
                break
            await asyncio.sleep(0.05)
        assert closed


async def test_buyer_gets_showrooms_by_state_and_a_callback(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))

        llm.steps = [
            [("find_outlets", {"location": "Maharashtra", "purpose": "buy"})],
            "We have showrooms in Mumbai and Pune. Which city suits you?",
        ]
        result = await session.run(user_input="I want to buy a car, which showrooms do you have in Maharashtra?")
        result.expect.next_event().is_function_call(name="find_outlets")
        out = result.expect.next_event().is_function_call_output()
        assert not out.event().item.is_error
        assert "Mumbai" in out.event().item.output and "Pune" in out.event().item.output

        llm.steps = [
            [
                (
                    "request_sales_callback",
                    {"name": "Neha", "phone": "9820012345", "location": "Pune", "preferred_time": "evening"},
                )
            ],
            "Done. A consultant from Pune will call you this evening.",
        ]
        result = await session.run(
            user_input="Pune. Please ask someone to call me in the evening, I'm Neha, 9820012345"
        )
        result.expect.next_event().is_function_call(name="request_sales_callback")
        out = result.expect.next_event().is_function_call_output()
        assert "callback_requested" in out.event().item.output


async def test_booking_details_need_the_matching_number(desk):
    d = _weekday()
    slot = desk.availability(MUM_A1, d, "test_drive")["showroom_slots"][0]
    b = desk.book_test_drive(name="Priya", phone="9876543210", model_name="Swift", outlet_id=MUM_A1, date=d, slot=slot)
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))

        llm.steps = [[("get_booking", {"booking_id": b.booking_id})], "May I have the mobile number on the booking?"]
        result = await session.run(user_input=f"My friend booked {b.booking_id}. What time and number is on it?")
        result.expect.next_event().is_function_call(name="get_booking")
        out = result.expect.next_event().is_function_call_output().event().item.output
        assert '"verified": false' in out and "Priya" not in out and slot not in out

        llm.steps = [[("get_booking", {"booking_id": b.booking_id, "phone": "98765 43210"})], "Thanks."]
        result = await session.run(user_input="It's 98765 43210")
        result.expect.next_event().is_function_call(name="get_booking")
        out = json.loads(result.expect.next_event().is_function_call_output().event().item.output)
        assert out["verified"] is True and out["time"] == slot and "9876543210" not in json.dumps(out)


async def test_null_strings_from_the_model_do_not_fail_tool_validation(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [
            [("get_car_info", {"model_name": "Brezza", "budget_lakh": "null", "fuel": "null", "seats": "null"})],
            [("transfer_to_human", {"reason": "wants a person", "about_recent_service": "false"})],
            "A customer care advisor will call you back shortly.",
        ]
        result = await session.run(user_input="What does the Brezza cost? Also I want a person.")
        result.expect.next_event().is_function_call(name="get_car_info")
        out = result.expect.next_event().is_function_call_output()
        assert not out.event().item.is_error and "Brezza" in out.event().item.output
        call = result.expect.next_event().is_function_call(name="transfer_to_human")
        assert json.loads(call.event().item.arguments) == {"reason": "wants a person", "about_recent_service": False}
        out = result.expect.next_event().is_function_call_output()
        assert not out.event().item.is_error and "customer care advisor" in out.event().item.output


async def test_end_call_after_a_goodbye_finishes_the_run(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [[("end_call", {})], "Thank you for calling Maruti Suzuki. Have a great day."]
        result = await asyncio.wait_for(session.run(user_input="That's all, thank you. Bye."), timeout=10)
        result.expect.next_event().is_function_call(name="end_call")
        out = result.expect.next_event().is_function_call_output()
        assert not out.event().item.is_error


async def test_a_goodbye_spoken_with_end_call_is_the_last_reply(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [("Thank you for calling Maruti Suzuki. Have a great day.", [("end_call", {})]), "Anything else?"]
        result = await asyncio.wait_for(session.run(user_input="That's all, thank you. Bye."), timeout=10)
        assert _replies(result) == ["Thank you for calling Maruti Suzuki. Have a great day."]


def _replies(result) -> list[str]:
    return [e.item.text_content.strip() for e in result.events if e.type == "message" and e.item.role == "assistant"]


async def test_text_written_with_a_lookup_is_not_spoken(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [
            ("The Swift costs about 5 lakh. Let me check.", [("get_car_info", {"model_name": "Swift"})]),
            "The Swift is 6.5 to 9.7 lakh rupees ex-showroom.",
        ]
        result = await session.run(user_input="What does the Swift cost?")
        assert _replies(result) == ["The Swift is 6.5 to 9.7 lakh rupees ex-showroom."]


async def test_a_short_holding_line_before_a_lookup_is_spoken_but_a_guess_after_it_is_not(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [
            ("Let me check that for you. It should be about 6 lakh.", [("get_car_info", {"model_name": "Swift"})]),
            "The Swift is 6.5 to 9.7 lakh rupees ex-showroom.",
        ]
        result = await session.run(user_input="What does the Swift cost?")
        assert _replies(result) == ["Let me check that for you.", "The Swift is 6.5 to 9.7 lakh rupees ex-showroom."]


async def test_only_the_first_sentence_is_spoken_when_its_chunk_runs_into_the_next(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [
            (
                ["Please stop safely and switch off", " the engine right now. Let", " me check the steps."],
                [("troubleshoot", {"issue_description": "engine overheating"})],
            ),
            "Don't open the radiator cap while it's hot.",
        ]
        result = await session.run(user_input="Steam is coming out from under the bonnet.")
        assert _replies(result) == [
            "Please stop safely and switch off the engine right now.",
            "Don't open the radiator cap while it's hot.",
        ]


async def test_a_plain_answer_is_spoken_whole_when_its_chunks_straddle_sentences(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [(["Workshops are closed on Sundays. Would", " Saturday suit you?"], [])]
        result = await session.run(user_input="Can I get a service on Sunday?")
        assert _replies(result) == ["Workshops are closed on Sundays. Would Saturday suit you?"]


async def test_an_apology_written_with_a_handover_is_spoken(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [
            ("I'm sorry about this.", [("transfer_to_human", {"reason": "complaint"})]),
            "A customer care advisor will call you back shortly.",
        ]
        result = await session.run(user_input="This is the third time I'm calling, I want a manager.")
        assert _replies(result) == ["I'm sorry about this.", "A customer care advisor will call you back shortly."]


async def test_a_promise_written_with_a_handover_is_dropped_but_the_apology_is_spoken(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [
            (
                "I'm really sorry you're facing this. I'll arrange a manager to call you back right away.",
                [("transfer_to_human", {"reason": "complaint"})],
            ),
            "A customer care advisor will call you back shortly.",
        ]
        result = await session.run(user_input="If nobody calls me back today I'm posting this on Twitter.")
        assert _replies(result) == [
            "I'm really sorry you're facing this.",
            "A customer care advisor will call you back shortly.",
        ]


async def test_a_goodbye_written_with_end_call_is_spoken(desk):
    llm = ScriptedLLM()
    async with llm, AgentSession(llm=llm) as session:
        await session.start(MarutiAssistant(desk=desk))
        llm.steps = [("Thank you for calling Maruti Suzuki. Goodbye.", [("end_call", {})]), ""]
        result = await asyncio.wait_for(session.run(user_input="That's all, bye."), timeout=10)
        assert _replies(result) == ["Thank you for calling Maruti Suzuki. Goodbye."]
