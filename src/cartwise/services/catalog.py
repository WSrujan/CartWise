"""Catalog CRUD, price updates, history queries, and alert checks."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from cartwise.models import (
    ItemCreate,
    ItemUpdate,
    PriceRecordCreate,
    StoreCreate,
    StoreUpdate,
)
from cartwise.seattle import is_seattle_zip, neighborhood_for_zip
from cartwise.services.deals import effective_price_of, enrich_items_with_deals


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "store"


def list_stores(conn: sqlite3.Connection, active_only: bool = False) -> list[dict[str, Any]]:
    query = "SELECT * FROM stores"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY is_active DESC, id ASC"
    rows = conn.execute(query).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["is_active"] = bool(d["is_active"])
        d["in_seattle_city"] = is_seattle_zip(d.get("zip_code", ""))
        result.append(d)
    return result


def create_store(conn: sqlite3.Connection, payload: StoreCreate) -> dict[str, Any]:
    slug = _slugify(payload.slug or payload.name)
    existing = conn.execute("SELECT id FROM stores WHERE slug = ?", (slug,)).fetchone()
    if existing:
        suffix = 2
        while conn.execute("SELECT id FROM stores WHERE slug = ?", (f"{slug}-{suffix}",)).fetchone():
            suffix += 1
        slug = f"{slug}-{suffix}"

    zip_code = payload.zip_code.strip() or "98101"
    neighborhood = payload.neighborhood.strip() or neighborhood_for_zip(zip_code)
    now = _now_iso()
    cur = conn.execute(
        """
        INSERT INTO stores (
            slug, name, color, website_url, zip_code, city, neighborhood,
            store_location_label, fulfillment_mode, adapter_type, is_active, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (
            slug,
            payload.name.strip(),
            payload.color,
            payload.website_url.strip(),
            zip_code,
            payload.city.strip() or "Seattle, WA",
            neighborhood,
            payload.store_location_label.strip() or payload.name.strip(),
            payload.fulfillment_mode,
            payload.adapter_type,
            now,
        ),
    )
    row = conn.execute("SELECT * FROM stores WHERE id = ?", (cur.lastrowid,)).fetchone()
    d = dict(row)
    d["is_active"] = bool(d["is_active"])
    d["in_seattle_city"] = is_seattle_zip(d.get("zip_code", ""))
    return d


def update_store(conn: sqlite3.Connection, store_id: int, payload: StoreUpdate) -> dict[str, Any] | None:
    existing = conn.execute("SELECT * FROM stores WHERE id = ?", (store_id,)).fetchone()
    if not existing:
        return None
    fields = payload.model_dump(exclude_unset=True)
    if "is_active" in fields and fields["is_active"] is not None:
        fields["is_active"] = 1 if fields["is_active"] else 0
    if "zip_code" in fields and fields["zip_code"] and "neighborhood" not in fields:
        fields["neighborhood"] = neighborhood_for_zip(fields["zip_code"])
    if fields:
        assignments = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(f"UPDATE stores SET {assignments} WHERE id = ?", (*fields.values(), store_id))
    row = conn.execute("SELECT * FROM stores WHERE id = ?", (store_id,)).fetchone()
    d = dict(row)
    d["is_active"] = bool(d["is_active"])
    d["in_seattle_city"] = is_seattle_zip(d.get("zip_code", ""))
    return d


def list_items(
    conn: sqlite3.Connection,
    *,
    search: str = "",
    category: str = "",
    store_slug: str = "",
    deals_only: bool = False,
    favorites_only: bool = False,
    alerts_only: bool = False,
    in_store_only: bool = False,
    sort_by: str = "deal_score",
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(i.name LIKE ? OR i.brand LIKE ? OR i.variant_label LIKE ? OR i.product_group LIKE ? OR i.category LIKE ? OR i.upc LIKE ?)")
        params.extend([like, like, like, like, like, like])
    if category.strip() and category.lower() != "all":
        clauses.append("LOWER(i.category) = LOWER(?)")
        params.append(category.strip())
    if favorites_only:
        clauses.append("i.is_favorite = 1")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT i.* FROM items i {where_sql} ORDER BY i.updated_at DESC, i.id DESC",
        params,
    ).fetchall()

    enriched = enrich_items_with_deals(conn, rows, in_store_only=in_store_only)

    if store_slug.strip() and store_slug.lower() != "all":
        target = store_slug.strip().lower()
        enriched = [
            it for it in enriched
            if any(l["store_slug"] == target for l in it["listings"])
        ]

    if deals_only:
        enriched = [
            it for it in enriched
            if (it["best_listing"] and it["best_listing"]["discount_pct"] > 0)
            or it["spread_savings"] >= 0.50
            or it["below_target"]
        ]

    if alerts_only:
        enriched = [it for it in enriched if it["below_target"] or it["is_all_time_low"]]

    if sort_by == "deal_score":
        enriched.sort(key=lambda x: (-x["deal_score"], -x["spread_savings"], x["name"]))
    elif sort_by == "lowest_price":
        enriched.sort(
            key=lambda x: (
                x["best_listing"]["effective_price"] if x["best_listing"] else 999999.0,
                x["name"],
            )
        )
    elif sort_by == "biggest_savings":
        enriched.sort(key=lambda x: (-x["spread_savings"], -x["deal_score"], x["name"]))
    elif sort_by == "name":
        enriched.sort(key=lambda x: x["name"].lower())

    return enriched


def get_item_detail(conn: sqlite3.Connection, item_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        return None
    enriched = enrich_items_with_deals(conn, [row])[0]
    history = conn.execute(
        """
        SELECT ph.*, s.name AS store_name, s.slug AS store_slug, s.color AS store_color
        FROM price_history ph
        JOIN stores s ON s.id = ph.store_id
        WHERE ph.item_id = ?
        ORDER BY ph.recorded_at ASC
        """,
        (item_id,),
    ).fetchall()
    enriched["price_history"] = [dict(h) for h in history]
    variants: list[dict[str, Any]] = []
    if row["product_group"]:
        sibs = conn.execute(
            "SELECT * FROM items WHERE product_group = ? AND id != ? ORDER BY unit_size ASC, name ASC",
            (row["product_group"], item_id),
        ).fetchall()
        variants = enrich_items_with_deals(conn, sibs)
    enriched["sibling_variants"] = variants
    return enriched


def create_item(conn: sqlite3.Connection, payload: ItemCreate) -> dict[str, Any]:
    now = _now_iso()
    cur = conn.execute(
        """
        INSERT INTO items (
            name, brand, variant_label, product_group, category, upc,
            unit_size, unit_name, is_variable_weight, image_url, target_price,
            is_favorite, notes, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload.name.strip(),
            payload.brand.strip(),
            payload.variant_label.strip(),
            payload.product_group.strip(),
            payload.category.strip() or "Groceries",
            payload.upc.strip(),
            float(payload.unit_size),
            payload.unit_name.strip() or "ea",
            1 if payload.is_variable_weight else 0,
            payload.image_url.strip(),
            payload.target_price,
            1 if payload.is_favorite else 0,
            payload.notes.strip(),
            now,
            now,
        ),
    )
    return get_item_detail(conn, cur.lastrowid)


def update_item(conn: sqlite3.Connection, item_id: int, payload: ItemUpdate) -> dict[str, Any] | None:
    existing = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not existing:
        return None
    fields = payload.model_dump(exclude_unset=True)
    if "is_favorite" in fields and fields["is_favorite"] is not None:
        fields["is_favorite"] = 1 if fields["is_favorite"] else 0
    if "is_variable_weight" in fields and fields["is_variable_weight"] is not None:
        fields["is_variable_weight"] = 1 if fields["is_variable_weight"] else 0
    if fields:
        fields["updated_at"] = _now_iso()
        assignments = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(f"UPDATE items SET {assignments} WHERE id = ?", (*fields.values(), item_id))
    return get_item_detail(conn, item_id)


def delete_item(conn: sqlite3.Connection, item_id: int) -> bool:
    cur = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    return cur.rowcount > 0


def upsert_store_price(conn: sqlite3.Connection, item_id: int, payload: PriceRecordCreate) -> dict[str, Any] | None:
    item = conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
    store = conn.execute("SELECT id FROM stores WHERE id = ?", (payload.store_id,)).fetchone()
    if not item or not store:
        return None

    now = _now_iso()
    reg = round(float(payload.regular_price), 2)
    sale = round(float(payload.sale_price), 2) if payload.sale_price is not None else None
    if sale is not None and sale >= reg:
        sale = None
    eff = effective_price_of(reg, sale)

    conn.execute(
        """
        INSERT INTO store_listings (
            item_id, store_id, external_product_id, product_url, variant_note,
            listing_unit_size, listing_unit_name, regular_price, sale_price,
            promo_label, promo_type, promo_min_qty, promo_expires_at, in_stock, source, last_checked_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(item_id, store_id) DO UPDATE SET
            external_product_id = CASE WHEN excluded.external_product_id != '' THEN excluded.external_product_id ELSE store_listings.external_product_id END,
            product_url = CASE WHEN excluded.product_url != '' THEN excluded.product_url ELSE store_listings.product_url END,
            variant_note = CASE WHEN excluded.variant_note != '' THEN excluded.variant_note ELSE store_listings.variant_note END,
            listing_unit_size = COALESCE(excluded.listing_unit_size, store_listings.listing_unit_size),
            listing_unit_name = CASE WHEN excluded.listing_unit_name != '' THEN excluded.listing_unit_name ELSE store_listings.listing_unit_name END,
            regular_price = excluded.regular_price,
            sale_price = excluded.sale_price,
            promo_label = excluded.promo_label,
            promo_type = excluded.promo_type,
            promo_min_qty = excluded.promo_min_qty,
            promo_expires_at = excluded.promo_expires_at,
            in_stock = excluded.in_stock,
            source = excluded.source,
            last_checked_at = excluded.last_checked_at
        """,
        (
            item_id,
            payload.store_id,
            payload.external_product_id.strip(),
            payload.product_url.strip(),
            payload.variant_note.strip(),
            payload.listing_unit_size,
            payload.listing_unit_name.strip(),
            reg,
            sale,
            payload.promo_label.strip(),
            payload.promo_type,
            payload.promo_min_qty,
            payload.promo_expires_at,
            1 if payload.in_stock else 0,
            payload.source,
            now,
        ),
    )

    conn.execute(
        """
        INSERT INTO price_history (
            item_id, store_id, regular_price, sale_price, effective_price,
            promo_label, source, recorded_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            item_id,
            payload.store_id,
            reg,
            sale,
            eff,
            payload.promo_label.strip(),
            payload.source,
            now,
        ),
    )

    conn.execute("UPDATE items SET updated_at = ? WHERE id = ?", (now, item_id))
    return get_item_detail(conn, item_id)


def get_dashboard_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    all_items = list_items(conn, sort_by="deal_score")
    stores = list_stores(conn, active_only=True)

    active_deals_count = sum(
        1 for it in all_items
        if any(l["discount_pct"] > 0 for l in it["listings"])
    )
    alerts_triggered = [it for it in all_items if it["below_target"]]
    all_time_lows = [it for it in all_items if it["is_all_time_low"] and it["deal_score"] >= 15]
    top_deals = [it for it in all_items if it["deal_score"] >= 10][:8]
    if not top_deals:
        top_deals = [it for it in all_items if it["listings"]][:8]

    live_items_count = sum(1 for it in all_items if it.get("has_live_price"))
    sample_only_items_count = len(all_items) - live_items_count

    # Store win tally: which store has the best price most often
    store_wins: dict[str, dict[str, Any]] = {
        s["slug"]: {"name": s["name"], "slug": s["slug"], "color": s["color"], "wins": 0}
        for s in stores
    }
    total_spread_potential = 0.0
    for it in all_items:
        best = it["best_listing"]
        if best and best["store_slug"] in store_wins:
            store_wins[best["store_slug"]]["wins"] += 1
        total_spread_potential += it["spread_savings"]

    categories = sorted({it["category"] for it in all_items})

    return {
        "total_items": len(all_items),
        "live_items_count": live_items_count,
        "sample_only_items_count": sample_only_items_count,
        "active_stores": len(stores),
        "active_deals_count": active_deals_count,
        "alerts_triggered_count": len(alerts_triggered),
        "all_time_lows_count": len(all_time_lows),
        "total_spread_potential": round(total_spread_potential, 2),
        "store_wins": sorted(store_wins.values(), key=lambda x: -x["wins"]),
        "categories": categories,
        "top_deals": top_deals,
        "alerts": alerts_triggered,
    }
