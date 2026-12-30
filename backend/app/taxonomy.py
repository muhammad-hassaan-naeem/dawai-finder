"""
backend/app/taxonomy.py — Canonical therapeutic classes & salt compositions.

Loaded by utils.py, seed.py, and ingest scripts. seed.py fails loudly if any
canonical generic salt lacks a mapped therapeutic class or conflicts across rows.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

VALID_CATEGORIES = frozenset({
    "Analgesic",
    "Antibiotic",
    "Anticoagulant",
    "Antidiabetic",
    "Antifungal",
    "Antihistamine",
    "Antihypertensive",
    "Antiplatelet",
    "Antiviral",
    "Corticosteroid",
    "Diuretic",
    "Gastroenterology",
    "NSAID",
    "Neuropathic Pain",
    "Proton Pump Inhibitor",
    "Psychotropic",
    "Respiratory",
    "Sexual Health",
    "Statin",
    "Thyroid",
    "Vitamins & Supplements",
    "General",
})

# Explicit canonical mapping: lowercase generic_name -> validated therapeutic class.
CANONICAL_CATEGORY_MAP: Dict[str, str] = {
    # Single-ingredient generics (60 from sample_medicines.csv)
    "acyclovir": "Antiviral",
    "alprazolam": "Psychotropic",
    "amlodipine": "Antihypertensive",
    "amoxicillin": "Antibiotic",
    "atenolol": "Antihypertensive",
    "atorvastatin": "Statin",
    "azithromycin": "Antibiotic",
    "calcium carbonate": "Vitamins & Supplements",
    "cefixime": "Antibiotic",
    "ceftriaxone": "Antibiotic",
    "celecoxib": "NSAID",
    "cetirizine": "Antihistamine",
    "ciprofloxacin": "Antibiotic",
    "clarithromycin": "Antibiotic",
    "clopidogrel": "Antiplatelet",
    "co-amoxiclav": "Antibiotic",
    "dexamethasone": "Corticosteroid",
    "diclofenac": "NSAID",
    "domperidone": "Gastroenterology",
    "doxycycline": "Antibiotic",
    "escitalopram": "Psychotropic",
    "esomeprazole": "Proton Pump Inhibitor",
    "ferrous sulphate": "Vitamins & Supplements",
    "fexofenadine": "Antihistamine",
    "fluconazole": "Antifungal",
    "fluticasone": "Respiratory",
    "folic acid": "Vitamins & Supplements",
    "furosemide": "Diuretic",
    "gabapentin": "Neuropathic Pain",
    "glibenclamide": "Antidiabetic",
    "glimepiride": "Antidiabetic",
    "ibuprofen": "NSAID",
    "insulin glargine": "Antidiabetic",
    "lansoprazole": "Proton Pump Inhibitor",
    "levothyroxine": "Thyroid",
    "lisinopril": "Antihypertensive",
    "loperamide": "Gastroenterology",
    "loratadine": "Antihistamine",
    "losartan": "Antihypertensive",
    "metformin": "Antidiabetic",
    "metronidazole": "Antibiotic",
    "montelukast": "Respiratory",
    "naproxen": "NSAID",
    "omeprazole": "Proton Pump Inhibitor",
    "ondansetron": "Gastroenterology",
    "pantoprazole": "Proton Pump Inhibitor",
    "paracetamol": "Analgesic",
    "prednisolone": "Corticosteroid",
    "pregabalin": "Neuropathic Pain",
    "ramipril": "Antihypertensive",
    "rosuvastatin": "Statin",
    "salbutamol": "Respiratory",
    "sertraline": "Psychotropic",
    "sildenafil": "Sexual Health",
    "simvastatin": "Statin",
    "spironolactone": "Diuretic",
    "tadalafil": "Sexual Health",
    "tramadol": "Analgesic",
    "vitamin d3": "Vitamins & Supplements",
    "warfarin": "Anticoagulant",
    # Separated multi-ingredient combinations
    "calcium carbonate + cholecalciferol": "Vitamins & Supplements",
    "ezetimibe + simvastatin": "Statin",
    "ferrous sulphate + folic acid": "Vitamins & Supplements",
    "ferrous sulphate + multivitamins": "Vitamins & Supplements",
    "glibenclamide + metformin": "Antidiabetic",
    "hydrochlorothiazide + losartan": "Antihypertensive",
    "hydrochlorothiazide + ramipril": "Antihypertensive",
    "metronidazole + nystatin": "Antibiotic",
    "misoprostol + naproxen": "NSAID",
    "omeprazole + sodium bicarbonate": "Proton Pump Inhibitor",
    "paracetamol + caffeine": "Analgesic",
    "paracetamol + pseudoephedrine + chlorpheniramine": "Respiratory",
    "sildenafil + vardenafil": "Sexual Health",
}

# Known non-delimited combination names -> canonical ingredient tuple (sorted lowercase INN).
KNOWN_COMBINATION_SALTS: Dict[str, Tuple[str, ...]] = {
    "co-amoxiclav": ("amoxicillin", "clavulanic acid"),
    "amoxicillin/clavulanic acid": ("amoxicillin", "clavulanic acid"),
    "amoxicillin + clavulanic acid": ("amoxicillin", "clavulanic acid"),
    "augmentin": ("amoxicillin", "clavulanic acid"),
}

# Keyword fallbacks only for unmapped external ingest records (strictly ordered!).
KEYWORD_CATEGORY_RULES: List[Tuple[List[str], str]] = [
    (["cillin", "mycin", "oxacin", "floxacin", "cycline", "azithro",
      "clav", "cefixime", "ceftriaxone", "metronidazole", "clarithro",
      "cefuroxime", "cephalexin"], "Antibiotic"),
    (["diclofenac", "naproxen", "celecoxib", "ketoprofen", "meloxicam",
      "mefenamic", "ibuprofen"], "NSAID"),
    (["paracetamol", "acetaminophen", "aspirin", "tramadol", "codeine"], "Analgesic"),
    (["statin", "atorva", "simva", "rosuva", "lovastatin", "ezetimibe"], "Statin"),
    (["metformin", "gliben", "glimep", "insulin", "sitagliptin",
      "glargine", "semaglutide", "empagliflozin"], "Antidiabetic"),
    (["amlodipine", "losartan", "atenolol", "ramipril", "valsartan",
      "lisinopril", "telmisartan", "bisoprolol"], "Antihypertensive"),
    (["omeprazole", "pantoprazole", "lansoprazole", "esomeprazole",
      "rabeprazole"], "Proton Pump Inhibitor"),
    (["cetirizine", "loratadine", "fexofenadine", "chlorphenamine",
      "levocetirizine"], "Antihistamine"),
    (["salbutamol", "budesonide", "fluticasone", "montelukast",
      "ipratropium", "pseudoephedrine"], "Respiratory"),
    (["pregabalin", "gabapentin"], "Neuropathic Pain"),
    (["fluoxetine", "sertraline", "alprazolam", "diazepam",
      "escitalopram", "clonazepam"], "Psychotropic"),
    (["prednisolone", "dexamethasone", "hydrocortisone", "betamethasone"], "Corticosteroid"),
    (["clopidogrel", "ticagrelor", "prasugrel"], "Antiplatelet"),
    (["warfarin", "heparin", "enoxaparin", "rivaroxaban", "apixaban"], "Anticoagulant"),
    (["fluconazole", "itraconazole", "clotrimazole", "terbinafine", "nystatin"], "Antifungal"),
    (["acyclovir", "valacyclovir", "oseltamivir"], "Antiviral"),
    (["levothyroxine", "methimazole", "propylthiouracil"], "Thyroid"),
    (["furosemide", "spironolactone", "hydrochlorothiazide"], "Diuretic"),
    (["ondansetron", "domperidone", "loperamide", "metoclopramide"], "Gastroenterology"),
    (["vitamin", "cholecalciferol", "calcium", "ferrous", "folic",
      "zinc", "iron"], "Vitamins & Supplements"),
    (["sildenafil", "tadalafil", "vardenafil"], "Sexual Health"),
]


class TaxonomyError(ValueError):
    """Raised when a generic salt lacks a valid class or conflicts across records."""


def resolve_category(generic_name: str, provided_category: str = "", strict: bool = False) -> str:
    """Resolve canonical therapeutic class by generic salt (never by brand name)."""
    key = " ".join((generic_name or "").strip().lower().split())
    if key in CANONICAL_CATEGORY_MAP:
        return CANONICAL_CATEGORY_MAP[key]

    # Try sorted '+' salt order for combinations written out of alphabetical order
    if "+" in key:
        sorted_key = " + ".join(sorted(p.strip() for p in key.split("+") if p.strip()))
        if sorted_key in CANONICAL_CATEGORY_MAP:
            return CANONICAL_CATEGORY_MAP[sorted_key]

    if strict:
        raise TaxonomyError(
            f"Unmapped generic salt in canonical taxonomy: {generic_name!r}. "
            "Add it to backend/app/taxonomy.py before seeding."
        )

    for keywords, cat in KEYWORD_CATEGORY_RULES:
        if any(k in key for k in keywords):
            return cat

    cleaned = " ".join((provided_category or "").strip().split())
    return cleaned if cleaned in VALID_CATEGORIES else "General"
