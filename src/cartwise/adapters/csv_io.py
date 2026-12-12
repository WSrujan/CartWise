"""CSV import and export utilities for bulk price and catalog tracking."""

from __future__ import annotations

import csv
import io
import sqlite3
from typing import Any

from cartwise.models import ItemCreate, PriceRecordCreate
from cartwise.services.catalog import create_item, create_store, list_items, upsert_store_price
from cartwise.models import StoreCreate


CSV_COLUMNS = [
    "item_name",
    "brand",
    "category",
    "unit_size",
    "unit_name",
    "target_price",
    "store_name",
    "regular_price",
    "sale_price",
    "promo_label",
    "promo_type",
    "product_url",
]


def export_catalog_csv(conn: sqlite3.Connection) -> str:
    """Export all tracked items and their store prices as a clean CSV string."""
    items = list_items(conn, sort_by="name")
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for it in items:
        if not it["listings"]:
            writer.writerow(
                {
                    "item_name": it["name"],
                    "brand": it["brand"],
                    "category": it["category"],
                    "unit_size": it["unit_size"],
                    "unit_name": it["unit_name"],
                    "target_price": it["target_price"] or "",
                    "store_name": "",
                    "regular_price": "",
                    "sale_price": "",
                    "promo_label": "",
                    "promo_type": "none",
                    "product_url": "",
                }
            )
            continue
        for l in it["listings"]:
            writer.writerow(
                {
                    "item_name": it["name"],
                    "brand": it["brand"],
                    "category": it["category"],
                    "unit_size": it["unit_size"],
                    "unit_name": it["unit_name"],
                    "target_price": it["target_price"] or "",
                    "store_name": l["store_name"],
                    "regular_price": f"{l['regular_price']:.2f}",
                    "sale_price": f"{l['sale_price']:.2f}" if l["sale_price"] is not None else "",
                    "promo_label": l["promo_label"],
                    "promo_type": l["promo_type"],
                    "product_url": l["product_url"],
                }
            )
    return buf.getvalue()


def import_catalog_csv(conn: sqlite3.Connection, csv_text: str) -> dict[str, Any]:
    """Import items and store price rows from CSV text."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    stores = {r["name"].lower(): r["id"] for r in conn.execute("SELECT id, name FROM stores").fetchall()}
    items = {r["name"].lower(): r["id"] for r in conn.execute("SELECT id, name FROM items").fetchall()}

    created_items = 0
    updated_prices = 0
    errors: list[str] = []

    for idx, row in enumerate(reader, start=2):
        name = (row.get("item_name") or "").strip()
        if not name:
            continue
        try:
            item_id = items.get(name.lower())
            if not item_id:
                target_raw = (row.get("target_price") or "").strip()
                created = create_item(
                    conn,
                    ItemCreate(
                        name=name,
                        brand=(row.get("brand") or "").strip(),
                        category=(row.get("category") or "Groceries").strip() or "Groceries",
                        unit_size=float(row.get("unit_size") or 1.0),
                        unit_name=(row.get("unit_name") or "ea").strip() or "ea",
                        target_price=float(target_raw) if target_raw else None,
                    ),
                )
                item_id = created["id"]
                items[name.lower()] = item_id
                created_items += 1

            store_name = (row.get("store_name") or "").strip()
            reg_raw = (row.get("regular_price") or "").strip()
            if store_name and reg_raw:
                store_id = stores.get(store_name.lower())
                if not store_id:
                    new_store = create_store(conn, StoreCreate(name=store_name))
                    store_id = new_store["id"]
                    stores[store_name.lower()] = store_id

                sale_raw = (row.get("sale_price") or "").strip()
                promo_type = (row.get("promo_type") or "none").strip() or "none"
                if promo_type not in {
                    "none",
                    "sale",
                    "digital_coupon",
                    "club_card",
                    "bogo",
                    "multi_buy",
                    "rollback",
                    "clearance",
                }:
                    promo_type = "sale" if sale_raw else "none"

                upsert_store_price(
                    conn,
                    item_id,
                    PriceRecordCreate(
                        store_id=store_id,
                        regular_price=float(reg_raw),
                        sale_price=float(sale_raw) if sale_raw else None,
                        promo_label=(row.get("promo_label") or "").strip(),
                        promo_type=promo_type,  # type: ignore[arg-type]
                        product_url=(row.get("product_url") or "").strip(),
                        source="csv_import",
                    ),
                )
                updated_prices += 1
        except Exception as exc:
            errors.append(f"Row {idx} ({name}): {exc}")

    return {
        "created_items": created_items,
        "updated_prices": updated_prices,
        "errors": errors,
    }
