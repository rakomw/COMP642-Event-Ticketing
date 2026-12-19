import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError
from sqlalchemy import Numeric, cast, func, select
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import Admin, Database
from app.db.mongo import event_content
from app.models.api import ContentEdit, EventEdit, EventWithContent, RecordId, TicketCreate, TicketEdit, VenueCreate
from app.models.sql import Event, Order, OrderItem, TicketType, Venue
from app.services.events import event_fields, invalidate_details, ticket_fields, trending_events

router = APIRouter(prefix="/admin", tags=["admin"])
logger = logging.getLogger("uvicorn.error.admin")


def require_event(session, event_id, *, lock=False):
    event = session.get(Event, event_id, with_for_update=lock)
    if event is None:
        raise HTTPException(404, "Event not found")
    return event


def require_venue(session, venue_id):
    venue = session.get(Venue, venue_id)
    if venue is None:
        raise HTTPException(404, "Venue not found")
    return venue


def venue_fields(venue):
    return {"id": venue.id, "name": venue.name, "address": venue.address,
            "city": venue.city, "state": venue.state, "capacity": venue.capacity}


def validate_event_schedule(event):
    if event.ends_at <= event.starts_at:
        raise HTTPException(422, "Event end must follow its start")
    if event.registration_ends_at <= event.registration_starts_at:
        raise HTTPException(422, "Registration end must follow its start")
    if event.registration_ends_at > event.starts_at:
        raise HTTPException(422, "Registration must end at or before the event starts")


def record_content(event, body):
    event_content.update_one(
        {"eventId": event.id},
        {"$set": {"kind": event.category, **body.model_dump(exclude_none=True)},
         "$setOnInsert": {"reviews": []}},
        upsert=True,
    )


@router.get("/venues")
def list_venues(admin: Admin, session: Database):
    return [venue_fields(venue) for venue in session.scalars(select(Venue).order_by(Venue.name, Venue.id))]


@router.post("/venues", status_code=201)
def create_venue(body: VenueCreate, admin: Admin, session: Database):
    venue = Venue(**body.model_dump())
    with session.begin():
        session.add(venue)
    return venue_fields(venue)


@router.get("/events")
def list_admin_events(admin: Admin, session: Database):
    return [event_fields(event, venue) for event, venue in session.execute(
        select(Event, Venue).join(Venue, Venue.id == Event.venue_id)
        .order_by(Event.starts_at, Event.id)
    )]


@router.post("/events", status_code=201)
def create_event(body: EventWithContent, admin: Admin, session: Database):
    event = Event(**body.model_dump(exclude={"content"}))
    if event.registration_ends_at is None:
        event.registration_ends_at = event.starts_at
    if event.registration_starts_at is None:
        event.registration_starts_at = min(
            datetime.now(timezone.utc), event.registration_ends_at - timedelta(microseconds=1)
        )
    validate_event_schedule(event)
    with session.begin():
        venue = require_venue(session, body.venue_id)
        session.add(event)
        session.flush()
    payload = event_fields(event, venue)
    if body.content is not None:
        try:
            record_content(event, body.content)
        except PyMongoError:
            logger.exception("Event %s committed but MongoDB content could not be saved", event.id)
            payload["content_warning"] = "Event saved. Retry content at the admin content endpoint."
        invalidate_details([event.id])
    return payload


def edit_fields(body):
    values = body.model_dump(exclude_unset=True)
    if any(value is None for value in values.values()):
        raise HTTPException(422, "Updated fields cannot be null")
    return values


@router.patch("/events/{event_id}")
def edit_event(event_id: RecordId, body: EventEdit, admin: Admin, session: Database):
    patch = edit_fields(body)
    with session.begin():
        event = require_event(session, event_id, lock=True)
        venue = require_venue(session, patch.get("venue_id", event.venue_id))
        for key, value in patch.items():
            setattr(event, key, value)
        validate_event_schedule(event)
    invalidate_details([event_id])
    return event_fields(event, venue)


@router.put("/events/{event_id}/content")
def write_content(event_id: RecordId, body: ContentEdit, admin: Admin, session: Database):
    event = require_event(session, event_id)
    record_content(event, body)
    invalidate_details([event_id])
    return {"event_id": event_id, "status": "saved"}


def raise_ticket_conflict(error):
    if getattr(error.orig, "sqlstate", None) != "23505":
        raise error
    raise HTTPException(409, "Ticket type name already exists for this event") from error


@router.post("/events/{event_id}/ticket-types", status_code=201)
def create_ticket_type(event_id: RecordId, body: TicketCreate, admin: Admin, session: Database):
    try:
        with session.begin():
            require_event(session, event_id)
            ticket = TicketType(event_id=event_id, **body.model_dump())
            session.add(ticket)
    except IntegrityError as error:
        raise_ticket_conflict(error)
    invalidate_details([event_id])
    return ticket_fields(ticket)


@router.patch("/ticket-types/{ticket_id}")
def edit_ticket_type(ticket_id: RecordId, body: TicketEdit, admin: Admin, session: Database):
    patch = edit_fields(body)
    try:
        with session.begin():
            ticket = session.get(TicketType, ticket_id, with_for_update=True)
            if ticket is None:
                raise HTTPException(404, "Ticket type not found")
            if patch.get("capacity", ticket.capacity) < ticket.sold_count:
                raise HTTPException(409, "Capacity cannot be lower than tickets sold")
            for key, value in patch.items():
                setattr(ticket, key, value)
    except IntegrityError as error:
        raise_ticket_conflict(error)
    invalidate_details([ticket.event_id])
    return ticket_fields(ticket)


@router.get("/events/{event_id}/inventory")
def inventory(event_id: RecordId, admin: Admin, session: Database):
    require_event(session, event_id)
    tickets = session.scalars(
        select(TicketType).where(TicketType.event_id == event_id).order_by(TicketType.id)
    )
    return [ticket_fields(ticket) for ticket in tickets]


def event_sales(session, start=None, end=None):
    paid = Order.status == "paid"
    if start is not None:
        paid &= Order.created_at >= start
    if end is not None:
        paid &= Order.created_at < end
    statement = (
        select(Event.id, Event.title,
               func.coalesce(func.sum(OrderItem.quantity).filter(paid), 0).label("tickets_sold"),
               func.coalesce(func.sum(OrderItem.quantity * cast(OrderItem.unit_price_cents, Numeric))
                             .filter(paid), 0).label("revenue_cents"),
               func.count(func.distinct(Order.id)).filter(paid).label("orders"))
        .outerjoin(TicketType, TicketType.event_id == Event.id)
        .outerjoin(OrderItem, OrderItem.ticket_type_id == TicketType.id)
        .outerjoin(Order, Order.id == OrderItem.order_id)
        .group_by(Event.id).order_by(Event.id)
    )
    return [{**row, "revenue_cents": int(row["revenue_cents"])}
            for row in session.execute(statement).mappings()]


@router.get("/sales")
def sales(admin: Admin, session: Database, start: AwareDatetime | None = None,
          end: AwareDatetime | None = None):
    if start and end and start >= end:
        raise HTTPException(422, "Sales end must follow the start")
    return event_sales(session, start, end)


@router.get("/activity")
def activity(admin: Admin, session: Database):
    rows = event_sales(session)
    ids = [row["id"] for row in rows]
    reviews = {
        doc["eventId"]: len(doc.get("reviews", []))
        for doc in event_content.find({"eventId": {"$in": ids}}, {"eventId": 1, "reviews": 1})
    }
    try:
        ranks = trending_events(session, status=None)
    except RedisError as error:
        raise HTTPException(503, "Popularity is temporarily unavailable") from error
    return {"events": [{**row, "reviews": reviews.get(row["id"], 0)} for row in rows],
            "top_by_views": ranks}
