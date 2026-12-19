from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text

from app.core.config import DEMO_MODE
from app.core.security import hash_password
from app.db.mongo import create_indexes, event_content
from app.db.postgres import Session
from app.db.redis import TRENDING, redis
from app.models.sql import Event, Order, OrderItem, Payment, TicketType, User, Venue

DEMO_PASSWORD = "Ticketing-demo-2026"
VENUES = [
    ("Sierra Convention Center", "800 Sierra Way", "Northridge", 1500),
    ("Valley Music Hall", "120 Haskell Avenue", "Van Nuys", 700),
    ("Matador Arena", "18111 Nordhoff Street", "Northridge", 2000),
    ("Foothill Community Studio", "430 Foothill Boulevard", "Sylmar", 200),
]
EVENTS = [
    ("AI and Data Science Conference", "conference", 0),
    ("Valley Alternative Live", "concert", 1),
    ("Build a Data Dashboard", "workshop", 3),
    ("Matador Basketball Invitational", "sports", 2),
    ("Student Research Expo", "university", 0),
    ("Neighborhood Makers Market", "community", 3),
    ("Modern Data Systems Summit", "conference", 0),
    ("Foothill Jazz Night", "concert", 1),
    ("Introduction to Printmaking", "workshop", 3),
    ("Valley Volleyball Finals", "sports", 2),
    ("Campus Film Showcase", "university", 1),
    ("Community Garden Exchange", "community", 3),
]

INVENTORY_CHECK = text("""
    SELECT tt.id, tt.sold_count,
           COALESCE(SUM(oi.quantity) FILTER (WHERE o.status = 'paid'), 0) AS paid_quantity
    FROM ticket_types tt
    LEFT JOIN order_items oi ON oi.ticket_type_id = tt.id
    LEFT JOIN orders o ON o.id = oi.order_id
    GROUP BY tt.id, tt.sold_count
    HAVING tt.sold_count <> COALESCE(SUM(oi.quantity) FILTER (WHERE o.status = 'paid'), 0)
""")


def check_inventory(session):
    mismatches = session.execute(INVENTORY_CHECK).all()
    if mismatches:
        raise RuntimeError(f"Inventory does not match paid orders: {mismatches}")


def ensure_record(session, model, record_id, **values):
    record = session.get(model, record_id)
    if record is None:
        record = model(id=record_id, **values)
        session.add(record)
        session.flush()
    return record


def previous_month(day, months_ago):
    year, month = divmod(day.year * 12 + day.month - 1 - months_ago, 12)
    return day.replace(year=year, month=month + 1, day=15)


def seed_postgres(today):
    # Explicit fixture IDs keep references stable when administrators edit demo records.
    # The generated IDs used by normal inserts begin at 1.
    with Session.begin() as session:
        session.execute(text("SELECT pg_advisory_xact_lock(6422026)"))
        venues = [
            ensure_record(session, Venue, 1_000_001 + i, name=name, address=address,
                          city=city, state="CA", capacity=capacity)
            for i, (name, address, city, capacity) in enumerate(VENUES)
        ]
        users = []
        for i in range(8):
            email = "admin@example.test" if i == 0 else f"buyer{i}@example.test"
            user = session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(email=email, display_name="Demo Admin" if i == 0 else f"Buyer {i}",
                            role="admin" if i == 0 else "user",
                            password_hash=hash_password(DEMO_PASSWORD))
                session.add(user)
                session.flush()
            users.append(user)

        events, tickets = [], []
        for i, (title, category, venue_index) in enumerate(EVENTS):
            start = today + timedelta(days=14 + i * 4, hours=19)
            event = ensure_record(
                session, Event, 1_010_001 + i, title=title, category=category,
                venue_id=venues[venue_index].id, starts_at=start,
                ends_at=start + timedelta(hours=3), status="published",
                registration_starts_at=previous_month(today, 3), registration_ends_at=start,
            )
            events.append(event)
            ids = [1_020_001 + i * 2, 1_020_002 + i * 2]
            tickets.append([
                ensure_record(session, TicketType, ids[0], event_id=event.id, name="General",
                              capacity=60, price_cents=2500 + i * 300),
                ensure_record(session, TicketType, ids[1], event_id=event.id, name="Premium",
                              capacity=10 if i in (0, 1) else 20, price_cents=4500 + i * 300),
            ])

        existing_refs = set(session.scalars(
            select(Payment.transaction_ref).where(Payment.transaction_ref.like("seed-sale-%"))
        ))
        for i in range(20):
            reference = f"seed-sale-{i + 1:02d}"
            if reference in existing_refs:
                continue
            first = tickets[i % len(tickets)][0]
            second_index = (i + 1) % len(tickets)
            # Leave the final Premium type unsold, while the first two sell 10 and 9.
            second = tickets[second_index][1 if second_index != 11 else 0]
            premium_quantities = {0: 10, 1: 5 if i == 0 else 4}
            quantity = premium_quantities.get(second_index, 1)
            lines = [(first, i % 3 + 1), (second, quantity)]
            total = sum(ticket.price_cents * count for ticket, count in lines)
            created_at = previous_month(today, i % 3 + 1) + timedelta(hours=i)
            order = Order(user_id=users[i % 7 + 1].id, status="paid",
                          total_cents=total, created_at=created_at)
            session.add(order)
            session.flush()
            for ticket, count in lines:
                ticket.sold_count += count
                session.add(OrderItem(order_id=order.id, ticket_type_id=ticket.id,
                                      quantity=count, unit_price_cents=ticket.price_cents))
            session.add(Payment(order_id=order.id, amount_cents=total, method="simulated",
                                status="approved", transaction_ref=reference, created_at=created_at))
        session.flush()
        check_inventory(session)
    return events, users


def seed_documents(events, users, today):
    create_indexes()
    extras = {
        0: {
            "tags": ["AI", "Data Science"],
            "speakers": [
                {"name": "Maria Chen", "organization": "TechAI", "topics": ["RAG", "Generative AI"]},
                {"name": "Sam Rivera", "organization": "CSUN", "topics": ["Data Systems"]},
            ],
            "schedule": [{"time": "09:00", "session": "Opening Keynote", "room": "Grand Ballroom"}],
            "reviews": [{"userId": users[1].id, "rating": 5, "comment": "Excellent speakers.",
                         "createdAt": previous_month(today, 1)}],
        },
        1: {"performers": ["Signal Coast", "Static Pines"], "genres": ["Rock", "Alternative"],
            "ageRestriction": 18, "tags": ["Live Music"]},
        2: {"materials": ["Laptop", "Sample dataset"], "tags": ["Data Science"],
            "schedule": [{"time": "10:00", "session": "Build a Dashboard", "room": "Lab A"}]},
        3: {"teams": ["Matadors", "Eagles"], "league": "Valley Invitational"},
        6: {"speakers": [
            {"name": "Jordan Lee", "organization": "TechAI", "topics": ["Storage"]},
            {"name": "Riley Park", "organization": "CSUN", "topics": ["RAG"]},
        ]},
        7: {"genres": ["Jazz"], "performers": ["Foothill Trio"], "ageRestriction": 0},
    }
    for i, event in enumerate(events):
        title, category, _ = EVENTS[i]
        document = {"kind": category, "description": f"Program and guest information for {title}.",
                    "tags": [category], "reviews": [], **extras.get(i, {})}
        event_content.update_one({"eventId": event.id}, {"$setOnInsert": document}, upsert=True)


def main():
    if not DEMO_MODE:
        raise SystemExit("The seed command requires DEMO_MODE=true.")
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    events, users = seed_postgres(today)
    seed_documents(events, users, today)
    redis.zadd(TRENDING, {str(event.id): (len(events) - i) * 3
                        for i, event in enumerate(events)}, nx=True)
    print(f"Seeded {len(events)} published events. Paid-order inventory check passed.")
    print(f"Demo event ID: {events[0].id}")


if __name__ == "__main__":
    main()
