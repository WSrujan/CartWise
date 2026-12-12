"""Starter catalog with realistic PNW prices, active deals, and price history."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from cartwise.db import db_session


DEFAULT_STORES = [
    {
        "slug": "qfc",
        "name": "QFC",
        "color": "#00529B",
        "website_url": "https://www.qfc.com",
        "zip_code": "98102",
        "city": "Seattle, WA",
        "neighborhood": "Capitol Hill North / Eastlake",
        "store_location_label": "QFC #847 - Capitol Hill (Broadway Market)",
        "fulfillment_mode": "in_store",
        "adapter_type": "kroger_api",
        "is_active": 1,
    },
    {
        "slug": "safeway",
        "name": "Safeway",
        "color": "#E31837",
        "website_url": "https://www.safeway.com",
        "zip_code": "98112",
        "city": "Seattle, WA",
        "neighborhood": "Capitol Hill East / Madison Park",
        "store_location_label": "Safeway - Capitol Hill (15th Ave E)",
        "fulfillment_mode": "in_store",
        "adapter_type": "url_scrape",
        "is_active": 1,
    },
    {
        "slug": "walmart",
        "name": "Walmart",
        "color": "#0071CE",
        "website_url": "https://www.walmart.com",
        "zip_code": "98101",
        "city": "Seattle, WA",
        "neighborhood": "Seattle Delivery",
        "store_location_label": "Walmart.com - Seattle Delivery (No Physical Seattle Store)",
        "fulfillment_mode": "delivery",
        "adapter_type": "url_scrape",
        "is_active": 1,
    },
]


# Each entry: item metadata + listings across stores + historical deltas (days_ago, regular, sale)
SEED_ITEMS = [
    {
        "name": "Honeycrisp Apples",
        "brand": "Washington Grown",
        "variant_label": "Bulk / Loose (per lb)",
        "product_group": "Honeycrisp Apples",
        "category": "Produce",
        "unit_size": 32.0,
        "unit_name": "oz",
        "is_variable_weight": 1,
        "target_price": 4.25,
        "is_favorite": 1,
        "in_shopping_list": 1,
        "listings": {
            "qfc": {
                "regular_price": 6.49,
                "sale_price": 3.98,
                "promo_label": "Digital Coupon: $1.99/lb",
                "promo_type": "digital_coupon",
                "variant_note": "2 lb avg loose",
                "history": [(25, 6.49, None), (18, 6.49, 5.49), (10, 6.49, None), (3, 6.49, 3.98)],
            },
            "safeway": {
                "regular_price": 6.99,
                "sale_price": 4.98,
                "promo_label": "Club Card Price",
                "promo_type": "club_card",
                "variant_note": "2 lb pouch",
                "history": [(25, 6.99, None), (16, 6.99, 5.99), (8, 6.99, None), (2, 6.99, 4.98)],
            },
            "walmart": {
                "regular_price": 6.96,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "variant_note": "3 lb bag",
                "listing_unit_size": 48.0,
                "listing_unit_name": "oz",
                "history": [(25, 7.24, None), (14, 6.96, None), (5, 6.96, None)],
            },
        },
    },
    {
        "name": "Hass Avocados (4-Count Bag)",
        "brand": "Fresh Express",
        "category": "Produce",
        "unit_size": 4.0,
        "unit_name": "ct",
        "target_price": 3.50,
        "is_favorite": 1,
        "in_shopping_list": 1,
        "listings": {
            "qfc": {
                "regular_price": 5.49,
                "sale_price": 3.99,
                "promo_label": "Weekly Ad Special",
                "promo_type": "sale",
                "history": [(24, 5.49, None), (14, 5.49, 4.49), (4, 5.49, 3.99)],
            },
            "safeway": {
                "regular_price": 5.99,
                "sale_price": 3.49,
                "promo_label": "for U Digital Deal",
                "promo_type": "digital_coupon",
                "history": [(24, 5.99, None), (12, 5.99, 4.99), (2, 5.99, 3.49)],
            },
            "walmart": {
                "regular_price": 3.74,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(24, 3.98, None), (12, 3.74, None)],
            },
        },
    },
    {
        "name": "Fairlife Whole Ultra-Filtered Milk",
        "brand": "Fairlife",
        "variant_label": "Whole Milk (52 fl oz)",
        "product_group": "Fairlife Milk",
        "category": "Dairy & Eggs",
        "unit_size": 52.0,
        "unit_name": "fl oz",
        "target_price": 4.00,
        "is_favorite": 1,
        "in_shopping_list": 1,
        "listings": {
            "qfc": {
                "regular_price": 5.29,
                "sale_price": 4.49,
                "promo_label": "Save $0.80 w/ Card",
                "promo_type": "club_card",
                "history": [(28, 5.29, None), (14, 5.29, 4.99), (3, 5.29, 4.49)],
            },
            "safeway": {
                "regular_price": 5.49,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(28, 5.49, None), (10, 5.49, 4.79), (2, 5.49, None)],
            },
            "walmart": {
                "regular_price": 4.48,
                "sale_price": 3.98,
                "promo_label": "Rollback",
                "promo_type": "rollback",
                "history": [(28, 4.48, None), (15, 4.48, None), (3, 4.48, 3.98)],
            },
        },
    },
    {
        "name": "Fairlife 2% Reduced Fat Ultra-Filtered Milk",
        "brand": "Fairlife",
        "variant_label": "2% Reduced Fat (52 fl oz)",
        "product_group": "Fairlife Milk",
        "category": "Dairy & Eggs",
        "unit_size": 52.0,
        "unit_name": "fl oz",
        "target_price": 4.00,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 5.29,
                "sale_price": 4.29,
                "promo_label": "Digital Coupon",
                "promo_type": "digital_coupon",
                "history": [(24, 5.29, None), (2, 5.29, 4.29)],
            },
            "safeway": {
                "regular_price": 5.49,
                "sale_price": 4.49,
                "promo_label": "Club Card",
                "promo_type": "club_card",
                "history": [(24, 5.49, None), (3, 5.49, 4.49)],
            },
            "walmart": {
                "regular_price": 4.48,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(24, 4.48, None)],
            },
        },
    },
    {
        "name": "Vital Farms Pasture-Raised Large Eggs",
        "brand": "Vital Farms",
        "category": "Dairy & Eggs",
        "unit_size": 12.0,
        "unit_name": "ct",
        "target_price": 5.50,
        "is_favorite": 1,
        "in_shopping_list": 1,
        "listings": {
            "qfc": {
                "regular_price": 7.49,
                "sale_price": 5.99,
                "promo_label": "Weekly Digital Deal",
                "promo_type": "digital_coupon",
                "history": [(26, 7.49, None), (12, 7.49, 6.49), (2, 7.49, 5.99)],
            },
            "safeway": {
                "regular_price": 7.99,
                "sale_price": 5.49,
                "promo_label": "Fab!5 Sale",
                "promo_type": "sale",
                "history": [(26, 7.99, None), (14, 7.99, 6.99), (1, 7.99, 5.49)],
            },
            "walmart": {
                "regular_price": 6.42,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(26, 6.48, None), (9, 6.42, None)],
            },
        },
    },
    {
        "name": "Tillamook Medium Cheddar Cheese Block",
        "brand": "Tillamook",
        "category": "Dairy & Eggs",
        "unit_size": 16.0,
        "unit_name": "oz",
        "target_price": 5.00,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 7.99,
                "sale_price": 4.99,
                "promo_label": "PNW Local Deal",
                "promo_type": "sale",
                "history": [(21, 7.99, None), (11, 7.99, 5.99), (2, 7.99, 4.99)],
            },
            "safeway": {
                "regular_price": 8.49,
                "sale_price": 5.49,
                "promo_label": "Club Price",
                "promo_type": "club_card",
                "history": [(21, 8.49, None), (10, 8.49, None), (2, 8.49, 5.49)],
            },
            "walmart": {
                "regular_price": 5.88,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(21, 5.98, None), (7, 5.88, None)],
            },
        },
    },
    {
        "name": "Kerrygold Pure Irish Butter (Salted)",
        "brand": "Kerrygold",
        "category": "Dairy & Eggs",
        "unit_size": 8.0,
        "unit_name": "oz",
        "target_price": 3.50,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 5.29,
                "sale_price": 3.49,
                "promo_label": "Buy 2+ Save $1.80 ea",
                "promo_type": "multi_buy",
                "promo_min_qty": 2,
                "history": [(20, 5.29, None), (9, 5.29, 4.49), (2, 5.29, 3.49)],
            },
            "safeway": {
                "regular_price": 5.49,
                "sale_price": 3.99,
                "promo_label": "Digital Coupon",
                "promo_type": "digital_coupon",
                "history": [(20, 5.49, None), (5, 5.49, 3.99)],
            },
            "walmart": {
                "regular_price": 3.96,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(20, 3.96, None)],
            },
        },
    },
    {
        "name": "Dave's Killer Bread 21 Whole Grains",
        "brand": "Dave's Killer Bread",
        "category": "Bakery",
        "unit_size": 27.0,
        "unit_name": "oz",
        "target_price": 5.25,
        "is_favorite": 1,
        "in_shopping_list": 1,
        "listings": {
            "qfc": {
                "regular_price": 6.99,
                "sale_price": 5.49,
                "promo_label": "Advantage Card",
                "promo_type": "club_card",
                "history": [(22, 6.99, None), (12, 6.99, 5.99), (3, 6.99, 5.49)],
            },
            "safeway": {
                "regular_price": 7.29,
                "sale_price": 4.99,
                "promo_label": "Friday $5 Deal",
                "promo_type": "sale",
                "history": [(22, 7.29, None), (8, 7.29, 5.99), (1, 7.29, 4.99)],
            },
            "walmart": {
                "regular_price": 5.48,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(22, 5.68, None), (7, 5.48, None)],
            },
        },
    },
    {
        "name": "Wild Alaskan Sockeye Salmon Fillets",
        "brand": "Wild Harvest",
        "category": "Meat & Seafood",
        "unit_size": 16.0,
        "unit_name": "oz",
        "target_price": 10.99,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 14.99,
                "sale_price": 9.99,
                "promo_label": "Seafood Flash Sale",
                "promo_type": "sale",
                "history": [(27, 14.99, None), (15, 14.99, 12.99), (2, 14.99, 9.99)],
            },
            "safeway": {
                "regular_price": 15.99,
                "sale_price": 11.99,
                "promo_label": "Member Price",
                "promo_type": "club_card",
                "history": [(27, 15.99, None), (9, 15.99, 11.99)],
            },
            "walmart": {
                "regular_price": 11.97,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(27, 12.44, None), (8, 11.97, None)],
            },
        },
    },
    {
        "name": "Boneless Skinless Chicken Breast (Family Pack)",
        "brand": "Foster Farms",
        "category": "Meat & Seafood",
        "unit_size": 32.0,
        "unit_name": "oz",
        "target_price": 6.50,
        "is_favorite": 0,
        "in_shopping_list": 1,
        "listings": {
            "qfc": {
                "regular_price": 9.98,
                "sale_price": 7.98,
                "promo_label": "$3.99/lb Special",
                "promo_type": "sale",
                "history": [(21, 9.98, None), (6, 9.98, 7.98)],
            },
            "safeway": {
                "regular_price": 10.58,
                "sale_price": 6.98,
                "promo_label": "BOGO 50% Equivalent",
                "promo_type": "bogo",
                "promo_min_qty": 2,
                "history": [(21, 10.58, None), (10, 10.58, 8.98), (2, 10.58, 6.98)],
            },
            "walmart": {
                "regular_price": 6.24,
                "sale_price": None,
                "promo_label": "Everyday Low Price",
                "promo_type": "none",
                "history": [(21, 6.48, None), (9, 6.24, None)],
            },
        },
    },
    {
        "name": "Rao's Homemade Marinara Sauce",
        "brand": "Rao's",
        "category": "Pantry",
        "unit_size": 24.0,
        "unit_name": "oz",
        "target_price": 6.00,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 8.99,
                "sale_price": 5.99,
                "promo_label": "Digital Coupon",
                "promo_type": "digital_coupon",
                "history": [(28, 8.99, None), (14, 8.99, 6.99), (3, 8.99, 5.99)],
            },
            "safeway": {
                "regular_price": 9.49,
                "sale_price": 6.99,
                "promo_label": "Club Price",
                "promo_type": "club_card",
                "history": [(28, 9.49, None), (6, 9.49, 6.99)],
            },
            "walmart": {
                "regular_price": 6.88,
                "sale_price": 5.74,
                "promo_label": "Rollback",
                "promo_type": "rollback",
                "history": [(28, 6.88, None), (12, 6.88, None), (2, 6.88, 5.74)],
            },
        },
    },
    {
        "name": "Stumptown Hair Bender Whole Bean Coffee",
        "brand": "Stumptown",
        "category": "Beverages",
        "unit_size": 12.0,
        "unit_name": "oz",
        "target_price": 11.50,
        "is_favorite": 1,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 15.99,
                "sale_price": 10.99,
                "promo_label": "Pacific NW Roaster Deal",
                "promo_type": "sale",
                "history": [(25, 15.99, None), (15, 15.99, 12.99), (2, 15.99, 10.99)],
            },
            "safeway": {
                "regular_price": 16.49,
                "sale_price": 12.99,
                "promo_label": "for U Coupon",
                "promo_type": "digital_coupon",
                "history": [(25, 16.49, None), (10, 16.49, 12.99)],
            },
            "walmart": {
                "regular_price": 13.48,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(25, 13.98, None), (7, 13.48, None)],
            },
        },
    },
    {
        "name": "LaCroix Sparkling Water Variety (12-Pack)",
        "brand": "LaCroix",
        "category": "Beverages",
        "unit_size": 144.0,
        "unit_name": "fl oz",
        "target_price": 4.50,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 6.49,
                "sale_price": 4.00,
                "promo_label": "3 for $12",
                "promo_type": "multi_buy",
                "promo_min_qty": 3,
                "history": [(20, 6.49, None), (11, 6.49, 4.99), (2, 6.49, 4.00)],
            },
            "safeway": {
                "regular_price": 6.99,
                "sale_price": 3.99,
                "promo_label": "Buy 2 Get 1 Free Avg",
                "promo_type": "bogo",
                "promo_min_qty": 3,
                "history": [(20, 6.99, None), (4, 6.99, 3.99)],
            },
            "walmart": {
                "regular_price": 4.98,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(20, 5.12, None), (8, 4.98, None)],
            },
        },
    },
    {
        "name": "Chobani Non-Fat Greek Yogurt (Vanilla)",
        "brand": "Chobani",
        "category": "Dairy & Eggs",
        "unit_size": 32.0,
        "unit_name": "oz",
        "target_price": 4.75,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 6.49,
                "sale_price": 4.99,
                "promo_label": "Save $1.50",
                "promo_type": "sale",
                "history": [(18, 6.49, None), (4, 6.49, 4.99)],
            },
            "safeway": {
                "regular_price": 6.79,
                "sale_price": 4.49,
                "promo_label": "Digital Coupon",
                "promo_type": "digital_coupon",
                "history": [(18, 6.79, None), (2, 6.79, 4.49)],
            },
            "walmart": {
                "regular_price": 5.24,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(18, 5.24, None)],
            },
        },
    },
    {
        "name": "Tide PODS Laundry Detergent Pacs (42 ct)",
        "brand": "Tide",
        "category": "Household",
        "unit_size": 42.0,
        "unit_name": "ct",
        "target_price": 10.50,
        "is_favorite": 1,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 14.99,
                "sale_price": 11.99,
                "promo_label": "$3 Digital Coupon",
                "promo_type": "digital_coupon",
                "history": [(29, 14.99, None), (13, 14.99, 12.99), (3, 14.99, 11.99)],
            },
            "safeway": {
                "regular_price": 15.49,
                "sale_price": 12.49,
                "promo_label": "Member Savings",
                "promo_type": "club_card",
                "history": [(29, 15.49, None), (7, 15.49, 12.49)],
            },
            "walmart": {
                "regular_price": 12.97,
                "sale_price": 9.97,
                "promo_label": "Rollback + $3 Bonus",
                "promo_type": "rollback",
                "history": [(29, 12.97, None), (14, 12.97, None), (1, 12.97, 9.97)],
            },
        },
    },
    {
        "name": "Bounty Select-A-Size Paper Towels (6 Double Rolls)",
        "brand": "Bounty",
        "category": "Household",
        "unit_size": 6.0,
        "unit_name": "ct",
        "target_price": 13.00,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 17.99,
                "sale_price": 14.99,
                "promo_label": "Mega Event Save $3",
                "promo_type": "sale",
                "history": [(20, 17.99, None), (3, 17.99, 14.99)],
            },
            "safeway": {
                "regular_price": 18.49,
                "sale_price": 13.99,
                "promo_label": "for U Coupon",
                "promo_type": "digital_coupon",
                "history": [(20, 18.49, None), (2, 18.49, 13.99)],
            },
            "walmart": {
                "regular_price": 13.84,
                "sale_price": 12.47,
                "promo_label": "Rollback",
                "promo_type": "rollback",
                "history": [(20, 13.84, None), (2, 13.84, 12.47)],
            },
        },
    },
    {
        "name": "Brita Standard Water Filter Replacements (3-Pack)",
        "brand": "Brita",
        "category": "Household",
        "unit_size": 3.0,
        "unit_name": "ct",
        "target_price": 14.00,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 19.99,
                "sale_price": 16.99,
                "promo_label": "Card Price",
                "promo_type": "club_card",
                "history": [(22, 19.99, None), (4, 19.99, 16.99)],
            },
            "safeway": {
                "regular_price": 20.99,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(22, 20.99, None)],
            },
            "walmart": {
                "regular_price": 15.88,
                "sale_price": 13.48,
                "promo_label": "Rollback",
                "promo_type": "rollback",
                "history": [(22, 15.88, None), (1, 15.88, 13.48)],
            },
        },
    },
    {
        "name": "Apple AirTag (4-Pack)",
        "brand": "Apple",
        "variant_label": "4-Pack",
        "product_group": "Apple AirTag",
        "category": "Electronics",
        "unit_size": 4.0,
        "unit_name": "ct",
        "target_price": 75.00,
        "is_favorite": 1,
        "in_shopping_list": 0,
        "listings": {
            "walmart": {
                "regular_price": 99.00,
                "sale_price": 72.99,
                "promo_label": "Online Deal",
                "promo_type": "rollback",
                "history": [(28, 99.00, 84.99), (14, 99.00, 79.00), (2, 99.00, 72.99)],
            },
            "qfc": {
                "regular_price": 99.00,
                "sale_price": None,
                "promo_label": "QFC Marketplace",
                "promo_type": "none",
                "history": [(28, 99.00, None)],
            },
        },
    },
    {
        "name": "Apple AirTag (1-Pack)",
        "brand": "Apple",
        "variant_label": "1-Pack Single",
        "product_group": "Apple AirTag",
        "category": "Electronics",
        "unit_size": 1.0,
        "unit_name": "ct",
        "target_price": 24.00,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "walmart": {
                "regular_price": 29.00,
                "sale_price": 23.99,
                "promo_label": "Rollback",
                "promo_type": "rollback",
                "history": [(20, 29.00, None), (2, 29.00, 23.99)],
            },
        },
    },
    {
        "name": "Crest 3D White Radiant Mint Toothpaste (2-Pack)",
        "brand": "Crest",
        "category": "Personal Care",
        "unit_size": 2.0,
        "unit_name": "ct",
        "target_price": 6.50,
        "is_favorite": 0,
        "in_shopping_list": 0,
        "listings": {
            "qfc": {
                "regular_price": 9.49,
                "sale_price": 6.99,
                "promo_label": "$2.50 Digital Coupon",
                "promo_type": "digital_coupon",
                "history": [(24, 9.49, None), (4, 9.49, 6.99)],
            },
            "safeway": {
                "regular_price": 9.99,
                "sale_price": 5.99,
                "promo_label": "Clearance / Club Deal",
                "promo_type": "clearance",
                "history": [(24, 9.99, None), (10, 9.99, 7.99), (1, 9.99, 5.99)],
            },
            "walmart": {
                "regular_price": 6.97,
                "sale_price": None,
                "promo_label": "",
                "promo_type": "none",
                "history": [(24, 7.24, None), (8, 6.97, None)],
            },
        },
    },
]


def seed_database_if_empty(db_path: Path) -> bool:
    """Populate starter stores, items, deals, and price history if DB has no stores yet."""
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    with db_session(db_path) as conn:
        store_count = conn.execute("SELECT COUNT(*) FROM stores").fetchone()[0]
        if store_count > 0:
            return False

        store_ids: dict[str, int] = {}
        for s in DEFAULT_STORES:
            cur = conn.execute(
                """
                INSERT INTO stores (
                    slug, name, color, website_url, zip_code, city, neighborhood,
                    store_location_label, fulfillment_mode, adapter_type, is_active, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    s["slug"],
                    s["name"],
                    s["color"],
                    s["website_url"],
                    s["zip_code"],
                    s["city"],
                    s["neighborhood"],
                    s["store_location_label"],
                    s["fulfillment_mode"],
                    s["adapter_type"],
                    s["is_active"],
                    now_iso,
                ),
            )
            store_ids[s["slug"]] = cur.lastrowid

        for entry in SEED_ITEMS:
            cur = conn.execute(
                """
                INSERT INTO items (
                    name, brand, variant_label, product_group, category,
                    unit_size, unit_name, is_variable_weight, target_price,
                    is_favorite, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry["name"],
                    entry["brand"],
                    entry.get("variant_label", ""),
                    entry.get("product_group", ""),
                    entry["category"],
                    entry["unit_size"],
                    entry["unit_name"],
                    entry.get("is_variable_weight", 0),
                    entry.get("target_price"),
                    entry.get("is_favorite", 0),
                    now_iso,
                    now_iso,
                ),
            )
            item_id = cur.lastrowid

            if entry.get("in_shopping_list"):
                conn.execute(
                    """
                    INSERT INTO shopping_list_items (item_id, quantity, checked, added_at)
                    VALUES (?, 1, 0, ?)
                    """,
                    (item_id, now_iso),
                )

            for slug, listing in entry["listings"].items():
                store_id = store_ids[slug]
                reg = float(listing["regular_price"])
                sale = float(listing["sale_price"]) if listing.get("sale_price") is not None else None
                conn.execute(
                    """
                    INSERT INTO store_listings (
                        item_id, store_id, variant_note, listing_unit_size, listing_unit_name,
                        regular_price, sale_price, promo_label,
                        promo_type, promo_min_qty, in_stock, source, last_checked_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'seed', ?)
                    """,
                    (
                        item_id,
                        store_id,
                        listing.get("variant_note", ""),
                        listing.get("listing_unit_size"),
                        listing.get("listing_unit_name", ""),
                        reg,
                        sale,
                        listing.get("promo_label", ""),
                        listing.get("promo_type", "none"),
                        listing.get("promo_min_qty", 1),
                        now_iso,
                    ),
                )

                for days_ago, h_reg, h_sale in listing.get("history", []):
                    ts = (now - timedelta(days=days_ago)).isoformat()
                    eff = float(h_sale) if (h_sale is not None and h_sale < h_reg) else float(h_reg)
                    conn.execute(
                        """
                        INSERT INTO price_history (
                            item_id, store_id, regular_price, sale_price, effective_price,
                            promo_label, source, recorded_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, 'seed', ?)
                        """,
                        (
                            item_id,
                            store_id,
                            float(h_reg),
                            float(h_sale) if h_sale is not None else None,
                            eff,
                            listing.get("promo_label", "") if h_sale is not None else "",
                            ts,
                        ),
                    )

        conn.execute(
            """
            INSERT OR IGNORE INTO app_settings (key, value, updated_at)
            VALUES ('default_zip', '98101', ?)
            """,
            (now_iso,),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO app_settings (key, value, updated_at)
            VALUES ('seattle_only_mode', 'true', ?)
            """,
            (now_iso,),
        )
    return True
