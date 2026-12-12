# CartWise

Cross-store grocery & product price tracker, deal finder, and smart basket optimizer for **QFC**, **Safeway**, **Walmart**, and custom stores.

Built as a **mobile-first Progressive Web App (PWA)** backed by **FastAPI + SQLite**, so it works smoothly on desktop browsers and phones on the same Wi-Fi (and can be installed to your phone's home screen).

## Features

- **Cross-Store Price Comparison**: Compare regular prices, sale/coupon/club prices, and normalized unit prices (`$/oz`, `$/fl oz`, `$/ea`) across QFC, Safeway, Walmart, and any custom retailer (Costco, Fred Meyer, Target, Trader Joe's, Best Buy, Amazon, etc.).
- **Better Deals & Alert Engine**: Ranks deals by discount %, cross-store spread savings, 30-day average drop, all-time lows, and your personal target price alerts.
- **Smart Basket Optimizer**: Compares the total cost of shopping at a single store vs. splitting your list across multiple stores, with a store-by-store pickup checklist.
- **30-Day Price History Charts**: Interactive SVG price trend charts per item across stores.
- **Pluggable Live Adapters**:
  - **Kroger / QFC Public API** (`developer.kroger.com`): Live QFC & Fred Meyer prices when you enter free client credentials.
  - **Product URL Extractor**: Pulls product name, brand, and price from public product URLs via JSON-LD / OpenGraph metadata.
  - **CSV Bulk Import & Export**: Round-trip spreadsheet import/export for your entire price book.

## Quick Start

```powershell
# 1. Create virtual environment & install dependencies
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# 2. (Optional) Configure .env for Kroger/QFC live API
copy .env.example .env

# 3. Run CartWise
python run.py
```

Open `http://localhost:8000` on your PC, or open the LAN URL printed in the terminal on your phone!

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```
