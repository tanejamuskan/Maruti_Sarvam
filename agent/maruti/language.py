from __future__ import annotations

import re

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


_LANG_NAMES = {
    "beng": "Bengali",
    "guru": "Punjabi",
    "gujr": "Gujarati",
    "orya": "Odia",
    "taml": "Tamil",
    "telu": "Telugu",
    "knda": "Kannada",
    "mlym": "Malayalam",
}

# Common Hindi words as callers type or STT romanises them. None of them is an English word, so two hits in one
# message reliably mean Hinglish.
_ROMAN_HINDI = {
    "hai", "hain", "kya", "kyun", "mujhe", "mujhko", "humko", "hume", "chahiye", "kitni", "kitna", "kitne",
    "kaise", "kahan", "kab", "nahi", "nahin", "haan", "aap", "aapka", "aapki", "aapke", "mera", "meri", "mere",
    "karna", "karni", "karo", "kijiye", "karwana", "ki", "ka", "ke", "ko", "mein", "se", "kal", "shaam", "subah",
    "parso", "gaadi", "gadi", "theek", "thik", "accha", "achha", "bhi", "aur", "koi", "paas", "wala", "wali",
    "batao", "bataiye", "chalega", "raha", "rahi", "rahe", "hoga", "sakta", "sakte", "sakti", "dijiye", "abhi",
    "kaunsa", "kaun", "yeh", "woh", "hum", "tum", "bahut", "zyada", "kam", "kuch", "lekin", "matlab", "bhai",
    "ji", "haanji", "namaste", "namaskar", "acha", "bolo", "boliye", "kariye", "chahta", "chahti", "liye",
}  # fmt: skip
_ENGLISH_MARKERS = {
    "the", "is", "are", "i", "my", "want", "to", "of", "please", "can", "what", "how", "when", "need", "and",
    "you", "it", "for", "this", "that", "with", "book", "would", "like", "have", "do", "does", "yes", "not",
    "don't", "sorry", "wrong", "number", "hello", "thanks", "thank", "okay", "bye", "your", "our", "we", "there",
    "which", "where", "why", "who", "from", "at", "on", "in", "an", "be", "will", "just", "get", "all", "about",
    "me", "am", "was", "any", "should", "could", "tell", "give", "help", "car", "its", "it's", "i'm", "i'd",
}  # fmt: skip
# Marathi words that Hindi doesn't use, to tell the two apart in Devanagari.
_MARATHI = {
    "आहे", "आहेत", "मला", "मी", "तुम्ही", "माझी", "माझा", "माझे", "माझ्या", "पाहिजे", "करायची", "करायचा", "करायचे",
    "ची", "चा", "चे",
}  # fmt: skip
_HINDI = {"है", "हैं", "मुझे", "मैं", "नहीं", "क्या", "का", "की", "के"}
# Tamil, Telugu, Kannada, Malayalam and Marathi as callers type them in Latin letters ("Tanglish").
_ROMAN_BY_LANGUAGE = {
    "Tamil": {"enakku", "venum", "pakkathula", "irukku", "irukka", "sollunga", "eppadi", "ungalukku", "romba"},
    "Telugu": {"naaku", "kavali", "kavalenu", "cheyyali"},
    "Kannada": {"nanage", "beku"},
    "Malayalam": {"enikku", "venam"},
    "Marathi": {"pahije", "pahijel"},
}
_ROMAN_OTHER = set().union(*_ROMAN_BY_LANGUAGE.values())


def caller_language(text: str) -> str | None:
    """Language of one caller message: "en", "hi" (Hindi or Hinglish in Latin letters), "latin-indic" (another
    Indian language in Latin letters), "mr" (Marathi), an Indic script name such as "deva" or "taml", or None when
    the message is too short to tell (a name, a number, "ok")."""
    counts: dict[str, int] = {}
    for ch in text:
        s = _script_of(ch)
        if s:
            counts[s] = counts.get(s, 0) + 1
    indic = {k: v for k, v in counts.items() if k != "latn"}
    if indic:
        script = max(indic, key=lambda k: indic[k])
        if script == "deva":
            deva_words = set(re.findall(r"[\u0900-\u0963\u0966-\u097F]+", text))
            if deva_words & _MARATHI and not deva_words & _HINDI:
                return "mr"
        return script
    words = [w.lower() for w in re.findall(r"[A-Za-z]+(?:'[a-z]+)?", text)]
    hindi = len({w for w in words if w in _ROMAN_HINDI})
    english = len({w for w in words if w in _ENGLISH_MARKERS})
    if english < 2 and any(w in _ROMAN_OTHER for w in words):
        return "latin-indic"
    if hindi >= 2 and hindi >= english:
        return "hi"
    if english >= 2:
        return "en"
    return None


def roman_indic_language(text: str) -> str | None:
    """Name of the Indian language a Latin-letter message is most likely in, e.g. "Tamil" for Tanglish."""
    words = {w.lower() for w in re.findall(r"[A-Za-z]+", text)}
    hits = {name: len(words & vocab) for name, vocab in _ROMAN_BY_LANGUAGE.items()}
    best = max(hits, key=lambda name: hits[name])
    return best if hits[best] else None


def reply_language_hint(language: str | None, text: str = "") -> str:
    """Per-turn reminder for the LLM, so it replies in the caller's language and the script Bulbul speaks best.
    With no clear caller message yet, the call is in English, like the greeting. text is the caller message the
    language was judged from."""
    car_words = "keep English car words such as Swift, test drive, showroom and CNG in Latin letters"
    neutral = "For the caller, use forms that don't assume a gender (चाहेंगे, not चाहेंगी or चाहती हैं)"
    if language == "hi":
        return f"Reply in Hindi written in Devanagari script; {car_words}. {neutral}. Don't mention the language."
    if language == "mr":
        return f"Reply in Marathi, in Devanagari script, not in Hindi; {car_words}. Don't mention the language."
    if language == "deva":
        return (
            f"Reply in the caller's language in Devanagari script; {car_words}. {neutral}. Don't mention the language."
        )
    if language in _LANG_NAMES:
        return f"Reply in {_LANG_NAMES[language]}, in its own script. Don't mention the language."
    if language == "latin-indic":
        name = roman_indic_language(text) or "the caller's Indian language"
        return f"Reply in {name}, in its own script, not in Hindi. Don't mention the language."
    return (
        "Reply in English only: no Hindi or other Indian-language words, no Devanagari, not even ji. "
        "Don't mention the language."
    )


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
