"""After a buying call, Sarvam Prism scores how likely the caller is to buy, so sales consultants can call the most
likely buyers back first (the callback_shortlist view). Prism answers with calibrated probabilities and writes no
text: https://github.com/sarvamai/skills/blob/main/prism/SKILL.md"""

from __future__ import annotations

import json
import logging
import os
import sys
import urllib.error
import urllib.request
from typing import Any

from livekit.agents import llm

from .validation import ValidationError, clean_name, mask_phones, normalize_phone

logger = logging.getLogger("maruti.leads")

PRISM_URL = "https://api.sarvam.ai/v2/systemone"
PRISM_MODEL = "sarvam-prism"
LEAD_REASONS = {"test_drive", "sales_enquiry"}
HOT, WARM = 0.7, 0.4
_CONTACT_TOOLS = ("request_sales_callback", "book_test_drive", "identify_caller", "book_service")
_MODEL_TOOLS = ("get_car_info", "find_outlets", "check_availability", "book_test_drive", "request_sales_callback")

QUESTIONS: dict[str, Any] = {
    "buys": {
        "type": "noul",
        "instructions": (
            "Will this caller probably buy a new Maruti Suzuki car within the next 3 months? Judge only from the call. "
            "A booked test drive, a sales callback, asking for the on-road price, EMI, offers or exchange, a budget, "
            "a chosen model or a timeline make it likelier. Just browsing, no budget or model, or a call about "
            "service, a problem or roadside help make it less likely."
        ),
    },
    "timeline": {
        "type": "choice",
        "instructions": "When is this caller likely to buy a car?",
        "criteria": {
            "this_month": "Wants to buy within about a month",
            "within_3_months": "Plans to buy in the next one to three months",
            "later": "Interested, but buying more than three months away or unsure when",
            "not_buying": "None of the above: not looking to buy a car",
        },
    },
}


def transcript(chat_ctx: llm.ChatContext, limit: int = 60) -> list[str]:
    """What the caller and Riya said, with mobile numbers masked; Prism needs the words, not the numbers."""
    lines = [
        f"{'Caller' if item.role == 'user' else 'Riya'}: {mask_phones(item.text_content or '')}"
        for item in chat_ctx.items
        if item.type == "message" and item.role in ("user", "assistant") and (item.text_content or "").strip()
    ]
    return lines[-limit:]


def contact(chat_ctx: llm.ChatContext, caller: dict[str, str] | None) -> tuple[str, str, list[str]]:
    """The caller's name and number (from who they said they were, or the last booking or callback they gave them
    for) and the models they asked about, in order."""
    name, phone = (caller or {}).get("name", ""), (caller or {}).get("phone", "")
    models: list[str] = []
    for item in chat_ctx.items:
        if item.type != "function_call":
            continue
        try:
            args = json.loads(item.arguments or "{}")
        except json.JSONDecodeError:
            continue
        model = str(args.get("model_name") or "").strip()
        if item.name in _MODEL_TOOLS and model and model.lower() not in ("null", "none") and model not in models:
            models.append(model)
        if item.name in _CONTACT_TOOLS and not phone:
            try:
                phone = normalize_phone(str(args.get("phone") or ""))
                name = name or clean_name(str(args.get("name") or ""))
            except ValidationError:
                pass
    return name, phone, models


def ask_prism(state: dict[str, Any], key: str, timeout: float = 15) -> dict[str, Any]:
    body = json.dumps({"model": PRISM_MODEL, "state": state, "questions": QUESTIONS}, ensure_ascii=False).encode()
    request = urllib.request.Request(
        PRISM_URL,
        data=body,
        headers={"Content-Type": "application/json", "api-subscription-key": key},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        answers = json.load(response)["answers"]
    timeline = answers["timeline"]
    return {"buying_probability": round(float(answers["buys"]["noul"]), 3), "timeline": timeline["choice"]}


def tier(probability: float | None) -> str:
    if probability is None:
        return "unscored"
    return "hot" if probability >= HOT else "warm" if probability >= WARM else "cold"


def lead_record(
    chat_ctx: llm.ChatContext,
    call: dict[str, Any],
    caller: dict[str, str] | None,
    key: str | None = None,
) -> dict[str, Any] | None:
    """A lead for the sales team, scored by Prism, from a call about buying or a test drive where the caller gave a
    number to call back on. Any other call gives None."""
    if not LEAD_REASONS & set(call["reasons"].split(",")):
        return None
    name, phone, models = contact(chat_ctx, caller)
    if not phone:
        return None
    key = key if key is not None else os.getenv("SARVAM_API_KEY", "")
    state = {
        "call": {
            "reasons": call["reasons"],
            "outcome": call["outcome"],
            "models": models,
            "test_drive_booked": any(b.startswith("TD-") for b in call["booking_ids"].split(",") if b),
            "minutes": round(call["duration_seconds"] / 60, 1),
        },
        "transcript": transcript(chat_ctx),
    }
    score: dict[str, Any] = {"buying_probability": None, "timeline": ""}
    if key:
        try:
            score = ask_prism(state, key)
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, TypeError):
            logger.exception("Sarvam Prism could not score the lead from call %s", call["call_id"])
    return {
        "call_id": call["call_id"],
        "called_at": call["started_at"],
        "name": name,
        "phone": phone,
        "models": ",".join(models),
        "reason": call["reason"],
        "outcome": call["outcome"],
        "booking_ids": call["booking_ids"],
        "first_request": call["first_request"],
        "language": call["language"],
        **score,
        "tier": tier(score["buying_probability"]),
    }


if __name__ == "__main__":
    # Live check: python -m maruti.leads scores a likely buyer and a service caller with the real API.
    key = os.environ["SARVAM_API_KEY"]
    samples = {
        "likely buyer": [
            "Caller: I want to buy a Brezza CNG this month, budget around 11 lakh. What's the on-road price in Pune?",
            "Riya: The Brezza starts at about 8.7 lakh ex-showroom; the dealer confirms on-road price and offers.",
            "Caller: Book me a test drive tomorrow morning and have sales call me about exchange and EMI.",
        ],
        "service caller": [
            "Caller: My Alto is due for its second service, can you book it for Saturday?",
            "Riya: Sure, which city are you in?",
        ],
    }
    scores = {}
    for label, lines in samples.items():
        scores[label] = ask_prism({"call": {}, "transcript": lines}, key)
        print(label, scores[label])
    sys.exit(0 if scores["likely buyer"]["buying_probability"] > scores["service caller"]["buying_probability"] else 1)
