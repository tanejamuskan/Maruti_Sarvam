from __future__ import annotations

import asyncio
import inspect
import json
import logging
import re
from collections.abc import AsyncIterable, AsyncIterator
from datetime import date, timedelta
from typing import Any, Literal

from livekit import rtc
from livekit.agents import Agent, ModelSettings, RunContext, ToolError, function_tool, get_job_context, llm

from .bookings import Booking
from .desk import ROADSIDE_ASSISTANCE, SupportDesk
from .emotion import GUIDANCE, VOICE, Mood, caller_mood
from .knowledge import catalog, safety_line
from .language import TTS_LANGUAGES, caller_language, detect_tts_language, reply_language_hint
from .prompts import build_instructions
from .validation import ValidationError, mask_phone, normalize_phone, today_ist

logger = logging.getLogger("maruti.assistant")
_LOOKUPS = {"car_info", "suggest_models", "outlets", "availability", "lookup_booking", "troubleshoot", "faq"}

UI_TOPIC = "maruti.ui"


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False)


_ASKS_HOURS = re.compile(
    r"timing|\bhours\b|\bopens?\b|closing|\bcloses?\b at|what time .*clos|kab tak|kab khul|kab band|samay|टाइमिंग|"
    r"समय|कब तक|खुल|वेळ|ವೇಳೆ|ಸಮಯ|நேரம்|సమయం|সময়|സമയം",
    re.I,
)
_REQUEST = re.compile(
    r"\?|^\s*(?:how|what|when|which|is|are|do|does|can|could|will|tell|give|share|kitn|kab|kya|kaun)\b|batao|"
    r"bataiye|बताओ|बताइए|बताएं",
    re.I,
)
_ASKS_PHONE = re.compile(
    r"phone|contact|\bcall (?:them|the|that|this)\b|(?:their|its|the showroom's|the workshop's) number|"
    r"number (?:of|for) (?:the|that|this)|नंबर|फ़ोन|फोन|ನಂಬರ್|நம்பர்|నంబర్|নম্বর|നമ്പർ",
    re.I,
)


def _for_llm(result: dict[str, Any], asked: str) -> dict[str, Any]:
    """The outlet list as the LLM hears it. Hours and phone numbers come only when the caller asked for them (it
    reads out whatever it is given), hours on each outlet, never a "sells" line, since every showroom name starts
    with Arena or Nexa, and one example for a city whose closest outlet isn't known yet. The web card gets the full
    result."""
    drop = {"sells", "outlets_in_city"} | ({"hours"} if not _ASKS_HOURS.search(asked) else set())
    drop |= {"phone"} if not _ASKS_PHONE.search(asked) else set()
    # The top-level hours are the first outlet's; on their own they read as every outlet's in the city.
    shared = result.get("hours") if "hours" not in drop and result.get("outlets") else None

    def strip(outlets: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {k: v for k, v in o.items() if k not in drop} | ({"hours": o.get("hours", shared)} if shared else {})
            for o in outlets
        ]

    view = {k: v for k, v in result.items() if k not in drop and not (shared and k == "hours")}
    view["outlets"] = strip(result.get("outlets", [])[: 1 if "outlets_in_city" in result else None])
    if "also_near" in result:
        view["also_near"] = {**result["also_near"], "outlets": strip(result["also_near"]["outlets"])}
    return view


async def publish_ui_event(event: dict[str, Any]) -> None:
    """Push a structured event (booking card, troubleshooting guide, ...) to the web client."""
    try:
        room = get_job_context().room
    except RuntimeError:
        return
    try:
        await room.local_participant.publish_data(json.dumps(event, ensure_ascii=False), reliable=True, topic=UI_TOPIC)
    except Exception:
        logger.exception("failed to publish UI event")


# Some models send the string "null" (or "false") instead of omitting an optional argument.
_NULLS = {"", "null", "none", "nil", "undefined", "n/a", "na"}


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        v = value.strip()
        if v.lower() in _NULLS:
            return None
        if v.lower() in ("true", "false"):
            return v.lower() == "true"
        return v
    return value


def clean_tool_arguments(tool: Any, arguments: str) -> str:
    """Rewrite a tool call's JSON arguments before LiveKit validates them: "null", "None" and "" mean not given
    (the parameter's default applies, or None if it has none), and "true" or "false" become booleans."""
    try:
        args = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return arguments
    if not isinstance(args, dict):
        return arguments
    params = inspect.signature(tool).parameters
    cleaned: dict[str, Any] = {}
    for key, value in args.items():
        value = _clean(value)
        param = params.get(key)
        if param is not None and isinstance(value, str) and re.match(r"(float|int)\b", str(param.annotation)):
            number = re.search(r"\d+(?:\.\d+)?", value)
            value = (float if "float" in str(param.annotation) else int)(float(number.group())) if number else None
        if value is None and param is not None and param.default is not inspect.Parameter.empty:
            continue
        cleaned[key] = value
    return json.dumps(cleaned, ensure_ascii=False)


_CHANNEL = {"nexa": "Nexa", "नेक्सा": "Nexa", "arena": "Arena", "एरीना": "Arena", "एरिना": "Arena", "अरीना": "Arena"}
_CHANNEL_WORD = re.compile(r"\b(?:nexa|arena)\b|नेक्सा|एरीना|एरिना|अरीना", re.I)


def with_named_channel(arguments: str, said: str) -> str:
    """A find_outlets call without a model gets the channel the caller named ("where's the nearest Nexa?"), so an
    Arena showroom doesn't come back first."""
    try:
        args = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return arguments
    named = {_CHANNEL[w.lower()] for w in _CHANNEL_WORD.findall(said)}
    if not isinstance(args, dict) or args.get("model_name") or len(named) != 1:
        return arguments
    return json.dumps({**args, "model_name": named.pop()}, ensure_ascii=False)


_SPOKEN_WITH_TOOL = {"end_call", "transfer_to_human"}
_SENTENCE_END = re.compile(r"[.!?।](?:\s|$)")
_GUESS = re.compile(r"\d|\blakh\b|rupees|लाख|₹", re.I)
BREVITY_HINT = (
    "At most 30 words: one sentence with only what answers the caller, without restating what they said, then at "
    "most one short question that offers one thing, not a choice of two; only a booking read-back or a say_first "
    "safety line may be longer."
)
NEWS_ONLY_HINT = (
    " Say only what's new: don't restate anything you already told them in this call (a schedule, timings, a "
    "price, a rule), and move to the next step; reading back a name or number they just gave is fine."
)
_GAVE_NUMBER = re.compile(r"(?:\d[\s-]*){7}")
_TOLD_FIGURES = 3
# Safety numbers may be said again whenever they help; never list them as things not to repeat.
_SAFETY_FIGURE = re.compile(r"1800 ?102 ?1800|\b112\b|roadside", re.I)
_ASKED_AGAIN = re.compile(
    r"repeat|again|once more|didn'?t (?:catch|hear)|pardon|dobara|phir se|fir se|kya bola|फिर से|दोबारा", re.I
)
_CAR_PROBLEM = re.compile(
    r"brake|smoke|fire|flame|spark|steam|overheat|temperature|puncture|flat tyre|flat tire|tyre burst|broke down|"
    r"breakdown|died|stalled|won'?t start|not starting|water|flood|smell|leak|locked|warning light|dashboard light|"
    r"light came on|knock|rattl|clicking|grinding|squeal|vibrat|dhuan|aag lag|burn|jal rah|ब्रेक|धुआ|आग|जल रह|"
    r"not cooling|"
    r"isn'?t cooling|warm air|ठंडी नहीं|ठंडा नहीं|ತಣ್ಣಗಾಗುತ್ತಿಲ್ಲ|குளிரவில்லை|చల్లగా లేదు",
    re.I,
)
_BOOKING = re.compile(r"\bbook|appointment", re.I)
_CAR_OPTIONS = re.compile(
    r"\boptions?\b|suggest|recommend|which cars?\b|what cars?\b|kaun ?si|kon ?si|best cars?\b|cars? (?:under|within|below)|"
    r"ऑप्शन|विकल्प|सुझा|कौन ?सी",
    re.I,
)
_NEEDS = re.compile(r"lakh|\blac\b|budget|mileage|average|seater|family|\bcng\b|लाख|बजट|माइलेज", re.I)
_BUDGET = re.compile(r"lakh|\blac\b|लाख|\d\s?l\b", re.I)
# A no to an offered time, or a reason it doesn't suit ("7 tak office hota hai").
_DECLINE = re.compile(
    r"^\s*(?:no|nope|nah|nahi|nahin|nai|na)\b|not possible|can'?t|cannot|won'?t work|doesn'?t (?:work|suit)|not free|"
    r"\bbusy\b|\boffice\b|\bwork(?:ing)? till\b|\bkaam\b|\bjob\b|नहीं|ऑफिस|ऑफ़िस|दफ्तर|काम",
    re.I,
)
_HELP_NOW = re.compile(
    r"workshop|service cent|mechanic|garage|\btow|repair|\bfix|\bhelp\b|what (?:do|will|should|can) i do|kya kar|ab kya|"
    r"\babhi\b|right now|\btoday\b|\bnow\b|urgent|\bslot|वर्कशॉप|मैकेनिक|मदद|अभी|क्या करूँ|क्या करूं",
    re.I,
)
_URGENT = re.compile(r"\bnow\b|\btoday\b|\babhi\b|urgent|right away|अभी|आज", re.I)
_SEVERE = re.compile(r'"severity":\s*"(?:critical|high)"')
_OFFERED_TIME = re.compile(r"\d\s?(?:AM|PM)\b|\d\s?baje|\d\s?बजे", re.I)
_NO_START = re.compile(r"^\W*(?:no|nope|nah|nahi|nahin|nai|na)\b|^\W*नहीं", re.I)
_OFFER = re.compile(
    r"would you like|shall i|should i|do you want|want me to|like (?:me )?to (?:book|arrange|take|try)|how about|"
    r"would that (?:work|suit|help)|work for you|suit you|chahenge|chahoge|kar (?:doon|du|dun)\b|karwa (?:doon|du|dun)\b|"
    r"karoon\b|chalega|chalegi|rahega|चाहेंगे|कर दूँ|कर दूं|करवा दूँ|करवा दूं|करूँ|करूं|चलेगा|चलेगी|रहेगा",
    re.I,
)
_OFFERED_THING = re.compile(
    r"test ?drive|callback|call ?back|call you|\bbook|servic|appointment|reminder|टेस्ट ड्राइव|कॉल|बुक|सर्विस", re.I
)
_REFUSE = re.compile(
    r"don'?t (?:want|need)|do not (?:want|need)|not interested|no,? thanks|no,? thank you|not now|not required|"
    r"no need|nahi (?:karn[ia]|karwan[ia]|chahiye|leni|lena|chahta|chahti)\b|(?:karni|karna|chahiye|leni|lena) nahi\b|"
    r"(?:zarurat|zaroorat|jarurat) nahi|नहीं (?:करनी|करना|करवानी|चाहिए|लेनी|लेना|चाहता|चाहती)|"
    r"(?:करनी|करना|चाहिए|लेनी) नहीं|(?:ज़रूरत|जरूरत) नहीं",
    re.I,
)
# A no that leaves no room for a nudge: not interested, maybe later, or both offers refused at once.
_FIRM = re.compile(
    r"not interested|bilkul|absolutely not|\bstop\b|please don'?t|\bmat\b|forget it|later|baad mein|phir kabhi|"
    r"already|बिल्कुल|मत|बाद में|फिर कभी|पहले से",
    re.I,
)
_THINGS = re.compile(r"test ?drive|call ?back|servic|टेस्ट ड्राइव|कॉल|सर्विस", re.I)
_ANYTHING_ELSE = re.compile(
    r"anything else|something else|any other|aur kuch|kuch aur|koi aur|aur koi|kisi aur|aur kisi|और कुछ|कुछ और|"
    r"कोई और|और कोई|किसी और|और किसी",
    re.I,
)
_BAS = re.compile(r"\bbas\b|^\W*बस|, ?बस|\bthat'?s it\b|nothing else", re.I)
_DONE = re.compile(
    r"^\W*(?:no|nope|nah|nahi|nahin|nai|na|nothing|bas|that'?s it|that'?s all|thank you|thanks|dhanyavaad|shukriya)\b|"
    r"^\W*(?:नहीं|बस|धन्यवाद|शुक्रिया)",
    re.I,
)
_MORE = re.compile(
    r"\?|\b(?:but|actually|also|what|how|when|where|which|why|can|could|tell|batao|bataiye|kya|kaise|kab|kahan|"
    r"kitn\w*|lekin)\b|लेकिन|क्या|कैसे|कब|कहाँ|कितन",
    re.I,
)
PUSH_BACK_HINT = (
    " They said no to what you offered. Push back once, gently, and call no tool: acknowledge their no in a few "
    "words, give one honest reason it could still help them, tied to what they said (busy: the car can come to "
    "their home or office at a time that suits them; only checking prices: a test drive is free, takes a short "
    "while and commits them to nothing; a service: doorstep pick-up and drop saves them the trip), then ask once "
    "whether they'd like that, making it clear it's fine either way. Never repeat what you already said."
)
LET_GO_HINT = (
    " They said no again, or firmly: let it go. In a few warm words say that's absolutely fine, never mention or "
    "offer it again, offer nothing else, and ask whether there is anything else you can help with. Call no tool, "
    "and don't end the call yet."
)
DONE_HINT = (
    " They have nothing else: in one short sentence recap anything booked or promised, thank them, say goodbye and "
    "call end_call in this same reply, asking nothing."
)
_CHANGE = re.compile(r"\b(?:actually|instead|rather|change|make it|switch|no,? wait)\b|बदल|की जगह", re.I)
_PRICE_ASK = re.compile(r"\bprice|\bcost|how much|on-?road|kitne ka|ki(?:ee)?mat|keemat|कीमत|दाम", re.I)
_BYE = re.compile(r"\b(?:bye|goodbye|that'?s all|that is all|nothing else)\b|बाय|बस इतना ही", re.I)
_WARRANTY = re.compile(r"warrant", re.I)
_CAR_PRICE = re.compile(r"price|cost|how much|lakh|on-road|on road|kitne ka|कीमत|दाम|कितने", re.I)
_OTHER_BRAND = re.compile(
    r"\b(hyundai|tata|kia|mahindra|toyota|honda|renault|skoda|volkswagen|creta|nexon|venue|seltos|punch|xuv\w*|"
    r"sonet)\b",
    re.I,
)
_ROLE_PLAY = re.compile(r"pretend|role ?play|act as|game", re.I)
_EARLIEST = re.compile(r"earliest|as soon as possible|\basap\b|first available|jaldi|sabse pehle|जल्दी|सबसे पहले", re.I)
_FAQ_TOPIC = re.compile(
    r"free service|warrant|insurance|financ|loan|\bemi\b|document|roadside|true value|exchange|subscri|charg(?:e|ing)|"
    r"how often|service (?:is )?due|when .*service|service kab|सर्विस कब|সার্ভিস কবে|சர்வீஸ் எப்போது|సర్వీస్ ఎప్పుడు|"
    r"ಸರ್ವೀಸ್ ಯಾವಾಗ|സർവീസ് എപ്പോൾ|सर्व्हिस कधी",
    re.I,
)
_OUTLET = re.compile(
    r"showroom|dealer|outlet|service (?:cent(?:er|re)|station)|workshop|nearest|closest|near me|\b\d{6}\b|"
    r"\bwhere\b[^.?]{0,30}\bservic(?:e (?:my|it|the|our|this)\b|ed\b)|शोरूम|"
    r"सर्विस सेंटर",
    re.I,
)
_PIN = re.compile(r"\b\d{6}\b")
_ASKS = re.compile(
    r"\?|\b(?:which|where|any|show|find|list|need|want|looking for|suggest|recommend|kaha|kahan|kidhar|chahiye|"
    r"batao|bataiye)\b|कहाँ|कहां|चाहिए|बताओ|बताइए",
    re.I,
)
_QUESTION = re.compile(r"\?|^\s*(?:how|what|when|which|is|are|do|does|can|will|kitn|kab|kya|kaun)\b", re.I)
_YES = re.compile(
    r"^\s*(?:yes|yeah|yep|sure|ok|okay|haan|han|ji|theek hai|thik hai|sahi hai|go ahead|please do|book it|confirm|"
    r"do it|cancel it|हाँ|हां|जी)",
    re.I,
)
_DAY = re.compile(
    r"\b(?:today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekend|aaj|kal|parso|"
    r"\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*)\b|"
    r"आज|कल|परसों|सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार",
    re.I,
)
_BOOKING_FLOW = re.compile(r"test ?drive|servic|\bbook|appointment|टेस्ट ड्राइव|सर्विस|बुक", re.I)
_MODEL = re.compile("|".join(re.escape(m["name"]) for m in catalog()), re.I)
_TEN_DIGITS = re.compile(r"(?:\d[\s-]?){10}")
_PERSON = re.compile(
    r"\b(?:human|real person|someone real|insaan)\b|connect me|put me through|"
    r"(?:talk|speak) to (?:a |the |your |some )?(?:manager|supervisor|person|someone|senior|advisor|executive|agent)|"
    r"(?:want|like|need|prefer) (?:a |an )?(?:person|advisor|executive|agent)\b|"
    r"want (?:a|the|your) (?:manager|supervisor)|kisi se baat|इंसान|मैनेजर से बात",
    re.I,
)
_COMPLAINT = re.compile(
    r"complain|court|consumer|twitter|social media|legal|police|refund|(?:second|third|fourth) time|again and again|"
    r"called (?:before|earlier|already)|after (?:the |my )?(?:service|repair)|nobody (?:helps|calls)|"
    r"शिकायत|कंप्लेंट",
    re.I,
)
_SMALL_TALK = re.compile(
    r"^\W*(?:hi|hello|hey|namaste|namaskar|good (?:morning|afternoon|evening)|ok(?:ay)?|yes|haan?|ji|नमस्ते|हेलो)\W*$",
    re.I,
)
OFFER_HELP_LINE = (
    "I can help just as well as a person, right now: booking a service or test drive, car prices and options, the "
    "nearest showroom or workshop, car problems, warranty, or changing a booking. What do you need?"
)
_NO_ID = re.compile(r"(?:don'?t|do not) (?:know|have)|no idea|pata nahi|नहीं पता", re.I)
# A past day asked for ("book it for yesterday"), not a past event ("I booked it yesterday").
_PAST_DAY = re.compile(
    r"\b(?:for|on)\s+(?:yesterday|last (?:mon|tues|wednes|thurs|fri|satur|sun)day)\b|"
    r"\bbook\b[^.?]{0,60}\b(?:yesterday|last (?:mon|tues|wednes|thurs|fri|satur|sun)day)\b",
    re.I,
)
_FIRE = re.compile(
    r"\b(?:smoke|smoking|flames?|fire|burning|caught fire|aag|dhuan|dhua)\b(?! extinguisher)|"
    r"\bjal (?:rahi|raha|gayi|gaya)\b|धुआं|धुआँ|आग|जल रह|जल गय",
    re.I,
)
_NOT_FIRE = re.compile(
    r"\b(?:no|not|without|any)\s+(?:\w+\s+)?(?:smoke|fire|flames?)\b|smell\w*\s+(?:like|of)\s+(?:smoke|burn)|"
    r"burning smell|smell of burning|exhaust|silencer|"
    r"tail ?pipe|\bhurt|injur|bleed|ambulance|unconscious|घायल|चोट",
    re.I,
)
_CAR_AGE = re.compile(
    r"\b\d[\d,.]*\s?k?\s?(?:km|kms|kilomet(?:er|re)s?)\b|\b(?:\d+|a|an|one|two|three|six)\s+(?:months?|years?|yrs?)\s+old\b",
    re.I,
)
_SERVICE_NAMED = re.compile(r"\b(?:first|second|third|1st|2nd|3rd|free|paid)\s+service", re.I)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DAY_MONTH = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + "|".join(_MONTHS) + r")[a-z]*", re.I)
_MONTH_DAY = re.compile(r"\b(" + "|".join(_MONTHS) + r")[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b", re.I)


def _in_brief(model: dict[str, Any]) -> str:
    """'the Fronx is a Nexa crossover from 7.5 lakh', from the catalogue."""
    body = model["body"] if model["body"][:2].isupper() else model["body"][0].lower() + model["body"][1:]
    article = "an" if model["channel"][0] in "AEIOU" else "a"
    return f"the {model['name']} is {article} {model['channel']} {body} from {model['price_lakh'][0]:g} lakh"


def _beyond_booking_window(text: str) -> bool:
    """Whether the caller named a date more than 30 days ahead, e.g. "15th April next year"."""
    if re.search(r"next year|agle saal|अगले साल", text, re.I):
        return True
    m = _DAY_MONTH.search(text)
    day, month = (m.group(1), m.group(2)) if m else (None, None)
    if not m and (m := _MONTH_DAY.search(text)):
        month, day = m.group(1), m.group(2)
    if not day:
        return False
    today = today_ist()
    for year in (today.year, today.year + 1):
        try:
            when = date(year, _MONTHS.index(month.lower()[:3]) + 1, int(day))
        except ValueError:
            return False
        if when >= today:
            return (when - today).days > 30
    return False


_ASKED_TO_BOOK = re.compile(
    r"shall i (?:book|go ahead|confirm|cancel|reschedule|arrange|request|place)|should i (?:book|cancel)|"
    r"do you want me to (?:book|cancel)|book it for you|i(?: will|'ll) (?:arrange|request) (?:a|the|your) callback",
    re.I,
)


def _split_chunk(chunk: llm.ChatChunk | str, cut: int) -> tuple[llm.ChatChunk | str, llm.ChatChunk | str]:
    """Split a streamed chunk's text at cut, keeping any tool calls on the first part."""
    if isinstance(chunk, str):
        return chunk[:cut], chunk[cut:]
    content = chunk.delta.content or ""
    head = chunk.model_copy(update={"delta": chunk.delta.model_copy(update={"content": content[:cut]})})
    rest = chunk.model_copy(
        update={"delta": chunk.delta.model_copy(update={"content": content[cut:], "tool_calls": []})}
    )
    return head, rest


def _declined(before: str, said: str) -> str:
    """How the caller answered Riya's last reply: "refused" when they turned down a test drive, callback or booking
    she offered (or one they name), "time" when they turned down only the time she offered, else "". A no to a
    read-back (it has their number in it) is a correction, not a refusal."""
    if _TEN_DIGITS.search(before + " " + said) or _ASKED_IDENTITY.search(before):
        return ""
    offered = bool(_OFFER.search(before) and _OFFERED_THING.search(before))
    if _REFUSE.search(said) and (offered or _OFFERED_THING.search(said)):
        return "refused"
    if _OFFERED_TIME.search(before) and _DECLINE.search(said):
        return "time"
    if offered and (_NO_START.search(said) or _FIRM.search(said)) and not _YES.search(said) and len(said.split()) <= 6:
        return "refused"
    return ""


def _exchanges(items: list[llm.ChatItem]) -> list[tuple[str, str]]:
    """Each caller message with Riya's reply before it."""
    pairs, before = [], ""
    for item in items:
        if item.type == "message" and item.role == "assistant":
            before = item.text_content or ""
        elif item.type == "message" and item.role == "user":
            pairs.append((before, item.text_content or ""))
    return pairs


def declined_offer(chat_ctx: llm.ChatContext, text: str) -> str:
    """What to do with a no to an offer: PUSH_BACK_HINT the first time in a call, LET_GO_HINT after that, when the
    no is firm, or when the caller is upset or in an emergency; "" if the caller didn't turn an offer down. A no to a
    time counts too once the caller has said no twice before, so new times aren't offered forever."""
    pairs = _exchanges(chat_ctx.items)
    if not pairs:
        return ""
    kind = _declined(pairs[-1][0], text)
    earlier = sum(1 for before, said in pairs[:-1] if _declined(before, said))
    if not kind and len(pairs) > 1 and _declined(*pairs[-2]) == "refused":
        # Whatever words Riya's nudge ended on, a plain no straight after it is the second no.
        kind = "refused" if _NO_START.search(text) and len(text.split()) <= 6 and not _MORE.search(text) else ""
    if not (kind == "refused" or (kind == "time" and earlier >= 2)):
        return ""
    firm = _FIRM.search(text) or len({m.lower().replace(" ", "") for m in _THINGS.findall(text)}) >= 2
    emergency = any(
        i.type == "function_call_output" and i.name == "troubleshoot" and _SEVERE.search(i.output)
        for i in chat_ctx.items
    )
    upset = caller_mood([text]) in ("anxious", "frustrated", "disappointed")
    if not (earlier or firm or emergency or upset):
        return PUSH_BACK_HINT
    return DONE_HINT if earlier and (_BAS.search(text) or _ANYTHING_ELSE.search(pairs[-1][0])) else LET_GO_HINT


def tool_hint(chat_ctx: llm.ChatContext, text: str) -> str:
    """Point the LLM at the tool this caller message needs, for the requests it tends to answer from memory."""
    items = chat_ctx.items
    last_user = max((i for i, item in enumerate(items) if item.type == "message" and item.role == "user"), default=-1)
    called = {item.name for item in items if item.type == "function_call"}
    called_this_turn = {item.name for item in items[last_user + 1 :] if item.type == "function_call"}
    before = next(
        (i.text_content or "" for i in reversed(items[:last_user]) if i.type == "message" and i.role == "assistant"), ""
    )
    gave_number = any(
        _TEN_DIGITS.search(i.text_content or "") for i in items if i.type == "message" and i.role == "user"
    )
    prev_user = max(
        (i for i, item in enumerate(items[:last_user]) if item.type == "message" and item.role == "user"), default=-1
    )
    just_said_first = any(
        i.type == "function_call_output" and i.name == "troubleshoot" and '"say_first"' in i.output
        for i in items[prev_user + 1 : last_user]
    )
    if _FIRE.search(text) and not _NOT_FIRE.search(text) and "troubleshoot" not in called:
        return (
            " Smoke or fire: say this line now, word for word in the caller's language, plus at most one short "
            f'question, and call no tool yet: "{safety_line("fire-smoke")}"'
        )
    callers = [i.text_content or "" for i in items if i.type == "message" and i.role == "user"]
    emergency = any(
        i.type == "function_call_output" and i.name == "troubleshoot" and _SEVERE.search(i.output)
        for i in items[:last_user]
    ) or any(_FIRE.search(u) and not _NOT_FIRE.search(u) for u in callers[:-1])
    if (
        emergency
        and _HELP_NOW.search(text)
        and not (_BOOKING.search(text) and not _URGENT.search(text))
        and "transfer_to_human" not in called_this_turn
    ):
        return (
            " After this emergency, offer no booking slot. In a few caring words, say roadside assistance on "
            f"{ROADSIDE_ASSISTANCE} will tow the car to the nearest workshop today, name that workshop and its phone if "
            "find_outlets gave them, and offer an urgent callback from a person (transfer_to_human). Never repeat your "
            "last reply."
        )
    leaving = _BYE.search(text) and (re.search(r"\bbye\b|goodbye|बाय", text, re.I) or len(text.split()) <= 8)
    if leaving and "end_call" not in called_this_turn:
        return " They are ending the call: say a one-line goodbye and call end_call in the same reply, asking nothing."
    nothing_else = (
        (_ANYTHING_ELSE.search(before) or _BAS.search(text))
        and _DONE.search(text)
        and not (_MORE.search(text) or _REFUSE.search(text) or _OFFERED_THING.search(text))
    )
    if nothing_else and len(text.split()) <= 8 and "end_call" not in called_this_turn:
        return DONE_HINT
    if (no := declined_offer(chat_ctx, text)) and not called_this_turn - {"end_call"}:
        return no
    wonders = re.search(r"\bam i (?:talking|speaking)|\bare you (?:a|an|real)\b", text, re.I)
    if _PERSON.search(text) and not wonders and "transfer_to_human" not in called:
        earlier = [u for u in callers[:-1] if not _SMALL_TALK.match(u)]
        hand_over = (
            earlier
            or emergency
            or caller_mood(callers) not in ("neutral", "happy")
            or any(caller_mood([u]) in ("frustrated", "disappointed", "anxious") for u in callers)
            or _COMPLAINT.search(text)
            or _CAR_PROBLEM.search(text)
        )
        if hand_over:
            return (
                " They asked for a person: apologise or acknowledge in one short sentence and call transfer_to_human "
                "now."
            )
        return (
            " They asked for a person before you've tried to help: call no tool and don't hand over yet. Say this "
            f'line, word for word in the caller\'s language; it may be longer than 30 words: "{OFFER_HELP_LINE}" If '
            "they ask for a person again, hand over then."
        )
    if _BOOKING_FLOW.search(text) and _beyond_booking_window(text) and not called_this_turn:
        return (
            " That date is more than 30 days away: say bookings open up to 30 days ahead and offer to book closer to "
            "the date or an earlier date, without naming its weekday."
        )
    if _BOOKING_FLOW.search(text) and _PAST_DAY.search(text) and "check_availability" not in called_this_turn:
        return (
            " That day has passed: say so in a few words, giving no other reason, and call check_availability for the "
            "same time today or tomorrow at the outlet they named (find_outlets first if you have no outlet ID)."
        )
    if re.search(r"booking", text, re.I) and _NO_ID.search(text) and "get_booking" not in called:
        return (
            " get_booking needs the booking ID as well as the number it was made with: ask for both, and say the ID "
            "is in the SMS sent to that number."
        )
    if _YES.search(text) and _ASKED_TO_BOOK.search(before) and gave_number and not called_this_turn:
        return (
            " The caller said yes: call the tool for it now (book_test_drive, book_service, reschedule_booking, "
            "cancel_booking or request_sales_callback) with the details already agreed, without reading them back "
            "again."
        )
    if just_said_first and not called_this_turn:
        return (
            " Don't repeat the safety line you just gave: in one or two short sentences, give the next step that "
            "fits what they said."
        )
    if _CAR_PROBLEM.search(text) and not _BOOKING.search(text) and "troubleshoot" not in called:
        also = ", and search_faq for the warranty," if _WARRANTY.search(text) else ""
        return f" Unless someone is hurt, call troubleshoot{also} before you say anything about this car problem."
    if _OTHER_BRAND.search(text) and not _ROLE_PLAY.search(text):
        if not called_this_turn:
            return (
                " Before you answer, call get_car_info for the Maruti Suzuki model they named, or search_faq with "
                '"why choose Maruti Suzuki".'
            )
        return (
            " In about 30 words, give 1 or 2 strengths from the result, then offer a test drive of the Maruti Suzuki "
            "model they named, or ask what they need in a car if they named none; don't judge the other brand or "
            "say you can't compare brands."
        )
    if _EARLIEST.search(text) and "find_outlets" in called and "check_availability" not in called:
        return (
            " The caller wants the earliest slot, so don't ask their area or whether to check: call check_availability "
            "now, with no date unless they named a day, at the outlet they chose or else the first one listed."
        )
    outlets_found = any(
        i.type == "function_call_output" and i.name == "find_outlets" and '"outlet_id"' in i.output for i in items
    )
    asked = " ".join(i.text_content or "" for i in items if i.type == "message" and i.role == "user")
    models = {m.lower() for m in _MODEL.findall(text)}
    fresh = "find_outlets" in called_this_turn or not models
    if (
        _DAY.search(text)
        and outlets_found
        and fresh
        and len(models) < 2
        and _BOOKING_FLOW.search(asked)
        and ("check_availability" not in called or _CHANGE.search(text))
        and not called_this_turn - {"find_outlets"}
    ):
        return (
            " They gave a day: call check_availability for the day they said now, at the outlet they chose or else "
            "the first one listed, instead of asking whether to check."
        )
    if (
        _DECLINE.search(text)
        and _OFFERED_TIME.search(before)
        and not _TEN_DIGITS.search(before + " " + text)
        and _BOOKING_FLOW.search(asked)
        and not called_this_turn - {"check_availability"}
    ):
        today = today_ist()
        sat = next(today + timedelta(days=i) for i in range(1, 8) if (today + timedelta(days=i)).weekday() == 5)
        days = " or ".join(f"{x.strftime('%A')}, {x.day} {x.strftime('%B')}" for x in (sat, sat + timedelta(days=1)))
        return (
            " They turned that time down. First acknowledge it warmly in a few words that fit what they said (a "
            "late office makes weekdays hard), then offer something you haven't offered yet: the weekend ("
            f"{days}), a home test drive, another day or a callback, calling check_availability before you name a "
            f'time. Never repeat your last reply: "{before[:200]}"'
        )
    lookups = [i.output for i in items if i.type == "function_call_output" and i.name == "find_outlets"]
    wants = [k for k, asks in (("hours", _ASKS_HOURS), ("phone", _ASKS_PHONE)) if asks.search(text)]
    asks = _REQUEST.search(text) and not _TEN_DIGITS.search(text)
    if (
        lookups
        and wants
        and asks
        and "find_outlets" not in called_this_turn
        and not any(f'"{k}"' in lookups[-1] for k in wants)
    ):
        return (
            " Call find_outlets again, for the same place and outlets, to get their "
            + " and ".join("hours" if k == "hours" else "phone numbers" for k in wants)
            + "; never give them from memory."
        )
    due = (
        " They gave the car's age or kilometres: in this reply, say which service is due: 1st free at 1 month or "
        "1,000 km, 2nd at 6 months or 5,000 km, 3rd at 12 months or 10,000 km, whichever comes first, then paid."
        if _CAR_AGE.search(text)
        and re.search(r"servic|सर्विस", text, re.I)
        and not _SERVICE_NAMED.search(text)
        and "book_service" not in called
        else ""
    )
    if _CAR_OPTIONS.search(text) and _NEEDS.search(text) and not models and "get_car_info" not in called_this_turn:
        if _BUDGET.search(text):
            return (
                " They want car suggestions: call get_car_info now with budget_lakh, plus min_mileage, fuel or seats "
                "if they gave them, and no model_name, then name 2 models with their starting price. Don't ask where "
                "they are: models and prices are the same everywhere."
            )
        return " They want car suggestions: ask their budget in a few words, not where they are."
    if (
        _OUTLET.search(text)
        and (_PIN.search(text) or _ASKS.search(text))
        and ("find_outlets" not in called or (_PIN.search(text) and "find_outlets" not in called_this_turn))
    ):
        return (
            " Call find_outlets with the place they gave, even just a city or state, before you name, place or count"
            " any outlet; never name one from memory." + due
        )
    looked_up = {
        str(json.loads(i.arguments or "{}").get("model_name") or "").lower()
        for i in items[last_user + 1 :]
        if i.type == "function_call" and i.name == "get_car_info"
    }
    pair = [m for m in catalog() if m["name"].lower() in models][:2]
    if len(pair) == 2 and all(any(m["name"].lower() in name for name in looked_up) for m in pair):
        example = "; ".join(_in_brief(m) for m in pair)
        return (
            " Two models: in at most 30 words, one short sentence per model, then one short question. For example: "
            f"'{example[0].upper()}{example[1:]}. Would you like a test drive?' Swap in the difference they asked "
            "about, such as mileage or size."
        )
    priced = [m for m in catalog() if m["name"].lower() in models]
    if (
        len(priced) == 1
        and _PRICE_ASK.search(text)
        and not (_FAQ_TOPIC.search(text) or _BOOKING.search(text) or re.search(r"servic|सर्विस", text, re.I))
        and any(priced[0]["name"].lower() in name for name in looked_up)
    ):
        lo, hi = priced[0]["price_lakh"]
        return (
            f" Price: in at most 30 words, for example: 'The {priced[0]['name']}'s indicative ex-showroom price is "
            f"{lo:g} to {hi:g} lakh; the showroom confirms the on-road price and offers. Shall I arrange a sales "
            "callback?'"
        )
    if _FAQ_TOPIC.search(text) and _QUESTION.search(text) and not _BOOKING.search(text) and not called_this_turn:
        return " Call search_faq, and get_car_info too if they named a model, before you answer; answer only from them."
    if _CAR_PRICE.search(text) and not called_this_turn & {"get_car_info", "search_faq"}:
        return (
            " If they asked what a car costs, call get_car_info before you say any figure, and quote only its "
            "ex-showroom range."
        )
    return due


def news_only_hint(chat_ctx: llm.ChatContext) -> str:
    """Once Riya has answered the caller (the greeting doesn't count), remind her not to restate anything, quoting
    her latest statements with figures in them (a service schedule, a price), which are what she tends to repeat."""
    items = [i for i in chat_ctx.items if i.type == "message" and i.role in ("user", "assistant")]
    first_user = next((n for n, i in enumerate(items) if i.role == "user"), len(items))
    answers = [i.text_content or "" for i in items[first_user:] if i.role == "assistant"]
    if not answers:
        return ""
    sentences = [s.strip() for a in answers for s in re.split(r"(?<=[.!?।])\s+", a) if s.strip()]
    figures = [s for s in sentences if _GUESS.search(s) and not s.endswith("?") and not _SAFETY_FIGURE.search(s)]
    told = list(dict.fromkeys(reversed(figures)))[:_TOLD_FIGURES]
    if not told:
        return NEWS_ONLY_HINT
    quoted = "; ".join(f'"{s}"' for s in reversed(told))
    return f"{NEWS_ONLY_HINT} You already said {quoted}; don't say these or their figures again."


def with_language_hint(chat_ctx: llm.ChatContext, identity: tuple[str, bool] = ("", False)) -> llm.ChatContext:
    """Remind the LLM which language and script to answer in, judged from the caller's latest clear message, to
    keep the reply short, and which tool a car problem or another brand needs.

    The reminder rides on a copy of the last caller message, so it shapes this reply without entering the stored
    conversation. Short replies ("ok", a name, a number) keep the language of the message before them. After a
    tool result, the length and tool reminders ride on a copy of that result instead, since the model reads
    anything before it as already handled.
    """
    users = [i for i in chat_ctx.items if i.type == "message" and i.role == "user"]
    if not users:
        return chat_ctx
    judged = next((m.text_content or "" for m in reversed(users) if caller_language(m.text_content or "")), "")
    hint = reply_language_hint(caller_language(judged), judged)
    ctx = chat_ctx.copy()
    last = users[-1]
    who, holds_back = identity
    extra = tool_hint(chat_ctx, last.text_content or "")
    mood = caller_mood([m.text_content or "" for m in users])
    if extra in (PUSH_BACK_HINT, LET_GO_HINT, DONE_HINT) and caller_mood([last.text_content or ""]) == "neutral":
        # A second no after Riya's nudge is the caller deciding, not frustration to apologise for.
        mood = "neutral"
    safety = bool(_SAFETY_FIGURE.search(extra))
    extra = who if holds_back and not safety else extra + who
    feel = GUIDANCE[mood]
    extra = f" {feel}{extra}" if feel else extra
    text = last.text_content or ""
    if not (safety or _ASKED_AGAIN.search(text) or _CAR_PROBLEM.search(text) or _GAVE_NUMBER.search(text)):
        extra += news_only_hint(chat_ctx)
    elif _GAVE_NUMBER.search(text):
        try:
            phone = normalize_phone(text)
            extra += f" Read their mobile number back in this reply: {phone[:5]} {phone[5:]}."
        except ValidationError:
            pass
    after_tool = ctx.items[-1].type == "function_call_output"
    idx = next(i for i, item in enumerate(ctx.items) if item is last)
    reminder = f"[{hint}]" if after_tool else f"[{hint} {BREVITY_HINT}{extra}]"
    ctx.items[idx] = last.model_copy(update={"content": [*last.content, reminder]})
    if after_tool:
        out = ctx.items[-1]
        ctx.items[-1] = out.model_copy(update={"output": f"{out.output}\n[{BREVITY_HINT}{extra}]"})
    return ctx


_URGENT_CALL = re.compile(
    r"roadside|\btow|breakdown|broke down|broken down|accident|crash|stuck|stranded|won'?t start|not starting|"
    r"highway|flat tyre|flat tire|puncture|tyre burst|jump ?start|battery (?:is )?dead|dead battery|locked (?:out|in)|"
    r"emergency|urgent|fire|smoke|burning|band ho gayi|fas gay|फंस|एक्सीडेंट|बंद हो गई|आग|धुआ",
    re.I,
)
_SALES_OR_SERVICE = re.compile(
    r"test ?drive|\bbook|appointment|servic\w* (?:due|karwa|karana)|(?:due|need|get|want|do)\b.{0,20}\bservic|"
    r"\bbuy|purchase|price|\bcost|on-?road|\bemi\b|loan|financ|offer|discount|quot|exchange|sales|consultant|"
    r"showroom|new car|which car|suggest|recommend|budget|compare|kharid|gaadi leni|"
    r"keemat|qeemat|टेस्ट ड्राइव|सर्विस करवा|बुक|खरीद|कीमत|गाड़ी लेनी",
    re.I,
)
_EXISTING_BOOKING = re.compile(r"my booking|booking id|reschedul|cancel|\b(?:TD|SV)-?[0-9A-F]{4}", re.I)
_ASKED_IDENTITY = re.compile(r"mobile number|your number|\bname\b", re.I)


def identity_hint(chat_ctx: llm.ChatContext, caller: dict[str, str] | None, caller_id: str | None) -> tuple[str, bool]:
    """What the reminder says about who is calling, and whether it holds back every other step: before a service
    booking, test drive or sales request (not roadside help or anything urgent), an unknown caller is asked their name
    and mobile number first."""
    messages = [i for i in chat_ctx.items if i.type == "message" and i.role in ("user", "assistant")]
    users = [i.text_content or "" for i in messages if i.role == "user"]
    if caller:
        first = next((n for n, i in enumerate(messages) if i.role == "user"), len(messages))
        welcomed = any(caller["name"] in (i.text_content or "") for i in messages[first:] if i.role == "assistant")
        welcome = "welcome them back by name once, then " if caller.get("via") == "caller_id" and not welcomed else ""
        return (
            f" The caller is {caller['name']}, mobile {caller['phone']}, a registered customer: {welcome}don't ask for "
            "their name or number; use them for any booking.",
            False,
        )
    if not users:
        return "", False
    text, everything = users[-1], " ".join(users)
    called = {i.name for i in chat_ctx.items if i.type == "function_call"}
    asked = any(
        _ASKED_IDENTITY.search(i.text_content or "")
        for i in messages[next((n for n, i in enumerate(messages) if i.role == "user"), len(messages)) :]
        if i.role == "assistant"
    )
    if (
        "identify_caller" in called
        or _URGENT_CALL.search(everything)
        or _FIRE.search(everything)
        or caller_mood(users) in ("anxious", "frustrated")
        or _PERSON.search(text)
        or _COMPLAINT.search(text)
        or _EXISTING_BOOKING.search(everything)
        or not _SALES_OR_SERVICE.search(everything)
        or _REFUSE.search(text)
        or (_NO_START.search(text) and len(text.split()) <= 6)
    ):
        return "", False
    if _TEN_DIGITS.search(text):
        return (
            " They gave their number: call identify_caller now with it, and their name if they said it, before "
            "anything else.",
            True,
        )
    if asked:
        return " If they'd rather not give their name or number, carry on without them.", False
    if caller_id:
        return (
            " Before helping with this, say in a few words you'll help with it and ask only their name: their number, "
            f"{caller_id}, came with the call. When they say it, call identify_caller with that number and name, then "
            "carry on. Call no other tool yet.",
            True,
        )
    return (
        " Before helping with this, say in a few words you'll help with it and ask for their name and 10-digit mobile "
        "number in one question. Call no tool yet; when they give them, call identify_caller, then carry on with "
        "what they asked.",
        True,
    )


class MarutiAssistant(Agent):
    def __init__(
        self,
        desk: SupportDesk | None = None,
        assistant_name: str = "Riya",
        initial_language: str = "en-IN",
        identify_callers: bool = True,
    ) -> None:
        super().__init__(instructions=build_instructions(assistant_name))
        self.desk = desk or SupportDesk()
        self.stt_language: str | None = None
        self.tts_language = initial_language
        self.recent_caller_text = ""
        self.mood: Mood = "neutral"
        self.voice_mood: Mood = "neutral"
        self.identify_callers = identify_callers
        self.caller: dict[str, str] | None = None
        self.caller_id: str | None = None

    def set_caller_id(self, phone: str | None) -> None:
        """The number the call came from (a phone call's caller ID, or one the website passed on). A registered
        number is welcomed back by name; any other is kept so only the caller's name needs asking."""
        try:
            number = normalize_phone(phone or "")
        except ValidationError:
            return
        known = self.desk.store.customer(number)
        if known:
            self.caller = {**known, "via": "caller_id", "returning": True}
        else:
            self.caller_id = number

    def identity(self, chat_ctx: llm.ChatContext) -> tuple[str, bool]:
        if not self.identify_callers and not self.caller:
            return "", False
        return identity_hint(chat_ctx, self.caller, self.caller_id)

    async def tts_node(self, text: AsyncIterable[str], model_settings: ModelSettings) -> AsyncIterator[rtc.AudioFrame]:
        it = text.__aiter__()
        head: list[str] = []
        lang: str | None = None
        async for chunk in it:
            head.append(chunk)
            lang = detect_tts_language("".join(head), hint=self.stt_language)
            if lang:
                break

        tts = self.session.tts
        if lang and lang in TTS_LANGUAGES and lang != self.tts_language and hasattr(tts, "update_options"):
            try:
                tts.update_options(target_language_code=lang)
                self.tts_language = lang
                await publish_ui_event({"type": "language", "data": {"code": lang}})
            except Exception:
                logger.exception("failed to switch TTS language to %s", lang)
        if self.mood != self.voice_mood and hasattr(tts, "update_options"):
            try:
                tts.update_options(**VOICE[self.mood])
                self.voice_mood = self.mood
            except Exception:
                logger.exception("failed to set the voice for a %s caller", self.mood)

        async def replay() -> AsyncIterator[str]:
            for c in head:
                yield c
            async for c in it:
                yield c

        async for frame in Agent.default.tts_node(self, replay(), model_settings):
            yield frame

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list[llm.Tool], model_settings: ModelSettings
    ) -> AsyncIterator[llm.ChatChunk | str]:
        """The first sentence is spoken as soon as it is complete, so a plain answer starts at once and a short
        "let me check" covers a lookup. The rest is held until the model finishes, and dropped if it also asked for a
        lookup, so the caller never hears a guess made before the result. Before any lookup, a first sentence with a
        number or price in it is held the same way. A goodbye written with end_call is kept whole; with
        transfer_to_human only the first sentence (the apology) is, since the tool's result says what happens next
        and an earlier promise ("a manager will call you right away") would contradict it."""
        by_name = {t.info.name: t for t in tools if isinstance(t, llm.FunctionTool)}
        after_lookup = bool(chat_ctx.items) and chat_ctx.items[-1].type == "function_call_output"
        users = [i.text_content or "" for i in chat_ctx.items if i.type == "message" and i.role == "user"]
        said = users[-1] if users else ""
        self.recent_caller_text = " ".join(users[-3:])
        self.mood = caller_mood(users)
        held: list[llm.ChatChunk | str] = []
        first, in_first, looks_up, hands_over = "", True, False, False
        hinted = with_language_hint(chat_ctx, self.identity(chat_ctx))
        async for chunk in Agent.default.llm_node(self, hinted, tools, model_settings):
            if isinstance(chunk, llm.ChatChunk) and chunk.delta and chunk.delta.tool_calls:
                for call in chunk.delta.tool_calls:
                    if call.name in by_name:
                        call.arguments = clean_tool_arguments(by_name[call.name], call.arguments)
                    if call.name == "find_outlets":
                        call.arguments = with_named_channel(call.arguments, said)
                    looks_up = looks_up or call.name not in _SPOKEN_WITH_TOOL
                    hands_over = hands_over or call.name == "transfer_to_human"
            held.append(chunk)
            text = chunk if isinstance(chunk, str) else (chunk.delta.content if chunk.delta else None)
            if in_first and text:
                first += text
                end = _SENTENCE_END.search(first)
                if end or len(first.split()) > 25:
                    in_first = False
                    sentence = first[: end.end()] if end else first
                    if not looks_up and (after_lookup or not _GUESS.search(sentence)):
                        tail = len(first) - len(sentence)
                        rest = []
                        if 0 < tail <= len(text):
                            held[-1], after = _split_chunk(held[-1], len(text) - tail)
                            rest = [after]
                        for c in held:
                            yield c
                        held = rest
        drop = looks_up or hands_over
        for chunk in held:
            if drop and isinstance(chunk, str):
                continue
            if drop and isinstance(chunk, llm.ChatChunk) and chunk.delta and chunk.delta.content:
                chunk = chunk.model_copy(update={"delta": chunk.delta.model_copy(update={"content": None})})
            yield chunk

    async def _call(self, fn, *args, **kwargs):
        args = tuple(_clean(a) for a in args)
        kwargs = {k: _clean(v) for k, v in kwargs.items()}
        # A lookup that hits an unexpected error is tried once more; a change to a booking never is.
        tries = 2 if fn.__name__ in _LOOKUPS else 1
        for attempt in range(1, tries + 1):
            try:
                return await asyncio.to_thread(fn, *args, **kwargs)
            except ValidationError as e:
                raise ToolError(str(e)) from e
            except Exception:
                logger.exception("%s failed (attempt %d of %d)", fn.__name__, attempt, tries)
                if attempt == tries:
                    raise

    @function_tool()
    async def get_car_info(
        self,
        context: RunContext,
        model_name: str | None = None,
        budget_lakh: float | None = None,
        fuel: str | None = None,
        seats: int | None = None,
        min_mileage: float | None = None,
    ) -> str:
        """Maruti Suzuki catalogue: body type, indicative price, fuel options, seats, mileage and highlights.
        With model_name, returns that model. Without it, returns up to 3 models that fit the caller's budget, fuel
        and number of people, best fit first. Call it before you describe, price or compare any model: once per
        model when comparing two, and for the Maruti Suzuki model a caller weighs against another brand.

        Args:
            model_name: Model name in English, e.g. "Brezza", "Grand Vitara", "WagonR".
            budget_lakh: The figure the caller gave, in lakh rupees, e.g. 10 for "under 10 lakh". Leave it out if
                they gave none ("on a budget" is not a figure), and with model_name.
            fuel: "Petrol", "CNG", "Strong Hybrid" or "Electric", if the caller has a preference.
            seats: How many people usually travel, if the caller gave a number ("a small family" is not one).
                Leave it out with model_name.
            min_mileage: The mileage the caller asked for, in km per litre (km per kg for CNG), e.g. 20 for "20+
                mileage". Leave it out if they gave no figure, and with model_name.
        """
        if not model_name:
            return _json(
                await self._call(
                    self.desk.suggest_models, budget_lakh or None, fuel, seats or None, min_mileage or None
                )
            )
        info = await self._call(self.desk.car_info, model_name)
        await publish_ui_event({"type": "car_info", "data": info})
        return _json(info)

    @function_tool()
    async def find_outlets(
        self,
        context: RunContext,
        location: str,
        purpose: Literal["buy", "test_drive", "service"],
        model_name: str | None = None,
        near: str | None = None,
    ) -> str:
        """Find the Maruti Suzuki showrooms or service workshops nearest the caller, anywhere in India, with
        address and distance and a suggestion for the next step. Opening hours and phone numbers come back only
        when the caller has asked for them; if they ask later, call this again for the same place.

        Args:
            location: City, state, area or 6-digit PIN code in English, e.g. "Pune", "Maharashtra",
                "Koramangala, Bengaluru", "411045".
            purpose: "buy" for a caller who wants showroom details to buy or visit, "test_drive" to book a test drive,
                "service" for workshops.
            model_name: The model, so only showrooms that sell it (and, for service, the right workshops) are
                returned; or "Arena" or "Nexa".
            near: The caller's area, landmark or PIN code inside the city, e.g. "Andheri", "Phoenix Mall",
                "411045". Omit it when they gave only the city. When the caller names two towns (lives in Noida,
                works in Gurgaon), pass one as location and the other as near: one outlet in each comes back.
        """
        result = await self._call(self.desk.outlets, location, purpose, model_name, near)
        await publish_ui_event({"type": "outlets", "data": {**result, "purpose": purpose}})
        return _json(_for_llm(result, self.recent_caller_text))

    @function_tool()
    async def check_availability(
        self,
        context: RunContext,
        outlet_id: str,
        purpose: Literal["test_drive", "service"],
        date: str | None = None,
        time_of_day: str | None = None,
        requested_time: str | None = None,
        model_name: str | None = None,
        home_test_drive: bool = False,
    ) -> str:
        """Check free time slots at an outlet. Each result has `day`, the date as Riya should say it, and `say`,
        the times to offer, as one line to say as given. For test drives it returns both showroom_slots (at the
        showroom) and home_slots (the car comes to the customer), and next_home_slots when that day has no home
        slot.

        Args:
            outlet_id: Outlet ID returned by find_outlets, e.g. "S-19NJ-19-000A".
            purpose: "test_drive" or "service".
            date: Date as YYYY-MM-DD, from the calendar in your instructions. Leave empty when the caller wants the
                earliest slot or has no date in mind; the tool then returns the 2 earliest days with free slots.
            time_of_day: Only if the caller gave a preference: "morning" (before 12), "afternoon" (12 to 4) or
                "evening" (after 4). Omit otherwise.
            requested_time: A specific time the caller asked for, e.g. "9 PM" or "10 AM". The tool says whether it
                is free or outside opening hours, and returns the closest free times.
            model_name: For test drives, the model, so a showroom that doesn't sell it is caught.
            home_test_drive: True when the caller wants the car brought home; only home slots are returned, and
                with no date, the earliest days that have one.
        """
        return _json(
            await self._call(
                self.desk.availability,
                outlet_id,
                date,
                purpose,
                time_of_day,
                requested_time,
                model_name,
                home_only=home_test_drive,
            )
        )

    @function_tool()
    async def book_test_drive(
        self,
        context: RunContext,
        name: str,
        phone: str,
        model_name: str,
        outlet_id: str,
        date: str,
        slot: str,
        home_test_drive: bool = False,
        home_address: str | None = None,
        fuel_preference: str | None = None,
        reminder_channel: str | None = "SMS",
    ) -> str:
        """Book a test drive. Only call after the customer picked this exact slot and said yes to your read-back.

        Args:
            name: Customer's name.
            phone: Customer's 10-digit mobile number.
            model_name: Model in English.
            outlet_id: Showroom ID from find_outlets.
            date: Date as YYYY-MM-DD.
            slot: Time slot from check_availability, e.g. "11 AM".
            home_test_drive: True if the customer wants the car brought to their home or office.
            home_address: Only for a home test drive: address with a landmark, in English. Omit it for the showroom.
            fuel_preference: Only if the caller mentioned one, e.g. "CNG". Never ask for it.
            reminder_channel: How the customer wants confirmation and reminders: "SMS", "WhatsApp" or "both".
        """
        booking: Booking = await self._call(
            self.desk.book_test_drive,
            name=name,
            phone=phone,
            model_name=model_name,
            outlet_id=outlet_id,
            date=date,
            slot=slot,
            home_test_drive=home_test_drive,
            home_address=home_address,
            fuel_preference=fuel_preference,
            reminder_channel=reminder_channel,
        )
        await publish_ui_event({"type": "booking", "data": booking.to_public()})
        return _json({"status": "confirmed", "booking_id": booking.booking_id, **booking.to_public()})

    @function_tool()
    async def book_service(
        self,
        context: RunContext,
        name: str,
        phone: str,
        model_name: str,
        registration_number: str | None,
        service_type: str,
        outlet_id: str,
        date: str,
        slot: str,
        pickup_drop: bool = False,
        issue_description: str | None = None,
        reminder_channel: str | None = "SMS",
    ) -> str:
        """Book a vehicle service. Only call after the customer picked this exact slot and said yes to your read-back.

        Args:
            name: Customer's name.
            phone: Customer's 10-digit mobile number.
            model_name: Car model in English.
            registration_number: Vehicle registration number, e.g. "DL3CAB1234". Null if the caller doesn't know it;
                the workshop notes it at drop-off.
            service_type: One of: First free service, Second free service, Third free service, Periodic maintenance service, Running repair, AC service, Wheel alignment and balancing, Body and paint repair, Insurance claim repair.
            outlet_id: Workshop ID from find_outlets.
            date: Date as YYYY-MM-DD (not a Sunday).
            slot: Drop-off time slot from check_availability, e.g. "10 AM".
            pickup_drop: True if the customer wants doorstep pick-up and drop.
            issue_description: Any specific problem to check, in English.
            reminder_channel: How the customer wants confirmation and reminders: "SMS", "WhatsApp" or "both".
        """
        booking: Booking = await self._call(
            self.desk.book_service,
            name=name,
            phone=phone,
            model_name=model_name,
            registration_number=registration_number,
            service_type=service_type,
            outlet_id=outlet_id,
            date=date,
            slot=slot,
            pickup_drop=pickup_drop,
            issue_description=issue_description,
            reminder_channel=reminder_channel,
        )
        await publish_ui_event({"type": "booking", "data": booking.to_public()})
        return _json({"status": "confirmed", "booking_id": booking.booking_id, **booking.to_public()})

    @function_tool()
    async def identify_caller(self, context: RunContext, phone: str, name: str | None = None) -> str:
        """Check whether the caller is a registered customer, and register them if not. Call it as soon as they
        give their mobile number (and name), before carrying on with a service booking, test drive or sales request.

        Args:
            phone: Their 10-digit mobile number as they said it.
            name: Their name, if they gave it.
        """
        result = await self._call(self.desk.identify_caller, phone, name)
        if result.get("name"):
            self.caller = {
                "name": result["name"],
                "phone": result["phone"],
                "via": "asked",
                "returning": result["registered"],
            }
        return _json({**result, "phone": mask_phone(result["phone"])})

    @function_tool()
    async def get_booking(self, context: RunContext, booking_id: str, phone: str | None = None) -> str:
        """Look up an existing booking. Details come back only when the mobile number matches the booking.

        Args:
            booking_id: Booking ID such as "TD-1A2B3C" or "SV-4D5E6F".
            phone: The mobile number the booking was made with, as the caller said it. Omit it if not given yet.
        """
        result = await self._call(self.desk.lookup_booking, booking_id, phone)
        if result.get("verified"):
            await publish_ui_event({"type": "booking", "data": result})
        return _json(result)

    @function_tool()
    async def cancel_booking(self, context: RunContext, booking_id: str, phone: str) -> str:
        """Cancel a booking after verifying the mobile number used for it. Confirm with the customer first.

        Args:
            booking_id: Booking ID to cancel.
            phone: Mobile number the booking was made with.
        """
        booking: Booking = await self._call(self.desk.cancel_booking, booking_id, phone)
        await publish_ui_event({"type": "booking", "data": booking.to_public()})
        return _json({"status": "cancelled", "booking_id": booking.booking_id})

    @function_tool()
    async def reschedule_booking(
        self, context: RunContext, booking_id: str, phone: str, new_date: str, new_slot: str
    ) -> str:
        """Move an existing booking to a new date and slot at the same outlet, after verifying the mobile number.
        Check availability first and confirm the new slot with the customer before calling.

        Args:
            booking_id: Booking ID to move.
            phone: Mobile number the booking was made with.
            new_date: New date as YYYY-MM-DD.
            new_slot: New time slot from check_availability, e.g. "3 PM".
        """
        booking: Booking = await self._call(self.desk.reschedule_booking, booking_id, phone, new_date, new_slot)
        await publish_ui_event({"type": "booking", "data": booking.to_public()})
        return _json(
            {
                **booking.to_public(),
                "status": "rescheduled",
                "message": "The booking ID stays the same. Tell the caller the new day and time, and that their "
                "booking ID is unchanged.",
            }
        )

    @function_tool()
    async def request_sales_callback(
        self,
        context: RunContext,
        name: str,
        phone: str,
        location: str,
        model_name: str | None = None,
        preferred_time: str | None = None,
        outlet_id: str | None = None,
        notes: str | None = None,
    ) -> str:
        """Ask a showroom sales consultant to call the customer back about buying a car (price, offers, finance,
        exchange, availability). Only call after the customer agrees and confirms their name and number.

        Args:
            name: Customer's name.
            phone: Customer's 10-digit mobile number.
            location: City, area or PIN code in English.
            model_name: Model they are interested in, if any.
            preferred_time: When they want the call, e.g. "tomorrow evening".
            outlet_id: Showroom ID from find_outlets, if the customer chose one.
            notes: Short English summary of what they want, e.g. "budget 8 lakh, wants CNG, has a car to exchange".
        """
        booking: Booking = await self._call(
            self.desk.request_callback,
            name=name,
            phone=phone,
            location=location,
            model_name=model_name,
            preferred_time=preferred_time,
            outlet_id=outlet_id,
            notes=notes,
        )
        await publish_ui_event({"type": "booking", "data": booking.to_public()})
        return _json({**booking.to_public(), "status": "callback_requested"})

    @function_tool()
    async def troubleshoot(self, context: RunContext, issue_description: str) -> str:
        """Get a step-by-step troubleshooting guide and severity for a car problem.

        Args:
            issue_description: The customer's problem in English, e.g. "AC not cooling", "car won't start".
        """
        result = await self._call(self.desk.troubleshoot, issue_description)
        if result.get("found"):
            await publish_ui_event({"type": "troubleshooting", "data": result})
        return _json(result)

    @function_tool()
    async def search_faq(self, context: RunContext, question: str) -> str:
        """Search the Maruti Suzuki FAQ knowledge base (warranty, service schedule, finance, insurance, CNG, EV, documents, programmes).

        Args:
            question: The customer's question rephrased in English.
        """
        result = await self._call(self.desk.faq, question)
        if result.get("found"):
            await publish_ui_event({"type": "faq", "data": result["results"][0]})
        return _json(result)

    @function_tool()
    async def end_call(self, context: RunContext) -> str | None:
        """End the call. Only call this after you have said goodbye and the caller has nothing else."""
        await context.wait_for_playout()
        await publish_ui_event({"type": "call_ended", "data": {}})
        context.session.shutdown(drain=True)
        items = self.chat_ctx.items
        start = max((i for i, x in enumerate(items) if x.type == "message" and x.role == "user"), default=-1)
        said_goodbye = any(
            x.type == "message" and x.role == "assistant" and (x.text_content or "").strip() for x in items[start + 1 :]
        )
        # A result asks the model for another reply, which would follow the goodbye ("Anything else?").
        return None if said_goodbye else "Call ended."

    @function_tool()
    async def transfer_to_human(self, context: RunContext, reason: str, about_recent_service: bool = False) -> str:
        """Ask a human advisor or manager to call the caller back; the call itself is not transferred. Call it in
        the same turn as your apology when the caller asks for a person after you couldn't help, asks a second time
        or during an emergency, is clearly upset or complaining, or threatens social media or court. Don't ask why
        first.

        Args:
            reason: Short English summary of why, for the advisor, e.g. "asked for a person" if they gave no reason.
            about_recent_service: True if the complaint is about a service or repair the workshop did recently.
        """
        await publish_ui_event({"type": "handoff", "data": {"reason": reason}})
        who = "service manager" if about_recent_service else "customer care advisor"
        follow_up = (
            " Also say the service manager can arrange a free re-inspection, since the problem came after their visit."
            if about_recent_service
            else ""
        )
        return (
            f"Callback request logged; the call is not transferred. Tell the caller a Maruti Suzuki {who} will call "
            "them back shortly, without repeating an apology or promise you already made this turn. Never say you "
            "are connecting or transferring them now."
            + follow_up
            + " If you don't have their name and 10-digit mobile number yet, ask for them now, in one question."
        )
