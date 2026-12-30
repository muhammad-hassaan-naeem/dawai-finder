from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime
import os
from typing import List, Optional, Tuple

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from .database import engine, get_db
from .models import Base, Brand, Generic, GenericIngredient, RetailerPrice
from .utils import (
    build_salt_signature,
    escape_like,
    fuzzy_match_with_score,
    normalize_name,
)

APP_VERSION = "2.1.0"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="DawaiFinder — Pakistan Generic Medicine API",
    description=(
        "Strict generic-equivalence comparison and price transparency API for Pakistan. "
        "Complementary to DRAP's Mehfooz Dawa 2D barcode authenticity app."
    ),
    version=APP_VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

_raw_origins = os.getenv("CORS_ORIGINS", "*").strip()
_allowed_origins = ["*"] if _raw_origins == "*" else [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class RetailerPriceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    retailer: str
    price_pkr: float
    above_mrp_flag: bool = False
    last_updated: datetime


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    manufacturer: str
    form: str
    strength: str
    release_profile: str = "IR"
    composition_signature: str
    is_combination: bool = False
    data_status: str = "verified"
    mrp_pkr: float
    retailer_prices: List[RetailerPriceOut] = []
    savings_pct: Optional[float] = None
    comparable: bool = True
    mismatch_reason: Optional[str] = None


class GenericOut(BaseModel):
    id: int
    name: str
    category: str
    salt_signature: str
    is_combination: bool = False
    ingredients: List[str] = []


class GenericSummaryOut(BaseModel):
    id: int
    name: str
    category: str
    is_combination: bool = False
    brand_count: int


class SearchResult(BaseModel):
    matched_brand: BrandOut
    generic: GenericOut
    alternatives: List[BrandOut]
    non_comparable_count: int = 0
    same_form_only: bool = True
    fuzzy_corrected: bool
    searched_by_generic: bool = False
    original_query: str


class AutocompleteResult(BaseModel):
    id: int
    name: str
    manufacturer: str
    generic_name: str
    form: str
    strength: str
    release_profile: str = "IR"
    is_combination: bool = False


class StatsOut(BaseModel):
    total_generics: int
    total_brands: int
    total_retailer_listings: int
    categories: int
    above_mrp_flags: int = 0


class HealthOut(BaseModel):
    status: str
    version: str


# ── Helpers ───────────────────────────────────────────────────────────────────

def _brand_load_options():
    return (
        joinedload(Brand.retailer_prices),
        joinedload(Brand.generic)
        .selectinload(Generic.ingredient_links)
        .joinedload(GenericIngredient.ingredient),
    )


def _compare_brands(alt: Brand, ref: Brand) -> Tuple[bool, Optional[str]]:
    reasons = []
    if alt.generic.salt_signature != ref.generic.salt_signature:
        reasons.append("Different active ingredient set")
    if alt.composition_signature != ref.composition_signature:
        reasons.append(f"Different strength/ratio ({alt.strength} vs {ref.strength})")
    if alt.form.strip().lower() != ref.form.strip().lower():
        reasons.append(f"Different dosage form ({alt.form} vs {ref.form})")
    if alt.release_profile.upper() != ref.release_profile.upper():
        reasons.append(f"Different release profile ({alt.release_profile} vs {ref.release_profile})")
    if alt.data_status != "verified" or ref.data_status != "verified":
        reasons.append("Unverified combination composition — confirm pack label")

    if reasons:
        return False, "; ".join(reasons)
    return True, None


def _generic_to_out(generic: Generic) -> GenericOut:
    ingredients = [link.ingredient.name for link in generic.ingredient_links]
    return GenericOut(
        id=generic.id,
        name=generic.name,
        category=generic.category,
        salt_signature=generic.salt_signature,
        is_combination=generic.is_combination,
        ingredients=ingredients,
    )


def _brand_to_out(
    brand: Brand,
    reference_mrp: Optional[float] = None,
    comparable: bool = True,
    mismatch_reason: Optional[str] = None,
) -> BrandOut:
    sorted_prices = sorted(brand.retailer_prices, key=lambda rp: rp.price_pkr)
    out = BrandOut(
        id=brand.id,
        name=brand.name,
        manufacturer=brand.manufacturer,
        form=brand.form,
        strength=brand.strength,
        release_profile=brand.release_profile,
        composition_signature=brand.composition_signature,
        is_combination=brand.is_combination,
        data_status=brand.data_status,
        mrp_pkr=brand.mrp_pkr,
        retailer_prices=[RetailerPriceOut.model_validate(rp) for rp in sorted_prices],
        comparable=comparable,
        mismatch_reason=mismatch_reason,
    )
    if comparable and reference_mrp and reference_mrp > 0 and brand.mrp_pkr < reference_mrp:
        out.savings_pct = round((1 - brand.mrp_pkr / reference_mrp) * 100, 1)
    return out


def _pick_reference_brand(db: Session, generic_id: int) -> Optional[Brand]:
    brands = (
        db.query(Brand)
        .options(*_brand_load_options())
        .filter(Brand.generic_id == generic_id)
        .all()
    )
    if not brands:
        return None
    pool = [b for b in brands if b.data_status == "verified"] or brands
    group_counts = Counter(
        (b.form.strip().lower(), b.composition_signature, b.release_profile.upper())
        for b in pool
    )
    primary_group, _ = max(group_counts.items(), key=lambda kv: (kv[1], kv[0]))
    primary_brands = [
        b for b in pool
        if (b.form.strip().lower(), b.composition_signature, b.release_profile.upper()) == primary_group
    ]
    return max(primary_brands, key=lambda b: b.mrp_pkr)


# ── API routes (MUST be registered before the SPA catch-all route) ────────────

@app.get("/api/health", response_model=HealthOut, tags=["health"])
def health():
    return HealthOut(status="ok", version=APP_VERSION)


@app.get("/api/search", response_model=SearchResult, tags=["search"])
def search_medicine(
    q: str = Query(..., min_length=2, description="Brand or generic name"),
    brand_id: Optional[int] = Query(None, gt=0, description="Exact brand ID (disambiguates duplicate names)"),
    same_form_only: bool = Query(
        True,
        description="Strict mode: only return exact form, strength/ratio, release-profile, and salt matches",
    ),
    db: Session = Depends(get_db),
):
    q_norm = normalize_name(q)
    if len(q_norm) < 2:
        raise HTTPException(status_code=422, detail="Query must contain at least 2 non-space characters.")

    q_lower = q_norm.lower()
    fuzzy_corrected = False
    searched_by_generic = False
    brand: Optional[Brand] = None

    # 0. Explicit brand ID (from autocomplete selection)
    if brand_id is not None:
        brand = (
            db.query(Brand)
            .options(*_brand_load_options())
            .filter(Brand.id == brand_id)
            .first()
        )
        if not brand:
            raise HTTPException(status_code=404, detail=f"No brand found with id={brand_id}")

    # 1. Exact case-insensitive brand match
    if not brand:
        brand = (
            db.query(Brand)
            .options(*_brand_load_options())
            .filter(func.lower(Brand.name) == q_lower)
            .order_by(Brand.mrp_pkr.desc())
            .first()
        )

    # 2. Exact generic name or canonical sorted salt signature match BEFORE fuzzy matching
    if not brand:
        salt_sig = build_salt_signature(q_norm)
        generic = (
            db.query(Generic)
            .filter(
                (func.lower(Generic.name) == q_lower)
                | (Generic.salt_signature == salt_sig)
            )
            .first()
        )
        if generic:
            brand = _pick_reference_brand(db, generic.id)
            searched_by_generic = True

    # 3. Fuzzy match against BOTH brands and generics, choosing the stronger match
    if not brand:
        all_brands = [b[0] for b in db.query(Brand.name).distinct().all()]
        all_generics = [g[0] for g in db.query(Generic.name).all()]

        best_b, score_b = fuzzy_match_with_score(q_norm, all_brands, threshold=72)
        best_g, score_g = fuzzy_match_with_score(q_norm, all_generics, threshold=72)

        if best_g and score_g > score_b:
            generic = db.query(Generic).filter(func.lower(Generic.name) == best_g.lower()).first()
            if generic:
                brand = _pick_reference_brand(db, generic.id)
                fuzzy_corrected = True
                searched_by_generic = True
        elif best_b:
            brand = (
                db.query(Brand)
                .options(*_brand_load_options())
                .filter(func.lower(Brand.name) == best_b.lower())
                .order_by(Brand.mrp_pkr.desc())
                .first()
            )
            fuzzy_corrected = True

    if not brand:
        raise HTTPException(status_code=404, detail=f"No medicine found matching '{q_norm}'")

    generic = brand.generic
    raw_alts = (
        db.query(Brand)
        .options(*_brand_load_options())
        .filter(Brand.generic_id == generic.id, Brand.id != brand.id)
        .order_by(Brand.mrp_pkr.asc())
        .all()
    )

    alt_items: List[BrandOut] = []
    non_comparable_count = 0
    for alt in raw_alts:
        comp, reason = _compare_brands(alt, brand)
        if not comp:
            non_comparable_count += 1
            if same_form_only:
                continue
        alt_items.append(
            _brand_to_out(
                alt,
                reference_mrp=brand.mrp_pkr,
                comparable=comp,
                mismatch_reason=reason,
            )
        )

    alt_items.sort(key=lambda item: (0 if item.comparable else 1, item.mrp_pkr))

    return SearchResult(
        matched_brand=_brand_to_out(brand, comparable=True),
        generic=_generic_to_out(generic),
        alternatives=alt_items,
        non_comparable_count=non_comparable_count,
        same_form_only=same_form_only,
        fuzzy_corrected=fuzzy_corrected,
        searched_by_generic=searched_by_generic,
        original_query=q_norm,
    )


@app.get("/api/autocomplete", response_model=List[AutocompleteResult], tags=["search"])
def autocomplete(
    q: str = Query(..., min_length=2),
    db: Session = Depends(get_db),
):
    q_norm = normalize_name(q)
    if len(q_norm) < 2:
        return []

    escaped = escape_like(q_norm)
    prefix_pat = f"{escaped}%"
    sub_pat = f"%{escaped}%"

    prefix_matches = (
        db.query(Brand)
        .options(joinedload(Brand.generic))
        .filter(Brand.name.ilike(prefix_pat, escape="\\"))
        .order_by(Brand.name.asc())
        .limit(8)
        .all()
    )
    brand_matches = (
        db.query(Brand)
        .options(joinedload(Brand.generic))
        .filter(Brand.name.ilike(sub_pat, escape="\\"))
        .order_by(Brand.name.asc())
        .limit(8)
        .all()
    )
    generic_matches = (
        db.query(Brand)
        .join(Generic)
        .options(joinedload(Brand.generic))
        .filter(Generic.name.ilike(sub_pat, escape="\\"))
        .order_by(Brand.mrp_pkr.desc())
        .limit(6)
        .all()
    )

    seen = set()
    combined = []
    for b in prefix_matches + brand_matches + generic_matches:
        if b.id not in seen:
            seen.add(b.id)
            combined.append(b)
        if len(combined) >= 10:
            break

    return [
        AutocompleteResult(
            id=b.id,
            name=b.name,
            manufacturer=b.manufacturer,
            generic_name=b.generic.name,
            form=b.form,
            strength=b.strength,
            release_profile=b.release_profile,
            is_combination=b.is_combination,
        )
        for b in combined
    ]


@app.get("/api/generics", response_model=List[GenericSummaryOut], tags=["browse"])
def list_generics(category: Optional[str] = None, db: Session = Depends(get_db)):
    q = (
        db.query(
            Generic.id,
            Generic.name,
            Generic.category,
            Generic.is_combination,
            func.count(Brand.id).label("brand_count"),
        )
        .outerjoin(Brand, Brand.generic_id == Generic.id)
        .group_by(Generic.id)
    )
    if category and category.strip():
        escaped = escape_like(category.strip())
        q = q.filter(Generic.category.ilike(f"%{escaped}%", escape="\\"))

    rows = q.order_by(Generic.name.asc()).all()
    return [
        GenericSummaryOut(
            id=r.id,
            name=r.name,
            category=r.category,
            is_combination=r.is_combination,
            brand_count=r.brand_count,
        )
        for r in rows
    ]


@app.get("/api/categories", response_model=List[str], tags=["browse"])
def list_categories(db: Session = Depends(get_db)):
    return sorted([c[0] for c in db.query(Generic.category).distinct().all()])


@app.get("/api/stats", response_model=StatsOut, tags=["info"])
def stats(db: Session = Depends(get_db)):
    return StatsOut(
        total_generics=db.query(Generic).count(),
        total_brands=db.query(Brand).count(),
        total_retailer_listings=db.query(RetailerPrice).count(),
        categories=db.query(Generic.category).distinct().count(),
        above_mrp_flags=db.query(RetailerPrice).filter(RetailerPrice.above_mrp_flag.is_(True)).count(),
    )


# ── Serve built frontend (MUST be registered AFTER /api/* routes) ─────────────

FRONTEND_DIST = os.path.realpath(
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "frontend",
        "dist",
    )
)

if os.path.isdir(FRONTEND_DIST):
    _assets_dir = os.path.join(FRONTEND_DIST, "assets")
    if os.path.isdir(_assets_dir):
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="assets")

    @app.get("/", include_in_schema=False)
    def serve_index():
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        # Never swallow unknown /api routes with index.html
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")

        candidate = os.path.realpath(os.path.join(FRONTEND_DIST, full_path))
        if os.path.commonpath([FRONTEND_DIST, candidate]) == FRONTEND_DIST and os.path.isfile(candidate):
            return FileResponse(candidate)

        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))
