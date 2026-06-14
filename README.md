# 🏥 DawaiFinder — Pakistan Generic Medicine & Price Transparency Portal

> Search any branded medicine → instantly see every generic equivalent sorted cheapest-first, with live prices from Dvago, Dawaai, and Sehat.

---

## Project Structure

```
dawai-finder/
│
├── backend/                    ← FastAPI Python server
│   └── app/
│       ├── main.py             ← All API routes  (/api/search, /api/autocomplete, …)
│       ├── models.py           ← SQLAlchemy ORM  (generics → brands → retailer_prices)
│       ├── database.py         ← SQLite connection
│       └── utils.py            ← Fuzzy matching, category inference
│
├── frontend/                   ← React + Vite UI
│   ├── src/
│   │   ├── App.jsx             ← Full single-page app
│   │   ├── api.js              ← All fetch calls in one file
│   │   ├── main.jsx            ← React entry point
│   │   └── index.css           ← Global styles + animations
│   ├── index.html
│   ├── vite.config.js          ← Dev proxy: /api → localhost:8765
│   └── package.json
│
├── ingest/                     ← Data ingestion pipeline
│   ├── 00_run_pipeline.py      ← Master orchestrator
│   ├── 01_drap_pdf_parser.py   ← Parses DRAP monthly MRP PDFs
│   ├── 02_dawaai_scraper.py    ← Crawls dawaai.pk product catalog
│   └── 03_kaggle_merge.py      ← Merges 4 Kaggle Pakistan datasets
│
├── data/
│   ├── sample_medicines.csv    ← 460 medicines across 60 generics (seed data)
│   ├── retailer_prices.csv     ← 720 e-pharmacy price listings
│   └── medicines.db            ← SQLite database (auto-created)
│
├── seed.py                     ← Populates DB from CSVs (run once)
└── requirements.txt
```

---

## Prerequisites

| Tool    | Version  | Check with          |
|---------|----------|---------------------|
| Python  | ≥ 3.11   | `python --version`  |
| Node.js | ≥ 18     | `node --version`    |
| npm     | ≥ 9      | `npm --version`     |
| git     | any      | `git --version`     |

---

## Setup & Run — Step by Step

### Step 1 — Clone the repository

```bash
git clone https://github.com/muhammad-hassaan-naeem/dawai-finder.git
cd dawai-finder
```

---

### Step 2 — Set up Python (backend)

```bash
# Create and activate a virtual environment
python -m venv venv

# On Windows:
venv\Scripts\activate

# On Mac/Linux:
source venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt
```

---

### Step 3 — Seed the database

This reads the two CSV files in `data/` and populates `data/medicines.db`.  
**Run this once** (or again any time you want to reset the data).

```bash
python seed.py
```

Expected output:
```
Clearing existing data...
Seeding generics and brands...
  ✓ 60 generics, 460 brands
Seeding retailer prices...
  ✓ 720 retailer price listings

✅ Database seeded successfully. You can now start the server.
```

---

### Step 4 — Start the backend server

```bash
uvicorn backend.app.main:app --reload --port 8765
```

The API is now running at **http://localhost:8765**

- Interactive API docs: http://localhost:8765/api/docs
- Health check:         http://localhost:8765/api/health

> Leave this terminal open. Open a new terminal for the next step.

---

### Step 5 — Set up and start the frontend

```bash
cd frontend
npm install
npm run dev
```

The app is now running at **http://localhost:5173** 🎉

> The Vite dev server automatically proxies all `/api` requests to the backend on port 8765.

---

### Step 6 — Open the app

Go to **http://localhost:5173** in your browser.

Try searching:
- `Augmentin` → see 4 cheaper Co-Amoxiclav generics
- `Lipitor` → see Atorvastatin generics saving up to 69%
- `augmenten` (with a typo) → fuzzy matching corrects it automatically
- Click any category button to browse by therapeutic class

---

## Production Build (optional)

To build the frontend and serve everything from a single Python process:

```bash
# Build the React app
cd frontend
npm run build
cd ..

# Start — serves API + static frontend on one port
uvicorn backend.app.main:app --port 8765
```

Visit **http://localhost:8765**

---

## Getting the Full Pakistani Market Dataset

The default seed has 460 brands. To expand to ~25,000–50,000 medicines:

### Option A — Kaggle datasets (easiest, ~15 minutes)

1. Create a free account at [kaggle.com](https://www.kaggle.com)
2. Go to **Account → Settings → Create New Token** → downloads `kaggle.json`
3. Set your credentials:
   ```bash
   # Mac/Linux:
   export KAGGLE_USERNAME=your_username
   export KAGGLE_KEY=your_api_key

   # Windows:
   set KAGGLE_USERNAME=your_username
   set KAGGLE_KEY=your_api_key
   ```
4. Run:
   ```bash
   python ingest/00_run_pipeline.py --quick
   ```
   This downloads and merges all 4 Pakistan medicine datasets from Kaggle.

### Option B — DRAP official price lists (~30 minutes)

```bash
python ingest/00_run_pipeline.py --stage 1
```
Downloads and parses DRAP's official monthly MRP PDF files.
Add `--all-months` to get all historical months back to 2020.

### Option C — Dawaai.pk live scraper (most complete, ~2–4 hours)

```bash
# First 1000 products (test run):
python ingest/00_run_pipeline.py --stage 2 --limit 1000

# Full catalog (40k+ products):
python ingest/00_run_pipeline.py --stage 2
```

Includes `--resume` to continue interrupted runs via checkpoint file.

### Option D — Everything at once

```bash
python ingest/00_run_pipeline.py
```

---

## API Reference

All routes are prefixed with `/api/`.

| Method | Route              | Params              | Description                        |
|--------|--------------------|---------------------|------------------------------------|
| GET    | `/api/health`      | —                   | Health check                       |
| GET    | `/api/search`      | `q=<name>`          | Search brand or generic; returns alternatives |
| GET    | `/api/autocomplete`| `q=<partial>`       | Suggestions for search input       |
| GET    | `/api/generics`    | `category=<cat>`    | List all generic salts             |
| GET    | `/api/categories`  | —                   | List all therapeutic categories    |
| GET    | `/api/stats`       | —                   | Total counts                       |

### Example response: `GET /api/search?q=augmentin`

```json
{
  "original_query":   "augmentin",
  "fuzzy_corrected":  false,
  "generic": {
    "id": 5, "name": "Co-Amoxiclav", "category": "Antibiotic"
  },
  "matched_brand": {
    "name": "Augmentin", "manufacturer": "GSK",
    "form": "Tablet",    "strength": "625mg", "mrp_pkr": 680,
    "retailer_prices": [
      { "retailer": "Dvago",  "price_pkr": 676 },
      { "retailer": "Dawaai", "price_pkr": 670 }
    ]
  },
  "alternatives": [
    { "name": "Broadclav", "mrp_pkr": 260, "savings_pct": 61.8 },
    { "name": "Duomox",    "mrp_pkr": 275, "savings_pct": 59.6 },
    { "name": "Clavam",    "mrp_pkr": 295, "savings_pct": 56.6 },
    { "name": "Amclav",    "mrp_pkr": 320, "savings_pct": 52.9 }
  ]
}
```

---

## Troubleshooting

**`ModuleNotFoundError: No module named 'backend'`**
→ Make sure you're in the project root (`dawai-finder/`), not inside a subfolder.

**`Address already in use` on port 8765**
→ Kill the existing process: `lsof -ti:8765 | xargs kill` (Mac/Linux)
→ Or use a different port: `uvicorn backend.app.main:app --port 8766`

**Frontend shows blank / can't connect to API**
→ Make sure the backend is running on port 8765 before starting the frontend.
→ Check the browser console for CORS or network errors.

**`thefuzz` import error**
→ Run: `pip install thefuzz python-Levenshtein`

---

## Tech Stack

| Layer    | Technology                                          |
|----------|-----------------------------------------------------|
| Backend  | Python 3.11, FastAPI, SQLAlchemy, SQLite, thefuzz   |
| Frontend | React 18, Vite 5, vanilla CSS                       |
| Data     | DRAP Price Index, Kaggle PK datasets, Dawaai.pk     |
| Search   | Levenshtein fuzzy matching (typo-tolerant)          |

---

## License

MIT — Open source for maximum public health impact.

> *Affordable medicine access is a right, not a privilege.*
