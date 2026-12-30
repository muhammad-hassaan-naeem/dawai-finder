import re
from typing import Optional, Tuple
from thefuzz import fuzz, process

ACRONYMS = {
    "XR", "SR", "ER", "CR", "DR", "MR", "ES", "DS", "CF", "IV", "IM",
    "IU", "HCL", "BP", "USP", "D3", "B12", "B6", "B1", "PK", "XL", "LP", "LA",
}
LOWER_UNITS = {"mg", "mcg", "ml", "g", "kg", "l", "iu", "meq"}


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
    """Extract strength including ratios like 120mg/5ml or 100IU/ml."""
    if not raw:
        return ""
    m = re.search(
        r"(\d+(?:\.\d+)?\s*(?:mg|g|ml|mcg|iu|%|unit|meq)(?:\s*/\s*\d*(?:\.\d+)?\s*(?:ml|l|g))?)",
        str(raw),
        re.IGNORECASE,
    )
    return re.sub(r"\s+", "", m.group(1)) if m else str(raw).strip()


def normalize_form(raw: str) -> str:
    cleaned = normalize_name(raw).title()
    mapping = {
        "Tab": "Tablet", "Tabs": "Tablet", "Cap": "Capsule", "Caps": "Capsule",
        "Syr": "Syrup", "Inj": "Injection", "Susp": "Suspension",
        "Oint": "Ointment", "Crm": "Cream", "Sol": "Solution", "Drp": "Drops",
    }
    return mapping.get(cleaned, cleaned) if cleaned else "Tablet"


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
            out.append(lo.replace("iu", "IU"))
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


def infer_category(generic_name: str) -> str:
    g = (generic_name or "").lower()
    rules = [
        (["cillin", "mycin", "oxacin", "floxacin", "cycline", "azithro",
          "clav", "cefixime", "ceftriaxone", "metronidazole", "clarithro",
          "ceftrix", "cefuroxime", "cephalexin"], "Antibiotic"),
        (["paracetamol", "ibuprofen", "aspirin", "tramadol", "codeine"], "Analgesic"),
        (["statin", "atorva", "simva", "rosuva", "lovastatin"], "Statin"),
        (["metformin", "gliben", "glimep", "insulin", "sitagliptin",
          "glargine", "semaglutide", "empagliflozin"], "Antidiabetic"),
        (["amlodipine", "losartan", "atenolol", "ramipril", "valsartan",
          "lisinopril", "telmisartan", "bisoprolol"], "Antihypertensive"),
        (["omeprazole", "pantoprazole", "lansoprazole", "esomeprazole",
          "rabeprazole"], "Proton Pump Inhibitor"),
        (["cetirizine", "loratadine", "fexofenadine", "chlorphenamine",
          "levocetirizine"], "Antihistamine"),
        (["diclofenac", "naproxen", "celecoxib", "ketoprofen", "meloxicam",
          "mefenamic"], "NSAID"),
        (["salbutamol", "budesonide", "fluticasone", "montelukast", "ipratropium"], "Respiratory"),
        (["pregabalin", "gabapentin"], "Neuropathic Pain"),
        (["fluoxetine", "sertraline", "alprazolam", "diazepam",
          "escitalopram", "clonazepam"], "Psychotropic"),
        (["prednisolone", "dexamethasone", "hydrocortisone", "betamethasone"], "Corticosteroid"),
        (["warfarin", "heparin", "clopidogrel", "enoxaparin", "rivaroxaban"], "Anticoagulant"),
        (["fluconazole", "itraconazole", "clotrimazole", "terbinafine"], "Antifungal"),
        (["acyclovir", "valacyclovir", "oseltamivir"], "Antiviral"),
        (["levothyroxine", "methimazole", "propylthiouracil"], "Thyroid"),
        (["furosemide", "spironolactone", "hydrochlorothiazide"], "Diuretic"),
        (["ondansetron", "domperidone", "loperamide", "metoclopramide"], "Gastroenterology"),
        (["vitamin", "cholecalciferol", "calcium", "ferrous", "folic",
          "zinc", "iron"], "Vitamins & Supplements"),
        (["sildenafil", "tadalafil", "vardenafil"], "Sexual Health"),
    ]
    for keywords, cat in rules:
        if any(k in g for k in keywords):
            return cat
    return "General"
