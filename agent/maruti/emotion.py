"""How the caller sounds, judged from their words, and how Riya answers it: what she says and how her voice sounds."""

from __future__ import annotations

import os
import re
from typing import Literal

Mood = Literal["anxious", "frustrated", "confused", "disappointed", "happy", "neutral"]

NEUTRAL_PACE = float(os.getenv("SARVAM_TTS_PACE", "1.05"))
# Bulbul v3's sampling temperature: higher sounds more expressive, lower steadier. The API default is 0.6.
NEUTRAL_TEMPERATURE = float(os.getenv("SARVAM_TTS_TEMPERATURE", "0.75"))

# Checked in this order: a scared caller who is also annoyed needs calm first.
_CUES: list[tuple[Mood, re.Pattern[str]]] = [
    (
        "anxious",
        re.compile(
            r"scared|afraid|worried|\bworry|panic|nervous|help me|please help|emergency|urgent|accident|stuck|stranded|"
            r"\balone\b|at night|\bkids\b|children|\bbaby\b|smoke|\bfire\b|burning|flames|brakes? (?:not|fail|gone)|"
            r"dar lag|ghabra|jaldi|bachao|डर|घबरा|जल्दी|मदद|बचाओ|फंस|आग|धुआ|जल रह",
            re.I,
        ),
    ),
    (
        "frustrated",
        re.compile(
            r"useless|stupid|idiot|\bnoob|\bdumb\b|nonsense|rubbish|ridiculous|pathetic|\bworst\b|fed up|frustrat|"
            r"annoy|angry|irritat|what is this|are you (?:even )?listening|listen to me|(?:already|just) (?:said|told)|"
            r"told you|how many times|again and again|same thing|what will i do with|bakwas|bekaa?r|faltu|pagal|"
            r"kitni baar|wahi baat|बकवास|बेकार|फालतू|कितनी बार|गुस्सा|पागल|वही बात",
            re.I,
        ),
    ),
    (
        "confused",
        re.compile(
            r"don'?t understand|didn'?t (?:understand|get)|confus|what do you mean|not clear|samajh nahi|"
            r"samjh?(?:a|i) nahi|kya matlab|समझ नहीं|मतलब",
            re.I,
        ),
    ),
    (
        "disappointed",
        re.compile(
            r"disappoint|\bsad\b|unhappy|let down|bad experience|not happy|not satisfied|dissatisf|\bupset|dukh|"
            r"nirash|naraz|दुख|निराश|नाराज",
            re.I,
        ),
    ),
    (
        "happy",
        re.compile(
            r"\bgreat\b|awesome|amazing|excited|\bhappy\b|wonderful|love it|fantastic|thank you so much|thanks a lot|"
            r"\b(?:i|we|have|just) (?:bought|purchased)\b|just got|got (?:my|the|a) (?:new )?car|took delivery|"
            r"delivered (?:yesterday|today)|delivery (?:mili|le li|ho gayi)|kharid(?:i|a|li|liya)\b|"
            r"(?:nayi|nai) (?:gaadi|gadi|car)|badhiya|\bmast\b|zabardast|bahut accha|shukriya|dhanyavaad|"
            r"खरीदी|खरीदा|नई गाड़ी|डिलीवरी मिल|बढ़िया|शानदार|खुश|धन्यवाद|शुक्रिया",
            re.I,
        ),
    ),
]
_NO = re.compile(r"^\s*(?:no|nope|nahi|nahin|nai|na)\b|^\s*नहीं", re.I)

GUIDANCE: dict[Mood, str] = {
    "anxious": "The caller sounds worried or under pressure: be calm and steady, reassure them in a few words, and "
    "give one clear step at a time.",
    "frustrated": "The caller sounds frustrated: begin with a short, sincere apology in your own words, never repeat "
    "anything you said before, and fix it fast; if they are clearly upset, follow Upset callers and handover.",
    "confused": "The caller sounds confused: say it more simply, one thing at a time.",
    "disappointed": "The caller sounds let down: acknowledge how they feel in a few warm words before anything else.",
    "happy": (
        "The caller sounds happy: share it once in a few warm words (congratulations on a new car), with no "
        "exclamation mark, then help."
    ),
    "neutral": "",
}

VOICE: dict[Mood, dict[str, float]] = {
    "anxious": {"pace": 0.95, "temperature": 0.5},
    "frustrated": {"pace": 0.97, "temperature": 0.55},
    "confused": {"pace": 0.92, "temperature": 0.6},
    "disappointed": {"pace": 0.97, "temperature": 0.65},
    "happy": {"pace": 1.08, "temperature": 0.9},
    "neutral": {"pace": NEUTRAL_PACE, "temperature": NEUTRAL_TEMPERATURE},
}


def _cue(text: str) -> Mood:
    return next((mood for mood, cue in _CUES if cue.search(text)), "neutral")


def caller_mood(messages: list[str]) -> Mood:
    """The mood of the caller's latest message. Stress carries over one message after an emergency ("ok we're out,
    which workshop?"), and a second no in a row reads as frustration."""
    if not messages:
        return "neutral"
    mood = _cue(messages[-1])
    if mood != "neutral" or len(messages) < 2:
        return mood
    if _cue(messages[-2]) == "anxious":
        return "anxious"
    if _NO.search(messages[-1]) and _NO.search(messages[-2]):
        return "frustrated"
    return "neutral"
