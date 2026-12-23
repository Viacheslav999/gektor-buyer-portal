"""Initial identity schema."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.get_bind().exec_driver_sql("""
CREATE TABLE users(id uuid primary key default gen_random_uuid(),email varchar(254) unique not null,password_hash text not null,verified boolean not null default false,created timestamptz default now());
CREATE TABLE companies(id text primary key,name text not null);
INSERT INTO companies values ('training','ООО Учебный покупатель');
CREATE TABLE company_members(user_id uuid primary key references users,company text not null references companies,role text not null check(role in ('buyer','manager','admin')));
CREATE TABLE sessions(id uuid primary key default gen_random_uuid(),user_id uuid not null references users,created timestamptz not null default now(),expires timestamptz not null default now()+interval '7 days',revoked boolean not null default false);
CREATE INDEX session_owner ON sessions(user_id,expires);
CREATE TABLE refresh_tokens(digest text primary key,sid uuid not null references sessions on delete cascade,used boolean not null default false);
CREATE INDEX family ON refresh_tokens(sid);
CREATE TABLE email_verifications(user_id uuid primary key references users,digest text not null,expires timestamptz not null,attempts int not null default 0);
CREATE TABLE password_resets(user_id uuid primary key references users,digest text unique not null,expires timestamptz not null);
CREATE TABLE security_events(id bigserial primary key,user_id uuid,action text not null,at timestamptz not null default now());
CREATE TABLE outbox_events(id uuid primary key,kind text not null,ciphertext text not null,correlation uuid not null,expires timestamptz not null,created timestamptz not null default now());
CREATE INDEX pending_events ON outbox_events(created);
""")


def downgrade():
    raise RuntimeError("Initial revision, restore a verified backup into a clean database")
