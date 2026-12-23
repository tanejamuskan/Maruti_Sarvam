from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime

from dotenv import load_dotenv
from livekit.agents import (
    AgentServer,
    AgentSession,
    CloseEvent,
    ConversationItemAddedEvent,
    JobContext,
    JobProcess,
    RecordingOptions,
    UserInputTranscribedEvent,
    UserStateChangedEvent,
    cli,
    llm,
    room_io,
)
from livekit.agents.inference import TurnDetector
from livekit.plugins import openai, sarvam, silero

from maruti.assistant import MarutiAssistant, publish_ui_event
from maruti.call_guard import CallGuard
from maruti.call_log import call_record
from maruti.emotion import NEUTRAL_PACE, NEUTRAL_TEMPERATURE
from maruti.knowledge import stt_keyterms, warm_up
from maruti.language import TTS_LANGUAGES
from maruti.leads import lead_record
from maruti.prompts import greeting_for
from maruti.validation import IST, mask_phones

load_dotenv(".env.local")
load_dotenv()

logger = logging.getLogger("maruti.agent")

AGENT_NAME = os.getenv("AGENT_NAME", "maruti-assistant")
ASSISTANT_NAME = os.getenv("ASSISTANT_NAME", "Riya")


MAX_REPLY_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "400"))
MAX_CALL_SECONDS = float(os.getenv("MAX_CALL_SECONDS", "600"))


def build_llm():
    provider = os.getenv("LLM_PROVIDER", "sarvam").lower()
    if provider == "sarvam":
        kwargs = {}
        # The plugin turns reasoning off by default for speed; "low" trades some latency for better judgement.
        if os.getenv("SARVAM_REASONING_EFFORT"):
            kwargs["reasoning_effort"] = os.environ["SARVAM_REASONING_EFFORT"]
        return sarvam.LLM(
            model=os.getenv("SARVAM_LLM_MODEL", "sarvam-105b"), temperature=0.3, max_tokens=MAX_REPLY_TOKENS, **kwargs
        )
    if provider == "openai":
        kwargs = {}
        if os.getenv("OPENAI_BASE_URL"):
            kwargs["base_url"] = os.environ["OPENAI_BASE_URL"]
        return openai.LLM(
            model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            temperature=0.3,
            max_completion_tokens=MAX_REPLY_TOKENS,
            **kwargs,
        )
    raise ValueError(f"Unknown LLM_PROVIDER '{provider}' (use 'sarvam' or 'openai')")


def build_stt():
    model = os.getenv("SARVAM_STT_MODEL", "saaras:v3-realtime")
    return sarvam.STTRealtime(
        language="auto",
        model=model,
        stream_type="fast",
        mode="codemix",
        keyterms=stt_keyterms()[:20] if model == "saaras:v4" else None,
        prompt="Maruti Suzuki customer support call about cars, test drives, service and bookings.",
    )


def build_tts(language: str):
    return sarvam.TTS(
        model=os.getenv("SARVAM_TTS_MODEL", "bulbul:v3"),
        speaker=os.getenv("SARVAM_TTS_SPEAKER", "ritu"),
        target_language_code=language,
        pace=NEUTRAL_PACE,
        temperature=NEUTRAL_TEMPERATURE,
        enable_preprocessing=True,
        speech_sample_rate=24000,
    )


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load()
    warm_up()


server = AgentServer()
server.setup_fnc = prewarm

# Each call's transcript goes to LiveKit Cloud (the project's agent sessions) when the call ends; audio and traces
# don't, since they would carry phone numbers unmasked.
RECORDING: RecordingOptions = {"audio": False, "traces": False, "transcript": True}
_sessions: dict[str, tuple[AgentSession, MarutiAssistant, datetime]] = {}


def mask_transcript(chat_ctx: llm.ChatContext) -> None:
    """Mask the caller's mobile numbers in what was said, tool arguments and tool results."""
    for n, item in enumerate(chat_ctx.items):
        if item.type == "message":
            update = {"content": [mask_phones(c) if isinstance(c, str) else c for c in item.content]}
        elif item.type == "function_call":
            update = {"arguments": mask_phones(item.arguments)}
        elif item.type == "function_call_output":
            update = {"output": mask_phones(item.output)}
        else:
            continue
        chat_ctx.items[n] = item.model_copy(update=update)


async def log_call(session: AgentSession, assistant: MarutiAssistant, started: datetime, ctx: JobContext) -> None:
    try:
        record = call_record(
            session.history,
            call_id=ctx.job.id,
            room=ctx.room.name,
            started=started,
            ended=datetime.now(IST),
            language=assistant.tts_language,
            caller=assistant.caller,
            caller_id=assistant.caller_id,
        )
        await asyncio.to_thread(assistant.desk.store.record_call, record)
        logger.info("call reason %s, outcome %s", record["reason"], record["outcome"])
    except Exception:
        logger.exception("failed to log the call's reason")
        return
    try:
        lead = await asyncio.to_thread(lead_record, session.history, record, assistant.caller)
        if lead:
            await asyncio.to_thread(assistant.desk.store.record_lead, lead)
            logger.info("lead %s, buying probability %s", lead["tier"], lead["buying_probability"])
    except Exception:
        logger.exception("failed to score the lead")


async def on_call_end(ctx: JobContext) -> None:
    """Runs after the call and before its transcript is uploaded: logs why they called and, for a buyer, how likely
    they are to buy, then masks numbers."""
    if entry := _sessions.pop(ctx.job.id, None):
        session, assistant, started = entry
        await log_call(session, assistant, started, ctx)
        mask_transcript(session.history)


@server.rtc_session(agent_name=AGENT_NAME, on_session_end=on_call_end)
async def entrypoint(ctx: JobContext) -> None:
    ctx.log_context_fields = {"room": ctx.room.name}

    try:
        metadata = json.loads(ctx.job.metadata or "{}")
    except json.JSONDecodeError:
        metadata = {}
    # The caller's language is detected from their speech; a language is only pinned if the client asks for one.
    greeting_language = metadata.get("language", "auto")
    language = greeting_language if greeting_language in TTS_LANGUAGES else "hi-IN"

    session = AgentSession(
        stt=build_stt(),
        llm=build_llm(),
        tts=build_tts(language),
        vad=ctx.proc.userdata["vad"],
        turn_handling={
            "turn_detection": TurnDetector(),
            "endpointing": {"min_delay": 0.4, "max_delay": 3.0},
            "preemptive_generation": {"enabled": True},
        },
        max_tool_steps=5,
        user_away_timeout=12.0,
    )
    guard = CallGuard(session, max_seconds=MAX_CALL_SECONDS)

    assistant = MarutiAssistant(assistant_name=ASSISTANT_NAME, initial_language=language)
    background_tasks: set[asyncio.Task[None]] = set()

    @session.on("user_input_transcribed")
    def _on_transcript(ev: UserInputTranscribedEvent) -> None:
        if ev.is_final and ev.language:
            assistant.stt_language = str(ev.language)

    @session.on("user_state_changed")
    def _on_user_state(ev: UserStateChangedEvent) -> None:
        guard.on_user_state(ev.new_state)

    @session.on("close")
    def _on_close(_ev: CloseEvent) -> None:
        guard.close()

    @session.on("conversation_item_added")
    def _on_item(ev: ConversationItemAddedEvent) -> None:
        item = ev.item
        if getattr(item, "role", None) != "assistant":
            return
        m = item.metrics
        latency = {
            k: round(m[k] * 1000)
            for k in ("e2e_latency", "llm_node_ttft", "tts_node_ttfb")
            if k in m and m[k] is not None
        }
        if latency:
            logger.info("turn latency ms: %s", latency)
            task = asyncio.create_task(publish_ui_event({"type": "latency", "data": latency}))
            background_tasks.add(task)
            task.add_done_callback(background_tasks.discard)

    room_options = room_io.RoomOptions()
    try:
        from livekit.plugins import noise_cancellation

        room_options = room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(noise_cancellation=noise_cancellation.BVC())
        )
    except ImportError:
        pass

    _sessions[ctx.job.id] = (session, assistant, datetime.now(IST))
    await session.start(agent=assistant, room=ctx.room, room_options=room_options, record=RECORDING)

    guard.start()
    caller = await ctx.wait_for_participant()
    await asyncio.to_thread(
        assistant.set_caller_id, caller.attributes.get("sip.phoneNumber") or metadata.get("caller_phone")
    )
    await session.say(greeting_for(greeting_language, ASSISTANT_NAME), allow_interruptions=True)


if __name__ == "__main__":
    cli.run_app(server)
