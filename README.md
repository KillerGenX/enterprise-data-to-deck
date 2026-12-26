# DeckArchitect v3.0 — Cinematic Customer Presentation & Data-to-Deck Studio

> **Part of the Unified Enterprise AI Solutions Portfolio Suite (App #3 of 4)** — built to outperform **Gamma**, **Beautiful.ai**, **Chronicle**, and **Prezent** for customer-facing executive presentations: combining **AI Photos & 18 Curated Cinematic Artworks**, **10 Executive Playbook Recipes + "Clone My `.pptx` Deck"**, **17 Consulting Layouts & 10 Curated Themes**, **True Corporate `.pptx` Master Analyzer**, **DuckDB Auto-Analytics + 1-Click QBR Refresh**, **Smart Multi-Model AI Routing (`fast` vs `deep`)**, **Cross-App Handoff (App #1 `RFP Architect` + App #2 `AccountPilot`)**, and **Dual-Mode Deliverables (`.pptx` · 16:9 Visual `.pdf` · Offline Interactive `.html`)**.

**Repository:** `https://github.com/KillerGenX/enterprise-data-to-deck`  
**Design System:** **Warm Boutique Executive 2026** (Warm Archival Ivory `#FAF9F6` default + Warm Obsidian `#0F0F0E` dark mode, sticky recessed stone sidebar `#F5F3EE`, charcoal CTAs `#18181B`, restrained emerald `#059669`, Framer Motion spring choreography, portalized `SlideOverDrawer`s & `StyledSelect`, and global `Ctrl+K` Command Palette).

---

## 1. Shared Portfolio Suite (`enterprise-ai-suite`)

| App | Product | Shared Supabase Tables |
|---|---|---|
| **App #1** | **RFP Architect v6.0** (`enterprise-rfp-architect`) — Tender Shredding, Hybrid RAG, Deal Desk & 4-Format Proposals | `rfp_projects`, `rfp_project_chunks`, plus shared suite tables |
| **App #2** | **AccountPilot** (`autonomous-account-strategy-agent`) — Proactive Account Strategy & Pitch Handoffs | `agent_accounts`, plus shared suite tables |
| **App #3** *(this repo)* | **DeckArchitect v3.0** — Cinematic Customer Presentation & Data-to-Deck Studio | `deck_projects`, plus shared `user_credentials`, `seller_profiles`, `product_catalog`, `kb_documents`, `kb_chunks`, `agent_memory` |
| **App #4** *(Planned)* | **Enterprise AI Gateway** (`enterprise-ai-gateway`) — Unified Governance, Routing & Audit Layer | Shared credentials, memory & audit tables |

---

## 2. Architecture & Flow

```mermaid
flowchart LR
    H["Cross-App Handoff<br/>RFP Architect + AccountPilot"] --> S1
    U["Universal Intake<br/>Excel / CSV / PDF 300p / DOCX /<br/>PPTX / Images / EML / URL"] --> D["DuckDB Engine + Analytics<br/>Indo Currency + TOTAL Strip +<br/>Pareto / Trends / Anomalies"]
    R["10 Playbook Recipes<br/>+ Clone My .pptx"] --> S2
    M["Corporate .pptx Master DNA<br/>theme1.xml + Fonts + Margins"] --> OUT
    V["Visual Studio<br/>Vertex Imagen 3 / Gemini / OpenAI<br/>+ 18 Curated HD Artworks"] --> S4
    D --> S1["1. Sources & Data<br/>Live Preview + Analytics"]
    S1 --> S2["2. AI Discussion (fast)<br/>Tailored Questions + Brief Lock"]
    S2 --> S3["3. Outline & SQL (deep/fast)<br/>17 Layouts + Schema Chips + Repair"]
    S3 --> S4["4. 16:9 Boardroom Studio<br/>10 Themes + 9 Charts + Theater Mode"]
    S4 --> OUT["Dual-Mode Exports<br/>Client-Safe vs Internal Presenter<br/>PPTX / 16:9 PDF / Offline HTML"]
    D -.->|"1-Click QBR Refresh"| S4
    S4 -.->|"Auto Edit-Diff"| MEM["Two-Way Self-Learning<br/>Pinned SOPs (#0) + agent_memory"]
    MEM -.->|"Rank #0 Grounding"| S2
```

---

## 3. What Is New in v3.0 (vs Gamma · Beautiful.ai · Chronicle · Prezent)

### A. Cinematic Visual Studio & AI Photo/Illustration Engine
- **AI Image Generation (BYOK):** Native support for **Vertex AI Imagen 3**, **Gemini Native Image (`gemini-2.5-flash-image`)**, and **OpenAI Images (`gpt-image-1` / `dall-e-3`)** with 5 editorial art direction styles (`cinematic_photo`, `editorial_3d`, `architectural_blueprint`, `abstract_silk`, `flat_vector`).
- **18 Curated High-Res Procedural Artworks (Rp 0 Offline):** 6 executive categories (`Cloud & AI Infrastructure`, `Executive Strategy & Boardroom`, `Cybersecurity & Zero Trust`, `Telecom & Connectivity Grid`, `Financial Growth & Analytics`, `Industrial & Smart Operations`) — 2× supersampled numpy/Pillow artwork cached locally (`0.003s` warm load).
- **Persistent User Asset Library:** Upload your own PNG/JPEG/WEBP photography, auto-resized and reused across slides inside the Studio **`Visuals`** inspector tab.
- **Full-Bleed Cinematic Scrims:** Cover & Section Divider slides automatically apply crisp dark gradient scrim overlays over visuals for razor-sharp white executive typography.

### B. 10 Executive Playbook Recipes + "Clone My `.pptx` Deck"
- **10 Built-In Customer & Board Blueprints:** *Customer Discovery Pitch*, *Commercial Solution Proposal*, *Executive QBR Review*, *Board & CFO Financial Review*, *CIO Architecture Workshop*, *5-Slide Executive Brief*, *Keynote Product Vision*, *Renewal & Expansion Pitch*, *Strategic Diagnostic*, and *Executive Growth / Investor Narrative* — each with tailored Step 2 clarification questions & recommended theme.
- **Clone My `.pptx`:** Upload any existing `.pptx` deck to extract its slide sequence, shape patterns, visual slots, and theme mood as a reusable custom Playbook Recipe.

### C. 17 Consulting Layouts · 10 Curated Themes · 9 Chart Types
- **17 Layouts:** `cover`, `section_divider`, `agenda_navigator`, `hero_visual_split`, `kpi_grid`, `chart_insight`, `comparison_split`, `data_table`, `commercial_pricing`, `pricing_tiers` (3-tier commercial cards w/ `Recommended` highlight), `case_study_spotlight` (Challenge · Solution · 3-KPI Verified Impact · Quote), `process_chevron`, `architecture_diagram` (offline 2× Pillow Mermaid renderer), `process_architecture`, `timeline_roadmap`, `matrix_2x2`, and `executive_takeaways`.
- **10 Executive Themes:** `navy-emerald`, `clean-slate`, `editorial-ivory`, `corporate-dark`, `custom`, **`obsidian-gold`**, **`midnight-cobalt`**, **`forest-editorial`**, **`terracotta-warm`**, and **`nordic-mono`**.
- **9 Chart Types:** `bar` (McKinsey `highlight_label` focus bar), `horizontal_bar`, `stacked_bar`, `combo` (Bars + Line dual-axis), `waterfall` (emerald/rose/total bridge), `line`, `area`, `donut` (center hero KPI + `%` legend), and `none`.

### D. Corporate `.pptx` Master Analyzer, 1-Click QBR Refresh & Cross-App Handoff
- **Corporate `.pptx` Master DNA:** Parses `ppt/theme/theme1.xml` corporate fonts, extracted color palette swatches (click-to-copy hex in `My Company`), slide aspect ratio, layout names, and safe header/footer margins — inherited cleanly during `.pptx` export!
- **1-Click QBR Data Refresh:** Drop a refreshed Excel/CSV file directly inside Slide Studio (`Refresh Data`) to re-execute DuckDB SQL queries and live-update charts & KPIs without rebuilding the deck.
- **Cross-App Handoff (`Import from Suite`):** Pull sanitized dossiers straight from **App #1 (`RFP Architect`)** and **App #2 (`AccountPilot`)** into a customer-ready pitch deck in 1 click (strips internal margins/COGS automatically).

### E. Dual-Mode 3-Format Deliverables (`Client-Safe` vs `Internal Presenter`)
| Format | `Client-Safe` (`?mode=client`, default) | `Internal Presenter` (`?mode=internal`) |
|---|---|---|
| **PowerPoint (`.pptx`)** | 17 native designs, 10 themes, full-bleed cover scrims, Master DNA inheritance, auto-paginated tables, **ZERO speaker notes / raw SQL / LLM metadata** | Adds speaker notes, `sql_provenance`, verification badges & **Internal Fact-Check Scorecard** slide |
| **16:9 Visual PDF (`.pdf`)** | **True `13.333" × 7.5"` landscape slide deck** w/ 2× supersampled charts, Mermaid diagrams & cinematic visuals — **ZERO notes / raw SQL** | Adds presenter cue strip & **Internal Fact-Check & Notes Appendix** |
| **Interactive HTML (`.html`)** | **100% offline** standalone deck (zero CDN links), SVG + HD PNG charts, Overview Grid (`G`), Fullscreen (`F`), `@media print` 16:9 — **ZERO notes/SQL in View Source** | Adds **`N` Presenter Notes Drawer**, verification badges & SQL provenance |

---

## 4. Key API Endpoints (v3.0)
| Method | Endpoint | Purpose |
|---|---|---|
| `GET`/`POST`/`DELETE` | `/api/v1/recipes`, `/recipes/clone-pptx`, `/recipes/{id}` | 10 Built-In Playbooks + `.pptx` Structure Cloning |
| `GET`/`POST`/`DELETE` | `/api/v1/assets`, `/assets/upload`, `/assets/{id}` | 18 Curated Cinematic Artworks + User Image Library |
| `POST` | `/api/v1/decks/{id}/slides/{n}/generate-visual` | AI Image Gen (Imagen 3 / Gemini / OpenAI) + Procedural HD fallback |
| `POST` | `/api/v1/decks/{id}/refresh-data` | 1-Click QBR Excel/CSV refresh re-running DuckDB slide SQL |
| `GET`/`POST` | `/api/v1/handoff/sources`, `/handoff/import` | Cross-App Handoff from `RFP Architect` & `AccountPilot` |
| `GET`/`POST` | `/api/v1/company/template/inspect`, `/company/template` | Corporate `.pptx` Master DNA extraction & caching |
| `POST` | `/api/v1/decks/intake`, `/briefing`, `/discuss`, `/outline/generate`, `/generate-stream` | Recipe-aware Smart Multi-Model SSE pipeline with 12s heartbeats |
| `GET` | `/api/v1/decks/{id}/export/{pptx\|pdf\|html}?mode=client\|internal` | Dual-Mode Boardroom Deliverable Exports |

---

## 5. Verification Status (v3.0)
- **Backend Suite:** `15/15 pytest PASSED` (`test_deck_suite.py` 4 + `test_deck_v2_suite.py` 6 + `test_deck_v3_suite.py` 5) covering Indonesian currency parsing, messy Excel row-7 headers + `TOTAL` strip, Smart Multi-Model routing, 10 recipes + `.pptx` cloning, 18 artworks + AI visual generator, Master DNA analyzer, Cross-App Handoff, 1-Click QBR refresh, and zero client-mode leaks across all 17 layouts & 10 themes.
- **Frontend Build:** `npm run build` **0 errors** (TypeScript / ESLint / Next.js static export).
- **Hygiene & Privacy:** Zero leaked keys, zero employer references, zero external font CDN fetches, custom portalized `StyledSelect`.

---

## 6. Local Setup & Run

### Backend (FastAPI + DuckDB + PyMuPDF + Pillow)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### Frontend (Next.js 15 + Tailwind v4 + Framer Motion + Recharts)
```powershell
cd frontend
npm install
npm run build
npm run dev
```

Open `http://localhost:3000`. Press **`Ctrl+K`** for Command Palette, **`F`** for Fullscreen Theater Mode inside Slide Studio.
