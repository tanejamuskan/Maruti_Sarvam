from datetime import timedelta

import pytest

from maruti.language import detect_tts_language
from maruti.validation import (
    ValidationError,
    normalize_phone,
    normalize_registration,
    parse_date,
    today_ist,
)


@pytest.mark.parametrize(
    "raw",
    [
        "9876543210",
        "+91 98765 43210",
        "098765-43210",
        "९८७६५४३२१०",
        "nine eight seven six five four three two one zero",
        "98765 double four three two one",
        "nau aath saat chhe paanch chaar teen do ek shunya",
    ],
)
def test_phone_ok(raw):
    assert len(normalize_phone(raw)) == 10


@pytest.mark.parametrize("raw", ["12345", "1234567890", "98765432"])
def test_phone_bad(raw):
    with pytest.raises(ValidationError):
        normalize_phone(raw)


def test_double_digits():
    assert normalize_phone("98765 double four three two one") == "9876544321"


def test_dates():
    t = today_ist()
    assert parse_date("tomorrow") == t + timedelta(days=1)
    assert parse_date((t + timedelta(days=5)).isoformat()) == t + timedelta(days=5)
    with pytest.raises(ValidationError, match="past"):
        parse_date((t - timedelta(days=1)).isoformat())
    with pytest.raises(ValidationError, match="30 days"):
        parse_date((t + timedelta(days=45)).isoformat())
    with pytest.raises(ValidationError):
        parse_date("next blue moon")


@pytest.mark.parametrize(
    "raw,expected", [("DL 3C AB 1234", "DL3CAB1234"), ("mh-12-de-1433", "MH12DE1433"), ("22 BH 4567 AA", "22BH4567AA")]
)
def test_registration(raw, expected):
    assert normalize_registration(raw) == expected


def test_registration_bad():
    with pytest.raises(ValidationError):
        normalize_registration("hello")


@pytest.mark.parametrize(
    "text,hint,expected",
    [
        ("Sure, I can book that for you.", None, "en-IN"),
        ("ज़रूर, मैं आपकी टेस्ट ड्राइव बुक कर देती हूँ।", None, "hi-IN"),
        ("आपकी Brezza की service booking हो गई है।", None, "hi-IN"),
        ("तुमची गाडी तयार आहे", "mr-IN", "mr-IN"),
        ("உங்கள் சர்வீஸ் புக் ஆகிவிட்டது", None, "ta-IN"),
        ("మీ బుకింగ్ పూర్తయింది", None, "te-IN"),
        ("Hi", None, None),
    ],
)
def test_detect_tts_language(text, hint, expected):
    assert detect_tts_language(text, hint=hint) == expected


def test_prompt_keeps_caller_on_topic():
    from maruti.prompts import build_instructions

    text = build_instructions("Riya")
    assert "# Staying on topic" in text
    assert "after 3 redirects" in text
    assert "one one two" not in text
