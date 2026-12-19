from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, UUID4, field_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3,
                                         max_length=255, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
Price = Annotated[int, Field(ge=0, le=100_000_000)]
Capacity = Annotated[int, Field(ge=0, le=1_000_000)]
RecordId = Annotated[int, Field(gt=0, le=2**63 - 1)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
TicketName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Status = Literal["draft", "published", "cancelled"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    email: Email
    password: Password


class Registration(Credentials):
    display_name: Name


class PurchaseItem(Input):
    ticket_type_id: RecordId
    quantity: int = Field(ge=1, le=1000)


class Purchase(Input):
    items: list[PurchaseItem] = Field(min_length=1, max_length=25)
    simulate_payment_result: Literal["approved", "declined"] = "approved"
    expected_total_cents: int | None = Field(default=None, ge=0, le=2**63 - 1)
    checkout_key: UUID4 | None = None

    @field_validator("items")
    @classmethod
    def reject_duplicate_items(cls, items):
        if len({item.ticket_type_id for item in items}) != len(items):
            raise ValueError("Provide each ticket type once")
        return items


class Review(Input):
    rating: int = Field(ge=1, le=5)
    comment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class VenueCreate(Input):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    state: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    capacity: int = Field(gt=0, le=2**31 - 1)


class EventCreate(Input):
    venue_id: RecordId
    title: Title
    category: Category
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    registration_starts_at: AwareDatetime | None = None
    registration_ends_at: AwareDatetime | None = None
    status: Status = "draft"


class EventEdit(Input):
    venue_id: RecordId | None = None
    title: Title | None = None
    category: Category | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    registration_starts_at: AwareDatetime | None = None
    registration_ends_at: AwareDatetime | None = None
    status: Status | None = None


class TicketCreate(Input):
    name: TicketName
    price_cents: Price
    capacity: Capacity


class TicketEdit(Input):
    name: TicketName | None = None
    price_cents: Price | None = None
    capacity: Capacity | None = None


class Speaker(Input):
    name: Name
    organization: Name | None = None
    topics: list[Name] = Field(default_factory=list, max_length=30)


class ScheduleEntry(Input):
    time: Name
    session: Title
    room: Name | None = None


class ContentEdit(Input):
    description: str | None = Field(default=None, max_length=10000)
    tags: list[str] | None = Field(default=None, max_length=50)
    speakers: list[Speaker] | None = Field(default=None, max_length=100)
    schedule: list[ScheduleEntry] | None = Field(default=None, max_length=200)
    performers: list[str] | None = Field(default=None, max_length=100)
    genres: list[str] | None = Field(default=None, max_length=50)
    ageRestriction: int | None = Field(default=None, ge=0, le=120)
    materials: list[str] | None = Field(default=None, max_length=100)
    teams: list[str] | None = Field(default=None, max_length=100)
    league: str | None = Field(default=None, max_length=120)


class EventWithContent(EventCreate):
    content: ContentEdit | None = None
