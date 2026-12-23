"""Constructs the real Sarvam STT/LLM/TTS objects and the agent, so a wrong option or tool schema fails in CI
without needing network access or real API keys."""

import json
import os

import pytest

os.environ.setdefault("SARVAM_API_KEY", "test-key")
os.environ.setdefault("OPENAI_API_KEY", "test-key")


def test_models_construct():
    import agent

    assert agent.build_stt() is not None
    assert agent.build_tts("hi-IN") is not None
    assert agent.build_llm() is not None


@pytest.mark.parametrize("model", ["saaras:v4"])
def test_stt_v4_with_keyterms(monkeypatch, model):
    import agent

    monkeypatch.setenv("SARVAM_STT_MODEL", model)
    assert agent.build_stt() is not None


def test_turn_detector_constructs(monkeypatch):
    from livekit.agents.inference import TurnDetector

    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "secret")
    assert TurnDetector() is not None


def test_openai_fallback(monkeypatch):
    import agent

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert agent.build_llm() is not None


def test_assistant_tools_have_schemas(tmp_path):
    from livekit.agents.llm import FunctionTool
    from livekit.agents.llm.utils import build_legacy_openai_schema

    from maruti.assistant import MarutiAssistant
    from maruti.bookings import BookingStore
    from maruti.desk import SupportDesk

    a = MarutiAssistant(desk=SupportDesk(BookingStore(tmp_path / "t.db")))
    tools = {t.id: t for t in a.tools if isinstance(t, FunctionTool)}
    assert {
        "get_car_info",
        "find_outlets",
        "check_availability",
        "book_test_drive",
        "book_service",
        "get_booking",
        "cancel_booking",
        "troubleshoot",
        "search_faq",
        "transfer_to_human",
        "end_call",
        "reschedule_booking",
        "request_sales_callback",
        "identify_caller",
    } <= set(tools)
    schema = build_legacy_openai_schema(tools["book_service"])
    params = schema["function"]["parameters"]
    assert {"name", "phone", "registration_number", "outlet_id", "date", "slot"} <= set(params["required"])
    assert "registration" in params["properties"]["registration_number"]["description"].lower()
    assert "Today is" in a.instructions


def test_transcripts_are_uploaded_with_phone_numbers_masked():
    from livekit.agents.llm import ChatContext, FunctionCall, FunctionCallOutput

    import agent

    assert agent.RECORDING == {"audio": False, "traces": False, "transcript": True}
    assert agent.server._session_end_fnc is agent.on_call_end
    ctx = ChatContext.empty()
    ctx.add_message(role="user", content="Rohit, plus 91 98111 22333. PIN 411016.")
    ctx.add_message(role="assistant", content="Got it, Rohit, and the number is 98111 22333.")
    ctx.items.append(FunctionCall(call_id="b", name="book_test_drive", arguments='{"phone": "9811122333"}'))
    ctx.items.append(
        FunctionCallOutput(call_id="b", name="book_test_drive", output='{"phone": "9811122333"}', is_error=False)
    )
    agent.mask_transcript(ctx)
    text = json.dumps(ctx.to_dict())
    assert "22333" not in text and text.count("98XXXXXX33") == 4 and "411016" in text


async def test_each_call_is_logged_with_its_reason_before_numbers_are_masked(tmp_path):
    from datetime import datetime, timedelta
    from types import SimpleNamespace

    from livekit.agents.llm import ChatContext, FunctionCall, FunctionCallOutput

    import agent
    from maruti.assistant import MarutiAssistant
    from maruti.bookings import BookingStore
    from maruti.desk import SupportDesk
    from maruti.validation import IST

    store = BookingStore(tmp_path / "t.db")
    assistant = MarutiAssistant(desk=SupportDesk(store))
    history = ChatContext.empty()
    history.add_message(role="user", content="I want to book a service for my Baleno. I'm Rohit, 98111 22333.")
    history.items.append(FunctionCall(call_id="s", name="book_service", arguments='{"phone": "9811122333"}'))
    history.items.append(
        FunctionCallOutput(
            call_id="s",
            name="book_service",
            output='{"status": "confirmed", "booking_id": "SV-1A2B3C"}',
            is_error=False,
        )
    )
    history.add_message(role="assistant", content="Booked, ID S V 1 A 2 B 3 C.")
    ctx = SimpleNamespace(job=SimpleNamespace(id="job-1"), room=SimpleNamespace(name="room-1"))
    agent._sessions["job-1"] = (SimpleNamespace(history=history), assistant, datetime.now(IST) - timedelta(seconds=95))
    await agent.on_call_end(ctx)

    [row] = store.calls()
    assert row["call_id"] == "job-1" and row["room"] == "room-1" and 94 <= row["duration_seconds"] <= 97
    assert row["reason"] == "service_booking" and row["outcome"] == "booked" and row["booking_ids"] == "SV-1A2B3C"
    assert "22333" not in row["first_request"] and "98XXXXXX33" in row["first_request"]
    assert "22333" not in json.dumps(history.to_dict())
    assert "job-1" not in agent._sessions
