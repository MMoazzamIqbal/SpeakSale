-- SpeakSale database schema (PostgreSQL)
-- Run on an empty database. Tables are in dependency order.
-- Stock tracking (stock_movements, current_stock) is not included yet.


-- Catalog ------------------------------------------------------------

CREATE TABLE categories (
    category_id  SERIAL PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE
);

CREATE TABLE subcategories (
    subcategory_id  SERIAL PRIMARY KEY,
    category_id     INTEGER NOT NULL REFERENCES categories (category_id),
    name            TEXT NOT NULL,
    UNIQUE (category_id, name)
);

CREATE TABLE products (
    product_id           TEXT PRIMARY KEY,
    name                 TEXT NOT NULL,
    subcategory_id       INTEGER NOT NULL REFERENCES subcategories (subcategory_id),
    brand                TEXT,
    base_unit            TEXT NOT NULL DEFAULT 'piece',
    full_price           NUMERIC NOT NULL,
    wholesale_price      NUMERIC NOT NULL,
    attributes           JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active            BOOLEAN NOT NULL DEFAULT TRUE,
    alias                TEXT[],
    current_cost_price   NUMERIC NOT NULL,
    package_qty_in_base  INTEGER NOT NULL,
    package_unit         TEXT
);


-- Recordings ---------------------------------------------------------

CREATE TABLE recordings (
    file_id           SERIAL PRIMARY KEY,
    file_path         TEXT NOT NULL UNIQUE,
    recorded_at       TIMESTAMPTZ NOT NULL,
    status            TEXT DEFAULT 'received',
    duration_seconds  NUMERIC,
    issue             TEXT,
    raw_transcript    TEXT,
    error_log         JSONB NOT NULL DEFAULT '[]'::jsonb,
    processed_at      TIMESTAMPTZ,
    extracted_json    JSONB
);


-- Sales --------------------------------------------------------------

CREATE TABLE sales (
    sale_id         SERIAL PRIMARY KEY,
    sold_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    customer_type   TEXT NOT NULL
                    CHECK (customer_type IN ('walk-in', 'wholesaler', 'regular', 'loyal')),
    customer_label  TEXT,
    file_id         INTEGER REFERENCES recordings (file_id)
);

CREATE TABLE sale_items (
    sale_id             INTEGER NOT NULL REFERENCES sales (sale_id),
    product_id          TEXT NOT NULL REFERENCES products (product_id),
    quantity            NUMERIC NOT NULL CHECK (quantity > 0),
    unit                TEXT NOT NULL,
    unit_price          NUMERIC NOT NULL,
    price_source        TEXT NOT NULL,
    discount_pct        NUMERIC DEFAULT 0,
    cost_price_at_sale  NUMERIC NOT NULL,
    variant             JSONB
);


-- Review queue -------------------------------------------------------

CREATE TABLE pending_customers (
    pending_id        SERIAL PRIMARY KEY,
    status            TEXT NOT NULL DEFAULT 'pending',
    problem           TEXT NOT NULL,
    customer          JSONB NOT NULL,
    resolved_at       TIMESTAMPTZ,
    resolved_sale_id  INTEGER,
    error_log         JSONB NOT NULL DEFAULT '[]'::jsonb,
    file_id           INTEGER REFERENCES recordings (file_id)
);
