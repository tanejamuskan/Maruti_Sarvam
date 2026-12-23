import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

from maruti import knowledge as kb
from maruti.bookings import BookingStore
from maruti.desk import SupportDesk, _spoken_phone
from maruti.validation import ValidationError, normalize_slot, today_ist


def outlet_id(city: str, kind: str, channel: str | None = None, n: int = 0) -> str:
    """The n-th outlet (by ID) of a type in a city, from the real dealer data."""
    ids = sorted(
        o["id"] for o in kb.outlets() if o["city"] == city and o["type"] == kind and channel in (None, o["channel"])
    )
    return ids[n]


BLR_N1 = outlet_id("Bengaluru", "showroom", "Nexa")
BLR_N2 = outlet_id("Bengaluru", "showroom", "Nexa", 1)
BLR_W1 = outlet_id("Bengaluru", "workshop", "Arena")
DEL_A1 = outlet_id("Delhi", "showroom", "Arena")
DEL_N1 = outlet_id("Delhi", "showroom", "Nexa")
DEL_W1 = outlet_id("Delhi", "workshop", "Arena")
GGN_A1 = outlet_id("Gurugram", "showroom", "Arena")
HYD_W1 = outlet_id("Hyderabad", "workshop", "Arena")
JAI_A1 = outlet_id("Jaipur", "showroom", "Arena")
MUM_A1 = outlet_id("Mumbai", "showroom", "Arena")
MUM_A2 = outlet_id("Mumbai", "showroom", "Arena", 1)
MUM_W1 = outlet_id("Mumbai", "workshop", "Arena")
NOI_A1 = outlet_id("Noida", "showroom", "Arena")
NOI_W1 = outlet_id("Noida", "workshop", "Arena")
PUN_A1 = outlet_id("Pune", "showroom", "Arena")
PUN_A2 = outlet_id("Pune", "showroom", "Arena", 1)
PUN_N1 = outlet_id("Pune", "showroom", "Nexa")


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
    assert nexa["cities"] == ["Bengaluru"] and len(nexa["outlets"]) == 3
    assert {kb.get_outlet(o["outlet_id"])["channel"] for o in nexa["outlets"]} == {"Nexa"}
    assert {o["sells"] for o in desk.outlets("gurgaon", "test_drive", "Swift")["outlets"]} == {"Arena models"}
    assert {kb.get_outlet(o["outlet_id"])["type"] for o in desk.outlets("Mumbai", "service")["outlets"]} == {"workshop"}
    nexa_service = desk.outlets("Mumbai", "service", "Grand Vitara", near="Andheri")
    assert {o.get("services") for o in nexa_service["outlets"]} == {"Nexa cars"}
    with pytest.raises(ValidationError, match="not found"):
        desk.outlets("Timbuktu", "service")


def test_book_test_drive_end_to_end(desk):
    date = next_weekday()
    slots = desk.availability(DEL_N1, date, "test_drive")["showroom_slots"]
    assert slots
    b = desk.book_test_drive(
        name="muskan sharma",
        phone="+91 98765 43210",
        model_name="baleno",
        outlet_id=DEL_N1,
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
            outlet_id=DEL_N1,
            date=next_weekday(),
            slot="11:00",
        )


def test_slots_fill_up(desk):
    date = next_weekday(3)
    slot = desk.availability(PUN_A1, date, "test_drive")["showroom_slots"][0]
    for _ in range(3):
        try:
            desk.book_test_drive(
                name="X Y", phone="9876543210", model_name="Dzire", outlet_id=PUN_A1, date=date, slot=slot
            )
        except ValidationError:
            break
    assert slot not in desk.availability(PUN_A1, date, "test_drive")["showroom_slots"]


def test_book_service_and_cancel(desk):
    date = next_weekday()
    slot = desk.availability(BLR_W1, date, "service")["available_slots"][0]
    b = desk.book_service(
        name="Ravi",
        phone="nine eight seven six five four three two one zero",
        model_name="swift",
        registration_number="ka 01 mj 4521",
        service_type="regular service",
        outlet_id=BLR_W1,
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
        desk.availability(DEL_W1, d.isoformat(), "service")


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


def test_faq_leaves_out_weak_matches(desk):
    r = desk.faq("How many free services are included with a new car and what is the service schedule?")
    assert [x["id"] for x in r["results"]] == ["service-free", "service-interval"]


def test_reschedule_booking(desk):
    date = next_weekday()
    slots = desk.availability(HYD_W1, date, "service")["available_slots"]
    b = desk.book_service(
        name="Asha",
        phone="9876501234",
        model_name="Ertiga",
        registration_number="TS 09 EA 1234",
        service_type="AC service",
        outlet_id=HYD_W1,
        date=date,
        slot=slots[0],
        reminder_channel="WhatsApp",
    )
    assert b.details["reminder_channel"] == "WhatsApp"
    new_date = next_weekday(4)
    new_slot = desk.availability(HYD_W1, new_date, "service")["available_slots"][-1]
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
            name="A B", phone="9876543210", model_name="Swift", outlet_id=DEL_A1, date=date, slot="07:00"
        )
    assert "available" in str(e.value)


def test_reminder_channel_defaults_to_sms(desk):
    date = next_weekday()
    slot = desk.availability(JAI_A1, date, "test_drive")["showroom_slots"][0]
    b = desk.book_test_drive(
        name="Ravi", phone="9876543210", model_name="Brezza", outlet_id=JAI_A1, date=date, slot=slot
    )
    assert b.details["reminder_channel"] == "SMS"


def test_states_and_regions_ask_for_the_city(desk):
    mh = desk.outlets("Maharashtra", "buy")
    assert mh["region"] == "Maharashtra" and mh["outlets"] == [] and mh["hours"]
    assert {"Mumbai", "Pune"} <= set(mh["cities"]) and "Ask which city" in mh["suggestion"]
    # Three towns are examples, not the whole list.
    assert re.search(r"showrooms in \d{3} towns and cities, such as", mh["suggestion"])
    assert desk.outlets("महाराष्ट्र", "service")["region"] == "Maharashtra"
    assert {"Delhi", "Gurugram", "Noida"} <= set(desk.outlets("Delhi NCR", "buy", "Swift")["cities"])
    assert desk.outlets("Kerala", "buy")["cities"][:3] == ["Kochi", "Kozhikode", "Thiruvananthapuram"]


def test_every_place_in_india_has_a_nearest_outlet(desk):
    for place in ("Guwahati", "Kochi", "Port Blair", "Shillong"):
        assert desk.outlets(place, "service")["outlets"]
    far = desk.outlets("Leh", "buy")
    assert "km away" in far["suggestion"] and far["outlets"][0]["distance_km"] > 25


def test_sales_callback(desk):
    b = desk.request_callback(
        name="Neha", phone="98200 12345", location="Pune", model_name="Grand Vitara", preferred_time="tomorrow evening"
    )
    assert b.booking_id.startswith("CB-")
    assert (b.kind, b.model, b.slot) == ("callback", "Grand Vitara", "tomorrow evening")
    assert kb.get_outlet(b.outlet_id)["channel"] == "Nexa"
    assert desk.get_booking(b.booking_id).status == "confirmed"
    assert desk.request_callback(name="Neha", phone="98200 12345", location="Kochi").outlet_id != "NATIONAL"
    nowhere = desk.request_callback(name="Neha", phone="98200 12345", location="Atlantis")
    assert nowhere.outlet_name == "Maruti Suzuki sales team"


def test_earliest_availability_and_time_of_day(desk):
    res = desk.availability(DEL_N1, None, "test_drive", "evening")
    assert 1 <= len(res["earliest"]) <= 2
    for day in res["earliest"]:
        slots = day["showroom_slots"] + day["home_slots"]
        assert slots and all(_hour(s) >= 16 for s in slots) and len(day["showroom_slots"]) <= 3
    service = desk.availability(DEL_W1, "earliest", "service")
    assert all(date.fromisoformat(d["date"]).weekday() != 6 for d in service["earliest"])
    d = next_weekday()
    morning = desk.availability(DEL_W1, d, "service", "morning")["available_slots"]
    assert all(_hour(s) < 12 for s in morning)


def test_home_test_drive_needs_address_and_reg_number_is_optional(desk):
    d = next_weekday()
    res = desk.availability(NOI_A1, d, "test_drive")
    assert "home_slots" in res and "showroom_slots" in res
    slot = res["home_slots"][0]
    with pytest.raises(ValidationError, match="address"):
        desk.book_test_drive(
            name="Ravi",
            phone="9876543210",
            model_name="Swift",
            outlet_id=NOI_A1,
            date=d,
            slot=slot,
            home_test_drive=True,
        )
    b = desk.book_test_drive(
        name="Ravi",
        phone="9876543210",
        model_name="Swift",
        outlet_id=NOI_A1,
        date=d,
        slot=slot,
        home_test_drive=True,
        home_address="Sector 62, near Fortis",
    )
    assert b.details["home_address"] == "Sector 62, near Fortis"
    s_slot = desk.availability(NOI_W1, d, "service")["available_slots"][0]
    sv = desk.book_service(
        name="Ravi",
        phone="9876543210",
        model_name="Swift",
        registration_number=None,
        service_type="Periodic maintenance",
        outlet_id=NOI_W1,
        date=d,
        slot=s_slot,
    )
    assert sv.details["registration_number"] == "To be noted at the workshop"


def test_closest_outlets_by_pincode_and_area(desk):
    by_pin = desk.outlets("411045", "test_drive")
    assert by_pin["searched_near"] == "PIN code 411045"
    assert " in Pune is the closest to PIN code 411045" in by_pin["suggestion"]
    distances = [o["distance_km"] for o in by_pin["outlets"]]
    assert distances == sorted(distances) and distances[0] < 5 and len(distances) <= 4
    by_area = desk.outlets("Mumbai", "test_drive", "Swift", near="Dadar")
    assert by_area["searched_near"] == "Dadar, Mumbai" and by_area["outlets"][0]["distance_km"] < 5
    assert by_area["outlets"][0]["distance"].startswith("about ")
    assert "home_test_drive" in by_area


def test_an_outlet_in_the_callers_area_comes_first(desk):
    res = desk.outlets("Andheri, Maharashtra", "test_drive", "Brezza", near="Andheri")
    assert "Andheri" in res["outlets"][0]["name"] and res["outlets"][0]["distance"] == "in Andheri"
    assert "Andheri" in res["suggestion"].split(" is the closest")[0]


def test_an_outlet_in_the_area_searched_is_in_it_not_a_distance_from_its_middle(desk):
    res = desk.outlets("Pune", "test_drive", near="Baner")
    first = res["outlets"][0]
    assert "Baner" in first["name"] and first["distance"] == "in Baner" and "distance_km" not in first


def test_outlets_the_locator_put_at_another_spot_are_at_their_own_locality(desk):
    assert all("OMR" not in o["name"] for o in desk.outlets("Chennai", "buy", near="Anna Nagar")["outlets"])
    assert desk.outlets("603103", "buy")["outlets"][0]["name"] == "Arena Cresco, OMR"
    tathawade = desk.outlets("Pune", "service", near="Tathawade")["outlets"][0]
    assert tathawade["name"] == "Sumankirti Cars workshop, Tathawade" and tathawade["distance"] == "in Tathawade"
    assert "Tathawade" not in desk.outlets("Pune", "service")["outlets"][0]["name"]


def test_outlets_outside_their_own_pin_code_are_moved_into_it(desk):
    # The locator puts a Wakad and a Mundhwa workshop in Shivajinagar and a Moshi one at Pune's own map point.
    for pin in ("411016", "411005"):
        for purpose in ("service", "test_drive"):
            names = " ".join(o["name"] for o in desk.outlets(pin, purpose)["outlets"])
            assert not re.search(r"Wakad|Bhumkar|Mundhwa|Borhade|Lohgaon", names), names
    wakad = desk.outlets("Pune", "service", near="Wakad")["outlets"]
    assert any("MY Car" in o["name"] for o in wakad[:2])
    bhumkar = next(o for o in kb.outlets() if o["name"] == "Nexa Service MY Car, Bhumkar Chowk")
    assert kb.km((bhumkar["lat"], bhumkar["lng"]), kb.pin_place("411016").point) > 8


def test_an_outlet_named_after_a_road_its_address_never_mentions_takes_its_address_area(desk):
    # The locator names Chowgule's Erandwane Nexa workshop "Pune Satara Road"; a Shivajinagar caller heard Satara Road.
    names = [o["name"] for o in desk.outlets("Pune", "service", model_name="Baleno", near="411016")["outlets"]]
    assert "Nexa Service Chowgule Industries, Erandwane" in names
    assert not any("Satara" in n for n in names), names


def test_two_named_towns_get_one_outlet_each(desk):
    res = desk.outlets("Gurgaon", "test_drive", near="Noida")
    assert {res["searched_near"], res["also_near"]["searched_near"]} == {"Gurugram", "Noida"}
    assert "two places" in res["suggestion"] and "giving no distances" in res["suggestion"]


def test_a_city_wide_answer_splits_arena_and_nexa(desk):
    res = desk.outlets("Bengaluru", "test_drive")
    assert re.search(r"Bengaluru has \d+ showrooms \(\d+ Arena and \d+ Nexa\)", res["suggestion"])
    assert all("distance" not in o for o in res["outlets"])


def test_parallel_lookups_share_the_places_database():
    # The model may look up two places at once; each tool call runs in its own thread.
    asks = [("Bengaluru", "Koramangla"), ("Mumbai", "Andheri West"), ("Kolkata", "Salt Lake"), ("Pune", "Banerr")]
    asks += [("Hyderabad", "Banjara Hils"), ("Chennai", "Velacheri"), ("Delhi", "Lajpat Nagr"), ("Noida", "Sec 62")]

    def look_up_all(_):
        return [str(kb.locate(city, near).place) for city, near in asks * 5]

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(look_up_all, range(8)))
    assert all(r == results[0] for r in results)


@pytest.mark.parametrize(
    ("phone", "spoken"),
    [("02243030324", "022 4303 0324"), ("01412345678", "0141 234 5678"), ("08046801234", "080 4680 1234")],
)
def test_landlines_are_grouped_by_their_std_code(phone, spoken):
    assert _spoken_phone(phone) == spoken


def test_home_test_drive_uses_its_own_capacity(desk):
    d = next_weekday()
    res = desk.availability(PUN_A1, d, "test_drive")
    slot = res["home_slots"][0]
    b = desk.book_test_drive(
        name="Asha",
        phone="9876543210",
        model_name="Swift",
        outlet_id=PUN_A1,
        date=d,
        slot=slot,
        home_test_drive=True,
        home_address="Wakad, near Phoenix Mall",
    )
    assert b.kind == "home_test_drive" and b.booking_id.startswith("TD-")
    assert slot not in desk.availability(PUN_A1, d, "test_drive")["home_slots"]


def test_availability_gives_spoken_day_and_times(desk):
    d = today_ist() + timedelta(days=1)
    res = desk.availability(PUN_A2, d.isoformat(), "test_drive")
    assert res["day"] == f"tomorrow, {d.strftime('%A')}, {d.day} {d.strftime('%B')}"
    assert all(s.endswith(("AM", "PM")) for s in res["showroom_slots"] + res["home_slots"])
    earliest = desk.availability(PUN_A2, None, "test_drive")["earliest"][0]
    assert earliest["day"].split(", ")[-1] == f"{date.fromisoformat(earliest['date']).day} " + date.fromisoformat(
        earliest["date"]
    ).strftime("%B")


def test_sunday_service_offers_saturday_and_monday(desk):
    d = today_ist() + timedelta(days=2)
    while d.weekday() != 6:
        d += timedelta(days=1)
    with pytest.raises(ValidationError) as e:
        desk.availability(MUM_W1, d.isoformat(), "service")
    msg = str(e.value)
    sat, mon = d - timedelta(days=1), d + timedelta(days=1)
    assert f"Saturday, {sat.day} {sat.strftime('%B')} ({sat.isoformat()})" in msg
    assert f"Monday, {mon.day} {mon.strftime('%B')} ({mon.isoformat()})" in msg


def test_requested_time_outside_hours_offers_closest(desk):
    d = next_weekday()
    res = desk.availability(BLR_N2, d, "test_drive", requested_time="9 PM")
    assert "outside opening hours" in res["requested_time"] and "10 AM to 9 PM" in res["requested_time"]
    assert res["showroom_slots"] == desk.availability(BLR_N2, d, "test_drive")["showroom_slots"][-3:]
    free = res["showroom_slots"][0]
    assert (
        "is free at the showroom" in desk.availability(BLR_N2, d, "test_drive", requested_time=free)["requested_time"]
    )


def test_a_time_after_the_last_slot_gets_the_latest_and_a_weekend_day(desk):
    d = next_weekday()
    res = desk.availability(PUN_A1, d, "test_drive", requested_time="8 PM")
    assert date.fromisoformat(res["weekend"]["date"]).weekday() in (5, 6)
    assert "the latest I have is" in res["say"] and res["weekend"]["day"] in res["say"]
    if "outside opening hours" not in res["requested_time"]:
        assert "after the last test drive slot of the day, 6 PM" in res["requested_time"]
    assert "weekend" not in desk.availability(PUN_A1, d, "test_drive", requested_time="11 AM")


def test_suggestions_can_ask_for_mileage(desk):
    picks = [m["model"] for m in desk.suggest_models(10, None, None, 20)["matches"]]
    assert picks and "Brezza" not in picks
    assert all(kb.mileage_figure(kb.find_model(p)) >= 20 for p in picks)
    assert kb.mileage_figure(kb.find_model("Brezza"), "CNG") == 25
    assert kb.mileage_figure(kb.find_model("e Vitara")) is None


def test_availability_catches_wrong_channel_for_model(desk):
    with pytest.raises(ValidationError, match="Nexa"):
        desk.availability(PUN_A1, next_weekday(), "test_drive", model_name="Baleno")


def test_booking_accepts_spoken_slot_and_reports_spoken_time(desk):
    d = next_weekday()
    slot = desk.availability(JAI_A1, d, "test_drive")["showroom_slots"][0]
    b = desk.book_test_drive(name="Ravi", phone="9876543210", model_name="Swift", outlet_id=JAI_A1, date=d, slot=slot)
    assert b.slot == normalize_slot(slot)
    public = b.to_public()
    assert public["time"] == slot and public["day"].endswith(date.fromisoformat(d).strftime("%B"))
    assert public["booking_id_spoken"] == " ".join(b.booking_id.replace("-", ""))
    assert public["booking_id_spoken"].startswith("T D ")


def test_troubleshooting_goes_one_step_at_a_time_and_offers_a_repair_when_severe(desk):
    knock = desk.troubleshoot("the engine is knocking")
    assert knock["guide_id"] == "engine-knocking" and "only the first step" in knock["message"]
    assert "offer to book a running repair" in knock["message"]
    assert "offer to book" not in desk.troubleshoot("AC not cooling")["message"]


def test_outlet_suggestions(desk):
    city_only = desk.outlets("Bengaluru", "buy")
    assert "area or PIN code" in city_only["suggestion"] and city_only["outlets_in_city"] > 3
    assert all("distance_km" not in o for o in city_only["outlets"])
    assert {o["sells"] for o in city_only["outlets"]} == {"Arena models", "Nexa models"}
    by_pin = desk.outlets("Bangalore", "test_drive", "Fronx", near="560034")
    assert "closest" in by_pin["suggestion"] and by_pin["outlets"][0]["distance_km"] < 5
    assert "how far" not in by_pin["suggestion"] and "outlets_in_city" not in by_pin
    kharadi = desk.outlets("Pune", "test_drive", "Brezza", near="Kharadi")
    assert "Say how far it is from Kharadi" in kharadi["suggestion"]
    by_area = desk.outlets("Mumbai", "test_drive", "Swift", near="Andheri")
    assert "is in Andheri itself" in by_area["suggestion"] and by_area["searched_near"] == "Andheri, Mumbai"
    unknown = desk.outlets("Pune", "buy", near="Zzyzx Colony")
    assert "not found in Pune" in unknown["suggestion"] and "PIN code" in unknown["suggestion"]
    twice = desk.outlets("Indiranagar", "buy")
    assert twice["outlets"] == [] and "Bengaluru" in twice["suggestion"] and "Lucknow" in twice["suggestion"]
    assert {o["sells"] for o in desk.outlets("Bangalore", "buy", "Nexa")["outlets"]} == {"Nexa models"}


def test_whole_country_is_not_a_place(desk):
    with pytest.raises(ValidationError, match="which city"):
        desk.outlets("India", "test_drive", "Swift")


def test_booking_lookup_needs_matching_phone(desk):
    d = next_weekday()
    slot = desk.availability(MUM_A1, d, "test_drive")["showroom_slots"][0]
    b = desk.book_test_drive(name="Priya", phone="9876543210", model_name="Swift", outlet_id=MUM_A1, date=d, slot=slot)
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


def test_availability_says_showroom_and_home_times_together(desk):
    outlet = next(o["id"] for o in kb.outlets() if o["type"] == "showroom" and o["city"] == "Pune")
    d = today_ist() + timedelta(days=3)
    res = desk.availability(outlet, d.isoformat(), "test_drive")
    showroom, home = res["showroom_slots"][:3], res["home_slots"][:3]
    assert res["say"].startswith(f"{d.strftime('%A')}, {d.day} {d.strftime('%B')}, I have {showroom[0]}")
    assert f"{showroom[-1]} at the showroom, and" in res["say"] and res["say"].endswith(f"{home[-1]} at your home.")
    free = desk.availability(outlet, d.isoformat(), "test_drive", requested_time=showroom[0])
    assert f"{showroom[0]} is free at the showroom" in free["say"]
    earliest = desk.availability(outlet, None, "test_drive")
    first = earliest["earliest"][0]
    assert earliest["say"].startswith(f"The earliest at {earliest['outlet']} is {first['day']}, at ")
    workshop = next(o["id"] for o in kb.outlets() if o["type"] == "workshop" and o["city"] == "Pune")
    weekday = d + timedelta(days=1) if d.weekday() == 6 else d
    assert "showroom" not in desk.availability(workshop, weekday.isoformat(), "service")["say"]


def test_a_part_of_day_passed_as_the_requested_time_filters_by_it(desk):
    outlet = next(o["id"] for o in kb.outlets() if o["type"] == "showroom" and o["city"] == "Pune")
    d = (today_ist() + timedelta(days=3)).isoformat()
    res = desk.availability(outlet, d, "test_drive", requested_time="evening")
    assert "requested_time" not in res
    assert res["showroom_slots"] == desk.availability(outlet, d, "test_drive", "evening")["showroom_slots"]
    assert all(int(s.split()[0]) >= 4 and s.endswith("PM") for s in res["showroom_slots"])


def test_suggestions_offer_only_fuels_that_fit_the_budget(desk):
    ten = desk.suggest_models(10, None, 5)
    assert ten["fuels_in_budget"] == ["Petrol", "CNG"]
    assert "Strong Hybrid" not in ten["message"] and "Electric" not in ten["message"]
    electric = desk.suggest_models(10, "Electric", None)
    assert electric["matches"] == [] and "Petrol, CNG" in electric["message"]
    assert "Strong Hybrid" in desk.suggest_models(20, None, None)["fuels_in_budget"]
    assert "fuels_in_budget" not in desk.suggest_models(None, "CNG", 7)


@pytest.mark.parametrize(
    ("location", "near", "expected"),
    [
        ("Koramangala, Bangalore", None, "Koramangala, Bengaluru"),
        ("Pune", "Kharadi", "Kharadi, Pune"),
        ("Hyderabad", "Madhapur", "Madhapur, Hyderabad"),
        ("Chennai", "T Nagar", "Thyagaraya Nagar, Chennai"),
        ("Mumbai", "Thane", "Thane"),
        ("Andheri West Mumbai", None, "Andheri, Mumbai"),
        ("Bangalore", "560 034", "PIN code 560034"),
        ("Delhi", "Connaught Place", "Connaught Place, Delhi"),
        ("बेंगलुरु", None, "Bengaluru"),
        ("Bombay", None, "Mumbai"),
        ("Aurangabad, Bihar", None, "Aurangabad"),
        ("Noida", "Sec 62", "Sector 62, Noida"),
        ("Mohali", "Phase 7", "Phase 7, Mohali"),
        ("Gurgaon", "Cyber City", "Cyber City, Gurugram"),
        ("Delhi", "Dwarka Sector 10", "Dwarka, Delhi"),
        ("Bangalore", "near the airport", "Bengaluru Airport, Bengaluru"),
        ("Whitefield", None, "Whitefield, Bengaluru"),
        ("Raipur", None, "Raipur"),
    ],
)
def test_locate_reads_cities_areas_and_pin_codes(location, near, expected):
    place = kb.locate(location, near).place
    assert place is not None and place.name == expected


def test_locate_keeps_areas_inside_the_named_city():
    bihar = kb.locate("Aurangabad, Bihar").place
    assert bihar is not None and bihar.state == "Bihar"
    madhapur = kb.locate("Hyderabad", "Madhapur").place
    assert madhapur is not None and kb.km(madhapur.point, (17.448, 78.391)) < 3
    raipur = kb.locate("Raipur").place
    assert raipur is not None and raipur.state == "Chhattisgarh" and kb.km(raipur.point, (21.25, 81.63)) < 15
    kharadi = kb.locate("Kharadi, Pune").place
    assert kharadi is not None and kharadi.name == "Kharadi, Pune"


def test_locate_does_not_guess_sector_numbers_or_long_roads():
    assert kb.locate("Noida", "Sector 15").place is None or "Rohini" not in kb.locate("Noida", "Sector 15").place.name
    assert kb.locate("Mohali", "Sector 70").place is None or "Sundargarh" not in str(kb.locate("Mohali", "Sector 70"))
    road = kb.locate("Bangalore", "Outer Ring Road")
    assert road.place is None or road.place.kind == "city"
