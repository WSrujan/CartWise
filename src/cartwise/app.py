"""FastAPI backend for CartWise cross-store price & deal tracker."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from cartwise.adapters.csv_io import export_catalog_csv, import_catalog_csv
from cartwise.adapters.kroger import KrogerAdapter
from cartwise.adapters.serpapi import SerpApiAdapter
from cartwise.adapters.url_extractor import fetch_and_extract_url
from cartwise.config import Settings, get_settings
from cartwise.db import db_session, init_db
from cartwise.models import (
    AdapterConfigUpdate,
    AdapterSearchRequest,
    ItemCreate,
    ItemUpdate,
    PriceRecordCreate,
    QuickTrackItemCreate,
    SerpSearchRequest,
    ShoppingListAdd,
    ShoppingListUpdate,
    StoreCreate,
    StoreUpdate,
    UrlExtractRequest,
)
from cartwise.seed import seed_database_if_empty
from cartwise.seattle import SEATTLE_NEIGHBORHOODS, SEATTLE_STORE_PRESETS, is_seattle_zip, neighborhood_for_zip
from cartwise.services.catalog import (
    create_item,
    create_store,
    delete_item,
    get_dashboard_summary,
    get_item_detail,
    list_items,
    list_stores,
    update_item,
    update_store,
    upsert_store_price,
)
from cartwise.services.deals import optimize_shopping_list


STATIC_DIR = Path(__file__).resolve().parent / "static"


def _get_app_settings_map(conn) -> dict[str, str]:
    rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


def _build_kroger_adapter(settings: Settings, db_settings: dict[str, str]) -> KrogerAdapter:
    return KrogerAdapter(
        client_id=db_settings.get("kroger_client_id") or settings.kroger_client_id,
        client_secret=db_settings.get("kroger_client_secret") or settings.kroger_client_secret,
        chain=db_settings.get("kroger_chain") or settings.kroger_chain,
    )


def _build_serp_adapter(settings: Settings, db_settings: dict[str, str]) -> SerpApiAdapter:
    return SerpApiAdapter(
        api_key=db_settings.get("serpapi_api_key") or settings.serpapi_api_key,
    )


def create_app(settings: Settings | None = None, auto_seed: bool = True) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db(cfg.db_path)
        if auto_seed:
            seed_database_if_empty(cfg.db_path)
        yield

    app = FastAPI(
        title="CartWise API",
        version="0.1.0",
        description="Track prices and find better deals across QFC, Safeway, Walmart, and custom stores.",
        lifespan=lifespan,
    )
    app.state.settings = cfg

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/manifest.json", include_in_schema=False)
    def serve_manifest():
        return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")

    @app.get("/sw.js", include_in_schema=False)
    def serve_sw():
        return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")

    @app.get("/api/health")
    def health():
        with db_session(cfg.db_path) as conn:
            items_count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
            stores_count = conn.execute("SELECT COUNT(*) FROM stores WHERE is_active = 1").fetchone()[0]
        return {"status": "ok", "items": items_count, "active_stores": stores_count}

    @app.get("/api/dashboard")
    def dashboard():
        with db_session(cfg.db_path) as conn:
            return get_dashboard_summary(conn)

    @app.get("/api/seattle/info")
    def api_seattle_info():
        return {
            "city": "Seattle, WA",
            "neighborhoods": SEATTLE_NEIGHBORHOODS,
            "presets": SEATTLE_STORE_PRESETS,
        }

    # --- Stores ---
    @app.get("/api/stores")
    def api_list_stores(active_only: bool = False):
        with db_session(cfg.db_path) as conn:
            return {"stores": list_stores(conn, active_only=active_only)}

    @app.post("/api/stores", status_code=201)
    def api_create_store(payload: StoreCreate):
        with db_session(cfg.db_path) as conn:
            db_settings = _get_app_settings_map(conn)
            seattle_only = db_settings.get("seattle_only_mode", "true").lower() == "true"
            if seattle_only and not is_seattle_zip(payload.zip_code):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Seattle-only mode is active: ZIP {payload.zip_code} is outside Seattle city limits. "
                        "Use a Seattle ZIP (e.g. 98101–98199) or disable Seattle-only mode in Stores & APIs."
                    ),
                )
            return create_store(conn, payload)

    @app.patch("/api/stores/{store_id}")
    def api_update_store(store_id: int, payload: StoreUpdate):
        with db_session(cfg.db_path) as conn:
            updated = update_store(conn, store_id, payload)
            if not updated:
                raise HTTPException(status_code=404, detail="Store not found")
            return updated

    # --- Items & Prices ---
    @app.get("/api/items")
    def api_list_items(
        search: str = "",
        category: str = "",
        store: str = "",
        deals_only: bool = False,
        favorites_only: bool = False,
        alerts_only: bool = False,
        in_store_only: bool = False,
        sort_by: str = Query(default="deal_score", pattern="^(deal_score|lowest_price|biggest_savings|name)$"),
    ):
        with db_session(cfg.db_path) as conn:
            items = list_items(
                conn,
                search=search,
                category=category,
                store_slug=store,
                deals_only=deals_only,
                favorites_only=favorites_only,
                alerts_only=alerts_only,
                in_store_only=in_store_only,
                sort_by=sort_by,
            )
            return {"items": items, "count": len(items)}

    @app.post("/api/items", status_code=201)
    def api_create_item(payload: ItemCreate):
        with db_session(cfg.db_path) as conn:
            return create_item(conn, payload)

    @app.post("/api/items/quick", status_code=201)
    def api_quick_create_item(payload: QuickTrackItemCreate):
        with db_session(cfg.db_path) as conn:
            created = create_item(conn, payload.item)
            for price in payload.prices:
                upsert_store_price(conn, created["id"], price)
            return get_item_detail(conn, created["id"])

    @app.get("/api/items/{item_id}")
    def api_get_item(item_id: int):
        with db_session(cfg.db_path) as conn:
            item = get_item_detail(conn, item_id)
            if not item:
                raise HTTPException(status_code=404, detail="Item not found")
            return item

    @app.patch("/api/items/{item_id}")
    def api_update_item(item_id: int, payload: ItemUpdate):
        with db_session(cfg.db_path) as conn:
            updated = update_item(conn, item_id, payload)
            if not updated:
                raise HTTPException(status_code=404, detail="Item not found")
            return updated

    @app.delete("/api/items/{item_id}")
    def api_delete_item(item_id: int):
        with db_session(cfg.db_path) as conn:
            ok = delete_item(conn, item_id)
            if not ok:
                raise HTTPException(status_code=404, detail="Item not found")
            return {"deleted": True}

    @app.post("/api/items/{item_id}/prices")
    def api_upsert_price(item_id: int, payload: PriceRecordCreate):
        with db_session(cfg.db_path) as conn:
            updated = upsert_store_price(conn, item_id, payload)
            if not updated:
                raise HTTPException(status_code=404, detail="Item or store not found")
            return updated

    # --- Shopping List & Basket Optimizer ---
    @app.get("/api/shopping-list")
    def api_get_shopping_list(in_store_only: bool = False):
        with db_session(cfg.db_path) as conn:
            return optimize_shopping_list(conn, in_store_only=in_store_only)

    @app.post("/api/shopping-list", status_code=201)
    def api_add_to_shopping_list(payload: ShoppingListAdd):
        now = datetime.now(timezone.utc).isoformat()
        with db_session(cfg.db_path) as conn:
            item = conn.execute("SELECT id FROM items WHERE id = ?", (payload.item_id,)).fetchone()
            if not item:
                raise HTTPException(status_code=404, detail="Item not found")
            conn.execute(
                """
                INSERT INTO shopping_list_items (item_id, quantity, checked, added_at)
                VALUES (?, ?, 0, ?)
                ON CONFLICT(item_id) DO UPDATE SET quantity = excluded.quantity, checked = 0
                """,
                (payload.item_id, payload.quantity, now),
            )
            return optimize_shopping_list(conn)

    @app.patch("/api/shopping-list/{item_id}")
    def api_update_shopping_list(item_id: int, payload: ShoppingListUpdate):
        with db_session(cfg.db_path) as conn:
            row = conn.execute("SELECT * FROM shopping_list_items WHERE item_id = ?", (item_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Item not in shopping list")
            qty = payload.quantity if payload.quantity is not None else row["quantity"]
            checked = (1 if payload.checked else 0) if payload.checked is not None else row["checked"]
            conn.execute(
                "UPDATE shopping_list_items SET quantity = ?, checked = ? WHERE item_id = ?",
                (qty, checked, item_id),
            )
            return optimize_shopping_list(conn)

    @app.delete("/api/shopping-list/{item_id}")
    def api_remove_shopping_list(item_id: int):
        with db_session(cfg.db_path) as conn:
            conn.execute("DELETE FROM shopping_list_items WHERE item_id = ?", (item_id,))
            return optimize_shopping_list(conn)

    # --- Adapters, URL Extractor & CSV ---
    @app.get("/api/adapters/status")
    def api_adapters_status():
        with db_session(cfg.db_path) as conn:
            db_settings = _get_app_settings_map(conn)
        kroger = _build_kroger_adapter(cfg, db_settings)
        k_status = kroger.status()
        serp = _build_serp_adapter(cfg, db_settings)
        s_status = serp.status()
        default_zip = db_settings.get("default_zip") or cfg.default_zip
        seattle_only = db_settings.get("seattle_only_mode", "true").lower() == "true"
        return {
            "settings": {
                "default_zip": default_zip,
                "neighborhood": neighborhood_for_zip(default_zip),
                "seattle_only_mode": seattle_only,
                "kroger_chain": db_settings.get("kroger_chain") or cfg.kroger_chain,
                "kroger_location_id": db_settings.get("kroger_location_id", ""),
                "kroger_client_id": db_settings.get("kroger_client_id") or cfg.kroger_client_id,
                "has_kroger_secret": bool(db_settings.get("kroger_client_secret") or cfg.kroger_client_secret),
                "has_serpapi_key": bool(db_settings.get("serpapi_api_key") or cfg.serpapi_api_key),
            },
            "adapters": [
                {
                    "key": k_status.key,
                    "name": k_status.name,
                    "stores_supported": k_status.stores_supported,
                    "configured": k_status.configured,
                    "mode": k_status.mode,
                    "description": k_status.description,
                    "setup_hint": k_status.setup_hint,
                },
                {
                    "key": s_status.key,
                    "name": s_status.name,
                    "stores_supported": s_status.stores_supported,
                    "configured": s_status.configured,
                    "mode": s_status.mode,
                    "description": s_status.description,
                    "setup_hint": s_status.setup_hint,
                },
                {
                    "key": "url_extractor",
                    "name": "Product URL Price Extractor",
                    "stores_supported": ["Any store URL with public JSON-LD / OpenGraph pricing"],
                    "configured": True,
                    "mode": "ready",
                    "description": "Paste a product URL to auto-extract title, brand, image, and price when accessible.",
                    "setup_hint": "Note: Safeway/Walmart may return HTTP 403 bot blocks; CartWise detects this cleanly and lets you save manually.",
                },
                {
                    "key": "csv_sync",
                    "name": "CSV Bulk Import / Export",
                    "stores_supported": ["All stores"],
                    "configured": True,
                    "mode": "ready",
                    "description": "Import or export your entire multi-store price book as a CSV spreadsheet.",
                    "setup_hint": "",
                },
            ],
        }

    @app.put("/api/adapters/config")
    def api_update_adapter_config(payload: AdapterConfigUpdate):
        now = datetime.now(timezone.utc).isoformat()
        updates = payload.model_dump(exclude_unset=True)
        with db_session(cfg.db_path) as conn:
            for k, v in updates.items():
                if v is None:
                    continue
                if k == "seattle_only_mode":
                    val = "true" if bool(v) else "false"
                else:
                    val = str(v).strip()
                    if k in ("kroger_client_secret", "serpapi_api_key") and val == "":
                        continue
                conn.execute(
                    """
                    INSERT INTO app_settings (key, value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                    """,
                    (k, val, now),
                )
        return api_adapters_status()

    @app.post("/api/adapters/kroger/search")
    async def api_kroger_search(payload: AdapterSearchRequest):
        with db_session(cfg.db_path) as conn:
            db_settings = _get_app_settings_map(conn)
        kroger = _build_kroger_adapter(cfg, db_settings)
        if not kroger.is_configured:
            return {
                "configured": False,
                "message": "Kroger/QFC API keys are not configured yet. Add free credentials in Settings to pull live QFC & Fred Meyer prices.",
                "products": [],
            }
        zip_code = payload.zip_code or db_settings.get("default_zip") or cfg.default_zip
        location_id = db_settings.get("kroger_location_id", "")
        try:
            products, loc_label = await kroger.search_products(
                payload.query,
                location_id=location_id,
                zip_code=zip_code,
                chain=payload.chain,
                limit=payload.limit,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Kroger API request failed: {exc}") from exc

        return {
            "configured": True,
            "location_label": loc_label,
            "products": [p.__dict__ for p in products],
        }

    @app.post("/api/adapters/serpapi/search")
    async def api_serpapi_search(payload: SerpSearchRequest):
        with db_session(cfg.db_path) as conn:
            db_settings = _get_app_settings_map(conn)
        serp = _build_serp_adapter(cfg, db_settings)
        if not serp.is_configured:
            return {
                "configured": False,
                "message": "SerpAPI key is not configured yet. Add a key in Stores & APIs to search live Walmart & Seattle stores.",
                "products": [],
            }
        try:
            if payload.engine == "walmart":
                products = await serp.search_walmart(payload.query, limit=payload.limit)
                return {
                    "configured": True,
                    "engine": "walmart",
                    "products": [p.__dict__ for p in products],
                }
            results = await serp.search_seattle_shopping(payload.query, limit=payload.limit)
            return {
                "configured": True,
                "engine": "google_shopping",
                "products": results,
            }
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"SerpAPI request failed: {exc}") from exc

    @app.post("/api/adapters/extract-url")
    async def api_extract_url(payload: UrlExtractRequest):
        try:
            data = await fetch_and_extract_url(payload.url)
            return data
        except Exception as exc:
            return {
                "url": payload.url,
                "blocked": True,
                "error": f"Could not fetch URL automatically ({exc}). Enter the item details & price manually.",
            }

    @app.post("/api/adapters/sync")
    async def api_sync_live_prices():
        with db_session(cfg.db_path) as conn:
            db_settings = _get_app_settings_map(conn)
            zip_code = db_settings.get("default_zip") or cfg.default_zip
            location_id = db_settings.get("kroger_location_id", "")
            rows = conn.execute(
                """
                SELECT sl.item_id, sl.store_id, sl.product_url, sl.external_product_id,
                       i.name AS item_name, i.upc, s.slug AS store_slug, s.adapter_type
                FROM store_listings sl
                JOIN items i ON i.id = sl.item_id
                JOIN stores s ON s.id = sl.store_id
                WHERE s.is_active = 1
                """
            ).fetchall()

        kroger = _build_kroger_adapter(cfg, db_settings)
        serp = _build_serp_adapter(cfg, db_settings)
        updated_count = 0
        blocked_urls: list[str] = []
        errors: list[str] = []

        # 1. Refresh Kroger/QFC listings if API credentials are configured
        if kroger.is_configured:
            kroger_rows = [r for r in rows if r["adapter_type"] == "kroger_api"][:15]
            for r in kroger_rows:
                query = r["upc"] or r["item_name"]
                try:
                    products, _ = await kroger.search_products(
                        query,
                        location_id=location_id,
                        zip_code=zip_code,
                        limit=1,
                    )
                    if products:
                        p = products[0]
                        with db_session(cfg.db_path) as conn:
                            upsert_store_price(
                                conn,
                                r["item_id"],
                                PriceRecordCreate(
                                    store_id=r["store_id"],
                                    regular_price=p.regular_price,
                                    sale_price=p.sale_price,
                                    promo_label=p.promo_label,
                                    promo_type="sale" if p.sale_price else "none",
                                    external_product_id=p.external_id,
                                    product_url=p.product_url,
                                    in_stock=p.in_stock,
                                    source="kroger_api",
                                ),
                            )
                        updated_count += 1
                except Exception as exc:
                    errors.append(f"{r['item_name']}: {exc}")

        # 2. Refresh Walmart listings via SerpAPI if API key is configured
        if serp.is_configured:
            walmart_rows = [r for r in rows if r["store_slug"] == "walmart"][:10]
            for r in walmart_rows:
                try:
                    products = await serp.search_walmart(r["item_name"], limit=1)
                    if products:
                        p = products[0]
                        with db_session(cfg.db_path) as conn:
                            upsert_store_price(
                                conn,
                                r["item_id"],
                                PriceRecordCreate(
                                    store_id=r["store_id"],
                                    regular_price=p.regular_price,
                                    sale_price=p.sale_price,
                                    promo_label=p.promo_label,
                                    promo_type="rollback" if p.sale_price else "none",
                                    external_product_id=p.external_id,
                                    product_url=p.product_url,
                                    in_stock=p.in_stock,
                                    source="serpapi_walmart",
                                ),
                            )
                        updated_count += 1
                except Exception as exc:
                    errors.append(f"{r['item_name']} (Walmart): {exc}")

        # 2. Refresh any listings that have a saved product_url
        url_rows = [r for r in rows if r["product_url"]]
        for r in url_rows[:10]:
            try:
                res = await fetch_and_extract_url(r["product_url"])
                if res.get("blocked"):
                    blocked_urls.append(r["product_url"])
                    continue
                if res.get("price"):
                    with db_session(cfg.db_path) as conn:
                        upsert_store_price(
                            conn,
                            r["item_id"],
                            PriceRecordCreate(
                                store_id=r["store_id"],
                                regular_price=float(res["price"]),
                                product_url=r["product_url"],
                                source="url_import",
                            ),
                        )
                    updated_count += 1
            except Exception as exc:
                errors.append(f"{r['item_name']}: {exc}")

        if not kroger.is_configured and not serp.is_configured and not url_rows:
            msg = (
                "No live API keys configured yet. Starter items use sample data. "
                "Add free Kroger/QFC keys or a SerpAPI key in Stores & APIs to pull live prices."
            )
        else:
            msg = f"Synced {updated_count} live listing(s)."
            if blocked_urls:
                msg += f" {len(blocked_urls)} URL(s) blocked automated fetch."

        return {
            "updated_count": updated_count,
            "kroger_configured": kroger.is_configured,
            "serpapi_configured": serp.is_configured,
            "url_candidates": len(url_rows),
            "blocked_urls": blocked_urls,
            "errors": errors,
            "message": msg,
        }

    @app.get("/api/export/csv")
    def api_export_csv():
        with db_session(cfg.db_path) as conn:
            csv_data = export_catalog_csv(conn)
        return PlainTextResponse(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="cartwise-prices.csv"'},
        )

    @app.post("/api/import/csv")
    async def api_import_csv(file: UploadFile = File(...)):
        raw = await file.read()
        text = raw.decode("utf-8-sig", errors="replace")
        with db_session(cfg.db_path) as conn:
            result = import_catalog_csv(conn, text)
        return result

    return app


app = create_app()
