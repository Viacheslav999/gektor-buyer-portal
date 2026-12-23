"""Initial orders schema."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.get_bind().exec_driver_sql("""
CREATE TABLE orders(id serial primary key,company text not null,number text not null,stage text not null check(stage in ('received','sourcing','partial_offer_ready','offer_ready','confirmed','cancelled')),version integer not null default 1,unique(company,number));
CREATE TABLE payer_details(order_id integer primary key references orders,details jsonb not null);
CREATE TABLE order_items(order_id integer references orders,id int,client_name text not null,quantity integer not null check(quantity>0),unit text not null,status text not null check(status in ('matched','pending','unavailable')),primary key(order_id,id));
CREATE TABLE product_offers(order_id int,item_id int,supplier_name text not null,sku text not null,price bigint not null check(price>=0),eta text,primary key(order_id,item_id),foreign key(order_id,item_id) references order_items);
CREATE TABLE invoices(id serial primary key,order_id int unique not null references orders,number text not null,digest char(64) not null,total bigint not null check(total>=0),payment text not null check(payment in ('awaiting_payment','paid','cancelled')));
CREATE TABLE invoice_items(invoice_id int references invoices,item_id int,snapshot jsonb not null,primary key(invoice_id,item_id));
CREATE FUNCTION frozen() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'immutable invoice'; END $$;
CREATE TRIGGER freeze_lines BEFORE UPDATE OR DELETE ON invoice_items FOR EACH ROW EXECUTE FUNCTION frozen();
CREATE TRIGGER freeze_header BEFORE UPDATE OF number,total,digest,order_id OR DELETE ON invoices FOR EACH ROW EXECUTE FUNCTION frozen();
CREATE TABLE order_status_history(id serial primary key,order_id int not null references orders,previous text,current_stage text not null,at timestamptz not null default now(),actor text not null,reason text not null);
CREATE INDEX history_order ON order_status_history(order_id,id);
CREATE TABLE payment_status_history(id serial primary key,invoice_id int not null references invoices,previous text,current_status text not null,at timestamptz not null default now(),actor text not null);
CREATE TABLE audit_logs(id serial primary key,order_id int references orders,actor text not null,action text not null,at timestamptz not null default now());
CREATE TABLE outbox_events(id uuid primary key,kind text not null,ciphertext text not null,correlation uuid not null,expires timestamptz not null,created timestamptz not null default now());
CREATE INDEX pending_events ON outbox_events(created);
""")


def downgrade():
    raise RuntimeError("Initial revision, restore a verified backup into a clean database")
