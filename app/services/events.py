import json
import logging

from fastapi.encoders import jsonable_encoder
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import EVENT_CACHE_TTL
from app.db.mongo import event_content
from app.db.redis import TRENDING, detail_key, redis
from app.models.sql import Event, Order, OrderItem, TicketType, Venue

logger = logging.getLogger("uvicorn.error.event_details")


def event_fields(event, venue):
    return {
        "id": event.id, "title": event.title, "category": event.category,
        "starts_at": event.starts_at, "ends_at": event.ends_at, "status": event.status,
        "registration_starts_at": event.registration_starts_at,
        "registration_ends_at": event.registration_ends_at,
        "venue": {"id": venue.id, "name": venue.name, "city": venue.city,
                  "state": venue.state, "address": venue.address},
    }


def ticket_fields(ticket):
    return {
        "id": ticket.id, "name": ticket.name, "price_cents": ticket.price_cents,
        "remaining": ticket.capacity - ticket.sold_count,
        "capacity": ticket.capacity, "sold_count": ticket.sold_count,
    }


def read_content(event_id):
    return event_content.find_one({"eventId": event_id}, {"_id": 0})


def invalidate_details(event_ids):
    if not event_ids:
        return
    try:
        redis.delete(*(detail_key(event_id) for event_id in set(event_ids)))
    except RedisError:
        logger.warning("Could not invalidate event detail cache for %s", event_ids, exc_info=True)


def load_detail(session: Session, event_id: int, *, bypass: bool = False):
    key = detail_key(event_id)
    payload = None
    if not bypass:
        try:
            raw = redis.get(key)
            payload = json.loads(raw) if raw is not None else None
        except (RedisError, ValueError):
            logger.warning("Could not read %s", key, exc_info=True)

    status = "HIT"
    if not isinstance(payload, dict) or not {"registration_starts_at", "registration_ends_at"} <= payload.keys():
        status = "BYPASS" if bypass else "MISS"
        row = session.execute(
            select(Event, Venue).join(Venue, Venue.id == Event.venue_id)
            .where(Event.id == event_id, Event.status == "published")
        ).one_or_none()
        if row is None:
            return None, status
        tickets = session.scalars(
            select(TicketType).where(TicketType.event_id == event_id).order_by(TicketType.id)
        ).all()
        payload = jsonable_encoder({
            **event_fields(*row), "ticket_types": [ticket_fields(ticket) for ticket in tickets],
            "content": read_content(event_id),
        })
        logger.info("Event %s %s fetched from PostgreSQL and MongoDB", event_id, status)
        if not bypass:
            try:
                redis.set(key, json.dumps(payload, separators=(",", ":")), ex=EVENT_CACHE_TTL)
                logger.info("Redis cached %s for %s seconds", key, EVENT_CACHE_TTL)
            except RedisError:
                logger.warning("Could not cache %s", key, exc_info=True)

    try:
        redis.zincrby(TRENDING, 1, str(event_id))
    except RedisError:
        logger.warning("Could not increment popularity for event %s", event_id, exc_info=True)

    return payload, status


def trending_events(session, *, status="published"):
    results = []
    for start in range(0, redis.zcard(TRENDING), 50):
        ranks = redis.zrevrange(TRENDING, start, start + 49, withscores=True)
        event_ids = [int(member) for member, _ in ranks if member.isdecimal()]
        statement = select(Event.id, Event.title, Event.status).where(Event.id.in_(event_ids))
        events = {row.id: row for row in session.execute(statement)}
        for member, score in ranks:
            row = events.get(int(member)) if member.isdecimal() else None
            if row is not None and (status is None or row.status == status):
                results.append({"id": row.id, "title": row.title, "score": int(score)})
                if len(results) == 10:
                    return results
    return results


def booked_events(session):
    tickets_booked = func.sum(OrderItem.quantity).label("tickets_booked")
    statement = (
        select(Event.id, Event.title, tickets_booked)
        .join(TicketType, TicketType.event_id == Event.id)
        .join(OrderItem, OrderItem.ticket_type_id == TicketType.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Event.status == "published", Order.status == "paid")
        .group_by(Event.id)
        .order_by(tickets_booked.desc(), Event.id)
        .limit(10)
    )
    return [dict(row) for row in session.execute(statement).mappings()]
