#!/usr/bin/env python3
"""
ingest/00_run_pipeline.py  —  Master data ingestion orchestrator
────────────────────────────────────────────────────────────────
Runs all three data sources in sequence, then cleans up the DB.

Usage:
    python ingest/00_run_pipeline.py              # full pipeline
    python ingest/00_run_pipeline.py --dry-run    # show plan only
    python ingest/00_run_pipeline.py --quick      # Kaggle only (fastest)
    python ingest/00_run_pipeline.py --stage 1    # DRAP PDFs only
    python ingest/00_run_pipeline.py --stage 2    # Dawaai scraper only
    python ingest/00_run_pipeline.py --stage 3    # Kaggle merge only
    python ingest/00_run_pipeline.py --stage 4    # DB cleanup only
    python ingest/00_run_pipeline.py --stage 2 --limit 500
"""
import argparse
import csv
import sys
import time
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

DATA_DIR = BASE_DIR / "data"
LOG_FILE = DATA_DIR / "pipeline.log"


def log(msg):
    ts   = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ── Stage 1: DRAP PDF parser ──────────────────────────────────────────────────

def run_stage1(all_months=False):
    log("▶ Stage 1: DRAP PDF Parser")
    from ingest.drap_pdf_parser import (
        discover_pdf_links, download_pdf, parse_drap_pdf,
        save_to_csv, seed_into_db
    )

    links = discover_pdf_links(max_pages=5 if all_months else 1)
    if not links:
        log("  No PDFs discovered — check network access to dra.gov.pk")
        return

    all_records = []
    for item in links:
        local = download_pdf(item["url"], DATA_DIR / "drap_pdfs")
        if local:
            all_records.extend(parse_drap_pdf(local))

    unique = list({
        (r["brand_name"].lower(), r["generic_name"].lower()): r
        for r in all_records
    }.values())

    save_to_csv(unique, DATA_DIR / "drap_mrp_parsed.csv")
    seed_into_db(unique)
    log(f"  ✅ Stage 1 done: {len(unique)} records")


# ── Stage 2: Dawaai scraper ───────────────────────────────────────────────────

def run_stage2(limit=0):
    log("▶ Stage 2: Dawaai.pk Scraper")
    from ingest.dawaai_scraper import (
        discover_from_sitemap, discover_from_categories,
        parse_product_page, append_to_csv,
        load_checkpoint, save_checkpoint, seed_into_db
    )

    OUTPUT = DATA_DIR / "dawaai_products.csv"

    urls = discover_from_sitemap() or discover_from_categories()
    if limit:
        urls = urls[:limit]

    done  = load_checkpoint()
    batch = []
    saved = 0

    for i, url in enumerate(urls, 1):
        if url in done:
            continue
        rec = parse_product_page(url)
        done.add(url)
        if rec:
            batch.append(rec)
        if len(batch) >= 100 or i == len(urls):
            if batch:
                append_to_csv(batch, OUTPUT)
                saved += len(batch)
                batch  = []
            save_checkpoint(done)

    if OUTPUT.exists():
        with open(OUTPUT, newline="", encoding="utf-8") as f:
            records = list(csv.DictReader(f))
        for r in records:
            r["mrp_pkr"]   = float(r.get("mrp_pkr") or 0)
            r["price_pkr"] = float(r.get("price_pkr") or 0)
        seed_into_db(records)

    log(f"  ✅ Stage 2 done: {saved} new products scraped")


# ── Stage 3: Kaggle merge ─────────────────────────────────────────────────────

def run_stage3():
    log("▶ Stage 3: Kaggle Dataset Merger")
    from ingest.kaggle_merge import download_datasets, merge_files, save_csv, seed_into_db

    OUTPUT     = DATA_DIR / "kaggle_merged.csv"
    KAGGLE_DIR = DATA_DIR / "kaggle_raw"

    files = download_datasets(KAGGLE_DIR)
    if not files:
        log("  ⚠ No Kaggle files found — set KAGGLE_USERNAME + KAGGLE_KEY env vars")
        log("    Or: python ingest/kaggle_merge.py --local /path/to/csvs")
        return

    records = merge_files(files)
    save_csv(records, OUTPUT)
    seed_into_db(records)
    log(f"  ✅ Stage 3 done: {len(records)} records merged")


# ── Stage 4: DB cleanup ───────────────────────────────────────────────────────

def run_stage4():
    log("▶ Stage 4: DB Consolidation & Cleanup")
    from backend.app.database import SessionLocal
    from backend.app.models import Generic, Brand
    from backend.app.utils import infer_category

    db    = SessionLocal()
    fixed = 0

    for g in db.query(Generic).filter(Generic.category.in_(["General", "Unknown", ""])).all():
        new_cat = infer_category(g.name)
        if new_cat != "General":
            g.category = new_cat
            fixed += 1

    for b in db.query(Brand).filter(Brand.manufacturer.in_(["Unknown", ""])).all():
        b.manufacturer = "Various"

    db.commit()
    generics = db.query(Generic).count()
    brands   = db.query(Brand).count()
    db.close()

    log(f"  Fixed {fixed} generic categories")
    log(f"  ✅ Stage 4 done: {generics} generics, {brands} brands in DB")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="DawaiFinder data ingestion pipeline")
    parser.add_argument("--stage",      type=int, choices=[1, 2, 3, 4])
    parser.add_argument("--dry-run",    action="store_true")
    parser.add_argument("--quick",      action="store_true", help="Kaggle only (stage 3 + 4)")
    parser.add_argument("--limit",      type=int, default=0, help="Cap on Dawaai products (0=all)")
    parser.add_argument("--all-months", action="store_true", help="Parse all DRAP monthly PDFs")
    args = parser.parse_args()

    if args.dry_run:
        print("""
DawaiFinder Ingestion Pipeline — Dry Run
─────────────────────────────────────────
Stage 1  DRAP PDFs     → data/drap_mrp_parsed.csv   (~10k–30k records)
Stage 2  Dawaai.pk     → data/dawaai_products.csv   (~15k–40k records)
Stage 3  Kaggle (×4)   → data/kaggle_merged.csv     (~5k–15k records)
Stage 4  DB cleanup    → data/medicines.db

After full run: ~25k–50k unique brands covering the Pakistani market.

Kaggle requires:  export KAGGLE_USERNAME=xxx  KAGGLE_KEY=xxx
Dawaai requires:  network access to dawaai.pk
DRAP requires:    network access to dra.gov.pk
""")
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    start = time.time()
    log("=" * 56)
    log("DawaiFinder Ingestion Pipeline")
    log("=" * 56)

    if args.quick:
        run_stage3()
        run_stage4()
    elif args.stage == 1:
        run_stage1(all_months=args.all_months)
    elif args.stage == 2:
        run_stage2(limit=args.limit)
    elif args.stage == 3:
        run_stage3()
    elif args.stage == 4:
        run_stage4()
    else:
        run_stage1(all_months=args.all_months)
        run_stage2(limit=args.limit)
        run_stage3()
        run_stage4()

    log(f"Pipeline finished in {time.time() - start:.1f}s")


if __name__ == "__main__":
    main()
