import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.core.security import hash_password, issue_token
from app.db.mongo import event_content
from app.db.postgres import Session
from app.db.redis import TRENDING, detail_key, redis
from app.main import app
from app.models.sql import Event, Order, OrderItem, Payment, TicketType, User, Venue

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1",
    reason="Set RUN_INTEGRATION=1 with a local, migrated three-store stack",
)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def data(client):
    suffix = uuid4().hex
    now = datetime.now(timezone.utc)
    with Session.begin() as session:
        venue = Venue(name=f"Test Venue {suffix}", address="1 Main", city="Test", state="CA", capacity=20)
        password_hash = hash_password("a-strong-test-password")
        buyer = User(email=f"{suffix}@example.test", display_name="Test User",
                     password_hash=password_hash, role="user")
        admin = User(email=f"admin-{suffix}@example.test", display_name="Test Admin",
                     password_hash=password_hash, role="admin")
        session.add_all([venue, buyer, admin])
        session.flush()
        event = Event(venue_id=venue.id, title=f"Test Event {suffix}", category="workshop",
                      starts_at=now + timedelta(days=2), ends_at=now + timedelta(days=3),
                      registration_starts_at=now - timedelta(days=1), registration_ends_at=now + timedelta(days=2),
                      status="published")
        session.add(event)
        session.flush()
        general = TicketType(event_id=event.id, name="General", price_cents=2500, capacity=2)
        premium = TicketType(event_id=event.id, name="Premium", price_cents=4500, capacity=1)
        session.add_all([general, premium])

    try:
        event_content.insert_one({"eventId": event.id, "kind": "workshop", "tags": ["Test"], "reviews": []})
        yield {
            "event": event,
            "buyer": buyer,
            "admin": admin,
            "general": general,
            "premium": premium,
            "auth": {"Authorization": f"Bearer {issue_token(buyer.id)}"},
            "admin_auth": {"Authorization": f"Bearer {issue_token(admin.id)}"},
        }
    finally:
        event_content.delete_many({"eventId": event.id})
        redis.delete(detail_key(event.id))
        redis.zrem(TRENDING, str(event.id))
        with Session.begin() as session:
            order_ids = select(Order.id).where(Order.user_id == buyer.id)
            session.execute(delete(Payment).where(Payment.order_id.in_(order_ids)))
            session.execute(delete(OrderItem).where(OrderItem.order_id.in_(order_ids)))
            session.execute(delete(Order).where(Order.user_id == buyer.id))
            session.execute(delete(TicketType).where(TicketType.event_id == event.id))
            session.execute(delete(Event).where(Event.id == event.id))
            session.execute(delete(Venue).where(Venue.id == venue.id))
            session.execute(delete(User).where(User.id.in_([buyer.id, admin.id])))


def request_purchase(client, data, *items, simulate="approved"):
    return client.post("/orders", headers=data["auth"], json={
        "items": [{"ticket_type_id": data[name].id, "quantity": quantity} for name, quantity in items],
        "simulate_payment_result": simulate,
    })


def sql_state(data):
    with Session() as session:
        buyer_id = data["buyer"].id
        order_ids = select(Order.id).where(Order.user_id == buyer_id)
        ticket_ids = [data["general"].id, data["premium"].id]
        return {
            "orders": session.scalar(select(func.count()).select_from(Order).where(Order.id.in_(order_ids))),
            "items": session.scalar(select(func.count()).select_from(OrderItem).where(OrderItem.order_id.in_(order_ids))),
            "payments": session.scalar(select(func.count()).select_from(Payment).where(Payment.order_id.in_(order_ids))),
            "sold": list(session.scalars(select(TicketType.sold_count).where(TicketType.id.in_(ticket_ids))
                                         .order_by(TicketType.id))),
        }


def test_health_catalog_and_cache(client, data, monkeypatch):
    event_id = data["event"].id
    assert client.get("/health").json()["stores"] == {"postgres": "ok", "mongo": "ok", "redis": "ok"}
    catalog = client.get("/events", params={"q": data["event"].title, "category": "workshop"})
    assert [event["id"] for event in catalog.json()] == [event_id]
    cold = client.get(f"/events/{event_id}")
    assert cold.headers["X-Cache"] == "MISS"
    assert cold.json()["content"]["tags"] == ["Test"]
    assert cold.json()["ticket_types"][0]["remaining"] == 2
    assert redis.ttl(detail_key(event_id)) > 0

    def unexpected_fetch(*args, **kwargs):
        pytest.fail("A warm request queried MongoDB or PostgreSQL")

    with monkeypatch.context() as patch:
        patch.setattr("app.services.events.read_content", unexpected_fetch)
        patch.setattr("sqlalchemy.orm.Session.execute", unexpected_fetch)
        warm = client.get(f"/events/{event_id}")
    assert warm.headers["X-Cache"] == "HIT"
    assert warm.json() == cold.json()
    assert redis.zscore(TRENDING, str(event_id)) == 2
    assert client.get("/events/9223372036854775807").status_code == 404
    assert redis.zscore(TRENDING, "9223372036854775807") is None
    ranks = client.get("/trending").json()
    assert len(ranks) <= 10
    scores = [row["score"] for row in ranks]
    assert scores == sorted(scores, reverse=True)


def test_admin_can_create_venue_and_publish_event(client, data):
    venue_body = {"name": "New Test Hall", "address": "77 Main", "city": "Test", "state": "CA", "capacity": 200}
    assert client.post("/admin/venues", headers=data["auth"], json=venue_body).status_code == 403
    assert client.post("/admin/venues", headers=data["admin_auth"], json={**venue_body, "capacity": 0}).status_code == 422
    created = client.post("/admin/venues", headers=data["admin_auth"], json=venue_body)
    assert created.status_code == 201, created.text
    venue = created.json()
    event_id = None
    try:
        assert venue == {**venue_body, "id": venue["id"]}
        assert venue in client.get("/admin/venues", headers=data["admin_auth"]).json()
        starts = data["event"].starts_at
        registration_end = starts - timedelta(hours=1)
        event = {"venue_id": venue["id"], "title": "New Test Event", "category": "workshop", "status": "published",
                 "starts_at": starts.isoformat(), "ends_at": (starts + timedelta(hours=2)).isoformat(),
                 "registration_starts_at": (starts - timedelta(days=1)).isoformat(),
                 "registration_ends_at": registration_end.isoformat()}
        response = client.post("/admin/events", headers=data["admin_auth"], json=event)
        assert response.status_code == 201, response.text
        event_id = response.json()["id"]
        catalog = client.get("/events", params={"venue_id": venue["id"]}).json()
        assert [item["id"] for item in catalog] == [event_id]
        assert datetime.fromisoformat(catalog[0]["registration_ends_at"]) == registration_end
    finally:
        with Session.begin() as session:
            if event_id is not None:
                session.execute(delete(Event).where(Event.id == event_id))
            session.execute(delete(Venue).where(Venue.id == venue["id"]))


def test_checkout_enforces_registration_boundaries(client, data, monkeypatch):
    event = data["event"]
    path = f"/events/{event.id}"
    midnight = datetime.now(timezone.utc).replace(microsecond=0)
    opens = midnight + timedelta(hours=1)
    closes = midnight + timedelta(hours=2)

    class CheckoutClock:
        current = midnight

        @classmethod
        def now(cls, tz):
            return cls.current.astimezone(tz)

    monkeypatch.setattr("app.services.checkout.datetime", CheckoutClock)
    original_detail = client.get(path).json()
    old_payload = {key: value for key, value in original_detail.items() if not key.startswith("registration_")}
    redis.set(detail_key(event.id), json.dumps(old_payload), ex=30)
    assert client.get(path).headers["X-Cache"] == "MISS"

    updated = client.patch("/admin" + path, headers=data["admin_auth"], json={
        "registration_starts_at": opens.isoformat(), "registration_ends_at": closes.isoformat(),
    })
    assert updated.status_code == 200, updated.text
    detail = client.get(path)
    assert detail.headers["X-Cache"] == "MISS"
    assert datetime.fromisoformat(detail.json()["registration_starts_at"]) == opens
    for invalid_end in (opens, event.starts_at + timedelta(minutes=1)):
        invalid = client.patch("/admin" + path, headers=data["admin_auth"],
                               json={"registration_ends_at": invalid_end.isoformat()})
        assert invalid.status_code == 422

    early = request_purchase(client, data, ("general", 1))
    assert early.status_code == 409 and "not opened" in early.json()["detail"]
    assert sql_state(data)["orders"] == 0
    CheckoutClock.current = opens
    assert request_purchase(client, data, ("general", 1)).status_code == 201
    CheckoutClock.current = closes
    late = request_purchase(client, data, ("general", 1))
    assert late.status_code == 409 and "closed" in late.json()["detail"]
    assert sql_state(data)["orders"] == 1
    assert client.get(path).status_code == 200


def test_checkout_success_and_review(client, data):
    event_id = data["event"].id
    client.get(f"/events/{event_id}")
    response = request_purchase(client, data, ("general", 2), ("premium", 1))
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["total_cents"] == 9500
    assert sql_state(data) == {"orders": 1, "items": 2, "payments": 1, "sold": [2, 1]}
    with Session() as session:
        payment = session.scalar(select(Payment).where(Payment.order_id == order["id"]))
        assert (payment.status, payment.amount_cents) == ("approved", 9500)
    assert client.get(f"/events/{event_id}").headers["X-Cache"] == "MISS"
    price_edit = client.patch(f"/admin/ticket-types/{data['general'].id}", headers=data["admin_auth"],
                              json={"price_cents": 3000})
    assert price_edit.status_code == 200
    assert client.get(f"/events/{event_id}").headers["X-Cache"] == "MISS"
    history = client.get("/users/me/orders", headers=data["auth"]).json()
    assert history[0]["items"][0]["unit_price_cents"] == 2500
    review = client.post(f"/events/{event_id}/reviews", headers=data["auth"],
                         json={"rating": 5, "comment": "Very helpful."})
    assert review.status_code == 201, review.text
    detail = client.get(f"/events/{event_id}")
    assert detail.headers["X-Cache"] == "MISS"
    assert detail.json()["content"]["reviews"][0]["rating"] == 5
    assert client.get("/admin/sales", headers=data["admin_auth"]).status_code == 200
    assert client.get("/admin/activity", headers=data["admin_auth"]).status_code == 200


def test_failed_checkout_leaves_database_unchanged(client, data):
    before = sql_state(data)
    assert request_purchase(client, data, ("general", 3)).status_code == 409
    assert request_purchase(client, data, ("general", 1), ("premium", 1), simulate="declined").status_code == 402
    assert request_purchase(client, data, ("general", 0)).status_code == 422
    assert sql_state(data) == before


def test_confirm_payment_receipt_and_booking_ranking(client, data, monkeypatch):
    event_id = data["event"].id
    client.get(f"/events/{event_id}")
    assert all(event["id"] != event_id for event in client.get("/trending/bookings").json())
    with Session.begin() as session:
        session.get(TicketType, data["general"].id).capacity = 40
    request_body = {"items": [{"ticket_type_id": data["general"].id, "quantity": 25}],
                    "checkout_key": str(uuid4()), "expected_total_cents": 62400}
    assert client.post("/orders", json=request_body, headers=data["auth"]).status_code == 409
    assert sql_state(data)["orders"] == 0
    request_body["expected_total_cents"] = 62500
    response = client.post("/orders", json=request_body, headers=data["auth"])
    assert response.status_code == 201, response.text
    order_id = response.json()["id"]
    repeated = client.post("/orders", json=request_body, headers=data["auth"])
    assert repeated.json() == response.json()
    assert sql_state(data)["orders"] == 1

    path = f"/orders/{order_id}"
    receipt = client.get(path, headers=data["auth"]).json()
    assert receipt["payment_reference"] == response.json()["payment_reference"]
    assert receipt["items"][0]["event_id"] == event_id
    assert receipt["items"][0]["venue"].startswith("Test Venue")
    pdf = client.get(path + "/ticket.pdf", headers=data["auth"])
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["cache-control"] == "no-store"
    assert pdf.content.startswith(b"%PDF-")

    sent = []
    monkeypatch.setattr("app.routers.orders.send_ticket_email", lambda to, order: sent.append((to, order["id"])))
    assert client.get(path, headers=data["admin_auth"]).status_code == 404
    assert client.get(path + "/ticket.pdf", headers=data["admin_auth"]).status_code == 404
    assert client.post(path + "/email", headers=data["admin_auth"]).status_code == 404
    assert client.post(path + "/email", headers=data["auth"]).json() == {"email": data["buyer"].email}
    assert sent == [(data["buyer"].email, order_id)]

    assert redis.zscore(TRENDING, str(event_id)) == 1
    bookings = client.get("/trending/bookings").json()
    assert len(bookings) <= 10
    assert next(event for event in bookings if event["id"] == event_id)["tickets_booked"] == 25


def test_concurrent_checkout_cannot_oversell(client, data):
    barrier = Barrier(2)

    def buy():
        barrier.wait(timeout=5)
        return request_purchase(client, data, ("premium", 1)).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(buy) for _ in range(2)]
        statuses = sorted(future.result(timeout=10) for future in pending)
    assert statuses == [201, 409]
    assert sql_state(data) == {"orders": 1, "items": 1, "payments": 1, "sold": [0, 1]}


def test_access_rules(client, data):
    event_id = data["event"].id
    other_id = data["admin"].id
    invalid = client.post("/auth/login", json={"email": data["buyer"].email, "password": "incorrect-password"})
    assert invalid.status_code == 401
    valid = client.post("/auth/login", json={"email": data["buyer"].email, "password": "a-strong-test-password"})
    assert valid.status_code == 200
    assert client.get("/users/me", headers={"Authorization": f"Bearer {valid.json()['access_token']}"}).json()["id"] == data["buyer"].id
    assert client.get(f"/users/{other_id}/orders", headers=data["auth"]).status_code == 403
    assert client.patch(f"/admin/events/{event_id}", headers=data["auth"], json={"title": "Blocked"}).status_code == 403
    assert client.post(f"/events/{event_id}/reviews", headers=data["auth"],
                       json={"rating": 4, "comment": "No ticket"}).status_code == 403

    client.get(f"/events/{event_id}")
    patch = client.patch(f"/admin/events/{event_id}", headers=data["admin_auth"], json={"status": "cancelled"})
    assert patch.status_code == 200, patch.text
    assert client.get(f"/events/{event_id}").status_code == 404
    assert request_purchase(client, data, ("general", 1)).status_code == 409
