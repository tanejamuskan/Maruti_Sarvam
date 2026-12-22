from __future__ import annotations

# Unicode block ranges for scripts Bulbul can speak.
_SCRIPTS: list[tuple[str, int, int]] = [
    ("deva", 0x0900, 0x097F),
    ("beng", 0x0980, 0x09FF),
    ("guru", 0x0A00, 0x0A7F),
    ("gujr", 0x0A80, 0x0AFF),
    ("orya", 0x0B00, 0x0B7F),
    ("taml", 0x0B80, 0x0BFF),
    ("telu", 0x0C00, 0x0C7F),
    ("knda", 0x0C80, 0x0CFF),
    ("mlym", 0x0D00, 0x0D7F),
]

_SCRIPT_TO_LANG = {
    "beng": "bn-IN",
    "guru": "pa-IN",
    "gujr": "gu-IN",
    "orya": "od-IN",
    "taml": "ta-IN",
    "telu": "te-IN",
    "knda": "kn-IN",
    "mlym": "ml-IN",
}

TTS_LANGUAGES = {"bn-IN", "en-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"}


def _script_of(ch: str) -> str | None:
    cp = ord(ch)
    for name, lo, hi in _SCRIPTS:
        if lo <= cp <= hi:
            return name
    if ch.isascii() and ch.isalpha():
        return "latn"
    return None


def detect_tts_language(text: str, hint: str | None = None, min_indic_ratio: float = 0.3) -> str | None:
    """Pick the Bulbul language for a reply from the script it is written in.

    Devanagari is shared by Hindi and Marathi, so the speech-recognition language is used as a
    tie-breaker. Code-mixed text (Hinglish with English car names) resolves to the Indic language.
    Returns None when there are not enough letters to decide yet.
    """
    counts: dict[str, int] = {}
    for ch in text:
        s = _script_of(ch)
        if s:
            counts[s] = counts.get(s, 0) + 1
    total = sum(counts.values())
    if total < 4:
        return None
    indic = {k: v for k, v in counts.items() if k != "latn"}
    if indic:
        script, n = max(indic.items(), key=lambda kv: kv[1])
        if n / total >= min_indic_ratio:
            if script == "deva":
                return "mr-IN" if hint == "mr-IN" else "hi-IN"
            return _SCRIPT_TO_LANG[script]
    return "en-IN"
