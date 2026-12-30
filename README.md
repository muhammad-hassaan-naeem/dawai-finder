# DawaiFinder — Pakistan Generic Medicine Comparator

Search a medicine brand and review alternatives from the included dataset. The app compares composition, dosage form, strength, and release profile; retailer prices are sample listings, not live quotes.

> **Medical information only:** Do not substitute a medicine based only on this app. Confirm the exact product and suitability with a licensed pharmacist or clinician.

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
│       ├── taxonomy.py         ← Therapeutic category mapping
│       └── utils.py            ← Normalization and fuzzy matching
│
├── frontend/                   ← React + Vite UI
│   ├── src/
│   │   ├── App.jsx
│   │   ├── api.js
│   │   ├── components/
│   │   ├── main.jsx
│   │   └── index.css
│   ├── index.html
│   ├── vite.config.js          ← Dev proxy: /api → localhost:8765
│   └── package.json
│
├── ingest/                     ← Optional data ingestion pipeline
│   ├── 00_run_pipeline.py      ← Master orchestrator
│   ├── drap_pdf_parser.py      ← DRAP price-list parser
│   ├── dawaai_scraper.py       ← Dawaai product scraper
│   ├── kaggle_merge.py         ← Kaggle dataset merger
│   └── sources/                ← Source adapters
│
├── data/
│   ├── sample_medicines.csv    ← 460 sample medicine rows
│   ├── retailer_prices.csv     ← 720 sample retailer listings
│   └── medicines.db            ← SQLite database (created by seed.py)
│
├── seed.py                     ← Rebuilds the database from the CSVs
└── requirements.txt
```

The CSV counts describe the checked-in sample dataset; retailer prices are not updated automatically.

---

## Prerequisites

| Tool    | Version  | Check with          |
|---------|----------|---------------------|
| Python  | 3.11 or 3.12 recommended | `python --version` |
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
# Create a virtual environment
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

# Windows Command Prompt:
.\.venv\Scripts\activate.bat

# macOS/Linux:
source .venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt
```

The pinned dependencies have not been validated on Python 3.14; use Python 3.11 or 3.12 if installation fails on a newer interpreter.

---

### Step 3 — Seed the database

This reads the CSV files in `data/` and recreates `data/medicines.db`. **It drops existing database tables and data**, so rerun it only when you intend to reset the local database.

```bash
python seed.py
```

The checked-in CSVs contain 460 medicine rows across 60 generic names and 720 retailer-price rows. Invalid or duplicate rows may be skipped during seeding.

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
- `Augmentin` → compare matching Co-Amoxiclav brands
- `Lipitor` → compare matching Atorvastatin brands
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

## Optional Data Ingestion

The pipeline can fetch external data and update the local database. Results depend on source availability and are not guaranteed to be complete or current. Review each source's terms and access rules before running it.

On Windows PowerShell, enable UTF-8 output for pipeline commands because some progress messages contain Unicode:

```powershell
$env:PYTHONUTF8 = "1"
```

### Stage 3 — Kaggle datasets

1. Create a free account at [kaggle.com](https://www.kaggle.com)
2. Go to **Account → Settings → Create New Token** → downloads `kaggle.json`
3. Set your credentials:
   ```bash
   # Mac/Linux:
   export KAGGLE_USERNAME=your_username
   export KAGGLE_KEY=your_api_key

   # Windows PowerShell:
   $env:KAGGLE_USERNAME="your_username"
   $env:KAGGLE_KEY="your_api_key"

   # Windows Command Prompt:
   set KAGGLE_USERNAME=your_username
   set KAGGLE_KEY=your_api_key
   ```
4. Run:
   ```bash
   python ingest/00_run_pipeline.py --quick
   ```
   This downloads and merges the configured Pakistan medicine datasets from Kaggle.

### Stage 1 — DRAP price lists

```bash
python ingest/00_run_pipeline.py --stage 1
```
Downloads and parses DRAP price-list PDFs. Add `--all-months` to check additional archive pages.

### Stage 2 — Dawaai.pk scraper

```bash
# First 1000 products (test run):
python ingest/00_run_pipeline.py --stage 2 --limit 1000

# Crawl without a product limit:
python ingest/00_run_pipeline.py --stage 2
```

The scraper saves a URL checkpoint and can skip previously processed URLs on a later run. The pipeline does not have a `--resume` command-line option.

### Run every stage

```bash
python ingest/00_run_pipeline.py
```

Use `python ingest/00_run_pipeline.py --dry-run` to print the planned stages without starting ingestion. The available options are `--stage 1|2|3|4`, `--quick`, `--limit N`, and `--all-months`; see `--help` for details. Kaggle downloads require API credentials configured as described in the [Kaggle API instructions](https://www.kaggle.com/docs/api).

---

## API Reference

All routes are prefixed with `/api/`.

| Method | Route              | Params              | Description                        |
|--------|--------------------|---------------------|------------------------------------|
| GET    | `/api/health`      | —                   | Health check                       |
| GET    | `/api/search`      | `q=<name>`; optional `brand_id`, `same_form_only` | Search a brand or generic and return alternatives |
| GET    | `/api/autocomplete`| `q=<partial>`       | Suggestions for search input       |
| GET    | `/api/generics`    | `category=<cat>`    | List all generic salts             |
| GET    | `/api/categories`  | —                   | List all therapeutic categories    |
| GET    | `/api/stats`       | —                   | Total counts                       |

By default, `/api/search` returns alternatives matching the reference medicine's composition, form, strength, and release profile. Set `same_form_only=false` to include non-comparable products, which include a mismatch reason. Use `brand_id` to select a specific brand when names are duplicated.

Example request:

```bash
curl "http://localhost:8765/api/search?q=augmentin"
```

---

## Troubleshooting

**`ModuleNotFoundError: No module named 'backend'`**
→ Make sure you're in the project root (`dawai-finder/`), not inside a subfolder.

**`Address already in use` on port 8765**
→ Stop the process using that port, or choose another backend port. If you change it, update `server.proxy./api.target` in `frontend/vite.config.js` to match.

**Frontend shows blank / can't connect to API**
→ Make sure the backend is running on port 8765 before starting the frontend.
→ Check the browser console for CORS or network errors.

**Python dependency installation fails on a newer Python version**
→ Use Python 3.11 or 3.12 with a fresh virtual environment, then reinstall `requirements.txt`.

---

## Tech Stack

| Layer    | Technology                                          |
|----------|-----------------------------------------------------|
| Backend  | Python, FastAPI, SQLAlchemy, SQLite, thefuzz        |
| Frontend | React 18, Vite 5, vanilla CSS                       |
| Data     | Checked-in sample CSVs; optional DRAP, Kaggle, and Dawaai ingestion |
| Search   | Fuzzy matching and strict medicine comparability   |

---

## License

MIT — Open source for maximum public health impact.

> *Affordable medicine access is a right, not a privilege.*
