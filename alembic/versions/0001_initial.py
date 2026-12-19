"""Create the seven ticketing tables."""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'users',
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('display_name', sa.String(length=120), nullable=False),
        sa.Column('password_hash', sa.Text(), nullable=False),
        sa.Column('role', sa.String(length=10), server_default='user', nullable=False),
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("role IN ('user', 'admin')", name='ck_users_role'),
        sa.CheckConstraint('email = lower(email) AND email = trim(email)', name='ck_users_email_normalized'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
    )
    op.create_table(
        'venues',
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('address', sa.String(length=200), nullable=False),
        sa.Column('city', sa.String(length=100), nullable=False),
        sa.Column('state', sa.String(length=40), nullable=False),
        sa.Column('capacity', sa.Integer(), nullable=False),
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('capacity > 0', name='ck_venues_capacity'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'events',
        sa.Column('venue_id', sa.BigInteger(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('category', sa.String(length=60), nullable=False),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ends_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=12), server_default='draft', nullable=False),
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'published', 'cancelled')", name='ck_events_status'),
        sa.CheckConstraint('ends_at > starts_at', name='ck_events_schedule'),
        sa.ForeignKeyConstraint(['venue_id'], ['venues.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_events_status_start', 'events', ['status', 'starts_at'], unique=False)
    op.create_index('ix_events_venue_start', 'events', ['venue_id', 'starts_at'], unique=False)
    op.create_table(
        'orders',
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('total_cents', sa.BigInteger(), nullable=False),
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('paid', 'cancelled')", name='ck_orders_status'),
        sa.CheckConstraint('total_cents >= 0', name='ck_orders_total'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_orders_user_created', 'orders', ['user_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_table(
        'payments',
        sa.Column('order_id', sa.BigInteger(), nullable=False),
        sa.Column('amount_cents', sa.BigInteger(), nullable=False),
        sa.Column('method', sa.String(length=30), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('transaction_ref', sa.String(length=80), nullable=False),
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('approved', 'declined')", name='ck_payments_status'),
        sa.CheckConstraint('amount_cents >= 0', name='ck_payments_amount'),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('transaction_ref'),
    )
    op.create_index(op.f('ix_payments_order_id'), 'payments', ['order_id'], unique=False)
    op.create_table(
        'ticket_types',
        sa.Column('event_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('price_cents', sa.BigInteger(), nullable=False),
        sa.Column('capacity', sa.Integer(), nullable=False),
        sa.Column('sold_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('capacity >= 0 AND sold_count BETWEEN 0 AND capacity', name='ck_ticket_types_inventory'),
        sa.CheckConstraint('price_cents >= 0', name='ck_ticket_types_price'),
        sa.ForeignKeyConstraint(['event_id'], ['events.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('event_id', 'name', name='uq_ticket_types_event_name'),
    )
    op.create_table(
        'order_items',
        sa.Column('order_id', sa.BigInteger(), nullable=False),
        sa.Column('ticket_type_id', sa.BigInteger(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('unit_price_cents', sa.BigInteger(), nullable=False),
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.CheckConstraint('quantity > 0', name='ck_order_items_quantity'),
        sa.CheckConstraint('unit_price_cents >= 0', name='ck_order_items_unit_price'),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id']),
        sa.ForeignKeyConstraint(['ticket_type_id'], ['ticket_types.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_id', 'ticket_type_id', name='uq_order_items_order_type'),
    )
    op.create_index(op.f('ix_order_items_ticket_type_id'), 'order_items', ['ticket_type_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_order_items_ticket_type_id'), table_name='order_items')
    op.drop_table('order_items')
    op.drop_table('ticket_types')
    op.drop_index(op.f('ix_payments_order_id'), table_name='payments')
    op.drop_table('payments')
    op.drop_index('ix_orders_user_created', table_name='orders')
    op.drop_table('orders')
    op.drop_index('ix_events_venue_start', table_name='events')
    op.drop_index('ix_events_status_start', table_name='events')
    op.drop_table('events')
    op.drop_table('venues')
    op.drop_table('users')
