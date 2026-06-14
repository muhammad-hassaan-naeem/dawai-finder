"""
ingest/03_kaggle_merge.py
─────────────────────────────────────────────────────────────────────────────
Downloads all available Pakistan medicine datasets from Kaggle and merges
them into a single clean CSV, deduplicating by (brand_name, strength).

Datasets targeted:
  1. muhammadabdullah222/pakistan-medicines-dataset
  2. mashinsp/pakistan-medicines-names-dataset
  3. talhasattar727/pakistan-pharmaceutical-dataset
  4. muhammadaashirirshad/pharmaceutical-product-pricing-and-availability-pk

Requirements:
  pip install kaggle pandas openpyxl
  Set KAGGLE_USERNAME and KAGGLE_KEY env vars (from kaggle.com > Account > API)
  OR place kaggle.json at ~/.kaggle/kaggle.json

Usage:
    python ingest/03_kaggle_merge.py                # download + merge
    python ingest/03_kaggle_merge.py --seed         # also load into DB
    python ingest/03_kaggle_merge.py --local ./csvs # merge local CSVs only
"""

import argparse
import csv
import os
import re
import sys
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

KAGGLE_DATASETS = [
    "muhammadabdullah222/pakistan-medicines-dataset",
    "mashinsp/pakistan-medicines-names-dataset",
    "talhasattar727/pakistan-pharmaceutical-dataset",
    "muhammadaashirirshad/pharmaceutical-product-pricing-and-availability-pk",
]

DOWNLOAD_DIR = BASE_DIR / "data" / "kaggle_raw"
OUTPUT_CSV   = BASE_DIR / "data" / "kaggle_merged.csv"


# ── Kaggle download ───────────────────────────────────────────────────────────

def download_datasets(dest: Path) -> list[Path]:
    """Download each Kaggle dataset and return paths to extracted CSV files."""
    try:
        import kaggle
    except ImportError:
        print("kaggle package not installed. Run: pip install kaggle")
        return []

    dest.mkdir(parents=True, exist_ok=True)
    csv_files = []

    for dataset_id in KAGGLE_DATASETS:
        slug = dataset_id.split("/")[1]
        target = dest / slug
        target.mkdir(exist_ok=True)

        print(f"⬇  Downloading: {dataset_id}")
        try:
            kaggle.api.dataset_download_files(
                dataset_id, path=str(target), unzip=True, quiet=False
            )
            # Find all CSV/Excel files in extracted folder
            for f in target.rglob("*"):
                if f.suffix.lower() in {".csv", ".xlsx", ".xls"}:
                    csv_files.append(f)
                    print(f"   → {f.name}")
        except Exception as e:
            print(f"   ✗ Failed: {e}")

    return csv_files


# ── Column normalisation map ──────────────────────────────────────────────────
# Maps various column names used across different datasets → our canonical names

COLUMN_ALIASES = {
    # brand_name
    "brand_name":    "brand_name",
    "brandname":     "brand_name",
    "medicine":      "brand_name",
    "medicine_name": "brand_name",
    "name":          "brand_name",
    "product_name":  "brand_name",
    "drug_name":     "brand_name",
    "trade_name":    "brand_name",

    # generic_name
    "generic_name":   "generic_name",
    "generic":        "generic_name",
    "salt":           "generic_name",
    "composition":    "generic_name",
    "active_ingredient": "generic_name",
    "formula":        "generic_name",
    "ingredient":     "generic_name",

    # manufacturer
    "manufacturer":   "manufacturer",
    "company":        "manufacturer",
    "mfr":            "manufacturer",
    "brand":          "manufacturer",
    "marketed_by":    "manufacturer",

    # form
    "dosage_form":    "form",
    "form":           "form",
    "type":           "form",
    "formulation":    "form",

    # strength
    "strength":       "strength",
    "dose":           "strength",
    "potency":        "strength",
    "concentration":  "strength",

    # price
    "mrp":            "mrp_pkr",
    "mrp_pkr":        "mrp_pkr",
    "price":          "mrp_pkr",
    "price_pkr":      "mrp_pkr",
    "retail_price":   "mrp_pkr",
    "pack_price":     "mrp_pkr",
    "cost":           "mrp_pkr",

    # category
    "category":       "category",
    "therapeutic_category": "category",
    "drug_class":     "category",
    "indication":     "category",
    "used_for":       "category",
}


def normalize_columns(headers: list[str]) -> dict:
    """Return {original_col_index: canonical_name} for known columns."""
    mapping = {}
    for i, h in enumerate(headers):
        key = h.strip().lower().replace(" ", "_").replace("-", "_")
        if key in COLUMN_ALIASES:
            canonical = COLUMN_ALIASES[key]
            if canonical not in mapping.values():  # first match wins
                mapping[i] = canonical
    return mapping


# ── File reader ───────────────────────────────────────────────────────────────

def read_file(path: Path) -> list[dict]:
    """Read CSV or Excel into list of raw dicts."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            with open(path, newline="", encoding="utf-8", errors="replace") as f:
                return list(csv.DictReader(f))
        elif suffix in {".xlsx", ".xls"}:
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                return []
            headers = [str(c or "").strip() for c in rows[0]]
            return [
                {headers[j]: str(v or "").strip() for j, v in enumerate(row)}
                for row in rows[1:]
                if any(v for v in row)
            ]
    except Exception as e:
        print(f"  ✗ Could not read {path.name}: {e}")
    return []


# ── Record normalization ──────────────────────────────────────────────────────

def normalize_record(raw: dict) -> dict | None:
    """Map raw dict to canonical schema; return None if unusable."""
    headers = list(raw.keys())
    col_map = normalize_columns(headers)
    # Invert: canonical → value
    canon = {}
    for idx, canonical in col_map.items():
        col_name = headers[idx]
        canon[canonical] = raw.get(col_name, "").strip()

    brand = canon.get("brand_name", "").strip()
    if not brand:
        return None

    # Clean MRP
    mrp_raw = canon.get("mrp_pkr", "0")
    mrp_clean = re.sub(r"[^\d.]", "", str(mrp_raw))
    try:
        mrp = float(mrp_clean) if mrp_clean else 0.0
    except ValueError:
        mrp = 0.0

    # Normalise strength
    strength_raw = canon.get("strength", "")
    m = re.search(r"(\d+\.?\d*\s*(?:mg|g|ml|mcg|iu|%|unit))", strength_raw, re.I)
    strength = m.group(1).strip() if m else strength_raw

    # Normalise form
    form_raw = canon.get("form", "").strip().title()
    form_map = {
        "Tab": "Tablet", "Tabs": "Tablet", "Cap": "Capsule", "Caps": "Capsule",
        "Syr": "Syrup", "Inj": "Injection", "Susp": "Suspension",
    }
    form = form_map.get(form_raw, form_raw) or "Tablet"

    return {
        "brand_name":   brand.title(),
        "generic_name": canon.get("generic_name", "").title(),
        "manufacturer": canon.get("manufacturer", "").title(),
        "form":         form,
        "strength":     strength,
        "mrp_pkr":      mrp,
        "category":     canon.get("category", ""),
        "source":       "kaggle",
    }


# ── Merge pipeline ────────────────────────────────────────────────────────────

def merge_files(files: list[Path]) -> list[dict]:
    all_records = []
    for f in files:
        raw_rows = read_file(f)
        print(f"  {f.name}: {len(raw_rows)} rows")
        for row in raw_rows:
            rec = normalize_record(row)
            if rec:
                all_records.append(rec)

    # Deduplicate by (brand_name.lower(), strength.lower())
    seen = {}
    unique = []
    for rec in all_records:
        key = (rec["brand_name"].lower(), rec["strength"].lower())
        if key not in seen:
            seen[key] = True
            unique.append(rec)
        else:
            # Keep the one with a higher MRP (more likely accurate)
            existing_idx = next(
                i for i, r in enumerate(unique)
                if (r["brand_name"].lower(), r["strength"].lower()) == key
            )
            if rec["mrp_pkr"] > unique[existing_idx]["mrp_pkr"]:
                unique[existing_idx] = rec

    print(f"\n📊 Merged: {len(all_records)} total → {len(unique)} unique records")
    return unique


def save_csv(records: list[dict], path: Path):
    if not records:
        return
    fields = ["brand_name","generic_name","manufacturer","form","strength","mrp_pkr","category","source"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(records)
    print(f"✅ Saved → {path}")


# ── DB seed ───────────────────────────────────────────────────────────────────

def seed_into_db(records: list[dict]):
    from backend.app.database import SessionLocal
    from backend.app.models import Generic, Brand
    from backend.app.utils import infer_category

    db = SessionLocal()
    added = skipped = 0

    for rec in records:
        gname = rec.get("generic_name") or "Unknown"
        cat   = rec.get("category") or infer_category(gname) or "General"

        generic = db.query(Generic).filter_by(name=gname).first()
        if not generic:
            generic = Generic(name=gname, category=cat)
            db.add(generic)
            db.flush()

        existing = db.query(Brand).filter_by(
            name=rec["brand_name"], generic_id=generic.id
        ).first()
        if existing:
            skipped += 1
            continue

        brand = Brand(
            name=rec["brand_name"],
            manufacturer=rec.get("manufacturer") or "Unknown",
            form=rec.get("form") or "Tablet",
            strength=rec.get("strength") or "N/A",
            mrp_pkr=rec["mrp_pkr"] or 1.0,
            generic_id=generic.id,
        )
        db.add(brand)
        added += 1

    db.commit()
    db.close()
    print(f"  DB: {added} added, {skipped} already existed")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Download and merge Kaggle Pakistan medicine datasets")
    parser.add_argument("--local", type=str, help="Path to folder with already-downloaded CSVs")
    parser.add_argument("--seed",  action="store_true", help="Seed merged data into DB")
    args = parser.parse_args()

    if args.local:
        local_dir = Path(args.local)
        files = list(local_dir.rglob("*.csv")) + list(local_dir.rglob("*.xlsx"))
        print(f"Using {len(files)} local files from {local_dir}")
    else:
        print("📦 Downloading Kaggle datasets…")
        files = download_datasets(DOWNLOAD_DIR)

    if not files:
        print("No files found. Check Kaggle credentials or use --local.")
        return

    print(f"\n🔀 Merging {len(files)} files…")
    records = merge_files(files)

    save_csv(records, OUTPUT_CSV)

    if args.seed:
        print("\n💾 Seeding into database…")
        seed_into_db(records)


if __name__ == "__main__":
    main()
