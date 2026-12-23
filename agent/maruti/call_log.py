"""One row per call for analytics: why the caller called and how the call ended, worked out from what they said
and which tools Riya used, so it costs the call nothing. Phone numbers are masked."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from livekit.agents import llm

from .assistant import (
    _CAR_PROBLEM,
    _COMPLAINT,
    _EXISTING_BOOKING,
    _FIRE,
    _PERSON,
    _SMALL_TALK,
    _URGENT_CALL,
)
from .emotion import caller_mood
from .validation import mask_phone, mask_phones

# Most urgent first; the rest follow the order the caller raised them in.
REASONS = (
    "roadside_emergency",
    "service_booking",
    "test_drive",
    "sales_enquiry",
    "car_problem",
    "manage_booking",
    "question",
    "complaint_or_person",
    "other",
)
_TEST_DRIVE = re.compile(r"test ?drive|टेस्ट ड्राइव", re.I)
_SERVICE = re.compile(
    r"(?:book|due|need|get|want|do)\b.{0,20}\bservic|servic\w* (?:due|book|karwa|karana)|सर्विस करवा", re.I
)
_SALES = re.compile(
    r"\bbuy|purchase|price|\bcost|on-?road|\bemi\b|loan|financ|offer|discount|quot|exchange|sales|showroom|new car|"
    r"which car|budget|compare|kharid|gaadi leni|keemat|qeemat|खरीद|कीमत|गाड़ी लेनी",
    re.I,
)
_BY_TOOL = {
    "book_service": "service_booking",
    "book_test_drive": "test_drive",
    "request_sales_callback": "sales_enquiry",
    "get_car_info": "sales_enquiry",
    "troubleshoot": "car_problem",
    "get_booking": "manage_booking",
    "reschedule_booking": "manage_booking",
    "cancel_booking": "manage_booking",
    "search_faq": "question",
    "transfer_to_human": "complaint_or_person",
}
_BY_PURPOSE = {"service": "service_booking", "test_drive": "test_drive", "buy": "sales_enquiry"}
_BOOKING_ID = re.compile(r'"booking_id": ?"([A-Z]{2}-[0-9A-F]{6})"')


def _from_text(text: str) -> list[str]:
    found = []
    if _URGENT_CALL.search(text) or _FIRE.search(text):
        found.append("roadside_emergency")
    if _EXISTING_BOOKING.search(text):
        found.append("manage_booking")
    elif _SERVICE.search(text):
        found.append("service_booking")
    if _TEST_DRIVE.search(text):
        found.append("test_drive")
    if _SALES.search(text):
        found.append("sales_enquiry")
    if _CAR_PROBLEM.search(text) and "roadside_emergency" not in found:
        found.append("car_problem")
    if _PERSON.search(text) or _COMPLAINT.search(text):
        found.append("complaint_or_person")
    return found


def _from_tool(name: str, arguments: str) -> str | None:
    try:
        purpose = json.loads(arguments or "{}").get("purpose")
    except (json.JSONDecodeError, AttributeError):
        purpose = None
    return _BY_PURPOSE.get(purpose) or _BY_TOOL.get(name)


def call_record(
    chat_ctx: llm.ChatContext,
    *,
    call_id: str,
    room: str,
    started: datetime,
    ended: datetime,
    language: str,
    caller: dict[str, str] | None = None,
    caller_id: str | None = None,
) -> dict[str, Any]:
    reasons: list[str] = []
    users: list[str] = []
    calls: dict[str, str] = {}
    tools: list[str] = []
    booking_ids: list[str] = []
    succeeded: set[str] = set()
    answered = False

    def note(reason: str | None) -> None:
        if reason and reason not in reasons:
            reasons.append(reason)

    for item in chat_ctx.items:
        if item.type == "message" and item.role == "user":
            text = item.text_content or ""
            if text.strip():
                users.append(text)
                for reason in _from_text(text):
                    note(reason)
        elif item.type == "message" and item.role == "assistant" and users:
            answered = answered or bool((item.text_content or "").strip())
        elif item.type == "function_call":
            calls[item.call_id] = item.name
            if item.name not in tools:
                tools.append(item.name)
            note(_from_tool(item.name, item.arguments))
        elif item.type == "function_call_output" and not item.is_error:
            name = calls.get(item.call_id, "")
            succeeded.add(name)
            if name in ("book_service", "book_test_drive"):
                booking_ids += _BOOKING_ID.findall(item.output)

    if users and not reasons:
        reasons.append("other")
    ordered = sorted(reasons, key=lambda r: (r != "roadside_emergency", reasons.index(r)))
    if booking_ids:
        outcome = "booked"
    elif "reschedule_booking" in succeeded:
        outcome = "rescheduled"
    elif "cancel_booking" in succeeded:
        outcome = "cancelled"
    elif "request_sales_callback" in succeeded:
        outcome = "sales_callback"
    elif "transfer_to_human" in succeeded:
        outcome = "handed_over"
    elif answered:
        outcome = "answered"
    else:
        outcome = "no_request"
    first = next((u for u in users if not _SMALL_TALK.match(u)), users[0] if users else "")
    phone = (caller or {}).get("phone") or caller_id
    return {
        "call_id": call_id,
        "room": room,
        "started_at": started.isoformat(timespec="seconds"),
        "ended_at": ended.isoformat(timespec="seconds"),
        "duration_seconds": round((ended - started).total_seconds()),
        "language": language,
        "reason": ordered[0] if ordered else "no_request",
        "reasons": ",".join(ordered),
        "first_request": mask_phones(first)[:300],
        "outcome": outcome,
        "handed_over": int("transfer_to_human" in succeeded),
        "booking_ids": ",".join(booking_ids),
        "tools": ",".join(tools),
        "caller_status": ("returning" if caller.get("returning") else "new") if caller else "unknown",
        "caller_phone": mask_phone(phone) if phone else "",
        "caller_mood": caller_mood(users) if users else "neutral",
        "caller_turns": len(users),
    }
