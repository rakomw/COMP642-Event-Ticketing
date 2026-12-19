from datetime import datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Text,
    UniqueConstraint, func, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Record:
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)


class Timestamp:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class User(Record, Timestamp, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email) AND email = trim(email)", name="ck_users_email_normalized"),
        CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
    )

    email: Mapped[str] = mapped_column(String(255), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(10), server_default="user")


class Venue(Record, Timestamp, Base):
    __tablename__ = "venues"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_venues_capacity"),
    )

    name: Mapped[str] = mapped_column(String(150))
    address: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(40))
    capacity: Mapped[int]


class Event(Record, Timestamp, Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_events_schedule"),
        CheckConstraint("registration_starts_at < registration_ends_at AND registration_ends_at <= starts_at",
                        name="ck_events_registration_window"),
        CheckConstraint("status IN ('draft', 'published', 'cancelled')", name="ck_events_status"),
        Index("ix_events_venue_start", "venue_id", "starts_at"),
        Index("ix_events_status_start", "status", "starts_at"),
    )

    venue_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("venues.id"))
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(60))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    registration_starts_at: Mapped[datetime]
    registration_ends_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(12), server_default="draft")


class TicketType(Record, Timestamp, Base):
    __tablename__ = "ticket_types"
    __table_args__ = (
        UniqueConstraint("event_id", "name", name="uq_ticket_types_event_name"),
        CheckConstraint("price_cents >= 0", name="ck_ticket_types_price"),
        CheckConstraint("capacity >= 0 AND sold_count BETWEEN 0 AND capacity", name="ck_ticket_types_inventory"),
    )

    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("events.id"))
    name: Mapped[str] = mapped_column(String(80))
    price_cents: Mapped[int] = mapped_column(BigInteger)
    capacity: Mapped[int]
    sold_count: Mapped[int] = mapped_column(server_default="0")


class Order(Record, Timestamp, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("status IN ('paid', 'cancelled')", name="ck_orders_status"),
        CheckConstraint("total_cents >= 0", name="ck_orders_total"),
        Index("ix_orders_user_created", "user_id", text("created_at DESC")),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(12))
    total_cents: Mapped[int] = mapped_column(BigInteger)


class OrderItem(Record, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "ticket_type_id", name="uq_order_items_order_type"),
        CheckConstraint("quantity > 0", name="ck_order_items_quantity"),
        CheckConstraint("unit_price_cents >= 0", name="ck_order_items_unit_price"),
    )

    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("orders.id"))
    ticket_type_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("ticket_types.id"), index=True)
    quantity: Mapped[int]
    unit_price_cents: Mapped[int] = mapped_column(BigInteger)


class Payment(Record, Timestamp, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_cents >= 0", name="ck_payments_amount"),
        CheckConstraint("status IN ('approved', 'declined')", name="ck_payments_status"),
    )

    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("orders.id"), index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    method: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(10))
    transaction_ref: Mapped[str] = mapped_column(String(80), unique=True)
