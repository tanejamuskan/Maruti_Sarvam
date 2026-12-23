import io
import json
from datetime import datetime, timedelta

import pytest
from livekit.agents.llm import ChatContext, FunctionCall, FunctionCallOutput

from maruti import leads
from maruti.bookings import BookingStore
from maruti.call_log import call_record
from maruti.validation import IST

START = datetime(2026, 12, 24, 10, 0, tzinfo=IST)


def _history(*items):
    ctx = ChatContext.empty()
    ctx.add_message(role="assistant", content="Hi, I'm Riya, your Maruti Suzuki assistant. How can I help you?")
    for n, item in enumerate(items):
        if isinstance(item, str):
            ctx.add_message(role="user" if n % 2 == 0 else "assistant", content=item)
        else:
            name, args, output = item
            ctx.items.append(FunctionCall(call_id=f"c{n}", name=name, arguments=json.dumps(args)))
            ctx.items.append(FunctionCallOutput(call_id=f"c{n}", name=name, output=output, is_error=False))
    return ctx


def _call(history, call_id="job-1"):
    return call_record(
        history, call_id=call_id, room="r", started=START, ended=START + timedelta(minutes=3), language="en-IN"
    )


BUYER = (
    "What's the on-road price of the Brezza CNG in Pune? I want to buy this month, I'm Neha, 98200 12345.",
    ("get_car_info", {"model_name": "Brezza"}, "{}"),
    "The Brezza starts at 8.7 lakh ex-showroom. Shall I arrange a sales callback?",
    "Yes please, tomorrow evening.",
    ("request_sales_callback", {"name": "neha", "phone": "98200 12345", "model_name": "Brezza"}, '{"ok": true}'),
    "Done, a sales consultant will call you tomorrow evening.",
)


@pytest.fixture
def prism(monkeypatch):
    sent = []

    def fake_urlopen(request, timeout):
        sent.append({"url": request.full_url, "headers": dict(request.headers), "body": json.loads(request.data)})
        answers = {"buys": {"type": "noul", "noul": 0.912}, "timeline": {"type": "choice", "choice": "this_month"}}
        return io.BytesIO(json.dumps({"answers": answers}).encode())

    monkeypatch.setattr(leads.urllib.request, "urlopen", fake_urlopen)
    return sent


def test_a_buying_call_is_scored_by_prism_and_shortlisted_first(prism, tmp_path):
    history = _history(*BUYER)
    lead = leads.lead_record(history, _call(history), None, key="k")
    assert lead["name"] == "Neha" and lead["phone"] == "9820012345" and lead["models"] == "Brezza"
    assert lead["buying_probability"] == 0.912 and lead["timeline"] == "this_month" and lead["tier"] == "hot"
    assert lead["outcome"] == "sales_callback" and lead["reason"] == "sales_enquiry"

    [request] = prism
    assert request["url"] == "https://api.sarvam.ai/v2/systemone"
    assert request["headers"]["Api-subscription-key"] == "k"
    body = request["body"]
    assert body["model"] == "sarvam-prism" and set(body["questions"]) == {"buys", "timeline"}
    assert body["questions"]["buys"]["type"] == "noul" and "other" not in body["questions"]["timeline"]["criteria"]
    assert "not_buying" in body["questions"]["timeline"]["criteria"]
    assert "12345" not in json.dumps(body) and body["state"]["call"]["models"] == ["Brezza"]

    store = BookingStore(tmp_path / "t.db")
    store.record_lead(lead)
    store.record_lead({**lead, "call_id": "cold", "buying_probability": 0.1, "tier": "cold"})
    store.record_lead({**lead, "call_id": "warm", "buying_probability": 0.5, "tier": "warm", "phone": "9000011111"})
    store.record_lead({**lead, "call_id": "unscored", "buying_probability": None, "tier": "unscored"})
    assert [r["call_id"] for r in store.shortlist()] == ["job-1", "warm", "unscored"]
    assert store.shortlist()[0]["phone"] == "9820012345"


def test_only_buying_calls_with_a_number_become_leads(prism):
    service = _history("My Alto is due for its second service, book it please. 98200 12345.")
    assert leads.lead_record(service, _call(service), None, key="k") is None
    anonymous = _history("What's the price of the Swift?", ("get_car_info", {"model_name": "Swift"}, "{}"))
    assert leads.lead_record(anonymous, _call(anonymous), None, key="k") is None
    known = leads.lead_record(
        anonymous, _call(anonymous), {"name": "Rohit Sharma", "phone": "9811122333", "via": "caller_id"}, key="k"
    )
    assert known["name"] == "Rohit Sharma" and known["models"] == "Swift"
    assert len(prism) == 1


def test_a_lead_is_kept_unscored_when_prism_is_down_or_no_key(monkeypatch):
    def down(request, timeout):
        raise leads.urllib.error.URLError("unreachable")

    monkeypatch.setattr(leads.urllib.request, "urlopen", down)
    history = _history(*BUYER)
    lead = leads.lead_record(history, _call(history), None, key="k")
    assert lead["tier"] == "unscored" and lead["buying_probability"] is None
    assert leads.lead_record(history, _call(history), None, key="")["tier"] == "unscored"


def test_tiers():
    assert [leads.tier(p) for p in (0.95, 0.7, 0.55, 0.39, None)] == ["hot", "hot", "warm", "cold", "unscored"]
