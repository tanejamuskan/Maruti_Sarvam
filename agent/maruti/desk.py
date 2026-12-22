"""Business logic behind the voice agent's tools. Pure Python, no LiveKit dependency, so it is unit-testable."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Literal

from . import knowledge as kb
from .bookings import SERVICE_TYPES, Booking, BookingKind, BookingStore, new_booking_id
from .validation import (
    ValidationError,
    clean_name,
    normalize_phone,
    normalize_registration,
    parse_date,
    today_ist,
)

OutletPurpose = Literal["buy", "test_drive", "service"]
TimeOfDay = Literal["morning", "afternoon", "evening"]
TIME_OF_DAY_HOURS = {"morning": (0, 12), "afternoon": (12, 16), "evening": (16, 24)}

ROADSIDE_ASSISTANCE = "1800 102 1800"
REMINDER_CHANNELS = {"sms": "SMS", "whatsapp": "WhatsApp", "both": "SMS and WhatsApp"}


def _reminder(channel: str | None) -> str:
    key = (channel or "sms").strip().lower().replace(" ", "")
    if key in ("smsandwhatsapp", "whatsappandsms"):
        key = "both"
    return REMINDER_CHANNELS.get(key, "SMS")


def coverage_summary() -> str:
    by_state = {r: c for r, c in kb.regions().items() if r != "Delhi NCR"}
    parts = [f"{' and '.join(c)} ({r})" for r, c in by_state.items()]
    parts.append("Delhi")
    return "; ".join(parts)


def _filter_slots(slots: list[str], time_of_day: str | None) -> list[str]:
    if not time_of_day or time_of_day not in TIME_OF_DAY_HOURS:
        return slots
    lo, hi = TIME_OF_DAY_HOURS[time_of_day]
    return [s for s in slots if lo <= _hour(s) < hi]


def _hour(slot: str) -> int:
    return int(slot.split(":")[0])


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
            names = ", ".join(x["name"] for x in kb.catalog())
            raise ValidationError(f"No Maruti Suzuki model matches '{model_name}'. Current models: {names}.")
        lo, hi = m["price_lakh"]
        return {
            "model": m["name"],
            "sold_at": m["channel"],
            "body_type": m["body"],
            "fuel_options": m["fuels"],
            "indicative_ex_showroom_price": f"{lo} to {hi} lakh rupees",
            "seats": m["seats"],
            "mileage": m["mileage"],
            "highlights": m["highlights"],
            "note": "Indicative sample prices. On-road price varies by city and variant.",
        }

    def outlets(
        self, location: str, purpose: OutletPurpose, model_name: str | None = None, near: str | None = None
    ) -> dict[str, Any]:
        if not near and kb.city_for_pincode(location):
            near = location
        region, cities = kb.resolve_location(location)
        if not cities:
            raise ValidationError(f"'{location}' is not covered by this line yet. Covered: {coverage_summary()}.")
        outlet_type = "workshop" if purpose == "service" else "showroom"
        channel = None
        if model_name and outlet_type == "showroom":
            m = kb.find_model(model_name)
            channel = m["channel"] if m else None
        found = kb.rank_by_proximity([o for city in cities for o in kb.find_outlets(city, outlet_type, channel)], near)
        if near:
            found = found[:3]
        result: dict[str, Any] = {
            "cities": cities,
            "hours": kb.outlet_hours(outlet_type),
            "outlets": [
                {
                    "outlet_id": o["id"],
                    "name": o["name"],
                    "city": o["city"],
                    "address": o["address"],
                    **({"sells": f"{o['channel']} models"} if outlet_type == "showroom" else {}),
                }
                for o in found
            ],
        }
        if region:
            result["region"] = region
        if near:
            result["closest_first_to"] = near
        if outlet_type == "showroom" and purpose == "test_drive":
            result["home_test_drive"] = "Available from every showroom: the car comes to the customer's home or office."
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
    ) -> dict[str, Any]:
        """Free slots. For test drives, returns both showroom slots and home test drive slots."""
        o = self._outlet(outlet_id, purpose)
        kinds: list[BookingKind] = (
            ["test_drive", "home_test_drive"] if purpose in ("test_drive", "home_test_drive") else [purpose]
        )
        allow_sunday = purpose != "service"

        def free(kind: BookingKind, d: Any) -> list[str]:
            return _filter_slots(self.store.available_slots(kind, o["id"], d), time_of_day)

        def label(kind: BookingKind) -> str:
            return {"test_drive": "showroom_slots", "home_test_drive": "home_slots"}.get(kind, "slots")

        if not date or date.strip().lower() in ("earliest", "any", "anytime", "asap", "soonest"):
            options = []
            start_day = today_ist()
            for offset in range(15):
                d = start_day + timedelta(days=offset)
                if d.weekday() == 6 and not allow_sunday:
                    continue
                day = {label(k): free(k, d)[:3] for k in kinds}
                if any(day.values()):
                    options.append({"date": d.isoformat(), "weekday": d.strftime("%A"), **day})
                if len(options) == 2:
                    break
            if not options:
                return {
                    "outlet": o["name"],
                    "earliest": [],
                    "message": "Nothing free in the next 2 weeks. Offer a callback.",
                }
            return {"outlet": o["name"], "earliest": options}

        d = parse_date(date, allow_sunday=allow_sunday)
        result: dict[str, Any] = {"outlet": o["name"], "date": d.isoformat(), "weekday": d.strftime("%A")}
        any_free = False
        for k in kinds:
            slots = free(k, d)
            any_free = any_free or bool(slots)
            result["available_slots" if k == "service" else label(k)] = slots
        if not any_free:
            other = [s for k in kinds for s in self.store.available_slots(k, o["id"], d)]
            if other and time_of_day:
                result["message"] = (
                    f"No {time_of_day} slots on this date. Other times that day: {', '.join(sorted(set(other))[:3])}."
                )
            else:
                nxt = self.availability(o["id"], None, purpose, time_of_day)["earliest"]
                result["message"] = "Fully booked on this date."
                if nxt:
                    result["next_available"] = nxt[0]
        return result

    def _reserve(self, kind: BookingKind, outlet: dict[str, Any], date: str, slot: str) -> tuple[str, str]:
        d = parse_date(date, allow_sunday=kind != "service")
        slot = slot.strip()
        if len(slot) == 4 and slot[1] == ":":
            slot = "0" + slot
        available = self.store.available_slots(kind, outlet["id"], d)
        if slot not in available:
            if not available:
                raise ValidationError(f"No slots are left on {d.isoformat()}. Ask the customer for another date.")
            try:
                nearest = sorted(available, key=lambda s: abs(_hour(s) - _hour(slot)))[:2]
            except ValueError:
                nearest = available[:2]
            raise ValidationError(
                f"The {slot} slot on {d.isoformat()} is not available. Offer the nearest: {', '.join(nearest)}."
            )
        return d.isoformat(), slot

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
        if outlet_id:
            o = self._outlet(outlet_id, "callback")
        else:
            _, cities = kb.resolve_location(location)
            showrooms = [o for city in cities for o in kb.find_outlets(city, "showroom")]
            if not showrooms:
                raise ValidationError(f"'{location}' is not covered by this line yet. Covered: {coverage_summary()}.")
            m = kb.find_model(model_name) if model_name else None
            o = next((s for s in showrooms if m and s["channel"] == m["channel"]), showrooms[0])
        m = kb.find_model(model_name) if model_name else None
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
        hits = kb.search_troubleshooting(issue)
        if not hits:
            return {
                "found": False,
                "message": "No guide found for this issue. Suggest booking a running repair inspection.",
                "roadside_assistance": ROADSIDE_ASSISTANCE,
            }
        g = hits[0].item
        return {
            "found": True,
            "guide_id": g["id"],
            "title": g["title"],
            "severity": g["severity"],
            "steps": g["steps"],
            "escalate_if": g["escalate_if"],
            "recommended_service": g["recommended_service"],
            "roadside_assistance": ROADSIDE_ASSISTANCE,
        }

    def faq(self, question: str) -> dict[str, Any]:
        hits = kb.search_faq(question)
        if not hits:
            return {"found": False, "message": "Not in the knowledge base. Do not guess; offer a human advisor."}
        return {
            "found": True,
            "results": [{"id": h.item["id"], "question": h.item["question"], "answer": h.item["answer"]} for h in hits],
        }
