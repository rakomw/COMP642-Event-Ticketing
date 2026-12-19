"""Add a ticket registration window to each event."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("events", sa.Column("registration_starts_at", sa.DateTime(timezone=True)))
    op.add_column("events", sa.Column("registration_ends_at", sa.DateTime(timezone=True)))
    op.execute("""
        UPDATE events
        SET registration_starts_at = LEAST(created_at, starts_at - INTERVAL '1 microsecond'),
            registration_ends_at = starts_at
    """)
    op.alter_column("events", "registration_starts_at", nullable=False)
    op.alter_column("events", "registration_ends_at", nullable=False)
    op.create_check_constraint(
        "ck_events_registration_window", "events",
        "registration_starts_at < registration_ends_at AND registration_ends_at <= starts_at",
    )


def downgrade():
    op.drop_constraint("ck_events_registration_window", "events", type_="check")
    op.drop_column("events", "registration_ends_at")
    op.drop_column("events", "registration_starts_at")
