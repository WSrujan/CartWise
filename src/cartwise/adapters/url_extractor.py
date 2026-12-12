"""Extract product name, brand, image, and price from pasted retailer URLs via JSON-LD / OpenGraph."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup


_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def parse_html_product_metadata(html: str, source_url: str = "") -> dict[str, Any]:
    """Pure HTML parser for JSON-LD schema.org/Product and OpenGraph product price tags."""
    soup = BeautifulSoup(html, "html.parser")
    result: dict[str, Any] = {
        "url": source_url,
        "domain": urlparse(source_url).netloc.lower() if source_url else "",
        "name": "",
        "brand": "",
        "price": None,
        "regular_price": None,
        "currency": "USD",
        "image_url": "",
        "availability": "unknown",
        "extraction_method": "none",
    }

    # 1. Inspect JSON-LD blocks for schema.org/Product
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue

        candidates = payload if isinstance(payload, list) else [payload]
        # Flatten @graph if present
        expanded: list[dict[str, Any]] = []
        for c in candidates:
            if isinstance(c, dict):
                if isinstance(c.get("@graph"), list):
                    expanded.extend(g for g in c["@graph"] if isinstance(g, dict))
                expanded.append(c)

        for obj in expanded:
            obj_type = obj.get("@type", "")
            types = obj_type if isinstance(obj_type, list) else [obj_type]
            if not any(str(t).lower().endswith("product") for t in types):
                continue

            result["name"] = str(obj.get("name", "")).strip() or result["name"]
            brand = obj.get("brand")
            if isinstance(brand, dict):
                result["brand"] = str(brand.get("name", "")).strip()
            elif isinstance(brand, str):
                result["brand"] = brand.strip()

            img = obj.get("image")
            if isinstance(img, list) and img:
                result["image_url"] = str(img[0])
            elif isinstance(img, str):
                result["image_url"] = img

            offers = obj.get("offers")
            offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
            for offer in offer_list:
                if not isinstance(offer, dict):
                    continue
                raw_price = offer.get("price") or offer.get("lowPrice")
                if raw_price is not None:
                    try:
                        parsed = float(str(raw_price).replace("$", "").replace(",", "").strip())
                        if parsed > 0:
                            result["price"] = round(parsed, 2)
                            result["regular_price"] = result["regular_price"] or round(parsed, 2)
                            result["extraction_method"] = "json_ld"
                    except ValueError:
                        pass
                avail = str(offer.get("availability", ""))
                if "InStock" in avail:
                    result["availability"] = "in_stock"
                elif "OutOfStock" in avail:
                    result["availability"] = "out_of_stock"
            if result["price"] is not None:
                return result

    # 2. Fallback to OpenGraph / meta product tags
    meta_map = {}
    for m in soup.find_all("meta"):
        key = (m.get("property") or m.get("name") or "").strip().lower()
        val = (m.get("content") or "").strip()
        if key and val:
            meta_map[key] = val

    if not result["name"]:
        result["name"] = meta_map.get("og:title") or (soup.title.get_text(strip=True) if soup.title else "")
    if not result["image_url"]:
        result["image_url"] = meta_map.get("og:image", "")

    for price_key in ("product:price:amount", "og:price:amount", "twitter:data1"):
        val = meta_map.get(price_key, "")
        m = re.search(r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)", val)
        if m:
            parsed = float(m.group(1).replace(",", ""))
            if parsed > 0:
                result["price"] = round(parsed, 2)
                result["regular_price"] = round(parsed, 2)
                result["extraction_method"] = "meta_tags"
                return result

    return result


async def fetch_and_extract_url(url: str) -> dict[str, Any]:
    """Fetch a public product page and extract structured price metadata."""
    async with httpx.AsyncClient(follow_redirects=True, timeout=12.0) as client:
        resp = await client.get(
            url,
            headers={
                "User-Agent": _USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        if resp.status_code in (401, 403, 429):
            return {
                "url": url,
                "domain": urlparse(url).netloc.lower(),
                "blocked": True,
                "status_code": resp.status_code,
                "error": (
                    f"Store returned HTTP {resp.status_code} (bot protection). "
                    "You can still paste/save the price manually or connect an official API adapter."
                ),
            }
        resp.raise_for_status()
        data = parse_html_product_metadata(resp.text, source_url=str(resp.url))
        data["blocked"] = False
        data["status_code"] = resp.status_code
        return data
