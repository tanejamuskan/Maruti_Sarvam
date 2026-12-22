from datetime import date, timedelta

import pytest

from maruti.bookings import BookingStore
from maruti.desk import SupportDesk
from maruti.validation import ValidationError, normalize_slot, today_ist


def _hour(spoken: str) -> int:
    return int(normalize_slot(spoken)[:2])


def next_weekday(days_ahead: int = 2) -> str:
    d = today_ist() + timedelta(days=days_ahead)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d.isoformat()


@pytest.fixture
def desk(tmp_path):
    return SupportDesk(BookingStore(tmp_path / "test.db"))


def test_car_info_fuzzy(desk):
    assert desk.car_info("grand vitara")["model"] == "Grand Vitara"
    assert desk.car_info("wagon r")["model"] == "WagonR"
    assert desk.car_info("Maruti Brezza")["sold_at"] == "Arena"
    with pytest.raises(ValidationError):
        desk.car_info("Creta")


def test_outlets_route_to_right_channel(desk):
    nexa = desk.outlets("Bangalore", "test_drive", "Fronx")
    assert nexa["cities"] == ["Bengaluru"]
    assert [o["outlet_id"] for o in nexa["outlets"]] == ["BLR-N1", "BLR-N2"]
    arena = desk.outlets("gurgaon", "test_drive", "Swift")
    assert [o["outlet_id"] for o in arena["outlets"]] == ["GGN-A1"]
    assert all(o["outlet_id"].split("-")[1].startswith("W") for o in desk.outlets("Mumbai", "service")["outlets"])
    with pytest.raises(ValidationError):
        desk.outlets("Timbuktu", "service")


def test_book_test_drive_end_to_end(desk):
    date = next_weekday()
    slots = desk.availability("DEL-N1", date, "test_drive")["showroom_slots"]
    assert slots
    b = desk.book_test_drive(
        name="muskan sharma",
        phone="+91 98765 43210",
        model_name="baleno",
        outlet_id="DEL-N1",
        date=date,
        slot=slots[0],
    )
    assert b.booking_id.startswith("TD-")
    assert b.name == "Muskan Sharma" and b.phone == "9876543210" and b.model == "Baleno"
    assert desk.get_booking(b.booking_id.lower()).status == "confirmed"
    assert b.to_public()["phone"] == "98XXXXXX10"


def test_test_drive_rejects_wrong_channel(desk):
    with pytest.raises(ValidationError, match="Arena"):
        desk.book_test_drive(
            name="A B",
            phone="9876543210",
            model_name="Swift",
            outlet_id="DEL-N1",
            date=next_weekday(),
            slot="11:00",
        )


def test_slots_fill_up(desk):
    date = next_weekday(3)
    slot = desk.availability("PUN-A1", date, "test_drive")["showroom_slots"][0]
    for _ in range(3):
        try:
            desk.book_test_drive(
                name="X Y", phone="9876543210", model_name="Dzire", outlet_id="PUN-A1", date=date, slot=slot
            )
        except ValidationError:
            break
    assert slot not in desk.availability("PUN-A1", date, "test_drive")["showroom_slots"]


def test_book_service_and_cancel(desk):
    date = next_weekday()
    slot = desk.availability("BLR-W1", date, "service")["available_slots"][0]
    b = desk.book_service(
        name="Ravi",
        phone="nine eight seven six five four three two one zero",
        model_name="swift",
        registration_number="ka 01 mj 4521",
        service_type="regular service",
        outlet_id="BLR-W1",
        date=date,
        slot=slot,
        pickup_drop=True,
        issue_description="brake noise",
    )
    assert b.booking_id.startswith("SV-")
    assert b.details["registration_number"] == "KA01MJ4521"
    assert b.details["service_type"] == "Periodic maintenance service"
    with pytest.raises(ValidationError, match="does not match"):
        desk.cancel_booking(b.booking_id, "9123456789")
    assert desk.cancel_booking(b.booking_id, "9876543210").status == "cancelled"
    with pytest.raises(ValidationError, match="already cancelled"):
        desk.cancel_booking(b.booking_id, "9876543210")


def test_service_closed_on_sunday(desk):
    d = today_ist() + timedelta(days=1)
    while d.weekday() != 6:
        d += timedelta(days=1)
    with pytest.raises(ValidationError, match="Sunday"):
        desk.availability("DEL-W1", d.isoformat(), "service")


def test_troubleshoot(desk):
    r = desk.troubleshoot("my AC is blowing warm air")
    assert r["guide_id"] == "ac-not-cooling" and r["severity"] == "low"
    r = desk.troubleshoot("brakes feel soft and the pedal goes down")
    assert r["guide_id"] == "brake-issue" and r["severity"] == "critical"
    assert desk.troubleshoot("car is not starting, clicking sound")["guide_id"] == "car-wont-start"
    assert desk.troubleshoot("check engine light came on")["guide_id"] == "check-engine-light"


@pytest.mark.parametrize(
    "question,expected",
    [
        ("how many free services do I get", "service-free"),
        ("what is the warranty on a new car", "warranty-standard"),
        ("difference between arena and nexa", "arena-vs-nexa"),
        ("is CNG safe", "cng-safety"),
        ("can I exchange my old car", "exchange"),
        ("roadside assistance number", "rsa"),
        ("how do I charge the e vitara", "ev-charging"),
    ],
)
def test_faq_retrieval(desk, question, expected):
    r = desk.faq(question)
    assert r["found"] and r["results"][0]["id"] == expected


def test_faq_no_answer(desk):
    assert desk.faq("who won the cricket world cup")["found"] is False


def test_reschedule_booking(desk):
    date = next_weekday()
    slots = desk.availability("HYD-W1", date, "service")["available_slots"]
    b = desk.book_service(
        name="Asha",
        phone="9876501234",
        model_name="Ertiga",
        registration_number="TS 09 EA 1234",
        service_type="AC service",
        outlet_id="HYD-W1",
        date=date,
        slot=slots[0],
        reminder_channel="WhatsApp",
    )
    assert b.details["reminder_channel"] == "WhatsApp"
    new_date = next_weekday(4)
    new_slot = desk.availability("HYD-W1", new_date, "service")["available_slots"][-1]
    with pytest.raises(ValidationError, match="does not match"):
        desk.reschedule_booking(b.booking_id, "9123456789", new_date, new_slot)
    moved = desk.reschedule_booking(b.booking_id, "98765 01234", new_date, new_slot)
    assert (moved.booking_id, moved.date, moved.slot) == (b.booking_id, new_date, normalize_slot(new_slot))
    stored = desk.get_booking(b.booking_id)
    assert (stored.date, stored.slot, stored.status) == (new_date, normalize_slot(new_slot), "confirmed")


def test_unavailable_slot_suggests_nearest(desk):
    date = next_weekday()
    with pytest.raises(ValidationError, match="nearest") as e:
        desk.book_test_drive(
            name="A B", phone="9876543210", model_name="Swift", outlet_id="DEL-A1", date=date, slot="07:00"
        )
    assert "available" in str(e.value)


def test_reminder_channel_defaults_to_sms(desk):
    date = next_weekday()
    slot = desk.availability("JAI-A1", date, "test_drive")["showroom_slots"][0]
    b = desk.book_test_drive(
        name="Ravi", phone="9876543210", model_name="Brezza", outlet_id="JAI-A1", date=date, slot=slot
    )
    assert b.details["reminder_channel"] == "SMS"


def test_outlets_accept_states_and_regions(desk):
    mh = desk.outlets("Maharashtra", "buy")
    assert mh["region"] == "Maharashtra"
    assert {o["city"] for o in mh["outlets"]} == {"Mumbai", "Pune"}
    assert mh["hours"] and all("sells" in o for o in mh["outlets"])
    assert {o["city"] for o in desk.outlets("महाराष्ट्र", "service")["outlets"]} == {"Mumbai", "Pune"}
    assert {o["city"] for o in desk.outlets("Delhi NCR", "buy", "Swift")["outlets"]} == {"Delhi", "Gurugram", "Noida"}


def test_uncovered_location_lists_cities_with_states(desk):
    with pytest.raises(ValidationError) as e:
        desk.outlets("Kerala", "buy")
    assert "Mumbai and Pune (Maharashtra)" in str(e.value)


def test_sales_callback(desk):
    b = desk.request_callback(
        name="Neha", phone="98200 12345", location="Pune", model_name="Grand Vitara", preferred_time="tomorrow evening"
    )
    assert b.booking_id.startswith("CB-")
    assert (b.kind, b.city, b.model, b.slot) == ("callback", "Pune", "Grand Vitara", "tomorrow evening")
    assert b.outlet_id == "PUN-N1"
    assert desk.get_booking(b.booking_id).status == "confirmed"
    elsewhere = desk.request_callback(name="Neha", phone="98200 12345", location="Kerala")
    assert (elsewhere.city, elsewhere.outlet_name) == ("Kerala", "Maruti Suzuki sales team")


def test_earliest_availability_and_time_of_day(desk):
    res = desk.availability("DEL-N1", None, "test_drive", "evening")
    assert 1 <= len(res["earliest"]) <= 2
    for day in res["earliest"]:
        slots = day["showroom_slots"] + day["home_slots"]
        assert slots and all(_hour(s) >= 16 for s in slots) and len(day["showroom_slots"]) <= 3
    service = desk.availability("DEL-W1", "earliest", "service")
    assert all(date.fromisoformat(d["date"]).weekday() != 6 for d in service["earliest"])
    d = next_weekday()
    morning = desk.availability("DEL-W1", d, "service", "morning")["available_slots"]
    assert all(_hour(s) < 12 for s in morning)


def test_home_test_drive_needs_address_and_reg_number_is_optional(desk):
    d = next_weekday()
    res = desk.availability("NOI-A1", d, "test_drive")
    assert "home_slots" in res and "showroom_slots" in res
    slot = res["home_slots"][0]
    with pytest.raises(ValidationError, match="address"):
        desk.book_test_drive(
            name="Ravi",
            phone="9876543210",
            model_name="Swift",
            outlet_id="NOI-A1",
            date=d,
            slot=slot,
            home_test_drive=True,
        )
    b = desk.book_test_drive(
        name="Ravi",
        phone="9876543210",
        model_name="Swift",
        outlet_id="NOI-A1",
        date=d,
        slot=slot,
        home_test_drive=True,
        home_address="Sector 62, near Fortis",
    )
    assert b.details["home_address"] == "Sector 62, near Fortis"
    s_slot = desk.availability("NOI-W1", d, "service")["available_slots"][0]
    sv = desk.book_service(
        name="Ravi",
        phone="9876543210",
        model_name="Swift",
        registration_number=None,
        service_type="Periodic maintenance",
        outlet_id="NOI-W1",
        date=d,
        slot=s_slot,
    )
    assert sv.details["registration_number"] == "To be noted at the workshop"


def test_closest_outlets_by_pincode_and_area(desk):
    by_pin = desk.outlets("411045", "test_drive")
    assert by_pin["cities"] == ["Pune"] and by_pin["outlets"][0]["outlet_id"] == "PUN-N1"
    assert by_pin["closest_first_to"] == "411045" and len(by_pin["outlets"]) <= 3
    by_area = desk.outlets("Mumbai", "test_drive", "Swift", near="Thane")
    assert by_area["outlets"][0]["outlet_id"] == "MUM-A2"
    assert "home_test_drive" in by_area


def test_home_test_drive_uses_its_own_capacity(desk):
    d = next_weekday()
    res = desk.availability("PUN-A1", d, "test_drive")
    slot = res["home_slots"][0]
    b = desk.book_test_drive(
        name="Asha",
        phone="9876543210",
        model_name="Swift",
        outlet_id="PUN-A1",
        date=d,
        slot=slot,
        home_test_drive=True,
        home_address="Wakad, near Phoenix Mall",
    )
    assert b.kind == "home_test_drive" and b.booking_id.startswith("TD-")
    assert slot not in desk.availability("PUN-A1", d, "test_drive")["home_slots"]


def test_availability_gives_spoken_day_and_times(desk):
    d = today_ist() + timedelta(days=1)
    res = desk.availability("PUN-A2", d.isoformat(), "test_drive")
    assert res["day"] == f"tomorrow, {d.strftime('%A')}, {d.day} {d.strftime('%B')}"
    assert all(s.endswith(("AM", "PM")) for s in res["showroom_slots"] + res["home_slots"])
    earliest = desk.availability("PUN-A2", None, "test_drive")["earliest"][0]
    assert earliest["day"].split(", ")[-1] == f"{date.fromisoformat(earliest['date']).day} " + date.fromisoformat(
        earliest["date"]
    ).strftime("%B")


def test_sunday_service_offers_saturday_and_monday(desk):
    d = today_ist() + timedelta(days=2)
    while d.weekday() != 6:
        d += timedelta(days=1)
    with pytest.raises(ValidationError) as e:
        desk.availability("MUM-W1", d.isoformat(), "service")
    msg = str(e.value)
    sat, mon = d - timedelta(days=1), d + timedelta(days=1)
    assert f"Saturday, {sat.day} {sat.strftime('%B')} ({sat.isoformat()})" in msg
    assert f"Monday, {mon.day} {mon.strftime('%B')} ({mon.isoformat()})" in msg


def test_requested_time_outside_hours_offers_closest(desk):
    d = next_weekday()
    res = desk.availability("BLR-N2", d, "test_drive", requested_time="9 PM")
    assert "outside opening hours" in res["requested_time"] and "10 AM to 8 PM" in res["requested_time"]
    assert res["showroom_slots"] == desk.availability("BLR-N2", d, "test_drive")["showroom_slots"][-3:]
    free = res["showroom_slots"][0]
    assert (
        "is free at the showroom" in desk.availability("BLR-N2", d, "test_drive", requested_time=free)["requested_time"]
    )


def test_availability_catches_wrong_channel_for_model(desk):
    with pytest.raises(ValidationError, match="Nexa"):
        desk.availability("PUN-A1", next_weekday(), "test_drive", model_name="Baleno")


def test_booking_accepts_spoken_slot_and_reports_spoken_time(desk):
    d = next_weekday()
    slot = desk.availability("JAI-A1", d, "test_drive")["showroom_slots"][0]
    b = desk.book_test_drive(name="Ravi", phone="9876543210", model_name="Swift", outlet_id="JAI-A1", date=d, slot=slot)
    assert b.slot == normalize_slot(slot)
    public = b.to_public()
    assert public["time"] == slot and public["day"].endswith(date.fromisoformat(d).strftime("%B"))


def test_outlet_suggestions(desk):
    assert "only Arena showroom in Gurugram" in desk.outlets("Gurgaon", "test_drive", "Swift")["suggestion"]
    assert "only workshop in Lucknow" in desk.outlets("Lucknow", "service")["suggestion"]
    by_pin = desk.outlets("Bangalore", "test_drive", "Fronx", near="560034")
    assert by_pin["outlets"][0]["outlet_id"] == "BLR-N2" and "closest" in by_pin["suggestion"]
    by_area = desk.outlets("Mumbai", "test_drive", "Swift", near="Andheri")
    assert by_area["outlets"][0]["outlet_id"] == "MUM-A1" and "closest" in by_area["suggestion"]
    city_only = desk.outlets("Delhi", "service", near="Delhi")
    assert "closest" not in city_only["suggestion"] and "any is fine" in city_only["suggestion"]
    assert "Mumbai and Pune" in desk.outlets("Maharashtra", "buy")["suggestion"]
    assert {o["sells"] for o in desk.outlets("Bangalore", "buy", "Nexa")["outlets"]} == {"Nexa models"}


def test_uncovered_place_and_country(desk):
    with pytest.raises(ValidationError) as e:
        desk.outlets("Guwahati", "test_drive", "Fronx")
    assert "not covered" in str(e.value) and "1800 102 1800" in str(e.value) and "name no outlet" in str(e.value)
    with pytest.raises(ValidationError, match="which city"):
        desk.outlets("India", "test_drive", "Swift")


def test_booking_lookup_needs_matching_phone(desk):
    d = next_weekday()
    slot = desk.availability("MUM-A1", d, "test_drive")["showroom_slots"][0]
    b = desk.book_test_drive(
        name="Priya", phone="9876543210", model_name="Swift", outlet_id="MUM-A1", date=d, slot=slot
    )
    unverified = desk.lookup_booking(b.booking_id, None)
    assert unverified["verified"] is False
    assert not {"name", "phone", "slot", "outlet_name", "model"} & set(unverified)
    with pytest.raises(ValidationError, match="does not match"):
        desk.lookup_booking(b.booking_id, "9123456789")
    verified = desk.lookup_booking(b.booking_id, "98765 43210")
    assert verified["verified"] is True and verified["name"] == "Priya"


def test_car_info_is_speakable_and_suggests_models(desk):
    fronx = desk.car_info("Fronx")
    assert fronx["indicative_ex_showroom_price"] == "7.5 to 13 lakh rupees"
    assert "km/" not in fronx["mileage"] and "~" not in fronx["mileage"]
    picks = [m["model"] for m in desk.suggest_models(10, "CNG", 5)["matches"]]
    assert picks and "Ertiga" not in picks and "Brezza" not in picks
    assert {"Dzire", "Swift"} <= set(picks)
    assert desk.suggest_models(3, "Electric", 9)["matches"] == []
