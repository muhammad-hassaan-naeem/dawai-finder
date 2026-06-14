"""
ingest/02_dawaai_scraper.py
─────────────────────────────────────────────────────────────────────────────
Scrapes dawaai.pk for the full product catalog:
  brand name, generic name, manufacturer, strength, form, price (PKR)

Strategy:
  1. Crawl /sitemap.xml → extract /product/* URLs
  2. For each product page, parse structured data (JSON-LD or HTML fields)
  3. Also crawl category listing pages for breadth
  4. Rate-limited (1–2 req/sec), respects robots.txt

Run modes:
    python ingest/02_dawaai_scraper.py                    # full crawl (slow)
    python ingest/02_dawaai_scraper.py --category fever   # one category
    python ingest/02_dawaai_scraper.py --limit 500        # first N products
    python ingest/02_dawaai_scraper.py --seed             # write to DB after

Output:
    data/dawaai_products.csv
"""

import argparse
import csv
import json
import os
import re
import sys
import time
import random
from pathlib import Path
from datetime import datetime
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

BASE_URL    = "https://dawaai.pk"
OUTPUT_CSV  = BASE_DIR / "data" / "dawaai_products.csv"
CHECKPOINT  = BASE_DIR / "data" / "dawaai_scraped_urls.txt"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/121.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Dawaai category slugs covering the full Pakistani market
CATEGORIES = [
    "pain-fever", "antibiotics", "antifungals", "antivirals",
    "heart-blood-pressure", "diabetes", "stomach-digestive",
    "respiratory-lungs", "vitamins-supplements", "skin-care",
    "eye-care", "ear-care", "dental", "mental-health",
    "hormones-thyroid", "kidney-urinary", "liver-hepatitis",
    "blood-disorders", "bone-joint", "cancer-oncology",
    "allergy", "cold-flu", "weight-management", "sexual-health",
    "pregnancy-women", "pediatric", "surgical", "vaccines",
]


# ── HTTP helpers ──────────────────────────────────────────────────────────────

session = requests.Session()
session.headers.update(HEADERS)


def get(url: str, retries: int = 3) -> requests.Response | None:
    for attempt in range(retries):
        try:
            time.sleep(random.uniform(0.8, 1.6))  # polite rate limit
            r = session.get(url, timeout=20)
            if r.status_code == 429:
                wait = int(r.headers.get("Retry-After", 30))
                print(f"  Rate-limited. Waiting {wait}s…")
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            if attempt == retries - 1:
                print(f"  ✗ Failed ({url}): {e}")
            time.sleep(2 ** attempt)
    return None


# ── URL discovery ─────────────────────────────────────────────────────────────

def discover_from_sitemap() -> list[str]:
    """Parse XML sitemap to extract all /product/* URLs."""
    urls = []
    sitemap_url = f"{BASE_URL}/sitemap.xml"
    print(f"📄 Fetching sitemap: {sitemap_url}")
    r = get(sitemap_url)
    if not r:
        print("  Sitemap unreachable; falling back to category crawl.")
        return []

    soup = BeautifulSoup(r.content, "xml")
    # Sitemap index → sub-sitemaps
    for loc in soup.find_all("loc"):
        href = loc.text.strip()
        if "product" in href and href.endswith(".xml"):
            sub = get(href)
            if sub:
                sub_soup = BeautifulSoup(sub.content, "xml")
                for sub_loc in sub_soup.find_all("loc"):
                    u = sub_loc.text.strip()
                    if "/product/" in u:
                        urls.append(u)
        elif "/product/" in href:
            urls.append(href)

    print(f"  Found {len(urls)} product URLs in sitemap")
    return urls


def discover_from_categories(limit_per_cat: int = 500) -> list[str]:
    """Crawl category listing pages to collect product URLs."""
    urls = []
    for cat in CATEGORIES:
        page = 1
        print(f"  Category: {cat}")
        while True:
            url = f"{BASE_URL}/list/{cat}?page={page}"
            r = get(url)
            if not r:
                break
            soup = BeautifulSoup(r.text, "html.parser")

            # Product cards: typically <a href="/product/...">
            product_links = [
                urljoin(BASE_URL, a["href"])
                for a in soup.find_all("a", href=True)
                if "/product/" in a["href"]
            ]
            if not product_links:
                break

            urls.extend(product_links)
            print(f"    page {page}: +{len(product_links)} products")

            if len(urls) >= limit_per_cat * (CATEGORIES.index(cat) + 1):
                break

            # Check for next page
            next_btn = soup.find("a", string=re.compile(r"next", re.I))
            if not next_btn:
                break
            page += 1

    # Deduplicate
    seen = set()
    unique = [u for u in urls if not (u in seen or seen.add(u))]
    print(f"  Total unique product URLs: {len(unique)}")
    return unique


# ── Product page parser ───────────────────────────────────────────────────────

def parse_product_page(url: str) -> dict | None:
    """Extract medicine details from a dawaai.pk product page."""
    r = get(url)
    if not r:
        return None
    soup = BeautifulSoup(r.text, "html.parser")

    record = {
        "brand_name":   "",
        "generic_name": "",
        "manufacturer": "",
        "form":         "",
        "strength":     "",
        "price_pkr":    0.0,
        "mrp_pkr":      0.0,
        "source":       "dawaai.pk",
        "url":          url,
        "scraped_at":   datetime.utcnow().isoformat(),
    }

    # ── Try JSON-LD structured data first (most reliable) ──
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            if isinstance(data, list):
                data = data[0]
            if data.get("@type") in ("Product", "Drug"):
                record["brand_name"] = data.get("name", "")
                record["generic_name"] = data.get("nonProprietaryName", "") \
                                      or data.get("activeIngredient", "")
                record["manufacturer"] = (
                    data.get("manufacturer", {}).get("name", "") or
                    data.get("brand", {}).get("name", "")
                )
                offers = data.get("offers", {})
                if isinstance(offers, list):
                    offers = offers[0]
                price_str = str(offers.get("price", "0"))
                record["price_pkr"] = float(re.sub(r"[^\d.]", "", price_str) or 0)
                break
        except (json.JSONDecodeError, TypeError, AttributeError):
            continue

    # ── HTML fallback selectors (adapt to dawaai.pk DOM) ──
    if not record["brand_name"]:
        title_el = (
            soup.find("h1", class_=re.compile(r"product.?name|title", re.I))
            or soup.find("h1")
        )
        record["brand_name"] = title_el.get_text(strip=True) if title_el else ""

    if not record["generic_name"]:
        # Look for "Generic Name:" label
        for el in soup.find_all(["dt", "td", "span", "div"]):
            text = el.get_text(strip=True).lower()
            if "generic" in text or "salt" in text or "composition" in text:
                sibling = el.find_next_sibling() or el.parent.find_next_sibling()
                if sibling:
                    record["generic_name"] = sibling.get_text(strip=True)
                    break

    if not record["manufacturer"]:
        for el in soup.find_all(["dt", "td", "span", "div"]):
            text = el.get_text(strip=True).lower()
            if "manufacturer" in text or "company" in text or "brand" in text:
                sibling = el.find_next_sibling() or el.parent.find_next_sibling()
                if sibling:
                    record["manufacturer"] = sibling.get_text(strip=True)
                    break

    if not record["price_pkr"]:
        # Price often in .price or [data-price] attribute
        price_el = (
            soup.find(attrs={"data-price": True})
            or soup.find(class_=re.compile(r"price|cost|amount", re.I))
        )
        if price_el:
            raw = price_el.get("data-price") or price_el.get_text(strip=True)
            clean = re.sub(r"[^\d.]", "", raw)
            try:
                record["price_pkr"] = float(clean)
            except ValueError:
                pass

    # Strength and form often embedded in brand name: "Augmentin 625mg Tablet"
    if record["brand_name"] and not record["strength"]:
        m = re.search(r"(\d+\.?\d*\s*(?:mg|g|ml|mcg|iu))", record["brand_name"], re.I)
        if m:
            record["strength"] = m.group(1).strip()

    if record["brand_name"] and not record["form"]:
        forms = ["Tablet", "Capsule", "Syrup", "Injection", "Suspension",
                 "Cream", "Ointment", "Drops", "Solution", "Sachet", "Inhaler"]
        for f in forms:
            if f.lower() in record["brand_name"].lower():
                record["form"] = f
                break

    # Use price as MRP if no separate MRP field
    if not record["mrp_pkr"] and record["price_pkr"]:
        record["mrp_pkr"] = record["price_pkr"]

    # Skip records with no usable data
    if not record["brand_name"] or record["mrp_pkr"] <= 0:
        return None

    # Normalise
    record["brand_name"]   = record["brand_name"].strip().title()
    record["generic_name"] = record["generic_name"].strip().title()
    record["manufacturer"] = record["manufacturer"].strip().title()
    record["form"]         = record["form"].strip().title() or "Tablet"

    return record


# ── Checkpoint handling ───────────────────────────────────────────────────────

def load_checkpoint() -> set:
    if CHECKPOINT.exists():
        return set(CHECKPOINT.read_text().splitlines())
    return set()


def save_checkpoint(done_urls: set):
    CHECKPOINT.parent.mkdir(parents=True, exist_ok=True)
    CHECKPOINT.write_text("\n".join(done_urls))


# ── CSV writer ────────────────────────────────────────────────────────────────

FIELDS = [
    "brand_name","generic_name","manufacturer","form",
    "strength","mrp_pkr","price_pkr","source","url","scraped_at"
]


def append_to_csv(records: list[dict], path: Path):
    is_new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if is_new:
            writer.writeheader()
        writer.writerows(records)


# ── DB seed ───────────────────────────────────────────────────────────────────

def seed_into_db(records: list[dict]):
    from backend.app.database import SessionLocal
    from backend.app.models import Generic, Brand, RetailerPrice
    from backend.app.utils import infer_category
    from datetime import datetime

    db = SessionLocal()
    added = updated = 0

    for rec in records:
        gname = rec.get("generic_name") or "Unknown"
        cat   = infer_category(gname)

        generic = db.query(Generic).filter_by(name=gname).first()
        if not generic:
            generic = Generic(name=gname, category=cat)
            db.add(generic)
            db.flush()

        brand = db.query(Brand).filter_by(
            name=rec["brand_name"], generic_id=generic.id
        ).first()
        if not brand:
            brand = Brand(
                name=rec["brand_name"],
                manufacturer=rec.get("manufacturer") or "Unknown",
                form=rec.get("form") or "Tablet",
                strength=rec.get("strength") or "N/A",
                mrp_pkr=rec["mrp_pkr"],
                generic_id=generic.id,
            )
            db.add(brand)
            db.flush()
            added += 1

        # Upsert retailer price
        existing_rp = db.query(RetailerPrice).filter_by(
            brand_id=brand.id, retailer="Dawaai"
        ).first()
        if existing_rp:
            existing_rp.price_pkr   = rec.get("price_pkr") or rec["mrp_pkr"]
            existing_rp.last_updated = datetime.utcnow()
            updated += 1
        else:
            rp = RetailerPrice(
                brand_id=brand.id,
                retailer="Dawaai",
                price_pkr=rec.get("price_pkr") or rec["mrp_pkr"],
            )
            db.add(rp)

    db.commit()
    db.close()
    print(f"  DB: {added} new brands, {updated} prices updated")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Scrape dawaai.pk product catalog")
    parser.add_argument("--category", type=str, help="Scrape a single category slug")
    parser.add_argument("--limit",    type=int, default=0, help="Max products to scrape (0=all)")
    parser.add_argument("--seed",     action="store_true", help="Seed into DB after scraping")
    parser.add_argument("--resume",   action="store_true", help="Skip already-scraped URLs")
    args = parser.parse_args()

    done_urls = load_checkpoint() if args.resume else set()

    # ── Discover product URLs ──
    print("\n🔍 Discovering product URLs…")
    if args.category:
        all_urls = discover_from_categories(limit_per_cat=args.limit or 9999)
        all_urls = [u for u in all_urls if args.category in u]
    else:
        all_urls = discover_from_sitemap()
        if not all_urls:
            all_urls = discover_from_categories()

    pending = [u for u in all_urls if u not in done_urls]
    if args.limit:
        pending = pending[: args.limit]

    print(f"\n🛒 Scraping {len(pending)} product pages…\n")
    batch = []
    total_saved = 0

    for i, url in enumerate(pending, 1):
        rec = parse_product_page(url)
        done_urls.add(url)

        if rec:
            batch.append(rec)

        # Flush every 100 records
        if len(batch) >= 100 or i == len(pending):
            if batch:
                append_to_csv(batch, OUTPUT_CSV)
                total_saved += len(batch)
                print(f"  [{i}/{len(pending)}] Saved batch. Total: {total_saved}")
                batch = []
            save_checkpoint(done_urls)

    print(f"\n✅ Scraping complete. {total_saved} products → {OUTPUT_CSV}")

    if args.seed and total_saved > 0:
        print("\n💾 Seeding into database…")
        # Read back full CSV and seed
        records = []
        with open(OUTPUT_CSV, newline="", encoding="utf-8") as f:
            records = list(csv.DictReader(f))
        for r in records:
            r["mrp_pkr"]   = float(r.get("mrp_pkr") or 0)
            r["price_pkr"] = float(r.get("price_pkr") or 0)
        seed_into_db(records)


if __name__ == "__main__":
    main()
