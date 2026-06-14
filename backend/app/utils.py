import re
from thefuzz import process, fuzz


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip())


def normalize_strength(raw: str) -> str:
    m = re.search(r"(\d+\.?\d*\s*(?:mg|g|ml|mcg|iu|%|unit))", raw, re.IGNORECASE)
    return m.group(1).strip() if m else raw.strip()


def fuzzy_match(query: str, choices: list, threshold: int = 60):
    if not choices:
        return None
    result = process.extractOne(query, choices, scorer=fuzz.WRatio)
    if result and result[1] >= threshold:
        return result[0]
    return None


def best_fuzzy_matches(query: str, choices: list, limit: int = 5, threshold: int = 50):
    results = process.extract(query, choices, scorer=fuzz.WRatio, limit=limit)
    return [r[0] for r in results if r[1] >= threshold]


def infer_category(generic_name: str) -> str:
    g = generic_name.lower()
    rules = [
        (["cillin", "mycin", "oxacin", "floxacin", "cycline", "azithro",
          "clav", "cefixime", "ceftriaxone", "metronidazole", "clarithro",
          "ceftrix", "doxycycline"], "Antibiotic"),
        (["paracetamol", "ibuprofen", "aspirin", "tramadol", "codeine",
          "naproxen"], "Analgesic"),
        (["statin", "atorva", "simva", "rosuva", "lovastatin"],     "Statin"),
        (["metformin", "gliben", "glimep", "insulin", "sitagliptin",
          "glargine"], "Antidiabetic"),
        (["amlodipine", "losartan", "atenolol", "ramipril", "valsartan",
          "lisinopril"], "Antihypertensive"),
        (["omeprazole", "pantoprazole", "lansoprazole", "esomeprazole"],
         "Proton Pump Inhibitor"),
        (["cetirizine", "loratadine", "fexofenadine", "chlorphenamine"],
         "Antihistamine"),
        (["diclofenac", "naproxen", "celecoxib", "ketoprofen"],      "NSAID"),
        (["salbutamol", "budesonide", "fluticasone", "montelukast"],  "Respiratory"),
        (["fluoxetine", "sertraline", "alprazolam", "diazepam",
          "escitalopram", "pregabalin", "gabapentin"],                "Psychotropic"),
        (["prednisolone", "dexamethasone", "hydrocortisone"],         "Corticosteroid"),
        (["warfarin", "heparin", "clopidogrel", "enoxaparin"],        "Anticoagulant"),
        (["fluconazole", "itraconazole", "clotrimazole"],             "Antifungal"),
        (["acyclovir", "valacyclovir", "oseltamivir"],                "Antiviral"),
        (["levothyroxine", "methimazole", "propylthiouracil"],        "Thyroid"),
        (["furosemide", "spironolactone", "hydrochlorothiazide"],     "Diuretic"),
        (["ondansetron", "domperidone", "loperamide", "omeprazole"],  "Gastroenterology"),
        (["vitamin", "calcium", "ferrous", "folic", "zinc", "iron"],  "Vitamins & Supplements"),
        (["sildenafil", "tadalafil", "vardenafil"],                   "Sexual Health"),
    ]
    for keywords, cat in rules:
        if any(k in g for k in keywords):
            return cat
    return "General"
