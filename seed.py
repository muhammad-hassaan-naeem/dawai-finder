#!/usr/bin/env python3
"""
seed.py — Populate SQLite DB from data/ CSVs with normalized compositions,
strict therapeutic-class assertions, release profiles, and MRP ceiling checks.

Usage:
    python seed.py
    python seed.py --allow-unmapped   # fallback to keyword taxonomy for extra CSV rows
"""
import argparse
from collections import defaultdict
import csv
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from backend.app.database import SessionLocal, engine
from backend.app.models import (
    Base,
    Brand,
    Generic,
    GenericIngredient,
    Ingredient,
    RetailerPrice,
)
from backend.app.taxonomy import TaxonomyError, resolve_category
from backend.app.utils import (
    build_composition_signature,
    build_salt_signature,
    extract_release_profile,
    normalize_form,
    normalize_name,
    normalize_strength,
    parse_ingredients,
    parse_price,
)


def _pick_matching_brand(candidates: list[Brand], price_pkr: float, manufacturer: str = "") -> Brand:
    if len(candidates) == 1:
        return candidates[0]
    if manufacturer:
        m_low = manufacturer.lower()
        exact_mfr = [b for b in candidates if b.manufacturer.strip().lower() == m_low]
        if exact_mfr:
            return exact_mfr[0]
    return min(
        candidates,
        key=lambda b: (0 if price_pkr <= b.mrp_pkr * 1.05 else 1, abs(b.mrp_pkr - price_pkr)),
    )


def _get_or_create_generic(
    db,
    gname: str,
    provided_category: str,
    generics_map: dict[str, Generic],
    ingredients_map: dict[str, Ingredient],
    strict_taxonomy: bool = True,
) -> Generic:
    ingredients = parse_ingredients(gname)
    salt_sig = "+".join(ingredients)
    category = resolve_category(gname, provided_category=provided_category, strict=strict_taxonomy)

    if salt_sig in generics_map:
        existing = generics_map[salt_sig]
        if existing.category != category:
            raise TaxonomyError(
                f"Conflicting therapeutic category for salt {salt_sig!r}: "
                f"{existing.category!r} vs {category!r}"
            )
        return existing

    g = Generic(
        name=gname,
        salt_signature=salt_sig,
        category=category,
        is_combination=len(ingredients) > 1,
    )
    db.add(g)
    db.flush()

    for pos, ing_name in enumerate(ingredients):
        if ing_name not in ingredients_map:
            ing = Ingredient(name=ing_name)
            db.add(ing)
            db.flush()
            ingredients_map[ing_name] = ing
        db.add(
            GenericIngredient(
                generic_id=g.id,
                ingredient_id=ingredients_map[ing_name].id,
                position=pos,
            )
        )

    generics_map[salt_sig] = g
    return g


def seed(strict_taxonomy: bool = True):
    medicines_csv = os.path.join(BASE_DIR, "data", "sample_medicines.csv")
    retailers_csv = os.path.join(BASE_DIR, "data", "retailer_prices.csv")

    if not os.path.isfile(medicines_csv):
        print(f"✗ Missing required file: {medicines_csv}", file=sys.stderr)
        sys.exit(1)

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        print("Seeding ingredients, generics, and brands...")
        generics_map: dict[str, Generic] = {}
        ingredients_map: dict[str, Ingredient] = {}
        brand_identities: dict[tuple, Brand] = {}
        brands_by_name: dict[str, list[Brand]] = defaultdict(list)
        brand_count = 0
        skipped_brands = 0

        with open(medicines_csv, newline="", encoding="utf-8-sig") as f:
            for line_no, row in enumerate(csv.DictReader(f), start=2):
                gname = normalize_name(row.get("generic_name") or "")
                bname = normalize_name(row.get("brand_name") or "")
                cat = normalize_name(row.get("category") or "")
                mfr = normalize_name(row.get("manufacturer") or "Unknown") or "Unknown"
                form = normalize_form(row.get("form") or "Tablet")
                strength = normalize_strength(row.get("strength") or "N/A") or "N/A"
                release_profile = extract_release_profile(bname, row.get("release_profile") or "")
                explicit_sig = normalize_name(row.get("composition_signature") or "")
                data_status = normalize_name(row.get("data_status") or "verified") or "verified"
                mrp = parse_price(row.get("mrp_pkr"))

                if not gname or not bname or mrp <= 0:
                    print(f"  [WARN] Skipping invalid medicine row {line_no}: {bname!r} / {gname!r}")
                    skipped_brands += 1
                    continue

                generic = _get_or_create_generic(
                    db,
                    gname=gname,
                    provided_category=cat,
                    generics_map=generics_map,
                    ingredients_map=ingredients_map,
                    strict_taxonomy=strict_taxonomy,
                )

                comp_sig = build_composition_signature(gname, strength, explicit_signature=explicit_sig)
                ident = (generic.id, bname.lower(), mfr.lower(), form.lower(), strength.lower(), release_profile.upper())
                if ident in brand_identities:
                    print(                    f"  [WARN] Skipping duplicate brand row {line_no}: {bname} ({mfr}, {form}, {strength}, {release_profile})")
                    skipped_brands += 1
                    continue

                b = Brand(
                    name=bname,
                    manufacturer=mfr,
                    form=form,
                    strength=strength,
                    release_profile=release_profile,
                    composition_signature=comp_sig,
                    is_combination=generic.is_combination,
                    data_status=data_status,
                    mrp_pkr=mrp,
                    generic_id=generic.id,
                )
                db.add(b)
                db.flush()
                brand_identities[ident] = b
                brands_by_name[bname.lower()].append(b)
                brand_count += 1

        db.commit()
        print(
            f"  [OK] {len(ingredients_map)} ingredients, {len(generics_map)} generics, {brand_count} brands"
            + (f" ({skipped_brands} skipped)" if skipped_brands else "")
        )

        print("Seeding retailer prices...")
        count = 0
        flagged_mrp = 0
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
                        print(f"  [WARN] Skipping duplicate retailer price row {line_no}: {bname} @ {retailer}")
                        skipped_prices += 1
                        continue

                    above_mrp = price > brand.mrp_pkr * 1.001
                    if above_mrp:
                        flagged_mrp += 1
                        print(
                            f"  [WARN] MRP anomaly row {line_no}: {brand.name} ({brand.manufacturer}) "
                            f"@ {retailer} listed Rs {price} > MRP Rs {brand.mrp_pkr}"
                        )

                    seen_rp.add(rp_key)
                    db.add(
                        RetailerPrice(
                            brand_id=brand.id,
                            retailer=retailer,
                            price_pkr=price,
                            above_mrp_flag=above_mrp,
                        )
                    )
                    count += 1
        else:
            print(f"  [WARN] Optional file not found, skipping: {retailers_csv}")

        db.commit()
        print(
            f"  [OK] {count} retailer listings ({flagged_mrp} flagged above MRP)"
            + (f" ({skipped_prices} skipped)" if skipped_prices else "")
        )
        print("\n[OK] Database seeded successfully.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed DawaiFinder SQLite database")
    parser.add_argument("--allow-unmapped", action="store_true", help="Disable strict taxonomy assertion")
    args = parser.parse_args()
    seed(strict_taxonomy=not args.allow_unmapped)
