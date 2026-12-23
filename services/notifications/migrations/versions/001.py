"""Initial notifications schema."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.get_bind().exec_driver_sql("""
CREATE TABLE deliveries(id uuid primary key,kind text not null,status text not null,attempts integer not null default 0,provider_id text,updated timestamptz not null default now());

""")


def downgrade():
    raise RuntimeError("Initial revision, restore a verified backup into a clean database")
