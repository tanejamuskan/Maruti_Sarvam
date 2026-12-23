"""Business logic behind the voice agent's tools. Pure Python, no LiveKit dependency, so it is unit-testable."""

from __future__ import annotations

import re
from collections import Counter
from datetime import timedelta
from typing import Any, Literal

from . import knowledge as kb
from .bookings import SERVICE_TYPES, SLOTS, Booking, BookingKind, BookingStore, new_booking_id
from .validation import (
    MAX_DAYS_AHEAD,
    ValidationError,
    clean_name,
    normalize_phone,
    normalize_registration,
    normalize_slot,
    parse_date,
    spoken_date,
    spoken_time,
    today_ist,
)

OutletPurpose = Literal["buy", "test_drive", "service"]
TimeOfDay = Literal["morning", "afternoon", "evening"]
TIME_OF_DAY_HOURS = {"morning": (0, 12), "afternoon": (12, 16), "evening": (16, 24)}
_WHERE = {"showroom_slots": "at the showroom", "home_slots": "at your home", "available_slots": ""}


def _either(times: list[str]) -> str:
    return times[0] if len(times) == 1 else f"{', '.join(times[:-1])} or {times[-1]}"


def _say_slots(result: dict[str, Any], requested: str | None) -> str:
    """The free times of an availability result as one spoken line, showroom and home together."""
    day = result["day"][0].upper() + result["day"][1:]
    where = [_WHERE[k] for k in _WHERE if requested in result.get(k, [])]
    if requested and where:
        return f"{day}, {requested} is free {' and '.join(where)}.".replace("  ", " ").replace(" .", ".")
    weekend = result.get("weekend")
    if weekend:
        latest = " or ".join(f"{result[k][-1]} {_WHERE[k]}".strip() for k in _WHERE if result.get(k))
        k = next(k for k in _WHERE if weekend.get(k))
        return (
            f"{day}, the latest I have is {latest}. On {weekend['day']}, I have {weekend[k][-1]} {_WHERE[k]}.".replace(
                " .", "."
            )
        )
    offers = [f"{_either(result[k][:3])} {_WHERE[k]}".strip() for k in _WHERE if result.get(k)]
    say = f"{day}, I have {', and '.join(offers)}."
    nxt = result.get("next_home_slots")
    if "home_slots" in result and not result["home_slots"] and nxt:
        say += f" The first home slots are on {nxt['day']}, at {_either(nxt['home_slots'])}."
    return say


_PART_OF_DAY: dict[str, TimeOfDay] = {
    "morning": "morning",
    "afternoon": "afternoon",
    "evening": "evening",
    "night": "evening",
    "shaam": "evening",
    "subah": "morning",
}
OPEN_HOURS = {"showroom": (10, 21), "workshop": (9, 18)}

ROADSIDE_ASSISTANCE = "1800 102 1800"
HELPLINE = "1800 102 1800"
REMINDER_CHANNELS = {"sms": "SMS", "whatsapp": "WhatsApp", "both": "SMS and WhatsApp"}
_ON_HIGHWAY = re.compile(r"\b(highway|expressway|motorway|nh ?\d+)\b", re.I)


def _reminder(channel: str | None) -> str:
    key = (channel or "sms").strip().lower().replace(" ", "")
    if key in ("smsandwhatsapp", "whatsappandsms"):
        key = "both"
    return REMINDER_CHANNELS.get(key, "SMS")


def coverage_summary() -> str:
    c = kb.coverage()
    return (
        f"every Maruti Suzuki showroom and workshop in India, from Maruti Suzuki's dealer locator: {c['showrooms']:,} "
        f"showrooms and {c['workshops']:,} workshops in {c['cities']:,} cities and towns"
    )


def _distance(d: float) -> float:
    return round(d, 1) if d < 10 else float(round(d))


def _how_far(d: float, o: dict[str, Any] | None = None, place: kb.Place | None = None) -> str:
    if o and o.get("approximate"):
        return f"somewhere in {o['city']} (its exact spot isn't listed)"
    if o and place and place.kind == "area" and _in_area(o, place):
        return f"in {place.name.split(',')[0]}"
    return "under a kilometre away" if d < 1 else f"about {_distance(d):g} km away"


def _in_area(o: dict[str, Any], place: kb.Place) -> bool:
    """An outlet in the very area searched (the Baner showroom for Baner): a distance from the area's middle means
    nothing to the caller."""
    area = re.sub(r"[^a-z0-9]", "", place.name.split(",")[0].lower())
    return len(area) >= 4 and area in re.sub(r"[^a-z0-9]", "", o["area"].lower())


def _spoken_phone(phone: str) -> str:
    """A landline grouped the way people read it out: 022 4303 0324, 0141 234 5678."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) != 11 or not digits.startswith("0"):
        return phone
    code = 3 if digits[1:3] in {"11", "20", "22", "33", "40", "44", "79", "80"} else 4
    return f"{digits[:code]} {digits[code:-4]} {digits[-4:]}"


def _open_window(o: dict[str, Any]) -> tuple[int, int]:
    """Opening and closing hour: a showroom's own hours from the locator, else the usual hours for its type."""
    m = re.fullmatch(r"(\d+)(?::\d+)? (AM|PM) to (\d+)(?::\d+)? (AM|PM)", o.get("hours") or "")
    if o["type"] != "showroom" or not m:
        return OPEN_HOURS[o["type"]]

    def hour(h: str, half: str) -> int:
        return int(h) % 12 + (12 if half == "PM" else 0)

    return hour(m.group(1), m.group(2)), hour(m.group(3), m.group(4))


def _filter_slots(slots: list[str], time_of_day: str | None) -> list[str]:
    if not time_of_day or time_of_day not in TIME_OF_DAY_HOURS:
        return slots
    lo, hi = TIME_OF_DAY_HOURS[time_of_day]
    return [s for s in slots if lo <= _hour(s) < hi]


def _hour(slot: str) -> int:
    return int(slot.split(":")[0])


def _lakh(x: float) -> str:
    return f"{x:g}"


def _model_summary(m: dict[str, Any]) -> dict[str, Any]:
    lo, hi = m["price_lakh"]
    return {
        "model": m["name"],
        "sold_at": m["channel"],
        "body_type": m["body"],
        "fuel_options": m["fuels"],
        "indicative_ex_showroom_price": f"{_lakh(lo)} to {_lakh(hi)} lakh rupees",
        "seats": m["seats"],
        "mileage": m["mileage"],
        "highlights": m["highlights"],
    }


def _match_service_type(raw: str) -> str:
    r = raw.lower()
    keywords = [
        (("first", "1st", "pehli"), "First free service"),
        (("second", "2nd", "doosri", "dusri"), "Second free service"),
        (("third", "3rd", "teesri"), "Third free service"),
        (("ac", "air condition", "cooling"), "AC service"),
        (("alignment", "balancing", "wheel"), "Wheel alignment and balancing"),
        (("insurance", "claim"), "Insurance claim repair"),
        (("body", "paint", "dent", "scratch", "accident"), "Body and paint repair"),
        (("repair", "problem", "issue", "noise", "running"), "Running repair"),
        (("periodic", "regular", "general", "paid", "maintenance", "routine"), "Periodic maintenance service"),
    ]
    for keys, service in keywords:
        if any(k in r.split() or (len(k) > 3 and k in r) for k in keys):
            return service
    raise ValidationError(f"Unknown service type '{raw}'. Valid types: {', '.join(SERVICE_TYPES)}.")


class SupportDesk:
    def __init__(self, store: BookingStore | None = None) -> None:
        self.store = store or BookingStore()

    def car_info(self, model_name: str) -> dict[str, Any]:
        m = kb.find_model(model_name)
        if not m:
            names = ", ".join(
                f"{x['name']} ({x['body'].lower()}, {_lakh(x['price_lakh'][0])} to {_lakh(x['price_lakh'][1])} lakh)"
                for x in kb.catalog()
            )
            raise ValidationError(
                f"'{model_name}' is not in the current Maruti Suzuki range. Say so plainly, and suggest the current "
                f"model with the same body type, if any, with its indicative ex-showroom price from this list. "
                f"Current models: {names}."
            )
        return {
            **_model_summary(m),
            "note": "Indicative sample prices. On-road price varies by city and variant. A feature that isn't listed "
            "here isn't confirmed for this model: say so, without guessing, and that the showroom confirms variant "
            "features. Never name these fields. Say only the facts the caller asked about, in at most 30 words for "
            "the whole reply even when comparing two models, with units in words (km per litre, not kmpl).",
        }

    def suggest_models(
        self,
        budget_lakh: float | None = None,
        fuel: str | None = None,
        seats: int | None = None,
        min_mileage: float | None = None,
    ) -> dict[str, Any]:
        picks = kb.recommend_models(budget_lakh, fuel, seats, min_mileage=min_mileage)
        in_budget = kb.recommend_models(budget_lakh, None, None, limit=len(kb.catalog())) if budget_lakh else []
        fuels = list(dict.fromkeys(f for m in in_budget for f in m["fuels"]))
        budget_note = (
            f" Within {_lakh(budget_lakh)} lakh the fuels are {', '.join(fuels)}; never offer any other fuel."
            if fuels
            else ""
        )
        if not picks:
            return {
                "matches": [],
                **({"fuels_in_budget": fuels} if fuels else {}),
                "message": "No model fits all of these needs. Ask which need matters most." + budget_note,
            }
        return {
            "matches": [_model_summary(m) for m in picks],
            **({"fuels_in_budget": fuels} if fuels else {}),
            "message": "Best fit first. Suggest at most 2, each with its starting price (from X lakh) and "
            + ("its mileage" if min_mileage else "one reason that fits the caller's need")
            + ", in at most 30 words."
            + budget_note,
        }

    @staticmethod
    def _channel(model_name: str | None) -> str | None:
        if not model_name:
            return None
        if model_name.strip().lower() in ("arena", "nexa"):
            return model_name.strip().title()
        m = kb.find_model(model_name)
        return m["channel"] if m else None

    @staticmethod
    def _pick(place: kb.Place, outlet_type: str, channel: str | None) -> list[tuple[dict[str, Any], float]]:
        """The nearest outlets: 3 of the caller's channel, or 2 Arena and 2 Nexa showrooms when no model is chosen.
        Nexa cars go to the nearest Nexa Service workshops when one is within 25 km, Arena cars to Arena workshops."""
        if outlet_type == "showroom":
            if channel:
                return kb.nearest_outlets(place, "showroom", channel)
            both = kb.nearest_outlets(place, "showroom", "Arena", 2) + kb.nearest_outlets(place, "showroom", "Nexa", 2)
            return sorted(both, key=lambda x: x[1])
        if channel == "Nexa":
            nexa = kb.nearest_outlets(place, "workshop", "Nexa")
            if nexa and nexa[0][1] <= 25:
                return nexa
            return kb.nearest_outlets(place, "workshop")
        if channel is None:
            # Nexa Service workshops take only Nexa cars; with the model unknown, general workshops come first.
            near = kb.nearest_outlets(place, "workshop", None, 8)
            general = [x for x in near if x[0]["channel"] != "Nexa"]
            return (general[:3] or near[:3]) if general and general[0][1] <= near[0][1] + 5 else near[:3]
        return kb.nearest_outlets(place, "workshop", channel)

    @staticmethod
    def _outlet_suggestion(
        picks: list[tuple[dict[str, Any], float]],
        place: kb.Place,
        unplaced: str | None,
        label: str,
        by_channel: Counter,
    ) -> str:
        first, d = picks[0]
        in_city = sum(by_channel.values())
        if place.kind == "city" and in_city == 0:
            return (
                f"There is no {label} in {place.city}. The nearest is {first['name']} in {first['city']}, about "
                f"{_distance(d):g} km away. Say how far it is, then offer it or a callback."
            )
        if place.kind == "city":
            lead = (
                f"'{unplaced}' was not found in {place.city}, so these are the {label}s nearest the city centre. "
                if unplaced
                else ""
            )
            if in_city > len(picks):
                split = (
                    f" ({by_channel['Arena']} Arena and {by_channel['Nexa']} Nexa)"
                    if label == "showroom" and len(by_channel) > 1
                    else ""
                )
                return (
                    f"{lead}{place.city} has {in_city} {label}s{split} and the caller's area isn't known yet, so none "
                    f"of them is the closest. Say how many there are, name one, and ask their area or PIN code, for "
                    f"example: '{place.city} has {in_city} {label}s. One is {first['name']}. Which area or PIN code "
                    "are you in?' Give no distances."
                )
            if len(picks) == 1 or in_city == 1:
                return f"{lead}{first['name']} is the only {label} in {place.city}. Use it; don't ask the caller to choose."
            return f"{lead}Name these {label}s and ask which suits the caller."
        if d > 25:
            return (
                f"The nearest {label} to {place.name} is {first['name']} in {first['city']}, about {_distance(d):g} km "
                "away. Say how far it is, then offer it or a callback."
            )
        mixed = len({o["channel"] for o, _ in picks}) > 1 and label == "showroom"
        which = "; say which outlets are Arena and which Nexa if the caller has no model in mind." if mixed else "."
        if place.kind == "area" and _in_area(first, place) and not first.get("approximate"):
            area = place.name.split(",")[0]
            return f"{first['name']} is in {area} itself. Say it is in {area} and suggest it{which}"
        say = f"Say how far it is from {place.name.split(',')[0]}, suggest it" if place.kind == "area" else "Suggest it"
        town = f" in {first['city']}" if place.kind == "pin" and first["city"] not in first["name"] else ""
        return (
            f"{first['name']}{town} is the closest to {place.name}, {_how_far(d, first, place)}. {say} and move on"
            f"{which}"
        )

    def outlets(
        self, location: str, purpose: OutletPurpose, model_name: str | None = None, near: str | None = None
    ) -> dict[str, Any]:
        if kb.is_whole_country(location) and not (near or "").strip():
            raise ValidationError(
                "That is the whole country, not a place. Ask which city or area the caller is in, or their PIN code."
            )
        outlet_type = "workshop" if purpose == "service" else "showroom"
        channel = self._channel(model_name)
        label = f"{channel} {outlet_type}" if channel and outlet_type == "showroom" else outlet_type
        found = kb.locate(location, near)
        if found.options:
            places = [p.city for p in found.options]
            return {
                "cities": places,
                "hours": kb.outlet_hours(outlet_type),
                "outlets": [],
                "suggestion": f"'{near or location}' could be in {', '.join(places[:-1])} or {places[-1]}. Ask which "
                f"city, offering {places[0]} as the likely one, then call find_outlets again.",
            }
        if found.place is None and found.state:
            cities = kb.top_cities(found.state)[:3]
            towns = kb.towns_with(found.state, outlet_type, channel)
            named = ", ".join(cities[:-1]) + f" and {cities[-1]}" if len(cities) > 1 else "".join(cities)
            where = f"{towns} towns and cities, such as {named}" if towns > len(cities) else named
            return {
                "region": found.state,
                "cities": cities,
                "hours": kb.outlet_hours(outlet_type),
                "outlets": [],
                "suggestion": f"{found.state} has {label}s in {where}. Ask which city or area the caller is in, "
                "naming these as examples.",
            }
        if found.place is None:
            raise ValidationError(
                f"'{found.unplaced or location}' was not found. Ask which city it is in, or the caller's PIN code."
            )
        place = found.place
        picks = self._pick(place, outlet_type, channel)
        if place.kind == "area":
            # The caller's own area: an outlet in it comes first, wherever the area's middle happens to be.
            own = [x for x in kb.nearest_outlets(place, outlet_type, channel, 10) if _in_area(x[0], place)]
            if own and not _in_area(picks[0][0], place):
                picks = [own[0]] + [x for x in picks if x[0] is not own[0][0]][: len(picks) - 1]
        in_city: Counter[str] = Counter()
        if place.kind == "city":
            in_city = Counter(
                o["channel"]
                for o in kb.outlets()
                if o["type"] == outlet_type
                and (channel is None or outlet_type == "workshop" or o["channel"] == channel)
                and (o["city"] == place.city or kb.km((o["lat"], o["lng"]), place.point) <= 12)
            )

        def entry(o: dict[str, Any], d: float, measured: bool) -> dict[str, Any]:
            return {
                "outlet_id": o["id"],
                "name": o["name"],
                "city": o["city"],
                "address": o["address"],
                **({"distance": _how_far(d, o, place)} if measured else {}),
                **(
                    {"distance_km": _distance(d)}
                    if measured and not o.get("approximate") and not _in_area(o, place)
                    else {}
                ),
                **({"phone": _spoken_phone(o["phone"])} if o.get("phone") else {}),
                **({"hours": kb.outlet_hours(o)} if kb.outlet_hours(o) != hours else {}),
                **({"sells": f"{o['channel']} models"} if outlet_type == "showroom" else {}),
                **({"services": "Nexa cars"} if outlet_type == "workshop" and o["channel"] == "Nexa" else {}),
            }

        measured = place.kind != "city" or not in_city
        hours = kb.outlet_hours(picks[0][0])
        result: dict[str, Any] = {
            "searched_near": place.name,
            "cities": sorted({o["city"] for o, _ in picks}),
            "hours": hours,
            "outlets": [entry(o, d, measured) for o, d in picks],
        }
        if place.approximate and place.kind == "pin":
            result["note"] = f"{place.name} is placed approximately, from neighbouring PIN codes."
        if outlet_type == "showroom" and purpose == "test_drive":
            result["home_test_drive"] = "Available from every showroom: the car comes to the customer's home or office."
        if place.kind == "city" and sum(in_city.values()) > len(picks):
            result["outlets_in_city"] = sum(in_city.values())
        result["suggestion"] = self._outlet_suggestion(picks, place, found.unplaced, label, in_city)
        result["suggestion"] += " Reply in at most 30 words, with hours or phone numbers only if asked."
        if found.also and (other := self._pick(found.also, outlet_type, channel)):
            o, d = other[0]
            result["also_near"] = {"searched_near": found.also.name, "outlets": [entry(o, d, False)]}
            result["suggestion"] = (
                f"The caller named two places. Offer one {label} in each, {picks[0][0]['name']} for "
                f"{place.name} and {o['name']} for {found.also.name}, giving no distances, and ask which suits them. "
                "Reply in at most 30 words, with hours or phone numbers only if asked."
            )
        return result

    def _outlet(self, outlet_id: str, purpose: BookingKind) -> dict[str, Any]:
        o = kb.get_outlet(outlet_id)
        expected = "workshop" if purpose == "service" else "showroom"
        if not o or o["type"] != expected:
            raise ValidationError(f"'{outlet_id}' is not a valid {expected} ID. Call find_outlets first.")
        return o

    def availability(
        self,
        outlet_id: str,
        date: str | None,
        purpose: BookingKind,
        time_of_day: TimeOfDay | None = None,
        requested_time: str | None = None,
        model_name: str | None = None,
        home_only: bool = False,
    ) -> dict[str, Any]:
        """Free slots, as spoken times ("4 PM"). For test drives, returns both showroom and home test drive slots,
        or only home slots with home_only. A test-drive day without a home slot also gets next_home_slots, the
        next day that has one.

        With requested_time, each list holds the free times closest to it, and the result says whether that exact
        time is free and whether it is outside opening hours.
        """
        o = self._outlet(outlet_id, purpose)
        time_of_day = _PART_OF_DAY.get((time_of_day or "").strip().lower(), time_of_day)
        if requested_time and requested_time.strip().lower() in _PART_OF_DAY:
            time_of_day = time_of_day or _PART_OF_DAY[requested_time.strip().lower()]
            requested_time = None
        if model_name and purpose != "service":
            m = kb.find_model(model_name)
            if m and m["channel"] != o["channel"]:
                raise ValidationError(
                    f"{m['name']} is sold only at {m['channel']} showrooms, and {o['name']} is an {o['channel']} "
                    f"showroom. Tell the caller, then call find_outlets with model_name {m['name']}."
                )
        kinds: list[BookingKind] = (
            ["test_drive", "home_test_drive"] if purpose in ("test_drive", "home_test_drive") else [purpose]
        )
        if home_only and purpose != "service":
            kinds = ["home_test_drive"]
        allow_sunday = purpose != "service"
        wanted = normalize_slot(requested_time) if requested_time else None

        def free(kind: BookingKind, d: Any) -> list[str]:
            slots = _filter_slots(self.store.available_slots(kind, o["id"], d), time_of_day)
            if wanted:
                slots = sorted(sorted(slots, key=lambda s: abs(_hour(s) - _hour(wanted)))[:3])
            return [spoken_time(s) for s in slots]

        def label(kind: BookingKind) -> str:
            return {"test_drive": "showroom_slots", "home_test_drive": "home_slots"}.get(kind, "available_slots")

        def day_fields(d: Any) -> dict[str, str]:
            return {"date": d.isoformat(), "day": spoken_date(d)}

        if not date or date.strip().lower() in ("earliest", "any", "anytime", "asap", "soonest"):
            options = []
            start_day = today_ist()
            for offset in range(15):
                d = start_day + timedelta(days=offset)
                if d.weekday() == 6 and not allow_sunday:
                    continue
                day = {label(k): free(k, d)[:3] for k in kinds}
                if any(day.values()):
                    options.append({**day_fields(d), **day})
                if len(options) == 2:
                    break
            if not options:
                return {
                    "outlet": o["name"],
                    "earliest": [],
                    "message": "Nothing free in the next 2 weeks. Offer a callback.",
                }
            first = options[0]
            times = {k: v for k, v in first.items() if k.endswith("_slots") and v}
            soonest = min((t for v in times.values() for t in v), key=lambda t: _hour(normalize_slot(t)))
            where = " or ".join(_WHERE[k] for k, v in times.items() if soonest in v and _WHERE[k])
            say = f"The earliest at {o['name']} is {first['day']}, at {soonest}{' ' + where if where else ''}."
            return {"outlet": o["name"], "earliest": options, "say": say}

        d = parse_date(date, allow_sunday=allow_sunday)
        result: dict[str, Any] = {"outlet": o["name"], **day_fields(d)}
        any_free = False
        for k in kinds:
            slots = free(k, d)
            any_free = any_free or bool(slots)
            result[label(k)] = slots
        if wanted:
            result["requested_time"] = self._requested_time_note(o, d, kinds, wanted)
            if _hour(wanted) > max(_hour(s) for k in kinds for s in SLOTS[k]):
                last = today_ist() + timedelta(days=MAX_DAYS_AHEAD)
                weekend_days = (5, 6) if allow_sunday else (5,)
                for x in (d + timedelta(days=i) for i in range(1, 8)):
                    if x.weekday() in weekend_days and x <= last and any(free(k, x) for k in kinds):
                        result["weekend"] = {**day_fields(x), **{label(k): free(k, x) for k in kinds}}
                        break
        if "home_test_drive" in kinds and not result["home_slots"]:
            last = today_ist() + timedelta(days=MAX_DAYS_AHEAD)
            later = [x for x in (d + timedelta(days=i) for i in range(1, 15)) if x <= last]
            for tod in dict.fromkeys([time_of_day, None]):
                hit = next((x for x in later if self._home_slots(o, x, tod)), None)
                if hit:
                    result["next_home_slots"] = {**day_fields(hit), "home_slots": self._home_slots(o, hit, tod)[:3]}
                    break
        if any_free:
            result["say"] = _say_slots(result, wanted and spoken_time(wanted))
        if not any_free:
            other = [s for k in kinds for s in self.store.available_slots(k, o["id"], d)]
            if other and time_of_day:
                times = ", ".join(spoken_time(s) for s in sorted(set(other))[:3])
                result["message"] = f"No {time_of_day} slots on this date. Other times that day: {times}."
            else:
                nxt = self.availability(o["id"], None, purpose, time_of_day, home_only=home_only)["earliest"]
                result["message"] = "Fully booked on this date."
                if nxt:
                    result["next_available"] = nxt[0]
        return result

    def _home_slots(self, o: dict[str, Any], d: Any, time_of_day: TimeOfDay | None) -> list[str]:
        return [
            spoken_time(s)
            for s in _filter_slots(self.store.available_slots("home_test_drive", o["id"], d), time_of_day)
        ]

    def _requested_time_note(self, o: dict[str, Any], d: Any, kinds: list[BookingKind], wanted: str) -> str:
        said = spoken_time(wanted)
        free = [k for k in kinds if wanted in self.store.available_slots(k, o["id"], d)]
        if free:
            where = " and ".join("at the showroom" if k == "test_drive" else "at home" for k in free)
            return f"{said} is free{'' if kinds == ['service'] else ' ' + where}."
        open_h, close_h = _open_window(o)
        if not open_h <= _hour(wanted) < close_h:
            return (
                f"{said} is outside opening hours ({kb.outlet_hours(o)}). Say so once, in a few words, then offer the "
                "times in say."
            )
        last = max((s for k in kinds for s in SLOTS[k]), key=_hour)
        if _hour(wanted) > _hour(last):
            what = "service" if kinds == ["service"] else "test drive"
            return (
                f"{said} is after the last {what} slot of the day, {spoken_time(last)}. Say so once, in a few words, "
                "then offer the times in say."
            )
        return f"{said} is not free. Offer the closest times listed."

    def _reserve(self, kind: BookingKind, outlet: dict[str, Any], date: str, slot: str) -> tuple[str, str]:
        d = parse_date(date, allow_sunday=kind != "service")
        slot = normalize_slot(slot)
        available = self.store.available_slots(kind, outlet["id"], d)
        if slot not in available:
            if not available:
                raise ValidationError(f"No slots are left on {spoken_date(d)}. Ask the customer for another date.")
            nearest = sorted(available, key=lambda s: abs(_hour(s) - _hour(slot)))[:2]
            raise ValidationError(
                f"{spoken_time(slot)} on {spoken_date(d)} is not available. Offer the nearest: "
                f"{', '.join(spoken_time(s) for s in nearest)}."
            )
        return d.isoformat(), slot

    def identify_caller(self, phone: str, name: str | None = None) -> dict[str, Any]:
        number = normalize_phone(phone)
        known = self.store.customer(number)
        if known:
            return {
                "registered": True,
                "name": known["name"],
                "phone": number,
                "next": f"Welcome {known['name']} back by name in a few words, then carry on with what they asked. "
                "Don't ask their name or number again in this call.",
            }
        if not (name or "").strip():
            return {
                "registered": False,
                "phone": number,
                "next": "This number isn't registered. Ask their name, then call identify_caller with the number "
                "and name.",
            }
        self.store.register(number, clean_name(name))
        return {
            "registered": False,
            "saved": True,
            "name": clean_name(name),
            "phone": number,
            "next": "Thank them by name in a few words, then carry on with what they asked. Don't ask their name or "
            "number again in this call.",
        }

    def book_test_drive(
        self,
        *,
        name: str,
        phone: str,
        model_name: str,
        outlet_id: str,
        date: str,
        slot: str,
        home_test_drive: bool = False,
        home_address: str | None = None,
        fuel_preference: str | None = None,
        reminder_channel: str | None = None,
    ) -> Booking:
        if home_test_drive and not (home_address or "").strip():
            raise ValidationError("A home test drive needs the customer's address and landmark. Ask for it.")
        m = kb.find_model(model_name)
        if not m:
            raise ValidationError(f"No Maruti Suzuki model matches '{model_name}'.")
        o = self._outlet(outlet_id, "test_drive")
        if o["channel"] != m["channel"]:
            raise ValidationError(
                f"{m['name']} is sold at {m['channel']} showrooms, but {o['name']} is a {o['channel']} showroom."
            )
        kind: BookingKind = "home_test_drive" if home_test_drive else "test_drive"
        d, s = self._reserve(kind, o, date, slot)
        booking = Booking(
            booking_id=new_booking_id(kind),
            kind=kind,
            name=clean_name(name),
            phone=normalize_phone(phone),
            model=m["name"],
            city=o["city"],
            outlet_id=o["id"],
            outlet_name=o["name"],
            outlet_address=o["address"],
            date=d,
            slot=s,
            details={
                "home_test_drive": home_test_drive,
                "home_address": (home_address or "").strip() if home_test_drive else "",
                "fuel_preference": fuel_preference,
                "reminder_channel": _reminder(reminder_channel),
            },
        )
        return self.store.create(booking)

    def book_service(
        self,
        *,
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
        reminder_channel: str | None = None,
    ) -> Booking:
        m = kb.find_model(model_name)
        model = m["name"] if m else model_name.strip().title()
        o = self._outlet(outlet_id, "service")
        d, s = self._reserve("service", o, date, slot)
        booking = Booking(
            booking_id=new_booking_id("service"),
            kind="service",
            name=clean_name(name),
            phone=normalize_phone(phone),
            model=model,
            city=o["city"],
            outlet_id=o["id"],
            outlet_name=o["name"],
            outlet_address=o["address"],
            date=d,
            slot=s,
            details={
                "registration_number": normalize_registration(registration_number)
                if registration_number
                else "To be noted at the workshop",
                "service_type": _match_service_type(service_type),
                "pickup_drop": pickup_drop,
                "issue_description": issue_description or "",
                "reminder_channel": _reminder(reminder_channel),
            },
        )
        return self.store.create(booking)

    def get_booking(self, booking_id: str) -> Booking:
        b = self.store.get(booking_id)
        if not b:
            raise ValidationError(f"No booking found with ID '{booking_id}'. Ask the customer to repeat it.")
        return b

    def lookup_booking(self, booking_id: str, phone: str | None) -> dict[str, Any]:
        """Booking details, only for a caller who gives the mobile number the booking was made with."""
        b = self.get_booking(booking_id)
        if not (phone or "").strip():
            return {
                "booking_id": b.booking_id,
                "verified": False,
                "message": "This booking exists. Ask for the mobile number it was made with, and share no detail "
                "of it (name, model, day, time, outlet) until that number matches.",
            }
        if normalize_phone(phone or "") != b.phone:
            raise ValidationError(
                "The mobile number does not match this booking. Share no details of it. Ask the caller to check the "
                "number, or ask the person who made the booking to call."
            )
        return {**b.to_public(), "verified": True}

    def cancel_booking(self, booking_id: str, phone: str) -> Booking:
        b = self.get_booking(booking_id)
        if normalize_phone(phone) != b.phone:
            raise ValidationError("The mobile number does not match this booking. Cannot cancel.")
        if b.status != "confirmed":
            raise ValidationError(f"This booking is already {b.status}.")
        cancelled = self.store.cancel(b.booking_id)
        assert cancelled is not None
        return cancelled

    def reschedule_booking(self, booking_id: str, phone: str, new_date: str, new_slot: str) -> Booking:
        b = self.get_booking(booking_id)
        if normalize_phone(phone) != b.phone:
            raise ValidationError("The mobile number does not match this booking. Cannot reschedule.")
        if b.status != "confirmed":
            raise ValidationError(f"This booking is {b.status} and cannot be rescheduled. Offer a new booking.")
        outlet = kb.get_outlet(b.outlet_id)
        assert outlet is not None
        d, s = self._reserve(b.kind, outlet, new_date, new_slot)
        updated = self.store.reschedule(b.booking_id, d, s)
        assert updated is not None
        return updated

    def request_callback(
        self,
        *,
        name: str,
        phone: str,
        location: str,
        model_name: str | None = None,
        preferred_time: str | None = None,
        outlet_id: str | None = None,
        notes: str | None = None,
    ) -> Booking:
        m = kb.find_model(model_name) if model_name else None
        if outlet_id:
            o = self._outlet(outlet_id, "callback")
        else:
            place = kb.locate(location).place
            nearest = kb.nearest_outlets(place, "showroom", m["channel"] if m else None, 1) if place else []
            if nearest and nearest[0][1] <= 50:
                o = nearest[0][0]
            else:
                # A place that can't be read, or far from any showroom, goes to the national sales desk.
                o = {
                    "id": "NATIONAL",
                    "city": place.city if place else location.strip().title(),
                    "name": "Maruti Suzuki sales team",
                    "address": "",
                }
        booking = Booking(
            booking_id=new_booking_id("callback"),
            kind="callback",
            name=clean_name(name),
            phone=normalize_phone(phone),
            model=m["name"] if m else (model_name or "Not decided").strip().title(),
            city=o["city"],
            outlet_id=o["id"],
            outlet_name=o["name"],
            outlet_address=o["address"],
            date=today_ist().isoformat(),
            slot=(preferred_time or "Anytime").strip(),
            details={"notes": notes or ""},
        )
        return self.store.create(booking)

    def troubleshoot(self, issue: str) -> dict[str, Any]:
        hits = kb.search_troubleshooting(issue, k=3)
        if not hits:
            return {
                "found": False,
                "message": "No guide found for this issue. Suggest booking a running repair inspection.",
                "roadside_assistance": ROADSIDE_ASSISTANCE,
            }
        g = hits[0].item
        if _ON_HIGHWAY.search(issue):
            g = next((h.item for h in hits if h.item["id"] == f"{g['id']}-highway"), g)
        result = {
            "found": True,
            "guide_id": g["id"],
            "title": g["title"],
            "severity": g["severity"],
            "steps": g["steps"],
            "escalate_if": g["escalate_if"],
            "recommended_service": g["recommended_service"],
            "roadside_assistance": ROADSIDE_ASSISTANCE,
        }
        if g.get("say_first"):
            result["say_first"] = g["say_first"]
            result["message"] = (
                "Your whole reply now is say_first, word for word (translated for a non-English caller), then at most "
                "one short question. Give the steps later, one per turn."
            )
        else:
            result["message"] = (
                "Give only the first step that fits what the caller described (as written, if they haven't said "
                "enough to choose), then ask a yes or no question about whether it helped."
            )
            if g["severity"] == "high":
                result["message"] += f" In the same reply, offer to book a {g['recommended_service'].lower()}."
        return result

    def faq(self, question: str) -> dict[str, Any]:
        hits = kb.search_faq(question)
        if not hits:
            return {"found": False, "message": "Not in the knowledge base. Do not guess; offer a human advisor."}
        # Weak matches only pad the answer with unrelated facts.
        hits = [h for h in hits if h.score >= hits[0].score / 2]
        return {
            "found": True,
            "results": [{"id": h.item["id"], "question": h.item["question"], "answer": h.item["answer"]} for h in hits],
            "message": "Answer only what was asked, usually with the first sentence of the best answer, in at most 30 "
            "words.",
        }
