# DeckArchitect — Universal Data & Story to Consulting Deck Studio (v1.0 MVP)

> **Part of the Unified Enterprise AI Solutions Portfolio Suite (App #3 of 4)** — demonstrating **Data Engineering (DuckDB Medallion SQL)**, **Applied AI Engineering (Multi-Agent + Interactive Human-in-the-Loop Discussion)**, **Continuous Institutional Memory (`agent_memory`)**, and **Native Consulting Office Automation (`.pptx` / `.html` / `.pdf`)**.

**Repository:** `https://github.com/KillerGenX/enterprise-data-to-deck`  
**Current Maturity:** **~30% (Working Full-Stack MVP Foundation)** — core end-to-end 4-step Wizard, DuckDB Silver/Gold SQL engine, Live Vertex AI / BYOK integration, Supabase 2-way sync, and native PowerPoint chart export are live and verified; advanced visual slide craft, relational multi-table joins, and enterprise collaboration are mapped in the Roadmap below.

---

## 1. Current State — What Is Built & Verified Today (v1.0)

### 4-Step Guided Wizard Workflow
| Step | Name | Implemented Capabilities |
|---|---|---|
| **Step 1** | **Universal Intake** | Single calm intake card accepting **Excel multi-sheet (`.xlsx`/`.xlsm`), CSV/TSV, JSON** (loaded into DuckDB in `< 0.5s`) combined with **PDF, DOCX, existing PPTX, pasted meeting/email notes, or public web URLs** (SSRF-guarded + Pre-LLM PII redaction). |
| **Step 2** | **Interactive AI Discussion** | Instant jump after file ingestion showing verified DuckDB table counts & rows while AI analyzes the actual data with a **live elapsed-seconds progress banner** (zero silent frozen spinners). AI summarizes key findings, offers clickable **Quick-Reply Chips**, updates the **Locked Deck Brief**, and saves preferences (`deck_preference`) to AI memory. |
| **Step 3** | **Editable Outline & DuckDB SQL Explorer** | Scannable 1-line slide outline editor (edit *Action Titles*, swap layout, reorder, add/delete slides) paired with an interactive **DuckDB NL-to-SQL Data Explorer** (strictly read-only `SELECT`/`WITH` whitelist) with live Recharts previews and **`+ Pin as Slide`**. |
| **Step 4** | **Live 16:9 Slide Studio & Exporters** | Real-time **SSE Multi-Agent Build** (`DuckDB Gold SQL → Slide Architect → Fact-Check Critic` with Pass #1 preservation resilience), 16:9 interactive Recharts preview across 8 consulting layouts, inline text editing, **Per-Slide AI Refine (~5s)** with continuous self-learning (`deck_correction`), custom Brand Theme/Color/Logo + Corporate `.pptx` Template upload, and native **`.pptx` (real native editable PowerPoint charts)**, standalone **`.html`**, and **`.pdf`** exports. |

### Shared Enterprise AI Suite Integration (`enterprise-ai-suite`)
- **Multi-User Auth & Encrypted BYOK Vault:** 100% synced 2-way with **App #1 (`RFP Architect`)** and **App #2 (`AccountPilot`)** via Supabase RLS (`public.user_credentials` with AES-256 Fernet encryption supporting **Google Cloud Vertex AI Service Account JSON**, **Gemini AI Studio**, and **OpenAI-Compatible** endpoints with live `/models` discovery).
- **Unified `My Company` Context Hub:** Shared `seller_profiles`, chunked RAG knowledge base (`kb_documents` / `kb_chunks`), and Universal AI Product Catalog (`product_catalog`).
- **Database Persistence & Continuous AI Learning:** Decks persist 2-way in local SQLite + Supabase RLS (`public.deck_projects`, schema in [`docs/supabase_schema_deck.sql`](docs/supabase_schema_deck.sql)), while user style preferences (`deck_preference`), slide edits (`deck_correction`), and completed decks (`deck_pattern`) compound inside shared **`public.agent_memory`**.
- **Public Demo Sandbox (`Rp 0`):** Unauthenticated visitors can test the full 4-step workflow immediately using 2 pre-seeded synthetic demos (including a live 24-row DuckDB Enterprise Q1–Q4 dataset).

---

## 2. Roadmap: From 30% MVP to 100% Enterprise Production Standard

To elevate **DeckArchitect** from a working 30% full-stack foundation to a true enterprise consulting studio ready for daily executive teams:

### A. Visual & Consulting Slide Craft (High Priority)
- [ ] **True Master Slide Layout Engine:** Map generated slides natively onto arbitrary corporate `.pptx` slide master placeholders, custom corporate fonts, and branded footer/header grids (not just blank-layout injection).
- [ ] **Advanced Executive Charts:** Add **Waterfall (Bridge)**, **Stacked 100% Bar**, **Combo Bar + Line**, **Scatter / Quadrant Matrix**, and **Mekko** charts natively in both Recharts preview and `python-pptx`.
- [ ] **Canvas Direct Manipulation:** Drag-and-drop resize/reposition elements, inline chart data table editing, and automatic overflow typography scaling.

### B. Data Engineering & Analytical Depth (DuckDB)
- [ ] **Multi-Table Relational Joins & Semantic Layer:** Automatically detect foreign keys across multiple uploaded Excel workbooks / CSV files (e.g., `vendor_payments` + `budget_plan` + `department_master`) and expose a curated semantic metrics layer.
- [ ] **Large Dataset & Warehouse Connectors:** Direct read-only connectors to **BigQuery**, **PostgreSQL / Supabase**, **Snowflake**, and **Parquet / S3** files alongside local uploads.
- [ ] **Automated Anomaly & Variance Detection:** Pre-compute MoM/QoQ/YoY deltas, Pareto 80/20 concentrations, and statistical outliers deterministically in Python/DuckDB before prompting the LLM.

### C. AI Responsiveness, Self-Learning & Streaming
- [ ] **Token-by-Token SSE Streaming Across All Stages:** Stream Stage 2 Discussion replies and Stage 3 Outlines token-by-token so heavy reasoning models feel instantaneous from second 1.
- [ ] **Active Memory Retrieval & Preference Profiles:** Let users inspect, approve, and pin explicit *"Deck Rules"* learned from past corrections (e.g., *"Always use 3 bullets max for CFO decks"*, *"Always show Margin % next to Revenue"*).
- [ ] **Smart Model Routing:** Optional fast/deep hybrid routing (fast model for rapid Discussion & SQL exploration, flagship reasoning model for final Narrative & Fact-Check Critique).

### D. Enterprise Governance & Deployment
- [ ] **Deck Versioning & Team Collaboration:** Slide-level comment threads, revision diffs, approval workflows, and shareable read-only executive web links.
- [ ] **Scheduled Data-to-Deck Refresh:** Re-run DuckDB SQL queries on refreshed weekly/monthly spreadsheets to auto-regenerate updated QBR/Board decks with one click.
- [ ] **Production Cloud Deployment:** Deploy Next.js static export to Cloudflare Pages and FastAPI + DuckDB worker to Cloud Run / Fly.io / VPS with automated GitHub Actions CI/CD.

---

## 3. Architecture & Tech Stack

- **Frontend:** Next.js 15 (Static Export), React 19, TypeScript, Tailwind CSS v4, Recharts, Lucide React, Supabase JS Auth.
- **Backend:** FastAPI, Python 3.12, **DuckDB** (Medallion Bronze → Silver → Gold read-only SQL), `openpyxl`, `pypdf`, `python-docx`, `python-pptx`, `reportlab`, `cryptography` (AES-256 Fernet), `PyJWT` (native Vertex AI OAuth2 RS256).
- **Database & Auth:** Shared Supabase PostgreSQL with Row-Level Security (`enterprise-ai-suite`) + local SQLite/DuckDB offline fallback.

---

## 4. Local Setup & Verification

### Step 1 — One-Time Supabase Table Setup (Shared Suite)
Run [`docs/supabase_schema_deck.sql`](docs/supabase_schema_deck.sql) once inside the Supabase SQL Editor for your `enterprise-ai-suite` project.

### Step 2 — Backend (FastAPI + DuckDB)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### Step 3 — Frontend (Next.js 15)
```powershell
cd frontend
npm install
npm run build
npm run dev
```

Open `http://localhost:3000`.
