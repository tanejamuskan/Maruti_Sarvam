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
    assert agent.server._session_end_fnc is agent.mask_before_upload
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
