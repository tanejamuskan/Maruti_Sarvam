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


class _Postgres:
    """One autocommit connection, opened again if the server dropped it (a pooler closes idle ones)."""

    def __init__(self, url: str) -> None:
        import psycopg

        self._psycopg = psycopg
        self._url = url
        self._conn: Any = None

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        for attempt in (1, 2):
            try:
                if self._conn is None or self._conn.closed:
                    # No prepared statements: Supabase's transaction pooler can't keep them across connections.
                    self._conn = self._psycopg.connect(self._url, autocommit=True, prepare_threshold=None)
                return self._conn.execute(sql.replace("?", "%s"), params)
            except self._psycopg.OperationalError:
                self._conn = None
                if attempt == 2:
                    raise

    def commit(self) -> None:
        pass


class BookingStore:
    """Bookings, registered callers and call reasons, in Postgres when DATABASE_URL is set (such as a Neon or
    Supabase project), so they survive redeploys, or else in a local SQLite file."""

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self._lock = threading.RLock()
        # Postgres is reached on first use, from a tool's worker thread, so a database waking from sleep never
        # holds up the greeting.
        self._url = None if path else os.getenv("DATABASE_URL")
        self._path = path
        if not self._url:
            self._use_file()

    def _use_file(self) -> None:
        self.path = str(self._path or os.getenv("BOOKINGS_DB", Path(__file__).resolve().parents[1] / "bookings.db"))
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._create_tables()

    def _ready(self) -> None:
        url, self._url = self._url, None
        if not url:
            return
        # Two calls starting at once can race on CREATE TABLE, so the second try usually succeeds.
        for attempt in (1, 2):
            try:
                self._conn: Any = _Postgres(url)
                self._create_tables()
                return
            except Exception:
                if attempt == 2:
                    logger.exception("DATABASE_URL is unusable; keeping bookings in a local file for now")
        self._use_file()

    def _create_tables(self) -> None:
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS bookings (
                booking_id TEXT PRIMARY KEY, kind TEXT, outlet_id TEXT, date TEXT, slot TEXT,
                phone TEXT, status TEXT, payload TEXT)"""
        )
        self._conn.execute("CREATE TABLE IF NOT EXISTS customers (phone TEXT PRIMARY KEY, name TEXT, since TEXT)")
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS calls (
                call_id TEXT PRIMARY KEY, room TEXT, started_at TEXT, ended_at TEXT, duration_seconds INTEGER,
                language TEXT, reason TEXT, reasons TEXT, first_request TEXT, outcome TEXT, handed_over INTEGER,
                booking_ids TEXT, tools TEXT, caller_status TEXT, caller_phone TEXT, caller_mood TEXT,
                caller_turns INTEGER)"""
        )
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS leads (
                call_id TEXT PRIMARY KEY, called_at TEXT, name TEXT, phone TEXT, models TEXT, reason TEXT,
                outcome TEXT, booking_ids TEXT, first_request TEXT, language TEXT, buying_probability REAL,
                timeline TEXT, tier TEXT)"""
        )
        postgres = isinstance(self._conn, _Postgres)
        self._conn.execute(
            (
                "CREATE OR REPLACE VIEW callback_shortlist WITH (security_invoker = true)"
                if postgres
                else "CREATE VIEW IF NOT EXISTS callback_shortlist"
            )
            + """ AS SELECT tier, buying_probability, timeline, name, phone, models, outcome, booking_ids,
                first_request, language, called_at, call_id FROM leads WHERE tier <> 'cold'
                ORDER BY buying_probability IS NULL, buying_probability DESC, called_at DESC"""
        )
        if postgres:
            # Supabase (and Neon's optional Data API) serve the public schema over a web API; with row level security on and no policies, only
            # the tables' owner (this connection) can read them.
            for table in ("bookings", "customers", "calls", "leads"):
                self._conn.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        self._conn.commit()

    def _rows(self, sql: str, params: tuple[Any, ...]) -> list[tuple[Any, ...]]:
        with self._lock:
            self._ready()
            return self._conn.execute(sql, params).fetchall()

    def _write(self, sql: str, params: tuple[Any, ...]) -> None:
        with self._lock:
            self._ready()
            self._conn.execute(sql, params)
            self._conn.commit()

    def customer(self, phone: str) -> dict[str, str] | None:
        """A registered caller: one who gave their name and number on an earlier call, or booked with it."""
        rows = self._rows("SELECT name FROM customers WHERE phone=?", (phone,))
        if rows:
            return {"name": rows[0][0], "phone": phone}
        booked = [json.loads(r[0]) for r in self._rows("SELECT payload FROM bookings WHERE phone=?", (phone,))]
        if not booked:
            return None
        return {"name": max(booked, key=lambda b: b["created_at"])["name"], "phone": phone}

    def register(self, phone: str, name: str) -> None:
        self._write(
            "INSERT INTO customers VALUES (?,?,?) ON CONFLICT(phone) DO UPDATE SET name=excluded.name",
            (phone, name, datetime.now(IST).isoformat(timespec="seconds")),
        )

    def record_call(self, record: dict[str, Any]) -> None:
        """Keep one call's reason and outcome (see call_log.call_record) for analytics."""
        columns = ",".join(record)
        self._write(
            f"INSERT INTO calls ({columns}) VALUES ({','.join('?' * len(record))}) ON CONFLICT(call_id) DO NOTHING",
            tuple(record.values()),
        )

    def record_lead(self, lead: dict[str, Any]) -> None:
        """Keep a buying call's Prism score (see leads.lead_record) for the sales team's callback shortlist."""
        columns = ",".join(lead)
        self._write(
            f"INSERT INTO leads ({columns}) VALUES ({','.join('?' * len(lead))}) ON CONFLICT(call_id) DO NOTHING",
            tuple(lead.values()),
        )

    def _select(self, sql: str) -> list[dict[str, Any]]:
        with self._lock:
            self._ready()
            cursor = self._conn.execute(sql)
            names = [d[0] for d in cursor.description]
            return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]

    def calls(self) -> list[dict[str, Any]]:
        return self._select("SELECT * FROM calls ORDER BY started_at")

    def shortlist(self) -> list[dict[str, Any]]:
        """Buyers worth a callback, most likely to buy first."""
        return self._select("SELECT * FROM callback_shortlist")

    def _booked_count(self, kind: BookingKind, outlet_id: str, d: date, slot: str) -> int:
        rows = self._rows(
            "SELECT COUNT(*) FROM bookings WHERE kind=? AND outlet_id=? AND date=? AND slot=? AND status='confirmed'",
            (kind, outlet_id, d.isoformat(), slot),
        )
        return int(rows[0][0])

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
        self._write(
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
        _post_webhook(booking)
        return booking

    def get(self, booking_id: str) -> Booking | None:
        rows = self._rows("SELECT payload, status FROM bookings WHERE booking_id=?", (booking_id.strip().upper(),))
        if not rows:
            return None
        data = json.loads(rows[0][0])
        data["status"] = rows[0][1]
        return Booking(**data)

    def reschedule(self, booking_id: str, new_date: str, new_slot: str) -> Booking | None:
        booking = self.get(booking_id)
        if not booking:
            return None
        booking.date = new_date
        booking.slot = new_slot
        self._write(
            "UPDATE bookings SET date=?, slot=?, payload=? WHERE booking_id=?",
            (new_date, new_slot, json.dumps(asdict(booking), ensure_ascii=False), booking.booking_id),
        )
        _post_webhook(booking)
        return booking

    def cancel(self, booking_id: str) -> Booking | None:
        booking = self.get(booking_id)
        if not booking or booking.status != "confirmed":
            return booking
        self._write("UPDATE bookings SET status='cancelled' WHERE booking_id=?", (booking.booking_id,))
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
