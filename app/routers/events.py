from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import AwareDatetime
from redis.exceptions import RedisError
from sqlalchemy import func, select

from app.core.config import DEMO_MODE
from app.core.dependencies import CurrentUser, Database
from app.db.mongo import event_content
from app.models.api import RecordId, Review
from app.models.sql import Event, Order, OrderItem, TicketType, Venue
from app.services.events import (
    booked_events, event_fields, invalidate_details, load_detail, read_content, trending_events,
)

router = APIRouter(tags=["events"])


@router.get("/events")
def list_events(
    session: Database,
    q: Annotated[str | None, Query(max_length=100)] = None,
    category: Annotated[str | None, Query(max_length=60)] = None,
    venue_id: Annotated[int | None, Query(gt=0)] = None,
    starts_after: AwareDatetime | None = None,
    starts_before: AwareDatetime | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    inventory = (
        select(TicketType.event_id, func.min(TicketType.price_cents).label("price"),
               func.sum(TicketType.capacity - TicketType.sold_count).label("remaining"))
        .group_by(TicketType.event_id).subquery()
    )
    statement = (
        select(Event, Venue, inventory.c.price, inventory.c.remaining)
        .join(Venue, Venue.id == Event.venue_id)
        .outerjoin(inventory, inventory.c.event_id == Event.id)
        .where(Event.status == "published")
    )
    if q:
        statement = statement.where(Event.title.icontains(q, autoescape=True))
    if category:
        statement = statement.where(Event.category == category)
    if venue_id is not None:
        statement = statement.where(Event.venue_id == venue_id)
    if starts_after is not None:
        statement = statement.where(Event.starts_at >= starts_after)
    if starts_before is not None:
        statement = statement.where(Event.starts_at <= starts_before)
    statement = statement.order_by(Event.starts_at, Event.id).offset(offset).limit(limit)
    return [
        {**event_fields(event, venue), "min_price_cents": price, "remaining": remaining or 0}
        for event, venue, price, remaining in session.execute(statement)
    ]


@router.get("/events/{event_id}")
def event_detail(event_id: RecordId, session: Database, request: Request, response: Response):
    bypass = DEMO_MODE and request.headers.get("X-Demo-Cache-Bypass") == "1"
    payload, status = load_detail(session, event_id, bypass=bypass)
    if payload is None:
        raise HTTPException(404, "Published event not found")
    response.headers["X-Cache"] = status
    return payload


@router.get("/events/{event_id}/content")
def event_document(event_id: RecordId, session: Database):
    event = session.get(Event, event_id)
    if event is None or event.status != "published":
        raise HTTPException(404, "Published event not found")
    content = read_content(event_id)
    if content is None:
        raise HTTPException(404, "Event content not found")
    return content


@router.get("/trending")
def trending(session: Database):
    try:
        return trending_events(session)
    except RedisError as error:
        raise HTTPException(503, "Trending is temporarily unavailable") from error


@router.get("/trending/bookings")
def trending_bookings(session: Database):
    return booked_events(session)


@router.post("/events/{event_id}/reviews", status_code=201)
def submit_review(event_id: RecordId, body: Review, user: CurrentUser, session: Database):
    event = session.get(Event, event_id)
    if event is None or event.status != "published":
        raise HTTPException(404, "Published event not found")
    purchase = (
        select(OrderItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(TicketType, TicketType.id == OrderItem.ticket_type_id)
        .where(Order.user_id == user.id, Order.status == "paid", TicketType.event_id == event_id)
        .limit(1)
    )
    if session.scalar(purchase) is None:
        raise HTTPException(403, "A paid ticket for the event is required")
    review = {"userId": user.id, "rating": body.rating, "comment": body.comment,
              "createdAt": datetime.now(timezone.utc)}
    event_content.update_one(
        {"eventId": event_id},
        {"$setOnInsert": {"kind": event.category}, "$push": {"reviews": review}},
        upsert=True,
    )
    invalidate_details([event_id])
    return review
