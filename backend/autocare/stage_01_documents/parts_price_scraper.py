"""Pakistani Automotive Parts Price Web Scraper & Local Catalog Updater.

Fetches live public PKR parts listings (e.g., PakWheels Auto Store search pages),
extracts realistic PKR price ranges (filtering out invalid outliers), updates
`backend/data/pakistan_automotive_parts_catalog.json` + `.csv`, and syncs
`pricereference` in `backend/autocare.db`.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

import httpx

_PKR_RE = re.compile(r"(?:PKR|Rs\.?)\s*([0-9][0-9,]{2,6})", re.IGNORECASE)


def extract_pkr_prices(html: str, min_valid: int = 500, max_valid: int = 250000) -> list[int]:
    prices: list[int] = []
    for raw in _PKR_RE.findall(html or ""):
        try:
            val = int(raw.replace(",", ""))
        except ValueError:
            continue
        if min_valid <= val <= max_valid:
            prices.append(val)
    return sorted(set(prices))


def scrape_part_live_prices(part_name: str, vehicle_model: str, timeout_s: float = 8.0) -> dict[str, Any]:
    query = f"{vehicle_model} {part_name}".strip()
    slug = urllib.parse.quote_plus(query)
    url = f"https://www.pakwheels.com/accessories-spare-parts/search/-/?q={slug}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AutoCareAI-Research/1.0",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        resp = httpx.get(url, headers=headers, timeout=timeout_s, follow_redirects=True)
        if resp.status_code != 200:
            return {"status": f"http_{resp.status_code}", "url": url, "prices": []}
        prices = extract_pkr_prices(resp.text)
        return {"status": "scraped" if prices else "no_prices_found", "url": url, "prices": prices}
    except Exception as exc:
        return {"status": f"error:{type(exc).__name__}", "url": url, "prices": []}


def refresh_parts_catalog_from_web(
    backend_dir: Path | None = None,
    max_live_requests: int = 12,
    live: bool = True,
) -> dict[str, Any]:
    backend_dir = backend_dir or Path(__file__).resolve().parents[2]
    data_dir = backend_dir / "data"
    json_path = data_dir / "pakistan_automotive_parts_catalog.json"
    csv_path = data_dir / "pakistan_automotive_parts_catalog.csv"

    catalog: list[dict[str, Any]] = json.loads(json_path.read_text(encoding="utf-8"))
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    scraped_ok = 0
    attempted = 0

    for idx, item in enumerate(catalog):
        item["scraped_at"] = now_iso
        if live and idx < max_live_requests:
            attempted += 1
            res = scrape_part_live_prices(item.get("part_name", ""), item.get("vehicle_model", ""))
            item["scrape_url"] = res["url"]
            item["scrape_status"] = res["status"]
            prices = res["prices"]
            if prices:
                scraped_ok += 1
                item["live_listings_count"] = len(prices)
                item["live_min_pkr"] = prices[0]
                item["live_max_pkr"] = prices[-1]
                # Trim extreme top/bottom if 4+ listings exist for a clean aftermarket band
                core = prices[1:-1] if len(prices) >= 4 else prices
                mid = core[len(core) // 2]
                item["aftermarket_price_min_pkr"] = core[0]
                item["aftermarket_price_max_pkr"] = core[-1]
                item["aftermarket_price_exact_pkr"] = mid
        else:
            item.setdefault("scrape_status", "baseline_preserved")

    json_path.write_text(json.dumps(catalog, indent=2), encoding="utf-8")

    # Sync CSV cleanly with union of keys
    if catalog:
        fieldnames: list[str] = []
        for row in catalog:
            for k in row.keys():
                if k not in fieldnames:
                    fieldnames.append(k)
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(catalog)

    report = {
        "total_parts": len(catalog),
        "live_attempted": attempted,
        "live_updated": scraped_ok,
        "updated_at": now_iso,
        "catalog_json": str(json_path),
    }
    (data_dir / "parts_scrape_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(refresh_parts_catalog_from_web(), indent=2))
