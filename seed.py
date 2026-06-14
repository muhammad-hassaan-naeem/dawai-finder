#!/usr/bin/env python3
"""
seed.py  —  Populate the database from the CSV files in data/

Run once before starting the server:
    python seed.py
"""
import csv
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from backend.app.database import engine, SessionLocal
from backend.app.models import Base, Generic, Brand, RetailerPrice


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    print("Clearing existing data...")
    db.query(RetailerPrice).delete()
    db.query(Brand).delete()
    db.query(Generic).delete()
    db.commit()

    print("Seeding generics and brands...")
    generics_map: dict[str, Generic] = {}
    brands_map:   dict[str, Brand]   = {}

    medicines_csv = os.path.join(BASE_DIR, "data", "sample_medicines.csv")
    with open(medicines_csv, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            gname = row["generic_name"].strip()
            if gname not in generics_map:
                g = Generic(name=gname, category=row["category"].strip())
                db.add(g)
                db.flush()
                generics_map[gname] = g

            b = Brand(
                name         = row["brand_name"].strip(),
                manufacturer = row["manufacturer"].strip(),
                form         = row["form"].strip(),
                strength     = row["strength"].strip(),
                mrp_pkr      = float(row["mrp_pkr"]),
                generic_id   = generics_map[gname].id,
            )
            db.add(b)
            db.flush()
            brands_map[b.name] = b

    db.commit()
    print(f"  ✓ {len(generics_map)} generics, {len(brands_map)} brands")

    print("Seeding retailer prices...")
    count = 0
    retailers_csv = os.path.join(BASE_DIR, "data", "retailer_prices.csv")
    with open(retailers_csv, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            bname = row["brand_name"].strip()
            if bname in brands_map:
                db.add(RetailerPrice(
                    brand_id  = brands_map[bname].id,
                    retailer  = row["retailer"].strip(),
                    price_pkr = float(row["price_pkr"]),
                ))
                count += 1

    db.commit()
    db.close()
    print(f"  ✓ {count} retailer price listings")
    print("\n✅ Database seeded successfully. You can now start the server.")


if __name__ == "__main__":
    seed()
