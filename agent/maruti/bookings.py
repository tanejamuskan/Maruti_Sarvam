from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import sqlite3
import threading
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from .validation import IST, spoken_date, spoken_time

logger = logging.getLogger("maruti.bookings")

BookingKind = Literal["test_drive", "home_test_drive", "service", "callback"]

SLOTS: dict[BookingKind, list[str]] = {
    "test_drive": ["10:00", "11:00", "12:00", "14:00", "15:00", "16:00", "17:00", "18:00"],
    "home_test_drive": ["10:00", "11:00", "12:00", "15:00", "16:00", "17:00"],
    "service": ["09:00", "10:00", "11:00", "12:00", "14:00", "15:00", "16:00"],
}
CAPACITY: dict[BookingKind, int] = {"test_drive": 2, "home_test_drive": 1, "service": 3}

SERVICE_TYPES = [
    "First free service",
    "Second free service",
    "Third free service",
    "Periodic maintenance service",
    "Running repair",
    "AC service",
    "Wheel alignment and balancing",
    "Body and paint repair",
    "Insurance claim repair",
]


@dataclass
class Booking:
    booking_id: str
    kind: BookingKind
    name: str
    phone: str
    model: str
    city: str
    outlet_id: str
    outlet_name: str
    outlet_address: str
    date: str
    slot: str
    details: dict[str, Any] = field(default_factory=dict)
    status: str = "confirmed"
    created_at: str = field(default_factory=lambda: datetime.now(IST).isoformat(timespec="seconds"))

    def to_public(self) -> dict[str, Any]:
        data = asdict(self)
        data["booking_id_spoken"] = " ".join(self.booking_id.replace("-", ""))
        data["phone"] = f"{self.phone[:2]}XXXXXX{self.phone[-2:]}"
        if self.kind != "callback":
            data["day"] = spoken_date(date.fromisoformat(self.date))
        data["time"] = spoken_time(self.slot)
        return data


class BookingStore:
    """SQLite-backed store. Good enough for a demo; swap for Postgres/CRM/DMS in production."""

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self.path = str(path or os.getenv("BOOKINGS_DB", Path(__file__).resolve().parents[1] / "bookings.db"))
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS bookings (
                booking_id TEXT PRIMARY KEY, kind TEXT, outlet_id TEXT, date TEXT, slot TEXT,
                phone TEXT, status TEXT, payload TEXT)"""
        )
        self._conn.execute("CREATE TABLE IF NOT EXISTS customers (phone TEXT PRIMARY KEY, name TEXT, since TEXT)")
        self._conn.commit()

    def customer(self, phone: str) -> dict[str, str] | None:
        """A registered caller: one who gave their name and number on an earlier call, or booked with it."""
        row = self._conn.execute("SELECT name FROM customers WHERE phone=?", (phone,)).fetchone()
        if row:
            return {"name": row[0], "phone": phone}
        row = self._conn.execute(
            "SELECT payload FROM bookings WHERE phone=? ORDER BY rowid DESC LIMIT 1", (phone,)
        ).fetchone()
        return {"name": json.loads(row[0])["name"], "phone": phone} if row else None

    def register(self, phone: str, name: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO customers VALUES (?,?,?) ON CONFLICT(phone) DO UPDATE SET name=excluded.name",
                (phone, name, datetime.now(IST).isoformat(timespec="seconds")),
            )
            self._conn.commit()

    def _booked_count(self, kind: BookingKind, outlet_id: str, d: date, slot: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE kind=? AND outlet_id=? AND date=? AND slot=? AND status='confirmed'",
            (kind, outlet_id, d.isoformat(), slot),
        ).fetchone()
        return int(row[0])

    @staticmethod
    def _simulated_load(kind: BookingKind, outlet_id: str, d: date, slot: str) -> int:
        """Deterministic pseudo-occupancy so the demo sometimes has full slots, like a real dealer."""
        h = hashlib.sha256(f"{kind}|{outlet_id}|{d.isoformat()}|{slot}".encode()).digest()[0]
        return h % (CAPACITY[kind] + 1)

    def available_slots(self, kind: BookingKind, outlet_id: str, d: date) -> list[str]:
        slots = SLOTS[kind]
        now = datetime.now(IST)
        if d == now.date():
            slots = [s for s in slots if int(s[:2]) > now.hour + 1]
        with self._lock:
            return [
                s
                for s in slots
                if self._simulated_load(kind, outlet_id, d, s) + self._booked_count(kind, outlet_id, d, s)
                < CAPACITY[kind]
            ]

    def create(self, booking: Booking) -> Booking:
        with self._lock:
            self._conn.execute(
                "INSERT INTO bookings VALUES (?,?,?,?,?,?,?,?)",
                (
                    booking.booking_id,
                    booking.kind,
                    booking.outlet_id,
                    booking.date,
                    booking.slot,
                    booking.phone,
                    booking.status,
                    json.dumps(asdict(booking), ensure_ascii=False),
                ),
            )
            self._conn.commit()
        _post_webhook(booking)
        return booking

    def get(self, booking_id: str) -> Booking | None:
        row = self._conn.execute(
            "SELECT payload, status FROM bookings WHERE booking_id=?", (booking_id.strip().upper(),)
        ).fetchone()
        if not row:
            return None
        data = json.loads(row[0])
        data["status"] = row[1]
        return Booking(**data)

    def reschedule(self, booking_id: str, new_date: str, new_slot: str) -> Booking | None:
        booking = self.get(booking_id)
        if not booking:
            return None
        booking.date = new_date
        booking.slot = new_slot
        with self._lock:
            self._conn.execute(
                "UPDATE bookings SET date=?, slot=?, payload=? WHERE booking_id=?",
                (new_date, new_slot, json.dumps(asdict(booking), ensure_ascii=False), booking.booking_id),
            )
            self._conn.commit()
        _post_webhook(booking)
        return booking

    def cancel(self, booking_id: str) -> Booking | None:
        booking = self.get(booking_id)
        if not booking or booking.status != "confirmed":
            return booking
        with self._lock:
            self._conn.execute("UPDATE bookings SET status='cancelled' WHERE booking_id=?", (booking.booking_id,))
            self._conn.commit()
        booking.status = "cancelled"
        return booking


def new_booking_id(kind: BookingKind) -> str:
    prefix = {"test_drive": "TD", "home_test_drive": "TD", "service": "SV", "callback": "CB"}[kind]
    return f"{prefix}-{secrets.token_hex(3).upper()}"


def _post_webhook(booking: Booking) -> None:
    """Optionally mirror bookings to a Google Sheet / Zapier / CRM webhook."""
    url = os.getenv("BOOKINGS_WEBHOOK_URL")
    if not url:
        return
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(asdict(booking), ensure_ascii=False).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=5).close()
    except Exception:
        logger.exception("failed to post booking webhook")
