-- Price Optimization schema (prototyped from Sample Use Case for AI.xlsx).
-- Single source of truth for the database, generators, validator, and Use Cases 1-4.
-- All monetary values are stored as whole cents (INTEGER). Dates are ISO 8601 (YYYY-MM-DD).

CREATE TABLE IF NOT EXISTS products (
    material_id       TEXT PRIMARY KEY,     -- 'P-00001' .. 'P-05000'
    name              TEXT NOT NULL,
    uom               TEXT NOT NULL,        -- 'EA', 'CS', 'BX'
    currency          TEXT NOT NULL,        -- 'USD'
    base_cost_cents   INTEGER NOT NULL CHECK (base_cost_cents BETWEEN 5000 AND 10000),
    list_price_cents  INTEGER NOT NULL CHECK (list_price_cents >= base_cost_cents),
    true_ped          REAL NOT NULL,        -- ground-truth elasticity used for synthetic demand
    revenue_class     TEXT CHECK (revenue_class IN ('Very High', 'High', 'Average', 'Medium', 'Low')),
    margin_class      TEXT CHECK (margin_class IN ('Premium', 'Superior', 'Luxury', 'Standard', 'Value'))
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id        TEXT PRIMARY KEY,    -- 'C-000001' .. 'C-050000'
    name               TEXT NOT NULL,
    discount_percent   REAL NOT NULL CHECK (discount_percent BETWEEN 5.0 AND 8.0),
    sensitivity_class  TEXT NOT NULL CHECK (sensitivity_class IN (
        'Loyal Customer',
        'Friendly Customer',
        'Stable Customer',
        'Watchful Customer',
        'Fast Reactive Customer'
    ))
);

CREATE TABLE IF NOT EXISTS competitor_prices (
    material_id             TEXT PRIMARY KEY REFERENCES products (material_id),
    competitor_name         TEXT NOT NULL,
    last_net_price_cents    INTEGER NOT NULL CHECK (last_net_price_cents >= 0),
    competitor_price_cents  INTEGER NOT NULL CHECK (competitor_price_cents >= 0)
);

CREATE TABLE IF NOT EXISTS margin_constraints (
    margin_class    TEXT PRIMARY KEY,
    min_margin_pct  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS revenue_constraints (
    revenue_class   TEXT PRIMARY KEY,
    min_growth_pct  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS competitor_constraints (
    margin_class   TEXT NOT NULL,
    revenue_class  TEXT NOT NULL,
    delta_pct      REAL NOT NULL,
    PRIMARY KEY (margin_class, revenue_class)
);

CREATE TABLE IF NOT EXISTS constraint_priorities (
    constraint_name  TEXT PRIMARY KEY,
    priority         INTEGER NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS orders (
    order_id     TEXT PRIMARY KEY,          -- 'O-0000001' .. 'O-1000000'
    order_date   TEXT NOT NULL,             -- ISO YYYY-MM-DD (Year 1: 2025, Year 2: 2026)
    customer_id  TEXT NOT NULL REFERENCES customers (customer_id)
);

CREATE TABLE IF NOT EXISTS order_lines (
    line_id                INTEGER PRIMARY KEY,
    order_id               TEXT NOT NULL REFERENCES orders (order_id),
    line_number            INTEGER NOT NULL,
    material_id            TEXT NOT NULL REFERENCES products (material_id),
    qty                    INTEGER NOT NULL CHECK (qty > 0),
    uom                    TEXT NOT NULL,
    currency               TEXT NOT NULL,
    unit_cost_cents        INTEGER NOT NULL CHECK (unit_cost_cents >= 0),
    list_price_cents       INTEGER NOT NULL CHECK (list_price_cents >= 0),
    discount_amount_cents  INTEGER NOT NULL CHECK (discount_amount_cents >= 0),
    net_sale_amount_cents  INTEGER NOT NULL CHECK (net_sale_amount_cents >= 0),
    cogs_cents             INTEGER NOT NULL CHECK (cogs_cents >= 0),
    cts_cents              INTEGER NOT NULL CHECK (cts_cents >= 0),
    is_contracted          INTEGER NOT NULL DEFAULT 0 CHECK (is_contracted IN (0, 1))
);

CREATE TABLE IF NOT EXISTS customer_contracts (
    contract_id           INTEGER PRIMARY KEY,
    customer_id           TEXT NOT NULL REFERENCES customers (customer_id),
    material_id           TEXT NOT NULL REFERENCES products (material_id),
    contract_price_cents  INTEGER NOT NULL CHECK (contract_price_cents >= 0),
    start_date            TEXT NOT NULL,
    end_date              TEXT NOT NULL,
    CHECK (start_date <= end_date)
);

CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders (customer_id);
CREATE INDEX IF NOT EXISTS idx_order_lines_order_id ON order_lines (order_id);
CREATE INDEX IF NOT EXISTS idx_contracts_lookup
    ON customer_contracts (customer_id, material_id, start_date, end_date);
