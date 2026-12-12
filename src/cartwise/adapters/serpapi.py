"""SerpAPI adapter for live Walmart and Seattle Google Shopping store prices."""

from __future__ import annotations

import re
from typing import Any

import httpx

from cartwise.adapters.base import AdapterProduct, AdapterStatus
from cartwise.adapters.kroger import parse_size_string


SERPAPI_URL = "https://serpapi.com/search.json"


def _parse_price(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return round(val, 2) if val > 0 else None
    m = re.search(r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)", str(raw))
    if not m:
        return None
    val = float(m.group(1).replace(",", ""))
    return round(val, 2) if val > 0 else None


class SerpApiAdapter:
    """Official SerpAPI REST client for Walmart and local Seattle store results."""

    def __init__(self, api_key: str = "") -> None:
        self.api_key = api_key.strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            key="serpapi",
            name="SerpAPI (Walmart + Seattle Stores)",
            stores_supported=["Walmart", "Safeway", "Target", "Best Buy", "QFC", "Costco"],
            configured=self.is_configured,
            mode="live_api" if self.is_configured else "unconfigured",
            description=(
                "Live Walmart pricing & Rollbacks plus Google Shopping Seattle store offers via your SerpAPI key."
            ),
            setup_hint=(
                "Get a free-tier API key at serpapi.com and save it in Stores & APIs (or .env as SERPAPI_API_KEY)."
            ),
        )

    def parse_walmart_results(self, payload: dict[str, Any], limit: int = 10) -> list[AdapterProduct]:
        products: list[AdapterProduct] = []
        for item in (payload.get("organic_results") or [])[:limit]:
            po = item.get("primary_offer") or {}
            offer_price = _parse_price(po.get("offer_price") or item.get("price"))
            was_price = _parse_price(po.get("was_price"))
            if offer_price is None:
                continue
            reg = was_price if (was_price and was_price > offer_price) else offer_price
            sale = offer_price if reg > offer_price else None
            title = str(item.get("title") or "Walmart Item").strip()
            unit_size, unit_name = parse_size_string(title)
            products.append(
                AdapterProduct(
                    external_id=str(item.get("us_item_id") or item.get("product_id") or ""),
                    name=title,
                    brand=str(item.get("brand") or ""),
                    upc="",
                    size_text=f"{unit_size:g} {unit_name}" if unit_size != 1 or unit_name != "ea" else "",
                    unit_size=unit_size,
                    unit_name=unit_name,
                    regular_price=reg,
                    sale_price=sale,
                    promo_label="Walmart Rollback / Deal" if sale else "",
                    image_url=str(item.get("thumbnail") or ""),
                    product_url=str(item.get("product_page_url") or ""),
                    in_stock=not bool(item.get("out_of_stock", False)),
                    store_location_label="Walmart.com (Seattle Delivery)",
                    raw_source="serpapi_walmart",
                )
            )
        return products

    def parse_google_shopping_results(self, payload: dict[str, Any], limit: int = 12) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for item in (payload.get("shopping_results") or [])[:limit]:
            price = _parse_price(item.get("extracted_price") or item.get("price"))
            old_price = _parse_price(item.get("extracted_old_price") or item.get("old_price"))
            if price is None:
                continue
            reg = old_price if (old_price and old_price > price) else price
            sale = price if reg > price else None
            title = str(item.get("title") or "Product").strip()
            unit_size, unit_name = parse_size_string(title)
            results.append(
                {
                    "external_id": str(item.get("product_id") or ""),
                    "name": title,
                    "store_name": str(item.get("source") or "Retailer"),
                    "regular_price": reg,
                    "sale_price": sale,
                    "promo_label": str(item.get("tag") or item.get("badge") or ("On Sale" if sale else "")),
                    "unit_size": unit_size,
                    "unit_name": unit_name,
                    "image_url": str(item.get("thumbnail") or ""),
                    "product_url": str(item.get("product_link") or item.get("link") or ""),
                    "raw_source": "serpapi_shopping",
                }
            )
        return results

    async def search_walmart(self, query: str, limit: int = 10) -> list[AdapterProduct]:
        if not self.is_configured:
            raise RuntimeError("SerpAPI key is not configured.")
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                SERPAPI_URL,
                params={
                    "engine": "walmart",
                    "query": query,
                    "api_key": self.api_key,
                },
            )
            resp.raise_for_status()
            return self.parse_walmart_results(resp.json(), limit=limit)

    async def search_seattle_shopping(self, query: str, limit: int = 12) -> list[dict[str, Any]]:
        if not self.is_configured:
            raise RuntimeError("SerpAPI key is not configured.")
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                SERPAPI_URL,
                params={
                    "engine": "google_shopping",
                    "q": query,
                    "location": "Seattle, Washington, United States",
                    "hl": "en",
                    "gl": "us",
                    "api_key": self.api_key,
                },
            )
            resp.raise_for_status()
            return self.parse_google_shopping_results(resp.json(), limit=limit)
