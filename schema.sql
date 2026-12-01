CREATE SCHEMA IF NOT EXISTS eds;
SET search_path TO eds;
CREATE TABLE IF NOT EXISTS products (
    product_id text PRIMARY KEY,
    product_name text NOT NULL,
    category text NOT NULL,
    shop_id text NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    review_id text PRIMARY KEY,
    product_id text NOT NULL REFERENCES products,
    rating smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
    review_text text NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    customer_id text PRIMARY KEY,
    customer_name text NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    session_id text PRIMARY KEY,
    customer_id text REFERENCES customers
);
CREATE TABLE IF NOT EXISTS orders (
    order_id text PRIMARY KEY,
    customer_id text NOT NULL REFERENCES customers,
    session_id text REFERENCES sessions,
    order_at timestamp NOT NULL,
    status text NOT NULL CHECK (status IN ('completed', 'cancelled'))
);
CREATE TABLE IF NOT EXISTS order_items (
    item_id text PRIMARY KEY,
    order_id text NOT NULL REFERENCES orders,
    product_id text NOT NULL REFERENCES products,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(14,2) NOT NULL CHECK (unit_price > 0)
);
CREATE TABLE IF NOT EXISTS events (
    event_id text PRIMARY KEY,
    session_id text NOT NULL REFERENCES sessions,
    product_id text NOT NULL REFERENCES products,
    event_at timestamp NOT NULL,
    event_type text NOT NULL CHECK (event_type IN ('view_product', 'add_to_cart')),
    received_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS load_batches (
    batch_id bigserial PRIMARY KEY,
    filename text NOT NULL,
    origin text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    accepted integer NOT NULL,
    rejected integer NOT NULL,
    duplicates integer NOT NULL
);
CREATE TABLE IF NOT EXISTS load_rejects (
    reject_id bigserial PRIMARY KEY,
    batch_id bigint NOT NULL REFERENCES load_batches,
    row_number integer NOT NULL,
    reason text NOT NULL,
    payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS reviews_product_idx ON reviews(product_id);
CREATE INDEX IF NOT EXISTS events_funnel_idx ON events(session_id, product_id, event_type, event_at);
CREATE INDEX IF NOT EXISTS orders_customer_idx ON orders(customer_id, order_at);
CREATE INDEX IF NOT EXISTS orders_session_idx ON orders(session_id, order_at);

