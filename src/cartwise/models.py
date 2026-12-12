"""Pydantic request and response schemas for CartWise API."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


PromoType = Literal[
    "none",
    "sale",
    "digital_coupon",
    "club_card",
    "bogo",
    "multi_buy",
    "rollback",
    "clearance",
]


FulfillmentMode = Literal["in_store", "delivery", "both"]


class StoreCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    slug: Optional[str] = None
    color: str = Field(default="#2563EB", max_length=20)
    website_url: str = ""
    zip_code: str = "98101"
    city: str = "Seattle, WA"
    neighborhood: str = ""
    store_location_label: str = ""
    fulfillment_mode: FulfillmentMode = "in_store"
    adapter_type: Literal["manual", "kroger_api", "url_scrape"] = "manual"


class StoreUpdate(BaseModel):
    name: Optional[str] = None
    color: Optional[str] = None
    website_url: Optional[str] = None
    zip_code: Optional[str] = None
    city: Optional[str] = None
    neighborhood: Optional[str] = None
    store_location_label: Optional[str] = None
    fulfillment_mode: Optional[FulfillmentMode] = None
    adapter_type: Optional[Literal["manual", "kroger_api", "url_scrape"]] = None
    is_active: Optional[bool] = None


class ItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    brand: str = ""
    variant_label: str = ""
    product_group: str = ""
    category: str = "Groceries"
    upc: str = ""
    unit_size: float = Field(default=1.0, gt=0)
    unit_name: str = Field(default="ea", max_length=20)
    is_variable_weight: bool = False
    image_url: str = ""
    target_price: Optional[float] = Field(default=None, gt=0)
    is_favorite: bool = False
    notes: str = ""


class ItemUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=180)
    brand: Optional[str] = None
    variant_label: Optional[str] = None
    product_group: Optional[str] = None
    category: Optional[str] = None
    upc: Optional[str] = None
    unit_size: Optional[float] = Field(default=None, gt=0)
    unit_name: Optional[str] = None
    is_variable_weight: Optional[bool] = None
    image_url: Optional[str] = None
    target_price: Optional[float] = None
    is_favorite: Optional[bool] = None
    notes: Optional[str] = None


class PriceRecordCreate(BaseModel):
    store_id: int
    regular_price: float = Field(gt=0)
    sale_price: Optional[float] = Field(default=None, gt=0)
    promo_label: str = ""
    promo_type: PromoType = "none"
    promo_min_qty: int = Field(default=1, ge=1)
    promo_expires_at: Optional[str] = None
    variant_note: str = ""
    listing_unit_size: Optional[float] = Field(default=None, gt=0)
    listing_unit_name: str = ""
    product_url: str = ""
    external_product_id: str = ""
    in_stock: bool = True
    source: str = "manual"


class QuickTrackItemCreate(BaseModel):
    item: ItemCreate
    prices: list[PriceRecordCreate] = Field(default_factory=list)


class ShoppingListAdd(BaseModel):
    item_id: int
    quantity: int = Field(default=1, ge=1, le=99)


class ShoppingListUpdate(BaseModel):
    quantity: Optional[int] = Field(default=None, ge=1, le=99)
    checked: Optional[bool] = None


class UrlExtractRequest(BaseModel):
    url: str = Field(min_length=8)
    store_id: Optional[int] = None


class AdapterSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    zip_code: Optional[str] = None
    chain: str = "QFC"
    limit: int = Field(default=10, ge=1, le=25)


class SerpSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    engine: Literal["walmart", "google_shopping"] = "walmart"
    limit: int = Field(default=10, ge=1, le=20)


class AdapterConfigUpdate(BaseModel):
    default_zip: Optional[str] = None
    seattle_only_mode: Optional[bool] = None
    kroger_client_id: Optional[str] = None
    kroger_client_secret: Optional[str] = None
    kroger_chain: Optional[str] = None
    kroger_location_id: Optional[str] = None
    serpapi_api_key: Optional[str] = None
