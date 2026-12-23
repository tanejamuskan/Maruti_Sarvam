import json
from datetime import timedelta

import pydantic
import pytest

from maruti import knowledge as kb
from maruti.assistant import MarutiAssistant, clean_tool_arguments, with_named_channel
from maruti.bookings import BookingStore
from maruti.desk import SupportDesk
from maruti.validation import normalize_phone, today_ist


@pytest.fixture
def desk(tmp_path):
    return SupportDesk(BookingStore(str(tmp_path / "bookings.db")))


def _showroom(city: str, channel: str) -> str:
    return sorted(
        o["id"] for o in kb.outlets() if o["city"] == city and o["type"] == "showroom" and o["channel"] == channel
    )[0]


def _args(tool, raw: dict) -> dict:
    return json.loads(clean_tool_arguments(tool, json.dumps(raw)))


def test_null_strings_and_string_booleans_are_cleaned_for_every_tool():
    car = _args(
        MarutiAssistant.get_car_info, {"model_name": "Grand Vitara", "budget_lakh": "null", "fuel": "None", "seats": ""}
    )
    assert car == {"model_name": "Grand Vitara"}
    handover = _args(MarutiAssistant.transfer_to_human, {"reason": "angry", "about_recent_service": "true"})
    assert handover == {"reason": "angry", "about_recent_service": True}
    assert _args(MarutiAssistant.transfer_to_human, {"reason": "x", "about_recent_service": "null"}) == {"reason": "x"}
    td = _args(
        MarutiAssistant.book_test_drive,
        {"name": "Muskan", "home_test_drive": "false", "home_address": "null", "fuel_preference": "null"},
    )
    assert td == {"name": "Muskan", "home_test_drive": False}
    service = _args(MarutiAssistant.book_service, {"registration_number": "null", "pickup_drop": "False"})
    assert service == {"registration_number": None, "pickup_drop": False}
    slots = _args(MarutiAssistant.check_availability, {"outlet_id": "X", "date": "null", "time_of_day": "NULL"})
    assert slots == {"outlet_id": "X"}
    budget = _args(MarutiAssistant.get_car_info, {"budget_lakh": "10 lakh", "seats": "5 people", "fuel": "CNG"})
    assert budget == {"budget_lakh": 10.0, "seats": 5, "fuel": "CNG"}
    assert _args(MarutiAssistant.get_car_info, {"budget_lakh": "any", "seats": 7}) == {"seats": 7}
    assert clean_tool_arguments(MarutiAssistant.get_car_info, "not json") == "not json"


def test_cleaned_arguments_pass_livekit_validation():
    from livekit.agents.llm.utils import validated_arguments

    agent = MarutiAssistant(desk=SupportDesk())
    raw = {"model_name": "Dzire", "budget_lakh": "null", "fuel": "CNG", "seats": "null"}
    with pytest.raises(pydantic.ValidationError):
        validated_arguments(agent.get_car_info, raw)
    fields = validated_arguments(agent.get_car_info, _args(agent.get_car_info, raw))
    assert fields["model_name"] == "Dzire" and fields.get("budget_lakh") is None and fields.get("seats") is None
    raw = {"reason": "wants a person", "about_recent_service": "null"}
    assert validated_arguments(agent.transfer_to_human, _args(agent.transfer_to_human, raw))["reason"]


async def test_a_lookup_that_fails_once_is_retried_but_a_booking_change_is_not(desk):
    agent = MarutiAssistant(desk=desk)
    calls = []

    def outlets(*args):
        calls.append("outlets")
        if len(calls) == 1:
            raise RuntimeError("database busy")
        return {"outlets": []}

    def cancel_booking(*args):
        calls.append("cancel")
        raise RuntimeError("database busy")

    assert await agent._call(outlets, "Pune", "buy") == {"outlets": []}
    with pytest.raises(RuntimeError):
        await agent._call(cancel_booking, "TD-1", "9876543210")
    assert calls == ["outlets", "outlets", "cancel"]


async def test_the_llm_hears_hours_and_phones_only_when_asked_but_the_card_keeps_everything(desk, monkeypatch):
    cards = []

    async def publish(event):
        cards.append(event)

    monkeypatch.setattr("maruti.assistant.publish_ui_event", publish)
    agent = MarutiAssistant(desk=desk)
    heard = json.loads(await agent.find_outlets(None, "Delhi", "test_drive", near="Noida"))
    assert heard["outlets"] and all("sells" not in o and "phone" not in o for o in heard["outlets"])
    assert "hours" not in heard and all(o["name"].startswith(("Arena ", "Nexa ")) for o in heard["outlets"])
    card = cards[0]["data"]
    assert card["hours"] and all(o["sells"] and o["phone"] for o in card["outlets"])
    two = json.loads(await agent.find_outlets(None, "Noida", "test_drive", "Dzire", "Gurgaon"))
    assert "sells" not in two["also_near"]["outlets"][0] and cards[1]["data"]["also_near"]["outlets"][0]["sells"]
    agent.recent_caller_text = "Which showrooms are in Pune? What are their timings and phone numbers?"
    asked = json.loads(await agent.find_outlets(None, "Pune", "buy"))
    assert "hours" not in asked and all(o["hours"] and o["phone"] for o in asked["outlets"])
    assert len(asked["outlets"]) == 1 and len(cards[-1]["data"]["outlets"]) > 1
    assert "outlets_in_city" not in asked and "outlets_in_city" not in two


def test_a_find_outlets_call_without_a_model_gets_the_channel_the_caller_named():
    def model(raw: dict, said: str):
        return json.loads(with_named_channel(json.dumps(raw), said)).get("model_name")

    near = {"location": "Lower Parel, Mumbai", "purpose": "buy", "near": "Phoenix Mills"}
    assert model(near, "I'm near Phoenix Mills in Lower Parel. Where's the nearest Nexa?") == "Nexa"
    assert model(near, "पुण्यात नेक्सा शोरूम कुठे आहे?") == "Nexa"
    assert model({**near, "model_name": "Swift"}, "Where's the nearest Nexa?") == "Swift"
    assert model(near, "Is the Arena or the Nexa showroom closer?") is None
    assert model(near, "Where's the nearest showroom?") is None


@pytest.mark.parametrize(
    "raw", ["+91 98111 22333", "plus 91 98111 22333", "0091 98111 22333", "098111 22333", "98111-22333"]
)
def test_country_code_and_leading_zero_are_dropped(raw):
    assert normalize_phone(raw) == "9811122333"


def test_no_home_slot_that_day_points_to_the_next_day_with_one(desk):
    outlet = _showroom("Bengaluru", "Nexa")
    d = today_ist() + timedelta(days=2)
    for slot in desk.availability(outlet, d.isoformat(), "test_drive")["home_slots"]:
        desk.book_test_drive(
            name="Kiran",
            phone="9876543210",
            model_name="Fronx",
            outlet_id=outlet,
            date=d.isoformat(),
            slot=slot,
            home_test_drive=True,
            home_address="Koramangala, near Forum Mall",
        )
    res = desk.availability(outlet, d.isoformat(), "test_drive")
    assert res["home_slots"] == []
    nxt = res["next_home_slots"]
    assert nxt["date"] > d.isoformat() and nxt["home_slots"] and nxt["day"]
    assert "at the showroom" in res["say"] and f"The first home slots are on {nxt['day']}" in res["say"]


def test_home_only_search_returns_the_earliest_home_slots(desk):
    outlet = _showroom("Bengaluru", "Nexa")
    res = desk.availability(outlet, None, "test_drive", home_only=True)
    assert res["earliest"] and all(set(day) == {"date", "day", "home_slots"} for day in res["earliest"])
    dated = desk.availability(outlet, (today_ist() + timedelta(days=3)).isoformat(), "test_drive", home_only=True)
    assert "showroom_slots" not in dated


@pytest.mark.parametrize(
    "issue,guide,must",
    [
        (
            "My car just died in the middle of the highway, it's dark and trucks are passing",
            "breakdown-on-road",
            "hazard",
        ),
        ("brake pedal goes all the way down", "brake-issue", "pump the brake"),
        ("flat tyre on the expressway", "flat-tyre-highway", "1800 102 1800"),
        ("steam from the bonnet and the temperature needle is in the red", "engine-overheating", "1800 102 1800"),
        ("car stuck in rainwater up to the doors and it stopped", "waterlogged", "1800 102 1800"),
        ("locked my keys inside the car in a mall parking", "keys-locked-in", "1800 102 1800"),
        ("smoke coming out of the bonnet and my kids are in the car", "fire-smoke", "112"),
        ("strong petrol smell inside the car", "fuel-gas-smell", "lighter"),
        ("CNG smell", "fuel-gas-smell", "1800 102 1800"),
    ],
)
def test_emergencies_lead_with_the_guides_safety_steps(desk, issue, guide, must):
    res = desk.troubleshoot(issue)
    assert res["guide_id"] == guide and must in res["say_first"]
    stationary = ("engine-overheating", "fire-smoke", "fuel-gas-smell")
    assert "switch off the engine" not in res["say_first"] or guide in stationary
    assert "word for word" in res["message"]


def test_say_first_lines_stay_short_and_give_roadside_assistance():
    guides = kb.troubleshooting_index().items
    for g in guides:
        if g.get("say_first"):
            assert len(g["say_first"].split()) <= 36, g["id"]
            # With failing brakes the car is still moving; the roadside number comes once it has stopped.
            if g["severity"] == "critical" and g["id"] != "brake-issue":
                assert "1800 102 1800" in g["say_first"], g["id"]


def test_the_prompt_leaves_every_safety_line_to_troubleshoot():
    from maruti.prompts import build_instructions

    text = build_instructions("Riya")
    assert "get everyone out" not in text and "1800 102 1800" in text
    assert "troubleshoot before you say anything" in text


def test_a_warning_light_leads_with_what_red_and_yellow_mean(desk):
    res = desk.troubleshoot("A warning light came on in my dashboard")
    assert res["guide_id"] == "warning-lights" and "red, stop safely" in res["say_first"]
    assert "yellow" in res["say_first"] and "word for word" in res["message"]


def test_ordinary_problems_have_no_urgent_line(desk):
    for issue in ("flat tyre in my parking", "AC not cooling", "glovebox clicking"):
        res = desk.troubleshoot(issue)
        assert "say_first" not in res and res["guide_id"] != "flat-tyre-highway"


@pytest.mark.parametrize(
    "question,expected",
    [
        ("Why shouldn't I just buy a Hyundai instead?", "why-maruti"),
        ("Can I book a test drive for April next year?", "booking-window"),
    ],
)
def test_faq_covers_competitors_and_the_booking_window(desk, question, expected):
    assert desk.faq(question)["results"][0]["id"] == expected


async def test_a_caller_is_registered_once_and_known_on_the_next_call(desk):
    first = desk.identify_caller("+91 98111 22333")
    assert first["registered"] is False and "Ask their name" in first["next"]
    saved = desk.identify_caller("98111 22333", "rohit sharma")
    assert saved["saved"] and saved["name"] == "Rohit Sharma"
    again = desk.identify_caller("9811122333")
    assert again["registered"] is True and again["name"] == "Rohit Sharma" and "Welcome" in again["next"]

    agent = MarutiAssistant(desk=desk)
    text = await agent.identify_caller._func(agent, None, phone="98111 22333")
    assert agent.caller == {"name": "Rohit Sharma", "phone": "9811122333", "via": "asked", "returning": True}
    assert "98XXXXXX33" in text and "9811122333" not in text

    agent = MarutiAssistant(desk=desk)
    agent.set_caller_id("+919811122333")
    assert agent.caller["name"] == "Rohit Sharma" and agent.caller["via"] == "caller_id"
    agent = MarutiAssistant(desk=desk)
    agent.set_caller_id("sip:unknown")
    assert agent.caller is None and agent.caller_id is None
    agent.set_caller_id("9000011111")
    assert agent.caller is None and agent.caller_id == "9000011111"


def test_anyone_who_booked_is_a_registered_caller(desk):
    outlet = _showroom("Bengaluru", "Nexa")
    day = (today_ist() + timedelta(days=2)).isoformat()
    slot = desk.availability(outlet, day, "test_drive")["showroom_slots"][0]
    desk.book_test_drive(name="Asha Rao", phone="9876543210", model_name="Fronx", outlet_id=outlet, date=day, slot=slot)
    assert desk.identify_caller("98765 43210")["name"] == "Asha Rao"


async def test_handover_says_it_is_a_callback_not_a_transfer():
    agent = MarutiAssistant(desk=SupportDesk())
    text = await agent.transfer_to_human._func(agent, None, reason="wants a person")
    assert "not transferred" in text and "customer care advisor" in text
    text = await agent.transfer_to_human._func(agent, None, reason="noise after service", about_recent_service=True)
    assert "service manager" in text and "re-inspection" in text


def test_a_model_outside_the_range_lists_current_body_types_and_prices(desk):
    with pytest.raises(Exception, match="not in the current Maruti Suzuki range") as e:
        desk.car_info("Ciaz")
    assert "Dzire (compact sedan, 6.8 to 10.2 lakh)" in str(e.value) and "Victoris (midsize suv," in str(e.value)
