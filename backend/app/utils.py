import re
from typing import List, Optional, Tuple
from thefuzz import fuzz, process

from .taxonomy import KNOWN_COMBINATION_SALTS, resolve_category

ACRONYMS = {
    "XR", "SR", "ER", "CR", "DR", "MR", "ES", "DS", "CF", "IV", "IM",
    "IU", "HCL", "BP", "USP", "D3", "B12", "B6", "B1", "PK", "XL", "LP", "LA", "EC",
}
RELEASE_PROFILES = ("XR", "SR", "ER", "CR", "DR", "MR", "EC", "ES", "DS", "LA", "XL", "LP")
_RELEASE_RE = re.compile(r"(?:^|[\s\-])(XR|SR|ER|CR|DR|MR|EC|ES|DS|LA|XL|LP)(?=$|[\s\-])", re.IGNORECASE)
_SALT_SPLIT_RE = re.compile(r"\s*(?:\+|/|&|\bwith\b|\band\b)\s*", re.IGNORECASE)
_STRENGTH_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:mg|g|ml|mcg|iu|%|unit|meq)(?:\s*/\s*\d*(?:\.\d+)?\s*(?:ml|l|g))?)",
    re.IGNORECASE,
)


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip())


def escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards (%, _, \\) for literal substring matching."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def parse_price(raw) -> float:
    """Safely parse price strings like 'Rs. 1,250.50', 'PKR 670', or numeric values."""
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return float(raw) if raw > 0 else 0.0
    s = str(raw).replace(",", "")
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m:
        return 0.0
    try:
        val = float(m.group(0))
        return val if val > 0 else 0.0
    except ValueError:
        return 0.0


def normalize_strength(raw: str) -> str:
    """Extract strength including ratios like 120mg/5ml, 600mg/5ml, or 100IU/ml."""
    if not raw:
        return ""
    s = str(raw).strip()
    m = _STRENGTH_RE.search(s)
    if not m:
        return normalize_name(s)
    token = re.sub(r"\s+", "", m.group(1)).lower()
    return token.replace("iu", "IU").replace("meq", "mEq")


def normalize_strength_key(raw: str) -> str:
    return normalize_strength(raw).lower().replace(" ", "")


def normalize_form(raw: str) -> str:
    cleaned = normalize_name(raw).title()
    mapping = {
        "Tab": "Tablet",
        "Tabs": "Tablet",
        "Cap": "Capsule",
        "Caps": "Capsule",
        "Syr": "Syrup",
        "Inj": "Injection",
        "Susp": "Suspension",
        "Oint": "Ointment",
        "Crm": "Cream",
        "Sol": "Solution",
        "Drp": "Drops",
        "Supp": "Suppository",
        "Neb": "Nebulizer",
        "Inh": "Inhaler",
    }
    return mapping.get(cleaned, cleaned) if cleaned else "Tablet"


def extract_release_profile(brand_name: str, explicit_profile: str = "") -> str:
    """Extract formulation release/strength modifier; defaults to IR (immediate release)."""
    exp = normalize_name(explicit_profile).upper()
    if exp in RELEASE_PROFILES or exp == "IR":
        return exp
    m = _RELEASE_RE.search(brand_name or "")
    return m.group(1).upper() if m else "IR"


def parse_ingredients(generic_name: str) -> List[str]:
    """
    Parse a generic name into sorted canonical lowercase INN ingredient names.
    Prevents single-salt strings from colliding with multi-ingredient combinations.
    """
    raw = normalize_name(generic_name)
    raw = re.sub(r"\s*[\(\[].*?[\)\]]", "", raw).strip()
    low = raw.lower()
    if not low:
        return []
    if low in KNOWN_COMBINATION_SALTS:
        return list(KNOWN_COMBINATION_SALTS[low])

    # Strip embedded strength numbers when splitting composite generic labels
    parts = []
    for chunk in _SALT_SPLIT_RE.split(raw):
        cleaned = _STRENGTH_RE.sub("", chunk).strip(" ,;-").lower()
        cleaned = re.sub(r"\s+", " ", cleaned)
        if cleaned:
            parts.append(cleaned)
    return sorted(set(parts)) if parts else [low]


def build_salt_signature(generic_name: str) -> str:
    ingredients = parse_ingredients(generic_name)
    return "+".join(ingredients)


def build_composition_signature(
    generic_name: str,
    strength: str,
    explicit_signature: str = "",
) -> str:
    """
    Canonical exact-composition signature used for strict generic equivalence checks:
    e.g. 'amoxicillin+clavulanic acid|625mg' or explicit 'amoxicillin:500mg+clavulanic acid:125mg'.
    """
    exp = normalize_name(explicit_signature).lower().replace(" ", "")
    if exp:
        parts = sorted(p for p in exp.split("+") if p)
        return "+".join(parts)
    salt_sig = build_salt_signature(generic_name)
    str_key = normalize_strength_key(strength) or "na"
    return f"{salt_sig}|{str_key}"


def normalize_generic_display(raw: str) -> str:
    """Normalize generic display text while preserving '+' separators and acronyms."""
    s = re.sub(r"\s*[\(\[].*?[\)\]]", "", normalize_name(raw))
    if "+" in s:
        parts = [normalize_brand_title(p.strip()) for p in s.split("+") if p.strip()]
        return " + ".join(parts)
    if s.lower() == "co-amoxiclav":
        return "Co-Amoxiclav"
    return normalize_brand_title(s)


def normalize_brand_title(raw: str) -> str:
    """Title-case brand names while preserving common pharma acronyms and dosage units."""
    tokens = normalize_name(raw).split(" ")
    out = []
    for tok in tokens:
        up = tok.upper()
        lo = tok.lower()
        if up in ACRONYMS:
            out.append(up)
        elif re.fullmatch(r"\d+(?:\.\d+)?(?:mg|mcg|ml|g|kg|iu|meq|%)(?:/\d*(?:\.\d+)?(?:ml|l))?", lo):
            out.append(lo.replace("iu", "IU").replace("meq", "mEq"))
        elif tok.isupper() and len(tok) <= 3:
            out.append(tok)
        elif "-" in tok:
            out.append("-".join(p.upper() if p.upper() in ACRONYMS else p.capitalize() for p in tok.split("-")))
        else:
            out.append(tok.capitalize())
    return " ".join(out)


def fuzzy_match_with_score(query: str, choices: list, threshold: int = 60) -> Tuple[Optional[str], int]:
    if not query or not query.strip() or not choices:
        return None, 0
    result = process.extractOne(query.strip(), choices, scorer=fuzz.WRatio)
    if result and result[1] >= threshold:
        return result[0], int(result[1])
    return None, 0


def fuzzy_match(query: str, choices: list, threshold: int = 60) -> Optional[str]:
    match, _ = fuzzy_match_with_score(query, choices, threshold=threshold)
    return match


def best_fuzzy_matches(query: str, choices: list, limit: int = 5, threshold: int = 50) -> list:
    if not query or not query.strip() or not choices:
        return []
    results = process.extract(query.strip(), choices, scorer=fuzz.WRatio, limit=limit)
    return [r[0] for r in results if r[1] >= threshold]


def infer_category(generic_name: str, strict: bool = False) -> str:
    return resolve_category(generic_name, strict=strict)
