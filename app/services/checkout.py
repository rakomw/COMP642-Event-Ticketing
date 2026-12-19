from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import func, select

from app.models.api import Purchase
from app.models.sql import Event, Order, OrderItem, Payment, TicketType, Venue
from app.services.events import invalidate_details


class PurchaseError(Exception):
    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code


def buy_tickets(session, user_id: int, purchase: Purchase):
    quantities = {item.ticket_type_id: item.quantity for item in purchase.items}
    reference = (f"sim-{user_id}-{purchase.checkout_key.hex}" if purchase.checkout_key
                 else f"sim-{uuid4().hex}")
    with session.begin():
        if purchase.checkout_key:
            # Serialize repeated confirmations of the same checkout before locking inventory.
            session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(reference, 0))))
            existing = session.scalar(select(Payment).where(Payment.transaction_ref == reference))
            if existing is not None:
                statement = user_order_items(user_id).where(Order.id == existing.order_id).order_by(OrderItem.id)
                rows = session.execute(statement).all()
                if (not rows or purchase.simulate_payment_result != "approved"
                        or quantities != {item.ticket_type_id: item.quantity for _, item, _, _ in rows}
                        or purchase.expected_total_cents not in (None, rows[0].Order.total_cents)):
                    raise PurchaseError(409, "This checkout was already confirmed with different details")
                return {**order_fields(rows[0].Order), "payment_reference": reference,
                        "items": [order_item_fields(item, ticket, event) for _, item, ticket, event in rows]}

        # Lock events before ticket types. Shared event locks allow different
        # ticket types to sell in parallel while excluding event status edits.
        event_ids = select(TicketType.event_id).where(TicketType.id.in_(quantities))
        events = {
            event.id: event for event in session.scalars(
                select(Event).where(Event.id.in_(event_ids)).order_by(Event.id).with_for_update(read=True)
            )
        }
        tickets = session.scalars(
            select(TicketType).where(TicketType.id.in_(quantities))
            .order_by(TicketType.id).with_for_update()
        ).all()
        if len(tickets) != len(quantities):
            raise PurchaseError(404, "Ticket type not found")

        now = datetime.now(timezone.utc)
        total = 0
        for ticket in tickets:
            event = events[ticket.event_id]
            quantity = quantities[ticket.id]
            if event.status != "published" or event.starts_at <= now:
                raise PurchaseError(409, "Event is unavailable for purchase")
            if now < event.registration_starts_at:
                raise PurchaseError(409, "Registration has not opened for this event")
            if now >= event.registration_ends_at:
                raise PurchaseError(409, "Registration has closed for this event")
            if quantity > ticket.capacity - ticket.sold_count:
                raise PurchaseError(409, f"Insufficient inventory for ticket type {ticket.id}")
            total += ticket.price_cents * quantity

        if purchase.expected_total_cents is not None and total != purchase.expected_total_cents:
            raise PurchaseError(409, "The ticket price changed. Return to the event for the current price.")

        order = Order(user_id=user_id, status="paid", total_cents=total)
        session.add(order)
        session.flush()
        items = []
        for ticket in tickets:
            quantity = quantities[ticket.id]
            ticket.sold_count += quantity
            item = OrderItem(order_id=order.id, ticket_type_id=ticket.id, quantity=quantity,
                             unit_price_cents=ticket.price_cents)
            session.add(item)
            items.append(order_item_fields(item, ticket, events[ticket.event_id]))

        approved = purchase.simulate_payment_result == "approved"
        payment = Payment(order_id=order.id, amount_cents=total, method="simulated",
                          status="approved" if approved else "declined",
                          transaction_ref=reference)
        session.add(payment)
        session.flush()
        if not approved:
            raise PurchaseError(402, "Simulated payment declined")
        payload = {**order_fields(order), "items": items, "payment_reference": payment.transaction_ref}
    invalidate_details(list(events))
    return payload


def order_fields(order):
    return {"id": order.id, "status": order.status, "total_cents": order.total_cents,
            "created_at": order.created_at}


def order_item_fields(item, ticket, event):
    return {"event_id": event.id, "event_title": event.title, "ticket_type_id": ticket.id,
            "ticket_type": ticket.name, "quantity": item.quantity,
            "unit_price_cents": item.unit_price_cents}


def user_order_items(user_id):
    return (
        select(Order, OrderItem, TicketType, Event)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .join(TicketType, TicketType.id == OrderItem.ticket_type_id)
        .join(Event, Event.id == TicketType.event_id)
        .where(Order.user_id == user_id)
    )


def order_history(session, user_id):
    statement = user_order_items(user_id).order_by(Order.created_at.desc(), Order.id.desc(), OrderItem.id)
    history = {}
    for order, item, ticket, event in session.execute(statement):
        if order.id not in history:
            history[order.id] = {**order_fields(order), "items": []}
        history[order.id]["items"].append(order_item_fields(item, ticket, event))
    return list(history.values())


def order_receipt(session, user_id, order_id):
    statement = (
        user_order_items(user_id).add_columns(Venue)
        .join(Venue, Venue.id == Event.venue_id)
        .where(Order.id == order_id, Order.status == "paid")
        .order_by(OrderItem.id)
    )
    rows = session.execute(statement).all()
    if not rows:
        return None
    payment_reference = session.scalar(
        select(Payment.transaction_ref)
        .where(Payment.order_id == order_id, Payment.status == "approved")
        .order_by(Payment.id.desc()).limit(1)
    )
    return {
        **order_fields(rows[0].Order),
        "payment_reference": payment_reference,
        "items": [
            {**order_item_fields(item, ticket, event), "starts_at": event.starts_at,
             "venue": venue.name, "venue_address": f"{venue.address}, {venue.city}, {venue.state}"}
            for _, item, ticket, event, venue in rows
        ],
    }
