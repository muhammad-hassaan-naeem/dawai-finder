"""
ingest/01_drap_pdf_parser.py
─────────────────────────────────────────────────────────────────────────────
Downloads and parses DRAP monthly Maximum Retail Price (MRP) PDF lists.

DRAP publishes price lists at:
  https://www.dra.gov.pk/tag/costing_pricing/

Each PDF contains tables with columns like:
  Brand Name | Generic Name | Manufacturer | Strength | Form | MRP (PKR)

Usage:
    python ingest/01_drap_pdf_parser.py                 # latest month
    python ingest/01_drap_pdf_parser.py --all           # all available months
    python ingest/01_drap_pdf_parser.py --pdf path.pdf  # parse local PDF
    python ingest/01_drap_pdf_parser.py --seed          # write results to DB
"""

import argparse
import csv
import os
import re
import sys
import time
from pathlib import Path
from datetime import datetime

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

try:
    import pdfplumber
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    print("⚠  pdfplumber not installed. Run: pip install pdfplumber")

DRAP_PRICING_URL = "https://www.dra.gov.pk/tag/costing_pricing/"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
}
DOWNLOAD_DIR = BASE_DIR / "data" / "drap_pdfs"
OUTPUT_CSV   = BASE_DIR / "data" / "drap_mrp_parsed.csv"


# ── PDF link discovery ────────────────────────────────────────────────────────

def discover_pdf_links(max_pages: int = 5) -> list[dict]:
    """Scrape DRAP pricing tag pages to collect monthly PDF URLs."""
    links = []
    url = DRAP_PRICING_URL
    for page_num in range(1, max_pages + 1):
        print(f"  Fetching index page {page_num}: {url}")
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
        except Exception as e:
            print(f"  ✗ Failed: {e}")
            break

        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.lower().endswith(".pdf") and (
                "price" in href.lower() or "mrp" in href.lower()
                or "cpi" in href.lower() or "costing" in href.lower()
            ):
                links.append({"url": href, "text": a.get_text(strip=True)})

        # Pagination — look for "Next" link
        next_link = soup.find("a", string=re.compile(r"next", re.I))
        if not next_link:
            break
        url = next_link["href"]
        time.sleep(0.8)

    # Deduplicate by URL
    seen = set()
    unique = []
    for item in links:
        if item["url"] not in seen:
            seen.add(item["url"])
            unique.append(item)
    print(f"  Found {len(unique)} unique DRAP price PDFs")
    return unique


# ── PDF download ──────────────────────────────────────────────────────────────

def download_pdf(url: str, dest_dir: Path) -> Path | None:
    """Download a PDF, return local path."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    fname = url.split("/")[-1].split("?")[0] or "drap_prices.pdf"
    dest = dest_dir / fname
    if dest.exists():
        print(f"  ↩  Already downloaded: {fname}")
        return dest
    try:
        r = requests.get(url, headers=HEADERS, timeout=30, stream=True)
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(65536):
                f.write(chunk)
        print(f"  ✓  Downloaded: {fname} ({dest.stat().st_size // 1024} KB)")
        return dest
    except Exception as e:
        print(f"  ✗  Failed to download {url}: {e}")
        return None


# ── PDF parsing ───────────────────────────────────────────────────────────────

# Common column name patterns in DRAP PDFs (they vary slightly each month)
BRAND_COLS    = {"brand", "brand name", "product name", "trade name", "name of product"}
GENERIC_COLS  = {"generic", "generic name", "composition", "active ingredient", "salt"}
MFR_COLS      = {"manufacturer", "mah", "market authorization holder", "company"}
STRENGTH_COLS = {"strength", "potency", "concentration", "dose"}
FORM_COLS     = {"dosage form", "form", "formulation"}
MRP_COLS      = {"mrp", "price", "retail price", "maximum retail price", "pkr", "rate"}


def _match_col(header: str, patterns: set) -> bool:
    h = header.lower().strip()
    return any(p in h for p in patterns)


def parse_drap_pdf(pdf_path: Path) -> list[dict]:
    """Extract medicine records from a DRAP price list PDF."""
    if not PDF_AVAILABLE:
        return []

    records = []
    print(f"  Parsing: {pdf_path.name}")

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, 1):
            tables = page.extract_tables()
            for table in tables:
                if not table or len(table) < 2:
                    continue

                # Try to identify header row (first row with recognisable columns)
                header_idx = None
                col_map = {}
                for i, row in enumerate(table[:4]):  # header usually in first 4 rows
                    if row is None:
                        continue
                    cells = [str(c or "").strip() for c in row]
                    found = {}
                    for j, cell in enumerate(cells):
                        if _match_col(cell, BRAND_COLS):    found["brand"]    = j
                        if _match_col(cell, GENERIC_COLS):  found["generic"]  = j
                        if _match_col(cell, MFR_COLS):      found["mfr"]      = j
                        if _match_col(cell, STRENGTH_COLS): found["strength"] = j
                        if _match_col(cell, FORM_COLS):     found["form"]     = j
                        if _match_col(cell, MRP_COLS):      found["mrp"]      = j
                    if "brand" in found and "mrp" in found:
                        header_idx = i
                        col_map = found
                        break

                if header_idx is None:
                    continue  # couldn't identify columns in this table

                for row in table[header_idx + 1:]:
                    if not row:
                        continue
                    cells = [str(c or "").strip() for c in row]
                    if len(cells) <= max(col_map.values()):
                        continue

                    brand   = cells[col_map.get("brand", 0)]
                    generic = cells[col_map.get("generic", 1)] if "generic" in col_map else ""
                    mfr     = cells[col_map.get("mfr", 2)]     if "mfr"     in col_map else ""
                    strength= cells[col_map.get("strength",3)] if "strength" in col_map else ""
                    form    = cells[col_map.get("form", 4)]     if "form"    in col_map else ""
                    mrp_raw = cells[col_map.get("mrp", 5)]

                    if not brand or brand.lower() in {"brand name", "product", "name", "-", ""}:
                        continue

                    # Clean MRP: strip Rs, commas, spaces
                    mrp_clean = re.sub(r"[^\d.]", "", mrp_raw)
                    try:
                        mrp = float(mrp_clean)
                    except ValueError:
                        continue
                    if mrp <= 0 or mrp > 500_000:
                        continue

                    records.append({
                        "brand_name":   brand.title(),
                        "generic_name": normalize_generic(generic),
                        "manufacturer": mfr.title(),
                        "form":         normalize_form(form),
                        "strength":     normalize_strength(strength),
                        "mrp_pkr":      mrp,
                        "source":       f"DRAP_{pdf_path.stem}",
                        "scraped_at":   datetime.utcnow().isoformat(),
                    })

    print(f"    → Extracted {len(records)} records")
    return records


# ── Normalization helpers ─────────────────────────────────────────────────────

def normalize_generic(raw: str) -> str:
    """Title-case, collapse whitespace, drop trailing junk."""
    raw = re.sub(r"\s+", " ", raw.strip())
    raw = re.sub(r"\s*[\(\[].*?[\)\]]", "", raw)  # remove parenthetical notes
    return raw.title()


def normalize_form(raw: str) -> str:
    raw = raw.strip().title()
    mapping = {
        "Tab": "Tablet", "Tabs": "Tablet", "Cap": "Capsule", "Caps": "Capsule",
        "Syr": "Syrup", "Inj": "Injection", "Susp": "Suspension",
        "Oint": "Ointment", "Crm": "Cream", "Sol": "Solution", "Drp": "Drops",
    }
    return mapping.get(raw, raw) if raw else "Tablet"


def normalize_strength(raw: str) -> str:
    # Extract first strength expression: 500mg, 5ml, 1g, 250mcg etc.
    m = re.search(r"(\d+\.?\d*\s*(?:mg|g|ml|mcg|iu|%|unit|meq))", raw, re.I)
    return m.group(1).strip() if m else raw.strip()


# ── CSV output ────────────────────────────────────────────────────────────────

def save_to_csv(records: list[dict], path: Path):
    if not records:
        print("No records to save.")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["brand_name","generic_name","manufacturer","form","strength","mrp_pkr","source","scraped_at"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(records)
    print(f"\n✅ Saved {len(records)} records → {path}")


# ── DB seed ───────────────────────────────────────────────────────────────────

def seed_into_db(records: list[dict]):
    """Upsert parsed DRAP records into the SQLite database."""
    from backend.app.database import SessionLocal
    from backend.app.models import Generic, Brand

    db = SessionLocal()
    added = skipped = 0

    for rec in records:
        gname = rec["generic_name"] or "Unknown"
        cat   = infer_category(gname)

        generic = db.query(Generic).filter_by(name=gname).first()
        if not generic:
            generic = Generic(name=gname, category=cat)
            db.add(generic)
            db.flush()

        existing = db.query(Brand).filter_by(
            name=rec["brand_name"], generic_id=generic.id
        ).first()
        if existing:
            existing.mrp_pkr = rec["mrp_pkr"]  # update price
            skipped += 1
        else:
            brand = Brand(
                name=rec["brand_name"],
                manufacturer=rec["manufacturer"] or "Unknown",
                form=rec["form"] or "Tablet",
                strength=rec["strength"] or "N/A",
                mrp_pkr=rec["mrp_pkr"],
                generic_id=generic.id,
            )
            db.add(brand)
            added += 1

    db.commit()
    db.close()
    print(f"  DB: {added} new brands added, {skipped} prices updated")


def infer_category(generic_name: str) -> str:
    """Rough therapeutic category from generic name keywords."""
    g = generic_name.lower()
    rules = [
        (["cillin", "mycin", "oxacin", "floxacin", "cycline", "azithro",
          "clav", "cefixime", "ceftriaxone", "metronidazole"], "Antibiotic"),
        (["paracetamol", "ibuprofen", "aspirin", "tramadol", "codeine"], "Analgesic"),
        (["statin", "atorva", "simva", "rosuvastatin", "lovastatin"],    "Statin"),
        (["metformin", "gliben", "glimep", "insulin", "sitagliptin"],    "Antidiabetic"),
        (["amlodipine", "losartan", "atenolol", "ramipril", "valsartan"],"Antihypertensive"),
        (["omeprazole", "pantoprazole", "lansoprazole", "esomeprazole"], "Proton Pump Inhibitor"),
        (["cetirizine", "loratadine", "fexofenadine", "chlorphenamine"], "Antihistamine"),
        (["diclofenac", "naproxen", "celecoxib", "ketoprofen"],          "NSAID"),
        (["salbutamol", "budesonide", "fluticasone", "montelukast"],     "Respiratory"),
        (["fluoxetine", "sertraline", "alprazolam", "diazepam"],         "Psychotropic"),
        (["azathioprine", "prednisolone", "dexamethasone"],              "Corticosteroid"),
        (["warfarin", "heparin", "clopidogrel", "enoxaparin"],           "Anticoagulant"),
    ]
    for keywords, cat in rules:
        if any(k in g for k in keywords):
            return cat
    return "General"


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Parse DRAP MRP PDF price lists")
    parser.add_argument("--all",  action="store_true", help="Download all available months")
    parser.add_argument("--pdf",  type=str, help="Parse a specific local PDF file")
    parser.add_argument("--seed", action="store_true", help="Seed parsed data into SQLite DB")
    args = parser.parse_args()

    all_records = []

    if args.pdf:
        all_records = parse_drap_pdf(Path(args.pdf))

    else:
        print("🌐 Discovering DRAP price list PDFs…")
        pdf_links = discover_pdf_links(max_pages=3 if args.all else 1)

        for item in pdf_links:
            local = download_pdf(item["url"], DOWNLOAD_DIR)
            if local:
                recs = parse_drap_pdf(local)
                all_records.extend(recs)
                time.sleep(0.5)

    if not all_records:
        print("No records extracted. Check PDF structure or network access.")
        return

    # Deduplicate by (brand_name, generic_name)
    seen = set()
    unique = []
    for r in all_records:
        key = (r["brand_name"].lower(), r["generic_name"].lower())
        if key not in seen:
            seen.add(key)
            unique.append(r)

    print(f"\n📊 Total unique records: {len(unique)}")
    save_to_csv(unique, OUTPUT_CSV)

    if args.seed:
        print("\n💾 Seeding into database…")
        seed_into_db(unique)


if __name__ == "__main__":
    main()
