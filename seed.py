#!/usr/bin/env python3
"""
seed.py  —  Populate the database from the CSV files in data/

Run once before starting the server (or again to reset):
    python seed.py
"""
from collections import defaultdict
import csv
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from backend.app.database import SessionLocal, engine
from backend.app.models import Base, Brand, Generic, RetailerPrice
from backend.app.utils import normalize_name, parse_price


def _pick_matching_brand(candidates: list[Brand], price_pkr: float, manufacturer: str = "") -> Brand:
    if len(candidates) == 1:
        return candidates[0]
    if manufacturer:
        m_low = manufacturer.lower()
        exact_mfr = [b for b in candidates if b.manufacturer.strip().lower() == m_low]
        if exact_mfr:
            return exact_mfr[0]
    # Disambiguate duplicate brand names (e.g., Pregalin by Sun Pharma vs Hilton Pharma)
    # by preferring the brand whose MRP is >= price_pkr (within 5% tolerance) and closest to price_pkr.
    return min(
        candidates,
        key=lambda b: (0 if price_pkr <= b.mrp_pkr * 1.05 else 1, abs(b.mrp_pkr - price_pkr)),
    )


def seed():
    medicines_csv = os.path.join(BASE_DIR, "data", "sample_medicines.csv")
    retailers_csv = os.path.join(BASE_DIR, "data", "retailer_prices.csv")

    if not os.path.isfile(medicines_csv):
        print(f"✗ Missing required file: {medicines_csv}", file=sys.stderr)
        sys.exit(1)

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        print("Clearing existing data...")
        db.query(RetailerPrice).delete()
        db.query(Brand).delete()
        db.query(Generic).delete()
        db.commit()

        print("Seeding generics and brands...")
        generics_map: dict[str, Generic] = {}
        brand_identities: dict[tuple, Brand] = {}
        brands_by_name: dict[str, list[Brand]] = defaultdict(list)
        brand_count = 0
        skipped_brands = 0

        with open(medicines_csv, newline="", encoding="utf-8-sig") as f:
            for line_no, row in enumerate(csv.DictReader(f), start=2):
                gname = normalize_name(row.get("generic_name") or "")
                bname = normalize_name(row.get("brand_name") or "")
                cat = normalize_name(row.get("category") or "General") or "General"
                mfr = normalize_name(row.get("manufacturer") or "Unknown") or "Unknown"
                form = normalize_name(row.get("form") or "Tablet") or "Tablet"
                strength = normalize_name(row.get("strength") or "N/A") or "N/A"
                mrp = parse_price(row.get("mrp_pkr"))

                if not gname or not bname or mrp <= 0:
                    print(f"  ⚠ Skipping invalid medicine row {line_no}: {bname!r} / {gname!r}")
                    skipped_brands += 1
                    continue

                gkey = gname.lower()
                if gkey not in generics_map:
                    g = Generic(name=gname, category=cat)
                    db.add(g)
                    db.flush()
                    generics_map[gkey] = g

                ident = (generics_map[gkey].id, bname.lower(), mfr.lower(), form.lower(), strength.lower())
                if ident in brand_identities:
                    print(f"  ⚠ Skipping duplicate brand row {line_no}: {bname} ({mfr}, {form}, {strength})")
                    skipped_brands += 1
                    continue

                b = Brand(
                    name=bname,
                    manufacturer=mfr,
                    form=form,
                    strength=strength,
                    mrp_pkr=mrp,
                    generic_id=generics_map[gkey].id,
                )
                db.add(b)
                db.flush()
                brand_identities[ident] = b
                brands_by_name[bname.lower()].append(b)
                brand_count += 1

        db.commit()
        print(f"  ✓ {len(generics_map)} generics, {brand_count} brands" + (f" ({skipped_brands} skipped)" if skipped_brands else ""))

        print("Seeding retailer prices...")
        count = 0
        skipped_prices = 0
        seen_rp: set[tuple[int, str]] = set()

        if os.path.isfile(retailers_csv):
            with open(retailers_csv, newline="", encoding="utf-8-sig") as f:
                for line_no, row in enumerate(csv.DictReader(f), start=2):
                    bname = normalize_name(row.get("brand_name") or "")
                    retailer = normalize_name(row.get("retailer") or "")
                    price = parse_price(row.get("price_pkr"))
                    mfr = normalize_name(row.get("manufacturer") or "")

                    candidates = brands_by_name.get(bname.lower(), [])
                    if not candidates or not retailer or price <= 0:
                        skipped_prices += 1
                        continue

                    brand = _pick_matching_brand(candidates, price, mfr)
                    rp_key = (brand.id, retailer.lower())
                    if rp_key in seen_rp:
                        print(f"  ⚠ Skipping duplicate retailer price row {line_no}: {bname} @ {retailer}")
                        skipped_prices += 1
                        continue

                    seen_rp.add(rp_key)
                    db.add(RetailerPrice(
                        brand_id=brand.id,
                        retailer=retailer,
                        price_pkr=price,
                    ))
                    count += 1
        else:
            print(f"  ⚠ Optional file not found, skipping: {retailers_csv}")

        db.commit()
        print(f"  ✓ {count} retailer price listings" + (f" ({skipped_prices} skipped)" if skipped_prices else ""))
        print("\n✅ Database seeded successfully. You can now start the server.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
