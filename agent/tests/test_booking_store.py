import os
from datetime import datetime, timedelta

import pytest

from maruti.bookings import Booking, BookingStore, new_booking_id
from maruti.validation import today_ist


def _booking(phone: str = "9876543210", name: str = "Asha Rao") -> Booking:
    return Booking(
        booking_id=new_booking_id("service"),
        kind="service",
        name=name,
        phone=phone,
        model="Baleno",
        city="Pune",
        outlet_id="W-TEST",
        outlet_name="Test workshop",
        outlet_address="Erandwane, Pune",
        date=(today_ist() + timedelta(days=3)).isoformat(),
        slot="10:00",
    )


@pytest.fixture
def postgres(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    import psycopg

    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP VIEW IF EXISTS callback_shortlist")
        conn.execute("DROP TABLE IF EXISTS bookings, customers, calls, leads")
    monkeypatch.setenv("DATABASE_URL", url)
    return url


def test_bookings_and_callers_are_kept_in_postgres_and_seen_by_the_next_call(postgres):
    store = BookingStore()
    assert not hasattr(store, "path")
    b = store.create(_booking())
    assert store.get(b.booking_id.lower()).name == "Asha Rao"
    store.reschedule(b.booking_id, b.date, "11:00")
    assert store.get(b.booking_id).slot == "11:00"
    assert store.customer("9876543210") == {"name": "Asha Rao", "phone": "9876543210"}
    store.register("9811122333", "Rohit Sharma")
    store.register("9811122333", "Rohit S")

    later = BookingStore()
    day = today_ist() + timedelta(days=3)
    assert later.customer("9811122333") == {"name": "Rohit S", "phone": "9811122333"}
    assert later._booked_count("service", "W-TEST", day, "11:00") == 1
    assert later.cancel(b.booking_id).status == "cancelled"
    assert later.get(b.booking_id).status == "cancelled"
    assert later._booked_count("service", "W-TEST", day, "11:00") == 0
    assert isinstance(later.available_slots("service", "W-TEST", day), list)


def test_a_dropped_postgres_connection_is_opened_again(postgres):
    store = BookingStore()
    store.register("9811122333", "Rohit Sharma")
    store._conn._conn.close()
    assert store.customer("9811122333")["name"] == "Rohit Sharma"


def test_an_unusable_database_url_falls_back_to_a_local_file(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody:x@127.0.0.1:1/none?connect_timeout=1")
    monkeypatch.setenv("BOOKINGS_DB", str(tmp_path / "fallback.db"))
    store = BookingStore()
    store.register("9811122333", "Rohit Sharma")
    assert store.path == str(tmp_path / "fallback.db")
    assert BookingStore().customer("9811122333")["name"] == "Rohit Sharma"


def test_a_given_path_always_uses_that_file(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody:x@127.0.0.1:1/none?connect_timeout=1")
    assert BookingStore(tmp_path / "t.db").path == str(tmp_path / "t.db")


def test_call_reasons_are_kept_in_postgres_once_per_call(postgres):
    from livekit.agents.llm import ChatContext

    from maruti.call_log import call_record
    from maruti.validation import IST

    history = ChatContext.empty()
    history.add_message(role="user", content="My car broke down on the expressway, need roadside help")
    start = datetime(2026, 12, 24, 10, 0, tzinfo=IST)
    record = call_record(
        history, call_id="job-9", room="r", started=start, ended=start + timedelta(minutes=2), language="en-IN"
    )
    BookingStore().record_call(record)
    BookingStore().record_call(record)
    [row] = BookingStore().calls()
    assert row == record and row["reason"] == "roadside_emergency" and row["duration_seconds"] == 120

    import psycopg

    with psycopg.connect(postgres) as conn:
        locked = conn.execute(
            "SELECT relname FROM pg_class WHERE relname IN ('bookings', 'customers', 'calls', 'leads') AND relrowsecurity"
        ).fetchall()
    assert len(locked) == 4


def test_the_callback_shortlist_works_in_postgres(postgres):
    lead = {
        "call_id": "a",
        "called_at": "2026-12-24T10:00:00+05:30",
        "name": "Neha",
        "phone": "9820012345",
        "models": "Brezza",
        "reason": "sales_enquiry",
        "outcome": "sales_callback",
        "booking_ids": "",
        "first_request": "price of Brezza",
        "language": "en-IN",
        "buying_probability": 0.9,
        "timeline": "this_month",
        "tier": "hot",
    }
    store = BookingStore()
    store.record_lead({**lead, "call_id": "b", "buying_probability": 0.45, "tier": "warm"})
    store.record_lead(lead)
    store.record_lead({**lead, "call_id": "c", "buying_probability": 0.2, "tier": "cold"})
    BookingStore().record_lead(lead)
    assert [r["call_id"] for r in BookingStore().shortlist()] == ["a", "b"]
