"""Kroger Public API adapter (powers QFC, Fred Meyer, Kroger, Ralphs, King Soopers)."""

from __future__ import annotations

import base64
import re
import time
from typing import Any

import httpx

from cartwise.adapters.base import AdapterProduct, AdapterStatus


KROGER_AUTH_URL = "https://api.kroger.com/v1/connect/oauth2/token"
KROGER_API_BASE = "https://api.kroger.com/v1"


def parse_size_string(size_str: str) -> tuple[float, str]:
    """Parse strings like '16 oz', '52 fl oz', '12 ct', '1.5 lb' into (float, unit)."""
    if not size_str:
        return 1.0, "ea"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(fl\s*oz|oz|lb|lbs|g|kg|ml|l|gal|qt|pt|ct|ea|pk|pack)\b", size_str, re.I)
    if not m:
        return 1.0, "ea"
    qty = float(m.group(1))
    unit = re.sub(r"\s+", " ", m.group(2).strip().lower())
    return qty, unit


class KrogerAdapter:
    """Official Kroger Developer API client for QFC & sibling banners."""

    def __init__(self, client_id: str = "", client_secret: str = "", chain: str = "QFC") -> None:
        self.client_id = client_id.strip()
        self.client_secret = client_secret.strip()
        self.chain = chain.strip() or "QFC"
        self._access_token: str = ""
        self._token_expires_at: float = 0.0

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            key="kroger_api",
            name="Kroger / QFC Official API",
            stores_supported=["QFC", "Fred Meyer", "Kroger", "Ralphs", "King Soopers"],
            configured=self.is_configured,
            mode="live_api" if self.is_configured else "unconfigured",
            description=(
                "Live store inventory, regular prices, and promo prices via the official Kroger Public API."
            ),
            setup_hint=(
                "Get free API keys at developer.kroger.com and save them in Settings (or .env as KROGER_CLIENT_ID / KROGER_CLIENT_SECRET)."
            ),
        )

    async def _get_token(self, client: httpx.AsyncClient) -> str:
        if self._access_token and time.time() < self._token_expires_at - 30:
            return self._access_token

        if not self.is_configured:
            raise RuntimeError("Kroger API credentials are not configured.")

        creds = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode("utf-8")).decode("ascii")
        resp = await client.post(
            KROGER_AUTH_URL,
            headers={
                "Authorization": f"Basic {creds}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={"grant_type": "client_credentials", "scope": "product.compact"},
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token = data["access_token"]
        self._token_expires_at = time.time() + int(data.get("expires_in", 1800))
        return self._access_token

    async def find_locations(self, zip_code: str, chain: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        async with httpx.AsyncClient() as client:
            token = await self._get_token(client)
            params: dict[str, Any] = {
                "filter.zipCode.near": zip_code,
                "filter.limit": limit,
            }
            if chain or self.chain:
                params["filter.chain"] = chain or self.chain
            resp = await client.get(
                f"{KROGER_API_BASE}/locations",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                params=params,
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json().get("data", [])
            return [
                {
                    "location_id": loc.get("locationId", ""),
                    "name": loc.get("name", ""),
                    "chain": loc.get("chain", ""),
                    "address": loc.get("address", {}),
                }
                for loc in data
            ]

    async def search_products(
        self,
        query: str,
        *,
        location_id: str = "",
        zip_code: str = "98101",
        chain: str | None = None,
        limit: int = 10,
    ) -> tuple[list[AdapterProduct], str]:
        async with httpx.AsyncClient() as client:
            token = await self._get_token(client)
            resolved_loc_label = ""
            if not location_id:
                locs = await self.find_locations(zip_code=zip_code, chain=chain or self.chain, limit=1)
                if locs:
                    location_id = locs[0]["location_id"]
                    resolved_loc_label = locs[0]["name"]

            params: dict[str, Any] = {
                "filter.term": query,
                "filter.limit": min(max(limit, 1), 25),
            }
            if location_id:
                params["filter.locationId"] = location_id

            resp = await client.get(
                f"{KROGER_API_BASE}/products",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                params=params,
                timeout=15.0,
            )
            resp.raise_for_status()

            results: list[AdapterProduct] = []
            for p in resp.json().get("data", []):
                items = p.get("items") or [{}]
                first_item = items[0]
                price_info = first_item.get("price") or {}
                reg = price_info.get("regular")
                promo = price_info.get("promo")
                if not reg:
                    continue
                reg_f = float(reg)
                sale_f = float(promo) if promo and float(promo) > 0 and float(promo) < reg_f else None

                size_text = first_item.get("size", "")
                unit_size, unit_name = parse_size_string(size_text)

                img_url = ""
                for img in p.get("images") or []:
                    if img.get("featured") or not img_url:
                        sizes = img.get("sizes") or []
                        if sizes:
                            img_url = sizes[-1].get("url", "")

                fulfillment = first_item.get("fulfillment") or {}
                in_stock = bool(
                    fulfillment.get("inStore", True)
                    or fulfillment.get("curbside", False)
                    or fulfillment.get("delivery", False)
                )

                results.append(
                    AdapterProduct(
                        external_id=str(p.get("productId", "")),
                        name=p.get("description", "Unknown Product"),
                        brand=p.get("brand", ""),
                        upc=p.get("upc", ""),
                        size_text=size_text,
                        unit_size=unit_size,
                        unit_name=unit_name,
                        regular_price=round(reg_f, 2),
                        sale_price=round(sale_f, 2) if sale_f is not None else None,
                        promo_label="Kroger/QFC Promo" if sale_f is not None else "",
                        image_url=img_url,
                        product_url=f"https://www.qfc.com/p/product/{p.get('productId', '')}",
                        in_stock=in_stock,
                        store_location_label=resolved_loc_label,
                        raw_source="kroger_api",
                    )
                )
            return results, resolved_loc_label
