# DESIGN.md — DeckArchitect v2.0 (Warm Boutique Executive 2026)

> Visual contract for **DeckArchitect** (`enterprise-data-to-deck`). Every screen, drawer, chart, PPTX slide, 16:9 visual PDF page, and interactive HTML deck follows this design system so the product reads like a boutique strategy firm's executive studio — calm, exact, customer-ready, and unmistakable.

## 1. Five-Line Design Direction
- **Product:** Universal data & story to customer-ready consulting presentation studio (beating Gamma, Beautiful.ai, Chronicle, and Prezent).
- **Character:** Editorial, authoritative, unhurried, exact.
- **World:** A boutique boardroom briefing studio meets a modern precision data tool (inspired by **Pitch**, **Chronicle**, **Linear**, and **Stripe**).
- **Moments:** (1) The **16:9 Boardroom Slide Studio** with 12 consulting layouts, 9 native charts, Fullscreen Theater Mode (`F`), and live `Client Pitch` privacy curtain; (2) **Live Multi-Agent Pipeline & SQL Explorer** bridging raw messy Excel/PDF/Images directly into verified customer slides.
- **Signature:** Hairline `1px` warm stone framing, restrained emerald signal dots, bold-lead editorial copy, and right-aligned `tabular-nums` IDR/USD/`%` figures.

## 2. Color System (Warm Boutique Executive 2026)
| Token | Light Mode (Default) | Dark Mode | Usage |
|---|---|---|---|
| `--bg-app` / `--bg-canvas` | `#FAF9F6` | `#0F0F0E` | Warm archival ivory / warm obsidian canvas |
| `--bg-sidebar` | `#F5F3EE` | `#141312` | Recessed sticky left rail |
| `--bg-surface` | `#FFFFFF` | `#191816` | Primary elevated cards, slide inspector, tables |
| `--bg-subtle` | `#F0EDE6` | `#23211E` | Segmented tracks, input wells, hover rows |
| `--border-hairline` | `rgba(24, 24, 27, 0.08)` | `rgba(250, 249, 246, 0.09)` | Structural dividers and card borders |
| `--border-strong` | `rgba(24, 24, 27, 0.16)` | `rgba(250, 249, 246, 0.18)` | Active focus rings and inputs |
| `--text-primary` | `#18181B` | `#FAF9F6` | Titles, entity names, hero metrics |
| `--text-secondary` | `#52525B` | `#A8A29E` | Body prose, bullets, table cells |
| `--text-muted` | `#71717A` | `#78716C` | Captions, timestamps, provenance |
| `--accent` | `#059669` | `#10B981` | Live status dots, SQL-verified badges, key delta |
| `--cta-bg` / `--btn-primary-bg` | `#18181B` | `#FAF9F6` | Primary monochrome executive CTA |
| `--cta-fg` | `#FAF9F6` | `#18181B` | Inverted CTA foreground |

**Strict Surface & Anti-Slop Rules:**
- Zero purple/blue neon gradients, zero glowing orbs, zero emoji badges inside UI controls, zero nested bordered card soup.
- Semantic colors (`emerald`, `amber`, `rose`) are used sparingly as `6px` status dots, subtle borders, chart highlights, and compact pills.
- Zero raw native Windows `<select>` arrows — always use `StyledSelect` (`appearance-none` + crisp `14px` Lucide `ChevronDown`).
- All slide-over drawers (`SlideOverDrawer`) render via `createPortal(..., document.body)` at `z-[60]` so Framer Motion `FocusStage` filters never clip fixed overlays.

## 3. Typography
- **Interface Sans:** System UI variable stack (`-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`) — never fetch `next/font/google` at build time.
- **Data / Mono:** `ui-monospace, SFMono-Regular, Menlo, Consolas, monospace` with `font-variant-numeric: tabular-nums` on every currency figure, percentage, SQL query, score, and row count.
- **Weights & Case:** Sentence case everywhere (zero `ALL CAPS` wide-tracked labels). Weights `400`, `500`, and `600` for headings/totals.

## 4. Layout Architecture
- **Sticky Left Sidebar (`h-screen`, `228px` expanded / `60px` collapsed):** Warm stone `#F5F3EE`, collapse toggle cleanly at top-right beside the `DA` monogram (clearing the bottom-left dev badge), `layoutId` spring active indicator, and compact Smart Multi-Model Engine status card.
- **Sticky Frosted Topbar:** Breadcrumbs, `Ctrl+K` Command Palette trigger, Light/Dark toggle, and Auth status.
- **4-Step Guided Wizard (`FocusStage` transitions):**
  1. `Sources & Data` — Universal intake (Excel/CSV/JSON/PDF/DOCX/PPTX/Images/EML/URL), live `preview_rows` table, column dtype pills (`DATE`/`DOUBLE`/`VARCHAR`), and deterministic Auto-Analytics insights (Pareto 80/20, YoY/MoM, Anomalies).
  2. `AI Discussion` — Formatted Markdown chat grounded in full documents + `My Company` RAG + `product_catalog`, inline Data Preview `SlideOverDrawer`, auto-saving Brief panel (`customer_name`, `story_strategy`, `core_thesis`, `call_to_action`).
  3. `Outline & SQL` — Editable 12-layout outline cards with chart picker, `SQL Grounded`/`SQL Pinned` badges, DuckDB NL-to-SQL Explorer with clickable table/column schema chips, real SQL result table, and dynamic Recharts chart preview.
  4. `Slide Studio` — Visual miniature filmstrip (add/duplicate/reorder/delete), 16:9 Boardroom Stage (12 layouts, 9 chart types, McKinsey focus bars, So-What strip, honest verification badge), Fullscreen Theater Mode (`F`, `←`/`→`, `Esc`), `Client Pitch` privacy curtain, portalized full `SlideOverDrawer` editor, Quick-Refine + 1-click Undo, and Dual-Mode Export (`Client-Safe` vs `Internal Presenter` for `.pptx`, 16:9 Visual `.pdf`, and `.html`).

## 5. Dual-Mode Deliverable Confidentiality
- **Client-Safe (`?mode=client`, default):** Clean executive deck ready to send directly to customers/BoD — ZERO speaker notes, ZERO raw SQL strings, clean business citations, ZERO internal quality scores or LLM metadata.
- **Internal Presenter (`?mode=internal`):** Includes speaker notes, SQL provenance, and Internal Fact-Check Quality Scorecard slide/appendix.
