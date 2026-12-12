"""Unit-price normalization, deal scoring, alerts, and basket optimization."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any


_WEIGHT_TO_OZ = {
    "oz": 1.0,
    "ounce": 1.0,
    "ounces": 1.0,
    "lb": 16.0,
    "lbs": 16.0,
    "pound": 16.0,
    "pounds": 16.0,
    "g": 0.03527396,
    "gram": 0.03527396,
    "grams": 0.03527396,
    "kg": 35.27396,
}

_VOLUME_TO_FL_OZ = {
    "fl oz": 1.0,
    "floz": 1.0,
    "ml": 0.03381402,
    "l": 33.81402,
    "liter": 33.81402,
    "liters": 33.81402,
    "gal": 128.0,
    "gallon": 128.0,
    "qt": 32.0,
    "pt": 16.0,
}

_COUNT_UNITS = {"ct", "ea", "each", "pack", "pk", "roll", "rolls", "pod", "pods", "count"}


@dataclass(frozen=True)
class NormalizedUnit:
    quantity: float
    unit_label: str


def normalize_unit(unit_size: float, unit_name: str) -> NormalizedUnit:
    """Convert diverse package units into comparable oz / fl oz / ea quantities."""
    size = max(float(unit_size or 1.0), 0.0001)
    key = (unit_name or "ea").strip().lower()
    if key in _WEIGHT_TO_OZ:
        return NormalizedUnit(quantity=size * _WEIGHT_TO_OZ[key], unit_label="oz")
    if key in _VOLUME_TO_FL_OZ:
        return NormalizedUnit(quantity=size * _VOLUME_TO_FL_OZ[key], unit_label="fl oz")
    if key in _COUNT_UNITS:
        return NormalizedUnit(quantity=size, unit_label="ea")
    return NormalizedUnit(quantity=size, unit_label=key)


def compute_unit_price(effective_price: float, unit_size: float, unit_name: str) -> tuple[float, str]:
    norm = normalize_unit(unit_size, unit_name)
    unit_price = round(effective_price / norm.quantity, 4)
    return unit_price, norm.unit_label


def effective_price_of(regular_price: float, sale_price: float | None) -> float:
    if sale_price is not None and sale_price < regular_price:
        return round(float(sale_price), 2)
    return round(float(regular_price), 2)


def effective_price_for_qty(listing: dict[str, Any], qty: int) -> tuple[float, bool]:
    """Return (unit_price_paid, promo_applied) honoring multi-buy minimum quantity."""
    reg = float(listing["regular_price"])
    sale = listing.get("sale_price")
    min_qty = int(listing.get("promo_min_qty") or 1)
    if sale is not None and float(sale) < reg and qty >= min_qty:
        return round(float(sale), 2), True
    return round(reg, 2), False


def enrich_items_with_deals(
    conn: sqlite3.Connection,
    item_rows: list[sqlite3.Row],
    *,
    in_store_only: bool = False,
) -> list[dict[str, Any]]:
    """Attach store listings, unit prices, historical stats, alerts, and deal scores."""
    if not item_rows:
        return []

    item_ids = [r["id"] for r in item_rows]
    placeholders = ",".join("?" for _ in item_ids)
    fulfillment_clause = "AND s.fulfillment_mode != 'delivery'" if in_store_only else ""

    listing_rows = conn.execute(
        f"""
        SELECT sl.*, s.name AS store_name, s.slug AS store_slug, s.color AS store_color,
               s.store_location_label, s.city AS store_city, s.neighborhood AS store_neighborhood,
               s.fulfillment_mode, s.is_active AS store_active
        FROM store_listings sl
        JOIN stores s ON s.id = sl.store_id
        WHERE sl.item_id IN ({placeholders}) AND s.is_active = 1 {fulfillment_clause}
        ORDER BY COALESCE(CASE WHEN sl.sale_price IS NOT NULL AND sl.sale_price < sl.regular_price THEN sl.sale_price ELSE sl.regular_price END, sl.regular_price) ASC
        """,
        item_ids,
    ).fetchall()

    history_rows = conn.execute(
        f"""
        SELECT item_id,
               MIN(effective_price) AS min_price,
               MAX(effective_price) AS max_price,
               AVG(effective_price) AS avg_price,
               COUNT(*) AS sample_count
        FROM price_history
        WHERE item_id IN ({placeholders})
        GROUP BY item_id
        """,
        item_ids,
    ).fetchall()

    shopping_rows = conn.execute(
        f"SELECT item_id, quantity, checked FROM shopping_list_items WHERE item_id IN ({placeholders})",
        item_ids,
    ).fetchall()

    listings_by_item: dict[int, list[dict[str, Any]]] = {i: [] for i in item_ids}
    history_by_item = {r["item_id"]: dict(r) for r in history_rows}
    shopping_by_item = {r["item_id"]: dict(r) for r in shopping_rows}
    item_map = {r["id"]: dict(r) for r in item_rows}

    for lr in listing_rows:
        item = item_map[lr["item_id"]]
        reg = round(float(lr["regular_price"]), 2)
        sale = round(float(lr["sale_price"]), 2) if lr["sale_price"] is not None else None
        eff = effective_price_of(reg, sale)
        discount_pct = round(((reg - eff) / reg) * 100, 1) if reg > 0 and eff < reg else 0.0
        pkg_size = float(lr["listing_unit_size"]) if lr["listing_unit_size"] else float(item["unit_size"])
        pkg_unit = lr["listing_unit_name"] if lr["listing_unit_name"] else item["unit_name"]
        unit_price, norm_unit = compute_unit_price(eff, pkg_size, pkg_unit)
        source_val = lr["source"] or "manual"
        listings_by_item[lr["item_id"]].append(
            {
                "id": lr["id"],
                "store_id": lr["store_id"],
                "store_name": lr["store_name"],
                "store_slug": lr["store_slug"],
                "store_color": lr["store_color"],
                "store_location_label": lr["store_location_label"],
                "store_city": lr["store_city"],
                "store_neighborhood": lr["store_neighborhood"],
                "fulfillment_mode": lr["fulfillment_mode"],
                "variant_note": lr["variant_note"] or "",
                "listing_unit_size": lr["listing_unit_size"],
                "listing_unit_name": lr["listing_unit_name"] or "",
                "effective_package_display": f"{pkg_size:g} {pkg_unit}",
                "regular_price": reg,
                "sale_price": sale,
                "effective_price": eff,
                "discount_pct": discount_pct,
                "savings_vs_regular": round(reg - eff, 2),
                "unit_price": unit_price,
                "normalized_unit": norm_unit,
                "unit_price_display": f"${unit_price:.2f}/{norm_unit}",
                "promo_label": lr["promo_label"],
                "promo_type": lr["promo_type"],
                "promo_min_qty": lr["promo_min_qty"],
                "promo_expires_at": lr["promo_expires_at"],
                "product_url": lr["product_url"],
                "external_product_id": lr["external_product_id"],
                "in_stock": bool(lr["in_stock"]),
                "source": source_val,
                "is_sample_price": source_val == "seed",
                "last_checked_at": lr["last_checked_at"],
            }
        )

    enriched: list[dict[str, Any]] = []
    for row in item_rows:
        item = dict(row)
        item["is_favorite"] = bool(item["is_favorite"])
        item["is_variable_weight"] = bool(item.get("is_variable_weight", 0))
        listings = listings_by_item.get(item["id"], [])
        listings.sort(key=lambda x: (not x["in_stock"], x["effective_price"], x["unit_price"], -x["discount_pct"]))

        hist = history_by_item.get(item["id"])
        best = listings[0] if listings else None
        best_unit = min(listings, key=lambda x: (not x["in_stock"], x["unit_price"], x["effective_price"]), default=None)
        highest_eff = max((l["effective_price"] for l in listings), default=None)
        highest_reg = max((l["regular_price"] for l in listings), default=None)

        spread_savings = round(highest_eff - best["effective_price"], 2) if (best and highest_eff is not None) else 0.0
        spread_pct = (
            round((spread_savings / highest_eff) * 100, 1)
            if (best and highest_eff and highest_eff > 0)
            else 0.0
        )

        hist_low = round(float(hist["min_price"]), 2) if hist else (best["effective_price"] if best else None)
        hist_avg = round(float(hist["avg_price"]), 2) if hist else (best["effective_price"] if best else None)
        hist_high = round(float(hist["max_price"]), 2) if hist else highest_reg

        if best and hist_low is not None:
            hist_low = min(hist_low, best["effective_price"])

        is_all_time_low = bool(best and hist_low is not None and best["effective_price"] <= hist_low + 0.01)
        below_target = bool(
            best and item["target_price"] is not None and best["effective_price"] <= float(item["target_price"]) + 0.001
        )
        below_avg_pct = (
            round(((hist_avg - best["effective_price"]) / hist_avg) * 100, 1)
            if (best and hist_avg and hist_avg > 0 and best["effective_price"] < hist_avg)
            else 0.0
        )

        # Compute deal score (0 - 100) for ranking "Better Deals"
        score = 0.0
        if best:
            score += min(best["discount_pct"] * 1.15, 45.0)
            score += min(spread_pct * 0.9, 25.0)
            score += min(below_avg_pct * 0.8, 15.0)
            if is_all_time_low and (best["discount_pct"] > 0 or spread_savings > 0):
                score += 10.0
            if below_target:
                score += 12.0
        deal_score = round(min(score, 100.0), 1)

        badges: list[str] = []
        if below_target:
            badges.append("Target Hit")
        if is_all_time_low and best and (best["discount_pct"] >= 5 or spread_savings >= 0.5):
            badges.append("All-Time Low")
        if best and best["discount_pct"] >= 10:
            badges.append(f"{int(round(best['discount_pct']))}% Off")
        if spread_savings >= 0.50:
            badges.append(f"Save ${spread_savings:.2f} vs highest")

        for l in listings:
            l["is_best_price"] = bool(best and l["store_id"] == best["store_id"])
            l["is_best_unit_value"] = bool(best_unit and l["store_id"] == best_unit["store_id"])

        has_live_price = any(not l["is_sample_price"] for l in listings)
        shop = shopping_by_item.get(item["id"])
        enriched.append(
            {
                **item,
                "listings": listings,
                "best_listing": best,
                "best_unit_listing": best_unit,
                "has_live_price": has_live_price,
                "highest_effective_price": highest_eff,
                "spread_savings": spread_savings,
                "spread_pct": spread_pct,
                "history_stats": {
                    "min_price": hist_low,
                    "avg_price": hist_avg,
                    "max_price": hist_high,
                    "sample_count": hist["sample_count"] if hist else len(listings),
                },
                "is_all_time_low": is_all_time_low,
                "below_target": below_target,
                "below_avg_pct": below_avg_pct,
                "deal_score": deal_score,
                "deal_badges": badges,
                "shopping_list": {
                    "in_list": shop is not None,
                    "quantity": shop["quantity"] if shop else 0,
                    "checked": bool(shop["checked"]) if shop else False,
                },
            }
        )

    return enriched


def optimize_shopping_list(conn: sqlite3.Connection, *, in_store_only: bool = False) -> dict[str, Any]:
    """Compare single-store shopping vs optimal multi-store split for the user's basket."""
    fulfillment_clause = "AND fulfillment_mode != 'delivery'" if in_store_only else ""
    stores = [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM stores WHERE is_active = 1 {fulfillment_clause} ORDER BY id ASC"
        ).fetchall()
    ]
    list_rows = conn.execute(
        """
        SELECT sli.item_id, sli.quantity, sli.checked, i.*
        FROM shopping_list_items sli
        JOIN items i ON i.id = sli.item_id
        ORDER BY sli.checked ASC, sli.added_at DESC
        """
    ).fetchall()

    if not list_rows:
        return {
            "item_count": 0,
            "unchecked_count": 0,
            "in_store_only": in_store_only,
            "items": [],
            "multi_store_plan": {"total": 0.0, "stores": [], "regular_baseline_total": 0.0, "savings_vs_regular": 0.0},
            "single_store_options": [],
            "best_single_store": None,
            "split_savings_vs_best_single": 0.0,
            "recommendation": "Add items to your shopping list to calculate single-store vs multi-store savings.",
        }

    enriched = enrich_items_with_deals(conn, list_rows, in_store_only=in_store_only)
    enriched_by_id = {e["id"]: e for e in enriched}

    active_items = []
    for row in list_rows:
        item_data = enriched_by_id[row["item_id"]]
        qty = int(row["quantity"])
        item_data["list_quantity"] = qty
        item_data["list_checked"] = bool(row["checked"])
        active_items.append(item_data)

    # Calculate for unchecked items if any are unchecked, otherwise all items
    calc_items = [it for it in active_items if not it["list_checked"]] or active_items

    split_buckets: dict[int, dict[str, Any]] = {}
    multi_total = 0.0
    regular_baseline_total = 0.0
    unmatched_items: list[str] = []

    for item in calc_items:
        qty = item["list_quantity"]
        listings = [l for l in item["listings"] if l["in_stock"]] or item["listings"]
        if not listings:
            unmatched_items.append(item["name"])
            continue

        # Pick best listing honoring promo_min_qty!
        priced_candidates = [
            (effective_price_for_qty(l, qty), l)
            for l in listings
        ]
        priced_candidates.sort(key=lambda pair: (pair[0][0], pair[1]["unit_price"]))
        (unit_paid, promo_applied), chosen = priced_candidates[0]

        max_reg = max((l["regular_price"] for l in listings), default=0.0)
        regular_baseline_total += max_reg * qty

        line_total = round(unit_paid * qty, 2)
        multi_total += line_total
        sid = chosen["store_id"]
        if sid not in split_buckets:
            split_buckets[sid] = {
                "store_id": sid,
                "store_name": chosen["store_name"],
                "store_slug": chosen["store_slug"],
                "store_color": chosen["store_color"],
                "store_location_label": chosen["store_location_label"],
                "subtotal": 0.0,
                "items": [],
            }
        promo_note = chosen["promo_label"] if promo_applied else (
            f"Need {chosen['promo_min_qty']}+ for deal (reg price used)" if chosen["promo_min_qty"] > 1 and chosen["sale_price"] else ""
        )
        split_buckets[sid]["subtotal"] = round(split_buckets[sid]["subtotal"] + line_total, 2)
        split_buckets[sid]["items"].append(
            {
                "item_id": item["id"],
                "name": item["name"],
                "quantity": qty,
                "unit_price_paid": unit_paid,
                "line_total": line_total,
                "promo_label": promo_note,
            }
        )

    multi_total = round(multi_total, 2)
    regular_baseline_total = round(regular_baseline_total, 2)

    single_store_options = []
    for st in stores:
        sid = st["id"]
        total = 0.0
        covered = 0
        missing = []
        for item in calc_items:
            qty = item["list_quantity"]
            match = next((l for l in item["listings"] if l["store_id"] == sid), None)
            if match:
                unit_paid, _ = effective_price_for_qty(match, qty)
                total += unit_paid * qty
                covered += 1
            else:
                missing.append(item["name"])
        single_store_options.append(
            {
                "store_id": sid,
                "store_name": st["name"],
                "store_slug": st["store_slug"] if "store_slug" in st else st["slug"],
                "store_color": st["color"],
                "total": round(total, 2),
                "covered_count": covered,
                "total_items": len(calc_items),
                "complete_coverage": covered == len(calc_items),
                "missing_items": missing,
            }
        )

    single_store_options.sort(key=lambda x: (not x["complete_coverage"], x["total"]))
    best_single = single_store_options[0] if single_store_options else None

    split_savings_vs_best_single = (
        round(best_single["total"] - multi_total, 2)
        if (best_single and best_single["complete_coverage"])
        else 0.0
    )

    if best_single and best_single["complete_coverage"]:
        if split_savings_vs_best_single >= 2.00:
            recommendation = (
                f"Split trip across {len(split_buckets)} stores for ${multi_total:.2f} — "
                f"saves ${split_savings_vs_best_single:.2f} vs shopping only at {best_single['store_name']} (${best_single['total']:.2f})."
            )
        else:
            recommendation = (
                f"One-stop trip at {best_single['store_name']} (${best_single['total']:.2f}) is within "
                f"${max(split_savings_vs_best_single, 0.0):.2f} of splitting across stores."
            )
    else:
        recommendation = f"Optimal multi-store basket total is ${multi_total:.2f} across {len(split_buckets)} store(s)."

    return {
        "item_count": len(active_items),
        "unchecked_count": sum(1 for it in active_items if not it["list_checked"]),
        "in_store_only": in_store_only,
        "unmatched_items": unmatched_items,
        "items": active_items,
        "multi_store_plan": {
            "total": multi_total,
            "stores": list(split_buckets.values()),
            "regular_baseline_total": regular_baseline_total,
            "savings_vs_regular": round(max(regular_baseline_total - multi_total, 0.0), 2),
        },
        "single_store_options": single_store_options,
        "best_single_store": best_single,
        "split_savings_vs_best_single": split_savings_vs_best_single,
        "recommendation": recommendation,
    }
