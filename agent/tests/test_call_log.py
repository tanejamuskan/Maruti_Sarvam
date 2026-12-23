from datetime import datetime, timedelta

from livekit.agents.llm import ChatContext, FunctionCall, FunctionCallOutput

from maruti.call_log import REASONS, call_record
from maruti.validation import IST

START = datetime(2026, 12, 24, 10, 0, tzinfo=IST)


def _call(*items, caller=None, caller_id=None):
    ctx = ChatContext.empty()
    ctx.add_message(role="assistant", content="Hi, I'm Riya, your Maruti Suzuki assistant. How can I help you?")
    for n, item in enumerate(items):
        if isinstance(item, str):
            ctx.add_message(role="user" if n % 2 == 0 else "assistant", content=item)
        else:
            name, args, output = item
            ctx.items.append(FunctionCall(call_id=f"c{n}", name=name, arguments=args))
            ctx.items.append(FunctionCallOutput(call_id=f"c{n}", name=name, output=output, is_error=False))
    return call_record(
        ctx,
        call_id="job",
        room="room",
        started=START,
        ended=START + timedelta(seconds=72),
        language="en-IN",
        caller=caller,
        caller_id=caller_id,
    )


def test_a_test_drive_booking_is_logged_with_reason_outcome_and_masked_number():
    row = _call(
        "I'd like a test drive of the Swift in Pune. What's the price?",
        ("find_outlets", '{"location": "Pune", "purpose": "test_drive"}', "{}"),
        ("book_test_drive", '{"phone": "9811122333"}', '{"status": "confirmed", "booking_id": "TD-7F3A21"}'),
        "Booked.",
        caller={"name": "Rohit Sharma", "phone": "9811122333", "via": "asked", "returning": False},
    )
    assert row["reason"] == "test_drive" and row["reasons"] == "test_drive,sales_enquiry"
    assert row["outcome"] == "booked" and row["booking_ids"] == "TD-7F3A21"
    assert row["duration_seconds"] == 72 and row["started_at"] == "2026-12-24T10:00:00+05:30"
    assert row["caller_status"] == "new" and row["caller_phone"] == "98XXXXXX33"
    assert row["tools"] == "find_outlets,book_test_drive" and row["handed_over"] == 0
    assert set(row["reasons"].split(",")) <= set(REASONS)


def test_an_emergency_comes_first_even_when_raised_later():
    row = _call(
        "Is the first service free?",
        "Yes, the first service is free.",
        "Also my car broke down on the highway just now.",
        ("troubleshoot", '{"problem": "breakdown"}', '{"say_first": "Call 1800 102 1800."}'),
        "Please call roadside assistance on 1800 102 1800.",
    )
    assert row["reason"] == "roadside_emergency" and row["outcome"] == "answered"
    assert row["first_request"] == "Is the first service free?"


def test_handover_callbacks_and_empty_calls_have_their_own_outcomes():
    upset = _call(
        "This is the third time I'm calling, I want a manager.",
        ("transfer_to_human", '{"reason": "repeat complaint"}', "Callback request logged"),
        "I'm sorry. A manager will call you back.",
    )
    assert upset["reason"] == "complaint_or_person" and upset["outcome"] == "handed_over" and upset["handed_over"] == 1
    sales = _call(
        "What's the on-road price of the Brezza?",
        ("get_car_info", '{"model_name": "Brezza"}', "{}"),
        ("request_sales_callback", '{"phone": "9811122333"}', "{}"),
        "A sales consultant will call you.",
        caller_id="9000011111",
    )
    assert sales["reason"] == "sales_enquiry" and sales["outcome"] == "sales_callback"
    assert sales["caller_status"] == "unknown" and sales["caller_phone"] == "90XXXXXX11"
    silent = _call()
    assert silent["reason"] == "no_request" and silent["outcome"] == "no_request" and silent["caller_turns"] == 0
    chat = _call(
        "Hello",
        "Hi, how can I help?",
        "Who will win the cricket match?",
        "I can only help with Maruti Suzuki cars here.",
    )
    assert chat["reason"] == "other" and chat["outcome"] == "answered"
    assert chat["first_request"] == "Who will win the cricket match?"
