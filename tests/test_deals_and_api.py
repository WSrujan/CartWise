"""Automated tests for CartWise deal engine, basket optimizer, adapters, and REST API."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from cartwise.adapters.kroger import parse_size_string
from cartwise.adapters.serpapi import SerpApiAdapter
from cartwise.adapters.url_extractor import parse_html_product_metadata
from cartwise.app import create_app
from cartwise.config import Settings
from cartwise.seattle import is_seattle_zip
from cartwise.services.deals import compute_unit_price, normalize_unit


def _make_client(tmp_path: Path, auto_seed: bool = True) -> TestClient:
    cfg = Settings(
        db_path=tmp_path / "test_cartwise.db",
        default_zip="98101",
        kroger_client_id="",
        kroger_client_secret="",
        kroger_chain="QFC",
    )
    app = create_app(settings=cfg, auto_seed=auto_seed)
    return TestClient(app)


def test_unit_normalization_and_unit_price():
    lb = normalize_unit(2.0, "lb")
    assert lb.unit_label == "oz"
    assert lb.quantity == 32.0

    unit_price, label = compute_unit_price(6.40, 2.0, "lb")
    assert label == "oz"
    assert unit_price == 0.20

    vol_price, vol_label = compute_unit_price(3.98, 52.0, "fl oz")
    assert vol_label == "fl oz"
    assert round(vol_price, 4) == round(3.98 / 52.0, 4)


def test_parse_size_string():
    assert parse_size_string("52 fl oz") == (52.0, "fl oz")
    assert parse_size_string("1.5 lb") == (1.5, "lb")
    assert parse_size_string("12 ct") == (12.0, "ct")
    assert parse_size_string("") == (1.0, "ea")


def test_url_extractor_json_ld_and_opengraph():
    json_ld_html = """
    <html><head>
      <script type="application/ld+json">
      {
        "@context": "https://schema.org/",
        "@type": "Product",
        "name": "Apple AirTag 4 Pack",
        "brand": {"@type": "Brand", "name": "Apple"},
        "offers": {"@type": "Offer", "price": "74.99", "availability": "https://schema.org/InStock"}
      }
      </script>
    </head><body></body></html>
    """
    parsed = parse_html_product_metadata(json_ld_html, "https://example.com/airtag")
    assert parsed["name"] == "Apple AirTag 4 Pack"
    assert parsed["brand"] == "Apple"
    assert parsed["price"] == 74.99
    assert parsed["availability"] == "in_stock"
    assert parsed["extraction_method"] == "json_ld"

    og_html = """
    <html><head>
      <meta property="og:title" content="Sparkling Water 12-Pack" />
      <meta property="product:price:amount" content="4.50" />
    </head><body></body></html>
    """
    og_parsed = parse_html_product_metadata(og_html, "https://example.com/water")
    assert og_parsed["name"] == "Sparkling Water 12-Pack"
    assert og_parsed["price"] == 4.50
    assert og_parsed["extraction_method"] == "meta_tags"


def test_seeded_dashboard_catalog_and_basket(tmp_path: Path):
    with _make_client(tmp_path, auto_seed=True) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["active_stores"] == 3
        assert health.json()["items"] >= 15

        dash = client.get("/api/dashboard")
        assert dash.status_code == 200
        d = dash.json()
        assert d["active_deals_count"] > 0
        assert len(d["top_deals"]) > 0
        assert {s["slug"] for s in d["store_wins"]} == {"qfc", "safeway", "walmart"}

        items_res = client.get("/api/items?store=qfc&sort_by=biggest_savings")
        assert items_res.status_code == 200
        assert items_res.json()["count"] > 0

        basket = client.get("/api/shopping-list").json()
        assert basket["item_count"] >= 5
        assert basket["multi_store_plan"]["total"] > 0
        assert basket["best_single_store"] is not None
        assert basket["multi_store_plan"]["total"] <= basket["best_single_store"]["total"]


def test_item_lifecycle_price_history_alerts_and_custom_store(tmp_path: Path):
    with _make_client(tmp_path, auto_seed=False) as client:
        # Create two Seattle stores: QFC and Costco SoDo
        s1 = client.post("/api/stores", json={"name": "QFC", "color": "#00529B", "zip_code": "98102"}).json()
        s2 = client.post("/api/stores", json={"name": "Costco", "color": "#005DAA", "zip_code": "98134"}).json()

        # Quick-create an item with target price $10.00
        created = client.post(
            "/api/items/quick",
            json={
                "item": {
                    "name": "Organic Olive Oil",
                    "brand": "Kirkland",
                    "category": "Pantry",
                    "unit_size": 33.8,
                    "unit_name": "fl oz",
                    "target_price": 10.0,
                },
                "prices": [
                    {"store_id": s1["id"], "regular_price": 14.99, "sale_price": 11.99, "promo_label": "Sale", "promo_type": "sale"},
                    {"store_id": s2["id"], "regular_price": 12.49},
                ],
            },
        )
        assert created.status_code == 201
        item = created.json()
        assert item["below_target"] is False
        assert item["best_listing"]["store_name"] == "QFC"
        assert item["spread_savings"] == 0.50

        # Log a price drop at Costco below target ($9.49)
        updated = client.post(
            f"/api/items/{item['id']}/prices",
            json={"store_id": s2["id"], "regular_price": 12.49, "sale_price": 9.49, "promo_label": "Warehouse Instant Savings", "promo_type": "sale"},
        ).json()
        assert updated["below_target"] is True
        assert updated["best_listing"]["store_name"] == "Costco"
        assert len(updated["price_history"]) == 3

        # Add to shopping list and verify basket optimizer splits or picks cheapest
        basket = client.post("/api/shopping-list", json={"item_id": item["id"], "quantity": 2}).json()
        assert basket["multi_store_plan"]["total"] == 18.98

        # Delete item
        del_res = client.delete(f"/api/items/{item['id']}")
        assert del_res.status_code == 200
        assert client.get(f"/api/items/{item['id']}").status_code == 404


def test_csv_roundtrip_and_adapter_secret_masking(tmp_path: Path):
    with _make_client(tmp_path, auto_seed=True) as client:
        csv_resp = client.get("/api/export/csv")
        assert csv_resp.status_code == 200
        assert "Honeycrisp Apples" in csv_resp.text

        sample_csv = (
            "item_name,brand,category,unit_size,unit_name,target_price,store_name,regular_price,sale_price,promo_label,promo_type,product_url\n"
            "Nintendo Switch Pro Controller,Nintendo,Electronics,1,ea,55,Walmart,69.99,54.00,Rollback,rollback,https://walmart.com\n"
        )
        imp = client.post("/api/import/csv", files={"file": ("import.csv", sample_csv.encode("utf-8"), "text/csv")})
        assert imp.status_code == 200
        assert imp.json()["created_items"] == 1
        assert imp.json()["updated_prices"] == 1

        cfg_res = client.put(
            "/api/adapters/config",
            json={
                "default_zip": "98109",
                "kroger_client_id": "demo-client-id",
                "kroger_client_secret": "super-secret-value",
            },
        )
        assert cfg_res.status_code == 200
        body = cfg_res.json()
        assert body["settings"]["default_zip"] == "98109"
        assert body["settings"]["has_kroger_secret"] is True
        assert "super-secret-value" not in cfg_res.text


def test_seattle_only_guard_and_in_store_filter(tmp_path: Path):
    assert is_seattle_zip("98101") is True
    assert is_seattle_zip("98107") is True
    assert is_seattle_zip("98004") is False  # Bellevue
    assert is_seattle_zip("98188") is False  # SeaTac

    with _make_client(tmp_path, auto_seed=True) as client:
        seattle_info = client.get("/api/seattle/info").json()
        assert seattle_info["city"] == "Seattle, WA"
        assert any(n["zip_code"] == "98107" for n in seattle_info["neighborhoods"])

        # All default stores should be in Seattle
        stores = client.get("/api/stores").json()["stores"]
        assert all(s["in_seattle_city"] for s in stores)
        walmart = next(s for s in stores if s["slug"] == "walmart")
        assert walmart["fulfillment_mode"] == "delivery"

        # Non-Seattle store ZIP should be rejected in Seattle-only mode
        rejected = client.post(
            "/api/stores",
            json={"name": "Bellevue Grocer", "zip_code": "98004"},
        )
        assert rejected.status_code == 400

        # In-store Seattle only basket excludes delivery-only Walmart
        in_store_basket = client.get("/api/shopping-list?in_store_only=true").json()
        assert in_store_basket["in_store_only"] is True
        plan_slugs = {s["store_slug"] for s in in_store_basket["multi_store_plan"]["stores"]}
        assert "walmart" not in plan_slugs


def test_variants_store_pack_sizes_promo_min_qty_and_sync(tmp_path: Path):
    with _make_client(tmp_path, auto_seed=False) as client:
        qfc = client.post("/api/stores", json={"name": "QFC", "zip_code": "98102"}).json()
        walmart = client.post(
            "/api/stores",
            json={"name": "Walmart", "zip_code": "98101", "fulfillment_mode": "delivery"},
        ).json()

        # Two sibling variants in the same product_group
        v1 = client.post(
            "/api/items/quick",
            json={
                "item": {
                    "name": "Sparkling Water 12-Pack",
                    "brand": "LaCroix",
                    "variant_label": "Lime 12-Pack",
                    "product_group": "LaCroix 12pk",
                    "category": "Beverages",
                    "unit_size": 144.0,
                    "unit_name": "fl oz",
                },
                "prices": [
                    {
                        "store_id": qfc["id"],
                        "regular_price": 6.49,
                        "sale_price": 4.00,
                        "promo_label": "3 for $12",
                        "promo_type": "multi_buy",
                        "promo_min_qty": 3,
                    },
                    {
                        "store_id": walmart["id"],
                        "regular_price": 4.98,
                        "listing_unit_size": 288.0,
                        "listing_unit_name": "fl oz",
                        "variant_note": "24-Pack bundle",
                    },
                ],
            },
        ).json()

        client.post(
            "/api/items/quick",
            json={
                "item": {
                    "name": "Sparkling Water Grapefruit 12-Pack",
                    "brand": "LaCroix",
                    "variant_label": "Pamplemousse 12-Pack",
                    "product_group": "LaCroix 12pk",
                    "category": "Beverages",
                    "unit_size": 144.0,
                    "unit_name": "fl oz",
                },
                "prices": [{"store_id": qfc["id"], "regular_price": 5.99}],
            },
        )

        detail = client.get(f"/api/items/{v1['id']}").json()
        assert len(detail["sibling_variants"]) == 1
        assert detail["best_unit_listing"]["store_name"] == "Walmart"
        assert detail["best_unit_listing"]["effective_package_display"] == "288 fl oz"

        # With qty=1, QFC's "3 for $12" promo_min_qty=3 is NOT met so Walmart ($4.98) beats QFC regular ($6.49)
        b1 = client.post("/api/shopping-list", json={"item_id": v1["id"], "quantity": 1}).json()
        assert b1["multi_store_plan"]["total"] == 4.98

        # With qty=3, QFC's "3 for $12" promo IS met ($4.00 x 3 = $12.00 < $4.98 x 3 = $14.94)
        b3 = client.patch(f"/api/shopping-list/{v1['id']}", json={"quantity": 3}).json()
        assert b3["multi_store_plan"]["total"] == 12.00

        # Live sync endpoint reports clearly when Kroger API keys are not set
        sync_res = client.post("/api/adapters/sync").json()
        assert sync_res["kroger_configured"] is False
        assert sync_res["serpapi_configured"] is False
        assert sync_res["updated_count"] == 0
        assert "sample data" in sync_res["message"].lower()


def test_serpapi_adapter_parsing_and_secret_masking(tmp_path: Path):
    adapter = SerpApiAdapter(api_key="test-key")
    walmart_parsed = adapter.parse_walmart_results(
        {
            "organic_results": [
                {
                    "us_item_id": "12345",
                    "title": "Fairlife Whole Milk, 52 fl oz",
                    "brand": "Fairlife",
                    "primary_offer": {"offer_price": 3.98, "was_price": 4.48},
                    "product_page_url": "https://www.walmart.com/ip/12345",
                }
            ]
        }
    )
    assert len(walmart_parsed) == 1
    assert walmart_parsed[0].regular_price == 4.48
    assert walmart_parsed[0].sale_price == 3.98
    assert walmart_parsed[0].unit_size == 52.0
    assert walmart_parsed[0].unit_name == "fl oz"

    shopping_parsed = adapter.parse_google_shopping_results(
        {
            "shopping_results": [
                {
                    "product_id": "abc",
                    "title": "Tillamook Sharp Cheddar 16 oz",
                    "source": "Safeway",
                    "extracted_price": 4.99,
                    "extracted_old_price": 7.99,
                    "tag": "Club Price",
                }
            ]
        }
    )
    assert len(shopping_parsed) == 1
    assert shopping_parsed[0]["store_name"] == "Safeway"
    assert shopping_parsed[0]["regular_price"] == 7.99
    assert shopping_parsed[0]["sale_price"] == 4.99

    with _make_client(tmp_path, auto_seed=True) as client:
        unconf = client.post("/api/adapters/serpapi/search", json={"query": "milk"}).json()
        assert unconf["configured"] is False

        cfg_res = client.put(
            "/api/adapters/config",
            json={"serpapi_api_key": "my-secret-serp-key"},
        )
        assert cfg_res.status_code == 200
        assert cfg_res.json()["settings"]["has_serpapi_key"] is True
        assert "my-secret-serp-key" not in cfg_res.text



