"""Base adapter contracts and normalized product search results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class AdapterProduct:
    external_id: str
    name: str
    brand: str
    upc: str
    size_text: str
    unit_size: float
    unit_name: str
    regular_price: float
    sale_price: Optional[float]
    promo_label: str
    image_url: str
    product_url: str
    in_stock: bool = True
    store_location_label: str = ""
    raw_source: str = ""


@dataclass
class AdapterStatus:
    key: str
    name: str
    stores_supported: list[str]
    configured: bool
    mode: str
    description: str
    setup_hint: str = ""
