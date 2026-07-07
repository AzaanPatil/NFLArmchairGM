# 🏈 NFLArmchairGM

*A data-driven platform for simulating NFL front office decision-making*

---

## 🚀 Overview

**NFLArmchairGM** is a modular analytics and simulation platform designed to replicate the real-world decision-making process of an NFL general manager.

By combining data engineering, machine learning, and interactive systems, this project aims to model how teams evaluate talent, manage rosters, and build competitive organizations.

---

## 🎯 Vision

NFLArmchairGM is not just a single project—it is a **scalable ecosystem** of tools that answer core front-office questions:

* Who should we draft?
* Where is our roster weakest?
* Is this player worth the investment?
* Are we building a winning team?

---

## 🧩 Modules

### 🏈 DraftIQ *(Current Focus)*

A data pipeline and analytics engine that evaluates NFL draft decisions.

**Features:**

* Compare mock drafts to actual draft results
* Compute accuracy metrics for analysts
* Analyze draft trends and decision patterns
* Build foundation for future ML models

---

### 🔮 Planned Modules

#### 💰 Contracts & Salary Cap

* Cap space tracking
* Contract valuation
* Dead cap and flexibility analysis

#### 🧠 Roster Builder

* Depth chart evaluation
* Team needs identification
* Positional strength modeling

#### 📈 Player Value Engine

* Career performance modeling
* Positional value analysis
* Prospect evaluation

#### 🎮 Simulation Engine

* Team strength modeling
* Season outcome prediction
* Scenario testing

---

## 🏗️ Architecture

```text
NFLArmchairGM/
│
├── core/               # Shared data models (Player, Team, League)
├── draft_iq/           # Draft analytics module
│   ├── scraping/       # Data scraping from web sources
│   ├── systems/        # Core logic (comparison, metrics)
│   ├── analysis/       # Notebooks + visualizations
│   ├── data/           # Raw + processed datasets
│   └── main.py         # Pipeline entry point
│
├── utils/              # Shared utilities
└── main.py             # Future central hub
```

---

## 🌐 Web Application (Django + React, in progress)

The project is now also an installable Python package with a Django + DRF
backend under `webapp/` and a React (Vite) frontend under `frontend/`. The
CLI modules above are unaffected — this sits alongside them.

Three tiers exist and are enforced end-to-end: **Guest** (no account,
`AllowAny` endpoints), **User** (logged in via Google/Apple OAuth,
`IsAuthenticated`), **Admin** (`is_staff`, `IsAdminUser` + Django admin).
Feature content lands phase-by-phase; Phase 1 is the auth/permission
plumbing itself.

**Backend:**
```bash
pip install -e ".[web]"      # editable install + Django/DRF/allauth/psycopg
cp .env.example .env         # optional — defaults to local SQLite, OAuth disabled
python manage.py migrate
python manage.py import_teams
python manage.py createsuperuser   # optional, for /admin/
python manage.py runserver
```

**Frontend** (requires Node.js — not installed/verified in this environment,
so treat the `frontend/` scaffold as written-but-unrun until someone with
Node confirms it):
```bash
cd frontend
npm install
npm run dev      # http://localhost:5173, proxies /api and /accounts to :8000
```

Google/Apple sign-in won't work until you supply real OAuth credentials in
`.env` (see the setup notes in `.env.example`) — the app boots fine without
them, only the login buttons are inert. Set `DATABASE_URL` in `.env` to
point at Postgres for anything beyond local dev.

---

## 🔄 Data Pipeline

```text
Web Data → Scraping → Raw CSV → Cleaning → Analysis → Metrics → ML (future)
```

---

## 📊 Example Outputs

* Average mock draft error
* Analyst accuracy rankings
* Draft position vs outcome trends
* Team drafting tendencies

---

## 🧪 Technologies Used

* Python
* Pandas
* NumPy
* Scikit-learn *(planned)*
* BeautifulSoup / Requests *(data scraping)*
* Matplotlib / Seaborn *(visualization)*

---

## 🎬 Current Status

🚧 **Early Development**

### ✅ Completed

* Project architecture and modular structure
* DraftIQ pipeline skeleton
* Initial data scraping framework

### 🔄 In Progress

* Scraping real draft data
* Mock vs actual comparison system
* Accuracy metrics computation

### 🔜 Planned

* Multi-year draft analysis
* Visualization dashboards
* Machine learning integration
* Additional modules (Roster, Contracts, Simulation)

---

## 🧠 What This Project Demonstrates

* End-to-end data pipeline design
* Web scraping and data engineering
* Modular system architecture
* Analytical thinking and modeling
* Scalable project development

---

## 📌 Why This Project Matters

NFLArmchairGM bridges the gap between **data analysis and real-world decision-making**, modeling how professional teams evaluate talent and build winning rosters.

---

## 🚀 Future Direction

* Expand into a full interactive GM simulation platform
* Add web-based dashboards (Streamlit / React)
* Integrate real-time and historical data sources
* Build predictive models for team success

---

## 📄 License

MIT License
