from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

MAX_DAYS_AHEAD = 30

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_WORD_DIGITS = {
    "zero": "0",
    "oh": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "shunya": "0",
    "ek": "1",
    "do": "2",
    "teen": "3",
    "char": "4",
    "chaar": "4",
    "paanch": "5",
    "panch": "5",
    "chhe": "6",
    "che": "6",
    "saat": "7",
    "aath": "8",
    "nau": "9",
}


class ValidationError(ValueError):
    pass


def today_ist() -> date:
    return datetime.now(IST).date()


def spoken_date(d: date) -> str:
    """How Riya should say a date, e.g. "tomorrow, Thursday, 24 December"."""
    label = f"{d.strftime('%A')}, {d.day} {d.strftime('%B')}"
    offset = (d - today_ist()).days
    return {0: f"today, {label}", 1: f"tomorrow, {label}"}.get(offset, label)


def spoken_time(slot: str) -> str:
    """'16:00' -> '4 PM', '10:30' -> '10:30 AM'. Free text (e.g. a callback window) is returned as is."""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", slot.strip())
    if not m:
        return slot
    h, mins = int(m.group(1)), m.group(2)
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12} {suffix}" if mins == "00" else f"{h12}:{mins} {suffix}"


def normalize_slot(raw: str) -> str:
    """Accept '16:00', '4:00', '4 PM', '4pm', '4:30 p.m.' and return 'HH:MM' (24-hour)."""
    s = raw.strip().lower().replace(".", "")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", s)
    if not m:
        raise ValidationError(f"Could not understand the time '{raw}'. Pass a slot from check_availability.")
    h, mins, ampm = int(m.group(1)), m.group(2) or "00", m.group(3)
    if ampm == "pm" and h < 12:
        h += 12
    elif ampm == "am" and h == 12:
        h = 0
    if not (0 <= h <= 23 and 0 <= int(mins) <= 59):
        raise ValidationError(f"Could not understand the time '{raw}'. Pass a slot from check_availability.")
    return f"{h:02d}:{mins}"


def normalize_phone(raw: str) -> str:
    """Accept spoken/transcribed Indian mobile numbers ("98765 43210", "+91-98765-43210", "nine eight ...")."""
    text = raw.translate(_DEVANAGARI_DIGITS).lower()
    words = re.findall(r"[a-z]+|\d+", text)
    expanded: list[str] = []
    i = 0
    while i < len(words):
        w = words[i]
        if w in ("double", "triple") and i + 1 < len(words):
            nxt = _WORD_DIGITS.get(words[i + 1], words[i + 1] if words[i + 1].isdigit() else "")
            if len(nxt) == 1:
                expanded.append(nxt * (2 if w == "double" else 3))
                i += 2
                continue
        expanded.append(_WORD_DIGITS.get(w, w if w.isdigit() else ""))
        i += 1
    digits = "".join(expanded)
    for prefix in ("0091", "910", "91", "0"):
        if len(digits) == 10 + len(prefix) and digits.startswith(prefix):
            digits = digits[len(prefix) :]
            break
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValidationError(
            "That isn't a 10-digit Indian mobile number. Thank the caller by name, without repeating what they "
            "said, and ask for their 10-digit mobile number once more."
        )
    return digits


def mask_phone(phone: str) -> str:
    return f"{phone[:2]}XXXXXX{phone[-2:]}"


_DIGIT_RUN = re.compile(r"(?<!\d)(?:\+?91[\s-]*|0)?(?:\d[\s-]*){9}\d(?!\d)")
_NUMBER_WORD = r"(?:\d+|double|triple|plus|" + "|".join(sorted(_WORD_DIGITS, key=len, reverse=True)) + ")"
_SPOKEN_RUN = re.compile(rf"(?<!\w){_NUMBER_WORD}(?:[\s,.-]+{_NUMBER_WORD})+(?!\w)", re.I)


def mask_phones(text: str) -> str:
    """Mask every Indian mobile number in a transcript line, written or spoken ("98111 22333", "+91 98111 22333",
    "nine eight one one ..."), as 98XXXXXX33."""

    def masked(m: re.Match[str]) -> str:
        try:
            return mask_phone(normalize_phone(m.group()))
        except ValidationError:
            return m.group()

    return _SPOKEN_RUN.sub(masked, _DIGIT_RUN.sub(masked, text))


def parse_date(raw: str, *, allow_sunday: bool = True) -> date:
    """Parse an ISO date (YYYY-MM-DD) or 'today'/'tomorrow', and check it is bookable."""
    s = raw.strip().lower()
    today = today_ist()
    if s in ("today", "aaj"):
        d = today
    elif s in ("tomorrow", "kal"):
        d = today + timedelta(days=1)
    elif s in ("day after tomorrow", "parso", "parson"):
        d = today + timedelta(days=2)
    else:
        try:
            d = date.fromisoformat(s)
        except ValueError as e:
            raise ValidationError(f"Could not understand the date '{raw}'. Pass it as YYYY-MM-DD.") from e
    if d < today:
        raise ValidationError(
            f"{spoken_date(d)} ({d.isoformat()}) is in the past. Today is {spoken_date(today)}. Ask for a future date."
        )
    if d > today + timedelta(days=MAX_DAYS_AHEAD):
        raise ValidationError(
            f"Bookings open only up to {MAX_DAYS_AHEAD} days ahead. Say so, without naming a weekday for "
            f"{d.isoformat()}, and offer to book closer to the date or an earlier date."
        )
    if not allow_sunday and d.weekday() == 6:
        options = [x for x in (d - timedelta(days=1), d + timedelta(days=1)) if x >= today]
        offer = " or ".join(f"{spoken_date(x)} ({x.isoformat()})" for x in options)
        raise ValidationError(f"Workshops are closed on Sundays ({spoken_date(d)}). Offer {offer} instead.")
    return d


_REG_RE = re.compile(r"^[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{1,4}$")
_BH_RE = re.compile(r"^\d{2}BH\d{4}[A-Z]{1,2}$")


def normalize_registration(raw: str) -> str:
    reg = re.sub(r"[^A-Z0-9]", "", raw.translate(_DEVANAGARI_DIGITS).upper())
    if not (_REG_RE.fullmatch(reg) or _BH_RE.fullmatch(reg)):
        raise ValidationError(
            f"'{raw}' is not a valid Indian registration number (e.g. DL 3C AB 1234). Ask the customer to spell it out."
        )
    return reg


def clean_name(raw: str) -> str:
    name = re.sub(r"\s+", " ", raw).strip()
    if len(name) < 2:
        raise ValidationError("Please ask for the customer's name.")
    return name.title() if name.isascii() else name
