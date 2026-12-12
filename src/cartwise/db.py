"""SQLite database initialization, schema, and connection helpers."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS stores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT '#2563EB',
    website_url TEXT NOT NULL DEFAULT '',
    zip_code TEXT NOT NULL DEFAULT '98101',
    city TEXT NOT NULL DEFAULT 'Seattle, WA',
    neighborhood TEXT NOT NULL DEFAULT '',
    store_location_label TEXT NOT NULL DEFAULT '',
    fulfillment_mode TEXT NOT NULL DEFAULT 'in_store',
    adapter_type TEXT NOT NULL DEFAULT 'manual',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    brand TEXT NOT NULL DEFAULT '',
    variant_label TEXT NOT NULL DEFAULT '',
    product_group TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Groceries',
    upc TEXT NOT NULL DEFAULT '',
    unit_size REAL NOT NULL DEFAULT 1.0,
    unit_name TEXT NOT NULL DEFAULT 'ea',
    is_variable_weight INTEGER NOT NULL DEFAULT 0,
    image_url TEXT NOT NULL DEFAULT '',
    target_price REAL,
    is_favorite INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS store_listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    external_product_id TEXT NOT NULL DEFAULT '',
    product_url TEXT NOT NULL DEFAULT '',
    variant_note TEXT NOT NULL DEFAULT '',
    listing_unit_size REAL,
    listing_unit_name TEXT NOT NULL DEFAULT '',
    regular_price REAL NOT NULL,
    sale_price REAL,
    promo_label TEXT NOT NULL DEFAULT '',
    promo_type TEXT NOT NULL DEFAULT 'none',
    promo_min_qty INTEGER NOT NULL DEFAULT 1,
    promo_expires_at TEXT,
    in_stock INTEGER NOT NULL DEFAULT 1,
    source TEXT NOT NULL DEFAULT 'manual',
    last_checked_at TEXT NOT NULL,
    UNIQUE(item_id, store_id)
);

CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    regular_price REAL NOT NULL,
    sale_price REAL,
    effective_price REAL NOT NULL,
    promo_label TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual',
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shopping_list_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL UNIQUE REFERENCES items(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL DEFAULT 1,
    checked INTEGER NOT NULL DEFAULT 0,
    added_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_listings_item ON store_listings(item_id);
CREATE INDEX IF NOT EXISTS idx_listings_store ON store_listings(store_id);
CREATE INDEX IF NOT EXISTS idx_history_item_store ON price_history(item_id, store_id, recorded_at DESC);
"""


def get_connection(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path) -> None:
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _migrate_columns(
            conn,
            "stores",
            [
                ("city", "TEXT NOT NULL DEFAULT 'Seattle, WA'"),
                ("neighborhood", "TEXT NOT NULL DEFAULT ''"),
                ("fulfillment_mode", "TEXT NOT NULL DEFAULT 'in_store'"),
            ],
        )
        _migrate_columns(
            conn,
            "items",
            [
                ("variant_label", "TEXT NOT NULL DEFAULT ''"),
                ("product_group", "TEXT NOT NULL DEFAULT ''"),
                ("is_variable_weight", "INTEGER NOT NULL DEFAULT 0"),
            ],
        )
        _migrate_columns(
            conn,
            "store_listings",
            [
                ("variant_note", "TEXT NOT NULL DEFAULT ''"),
                ("listing_unit_size", "REAL"),
                ("listing_unit_name", "TEXT NOT NULL DEFAULT ''"),
            ],
        )


def _migrate_columns(conn: sqlite3.Connection, table: str, migrations: list[tuple[str, str]]) -> None:
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    for col_name, col_def in migrations:
        if col_name not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def};")
