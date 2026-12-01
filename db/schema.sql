-- PricingLab schema. This file is the single source of truth for the database.
-- pricing/sample_data.py applies it on first run, and the Lab 1 data generators must match it.
-- Money is stored as whole cents. Dates are ISO 8601 text (YYYY-MM-DD).

CREATE TABLE IF NOT EXISTS customers (
    customer_id         TEXT PRIMARY KEY,   -- 'C-' followed by 6 digits, e.g. C-000042
    name                TEXT NOT NULL,
    segment             TEXT NOT NULL CHECK (segment IN ('Enterprise', 'MidMarket', 'SMB')),
    country_code        TEXT NOT NULL,      -- ISO 3166-1 alpha-2, e.g. US
    parent_customer_id  TEXT REFERENCES customers (customer_id)
);

CREATE TABLE IF NOT EXISTS products (
    sku               TEXT PRIMARY KEY,     -- 'P-' followed by 5 digits, e.g. P-00042
    name              TEXT NOT NULL,
    category          TEXT NOT NULL,
    list_price_cents  INTEGER NOT NULL CHECK (list_price_cents >= 0)
);

-- A line earns the discount of the highest tier whose min_quantity it reaches.
CREATE TABLE IF NOT EXISTS discount_tiers (
    tier_id           INTEGER PRIMARY KEY,
    category          TEXT NOT NULL,
    min_quantity      INTEGER NOT NULL CHECK (min_quantity > 0),
    discount_percent  INTEGER NOT NULL CHECK (discount_percent BETWEEN 0 AND 100)
);

CREATE TABLE IF NOT EXISTS orders (
    order_id     TEXT PRIMARY KEY,          -- 'O-' followed by 7 digits, e.g. O-0000042
    customer_id  TEXT NOT NULL REFERENCES customers (customer_id),
    order_date   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_lines (
    line_id      INTEGER PRIMARY KEY,
    order_id     TEXT NOT NULL REFERENCES orders (order_id),
    line_number  INTEGER NOT NULL,          -- 1-based within an order
    sku          TEXT NOT NULL REFERENCES products (sku),
    quantity     INTEGER NOT NULL CHECK (quantity > 0)
);
