from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel
from datetime import datetime
import os

from .database import get_db, engine
from .models import Base, Generic, Brand, RetailerPrice
from .utils import fuzzy_match, normalize_name

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="DawaiFinder — Pakistan Generic Medicine API",
    description="Find generic alternatives and compare prices across Pakistani e-pharmacies",
    version="2.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Serve built frontend (after `npm run build`) ──────────────────────────────
FRONTEND_DIST = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "frontend", "dist"
)
if os.path.isdir(FRONTEND_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="assets")

    @app.get("/", include_in_schema=False)
    def serve_index():
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        file_path = os.path.join(FRONTEND_DIST, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class RetailerPriceOut(BaseModel):
    retailer:     str
    price_pkr:    float
    last_updated: datetime
    class Config: from_attributes = True


class BrandOut(BaseModel):
    id:              int
    name:            str
    manufacturer:    str
    form:            str
    strength:        str
    mrp_pkr:         float
    retailer_prices: List[RetailerPriceOut] = []
    savings_pct:     Optional[float] = None
    class Config: from_attributes = True


class GenericOut(BaseModel):
    id:       int
    name:     str
    category: str
    class Config: from_attributes = True


class SearchResult(BaseModel):
    matched_brand:   BrandOut
    generic:         GenericOut
    alternatives:    List[BrandOut]
    fuzzy_corrected: bool
    original_query:  str


class AutocompleteResult(BaseModel):
    name:         str
    manufacturer: str
    generic_name: str
    form:         str
    strength:     str


# ── Helpers ───────────────────────────────────────────────────────────────────

def _brand_to_out(brand: Brand, reference_mrp: float = None) -> BrandOut:
    out = BrandOut.model_validate(brand)
    if reference_mrp and brand.mrp_pkr < reference_mrp:
        out.savings_pct = round((1 - brand.mrp_pkr / reference_mrp) * 100, 1)
    return out


# ── API routes ────────────────────────────────────────────────────────────────

@app.get("/api/health", tags=["health"])
def health():
    return {"status": "ok", "version": "2.0.0"}


@app.get("/api/search", response_model=SearchResult, tags=["search"])
def search_medicine(
    q: str = Query(..., min_length=2, description="Brand or generic name"),
    db: Session = Depends(get_db),
):
    q_norm          = normalize_name(q)
    fuzzy_corrected = False

    # 1. Exact brand match
    brand = db.query(Brand).filter(Brand.name.ilike(q_norm)).first()

    # 2. Fuzzy brand match
    if not brand:
        all_brands = [b.name for b in db.query(Brand.name).all()]
        best = fuzzy_match(q_norm, all_brands, threshold=55)
        if best:
            brand           = db.query(Brand).filter(Brand.name.ilike(best)).first()
            fuzzy_corrected = True

    # 3. Exact generic match → return most expensive brand (reference point)
    if not brand:
        generic = db.query(Generic).filter(Generic.name.ilike(q_norm)).first()
        if not generic:
            all_generics = [g.name for g in db.query(Generic.name).all()]
            best_g = fuzzy_match(q_norm, all_generics, threshold=55)
            if best_g:
                generic         = db.query(Generic).filter(Generic.name.ilike(best_g)).first()
                fuzzy_corrected = True
        if generic:
            brand = (
                db.query(Brand)
                .filter(Brand.generic_id == generic.id)
                .order_by(Brand.mrp_pkr.desc())
                .first()
            )

    if not brand:
        raise HTTPException(status_code=404, detail=f"No medicine found matching '{q}'")

    generic      = brand.generic
    alternatives = (
        db.query(Brand)
        .filter(Brand.generic_id == generic.id, Brand.id != brand.id)
        .order_by(Brand.mrp_pkr.asc())
        .all()
    )

    return SearchResult(
        matched_brand   = _brand_to_out(brand),
        generic         = GenericOut.model_validate(generic),
        alternatives    = [_brand_to_out(a, reference_mrp=brand.mrp_pkr) for a in alternatives],
        fuzzy_corrected = fuzzy_corrected,
        original_query  = q,
    )


@app.get("/api/autocomplete", response_model=List[AutocompleteResult], tags=["search"])
def autocomplete(q: str = Query(..., min_length=2), db: Session = Depends(get_db)):
    brand_matches = (
        db.query(Brand).join(Generic)
        .filter(Brand.name.ilike(f"%{q}%"))
        .limit(8).all()
    )
    generic_matches = (
        db.query(Brand).join(Generic)
        .filter(Generic.name.ilike(f"%{q}%"))
        .limit(4).all()
    )
    seen     = {b.id for b in brand_matches}
    combined = brand_matches + [b for b in generic_matches if b.id not in seen]
    return [
        AutocompleteResult(
            name         = b.name,
            manufacturer = b.manufacturer,
            generic_name = b.generic.name,
            form         = b.form,
            strength     = b.strength,
        )
        for b in combined[:10]
    ]


@app.get("/api/generics", tags=["browse"])
def list_generics(category: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Generic)
    if category:
        q = q.filter(Generic.category.ilike(f"%{category}%"))
    return [
        {"id": g.id, "name": g.name, "category": g.category, "brand_count": len(g.brands)}
        for g in q.order_by(Generic.name).all()
    ]


@app.get("/api/categories", tags=["browse"])
def list_categories(db: Session = Depends(get_db)):
    return sorted([c[0] for c in db.query(Generic.category).distinct().all()])


@app.get("/api/stats", tags=["info"])
def stats(db: Session = Depends(get_db)):
    return {
        "total_generics":          db.query(Generic).count(),
        "total_brands":            db.query(Brand).count(),
        "total_retailer_listings": db.query(RetailerPrice).count(),
        "categories":              db.query(Generic.category).distinct().count(),
    }
