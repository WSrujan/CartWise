"""Seattle-specific neighborhoods, ZIP validation, and local store branch presets."""

from __future__ import annotations

from typing import TypedDict


class NeighborhoodInfo(TypedDict):
    zip_code: str
    name: str
    area: str


SEATTLE_NEIGHBORHOODS: list[NeighborhoodInfo] = [
    {"zip_code": "98101", "name": "Downtown / Pike-Pine", "area": "Central Seattle"},
    {"zip_code": "98102", "name": "Capitol Hill North / Eastlake", "area": "Central Seattle"},
    {"zip_code": "98103", "name": "Fremont / Wallingford / Green Lake", "area": "North Seattle"},
    {"zip_code": "98104", "name": "Pioneer Square / International District", "area": "Downtown"},
    {"zip_code": "98105", "name": "University District / Ravenna / U Village", "area": "North Seattle"},
    {"zip_code": "98106", "name": "Delridge / Highland Park", "area": "West Seattle"},
    {"zip_code": "98107", "name": "Ballard", "area": "Northwest Seattle"},
    {"zip_code": "98108", "name": "Georgetown / Beacon Hill South", "area": "South Seattle"},
    {"zip_code": "98109", "name": "Queen Anne / South Lake Union", "area": "Central Seattle"},
    {"zip_code": "98112", "name": "Capitol Hill East / Madison Park", "area": "Central Seattle"},
    {"zip_code": "98115", "name": "Roosevelt / Wedgwood / View Ridge", "area": "Northeast Seattle"},
    {"zip_code": "98116", "name": "West Seattle / Admiral / Alki", "area": "West Seattle"},
    {"zip_code": "98117", "name": "Crown Hill / Loyal Heights", "area": "Northwest Seattle"},
    {"zip_code": "98118", "name": "Columbia City / Rainier Valley", "area": "Southeast Seattle"},
    {"zip_code": "98119", "name": "Lower Queen Anne / Uptown", "area": "Central Seattle"},
    {"zip_code": "98121", "name": "Belltown", "area": "Downtown"},
    {"zip_code": "98122", "name": "Capitol Hill South / Central District", "area": "Central Seattle"},
    {"zip_code": "98125", "name": "Northgate / Lake City", "area": "North Seattle"},
    {"zip_code": "98126", "name": "Westwood / High Point", "area": "West Seattle"},
    {"zip_code": "98133", "name": "Bitter Lake / Haller Lake", "area": "North Seattle"},
    {"zip_code": "98134", "name": "SoDo / Industrial District", "area": "South Seattle"},
    {"zip_code": "98136", "name": "Fauntleroy / Lincoln Park", "area": "West Seattle"},
    {"zip_code": "98144", "name": "Mount Baker / Leschi / Jackson", "area": "Central-South Seattle"},
    {"zip_code": "98199", "name": "Magnolia", "area": "Northwest Seattle"},
]

SEATTLE_ZIP_MAP: dict[str, NeighborhoodInfo] = {n["zip_code"]: n for n in SEATTLE_NEIGHBORHOODS}


def is_seattle_zip(zip_code: str) -> bool:
    """Return True if zip_code is a Seattle city residential/commercial ZIP."""
    cleaned = (zip_code or "").strip()[:5]
    return cleaned in SEATTLE_ZIP_MAP


def neighborhood_for_zip(zip_code: str) -> str:
    cleaned = (zip_code or "").strip()[:5]
    info = SEATTLE_ZIP_MAP.get(cleaned)
    return info["name"] if info else "Outside Seattle"


SEATTLE_STORE_PRESETS = [
    {
        "name": "Target",
        "color": "#CC0000",
        "website_url": "https://www.target.com",
        "zip_code": "98101",
        "neighborhood": "Downtown / Pike-Pine",
        "store_location_label": "Target - Downtown Seattle (2nd & Pike)",
        "adapter_type": "url_scrape",
        "fulfillment_mode": "in_store",
    },
    {
        "name": "Fred Meyer",
        "color": "#D22630",
        "website_url": "https://www.fredmeyer.com",
        "zip_code": "98107",
        "neighborhood": "Ballard",
        "store_location_label": "Fred Meyer - Ballard (15th Ave NW)",
        "adapter_type": "kroger_api",
        "fulfillment_mode": "in_store",
    },
    {
        "name": "Trader Joe's",
        "color": "#C8102E",
        "website_url": "https://www.traderjoes.com",
        "zip_code": "98122",
        "neighborhood": "Capitol Hill South / Central District",
        "store_location_label": "Trader Joe's - Capitol Hill (17th & Madison)",
        "adapter_type": "manual",
        "fulfillment_mode": "in_store",
    },
    {
        "name": "Costco",
        "color": "#005DAA",
        "website_url": "https://www.costco.com",
        "zip_code": "98134",
        "neighborhood": "SoDo / Industrial District",
        "store_location_label": "Costco - SoDo Seattle (4th Ave S)",
        "adapter_type": "manual",
        "fulfillment_mode": "in_store",
    },
    {
        "name": "PCC Community Markets",
        "color": "#2E7D32",
        "website_url": "https://www.pccmarkets.com",
        "zip_code": "98103",
        "neighborhood": "Fremont / Wallingford / Green Lake",
        "store_location_label": "PCC - Fremont (N 35th St)",
        "adapter_type": "manual",
        "fulfillment_mode": "in_store",
    },
    {
        "name": "Whole Foods Market",
        "color": "#00674B",
        "website_url": "https://www.wholefoodsmarket.com",
        "zip_code": "98109",
        "neighborhood": "Queen Anne / South Lake Union",
        "store_location_label": "Whole Foods - South Lake Union (Westlake)",
        "adapter_type": "url_scrape",
        "fulfillment_mode": "in_store",
    },
    {
        "name": "Amazon Fresh",
        "color": "#FF9900",
        "website_url": "https://www.amazon.com/fresh",
        "zip_code": "98144",
        "neighborhood": "Mount Baker / Leschi / Jackson",
        "store_location_label": "Amazon Fresh - Central District (23rd & Jackson)",
        "adapter_type": "url_scrape",
        "fulfillment_mode": "both",
    },
]
