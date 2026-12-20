# DESIGN.md — AccountPilot (Enterprise Account Strategy Workstation)

> Visual contract for **AccountPilot** (`autonomous-account-strategy-agent`). Every screen, component, PDF export, and PPTX slide must adhere to this specification so the interface reads like an institutional enterprise deal workstation—never a generic AI template.

## 1. Five-Line Design Direction
- **Product:** Autonomous B2B account intelligence, KYC dossier, commercial deal sizer, and executive pitch studio for Enterprise Solution Architects.
- **Character:** Calm, exact, institutional.
- **World:** An executive investment-committee briefing room meets a modern relational CRM dossier (inspired by **Attio**, **Perplexity Finance**, **Linear**, and **Pitch**).
- **Moments:** (1) The **Interactive 16:9 Pitch Studio Stage** with live audience switching (`Client Pitch` vs `Internal Deal Desk`), and (2) the **Live Commercial Deal Sizer & Chart** where adjusting site/cluster quantities recalculates 3-year contract value instantaneously.
- **Signature:** Hairline `1px` structural grids with inline verified evidence citation chips (`E1`, `E2`) and right-aligned `tabular-nums` IDR/USD financial figures.

## 2. Color System (Graphite Neutral Ramp + Restrained Emerald)
| Token | Light Mode | Dark Mode | Usage |
|---|---|---|---|
| `--bg-app` | `#FAFAFA` | `#0F1012` | Base canvas |
| `--bg-sidebar` | `#F4F4F5` | `#141518` | Left collapsible rail & right KYC inspector rail |
| `--bg-surface` | `#FFFFFF` | `#18191D` | Primary editorial/table plane & elevated sheets |
| `--bg-subtle` | `#F1F2F4` | `#202227` | Hover rows, input wells, segmented tracks |
| `--border-hairline` | `rgba(15, 23, 42, 0.08)` | `rgba(248, 250, 252, 0.08)` | Structural dividers, table rules, inspector borders |
| `--border-strong` | `rgba(15, 23, 42, 0.16)` | `rgba(248, 250, 252, 0.16)` | Active inputs and focus framing |
| `--text-primary` | `#111318` | `#F3F4F6` | Headings, entity names, primary financial numbers |
| `--text-secondary` | `#4B5563` | `#A1A6B3` | Body prose, table cells, descriptions |
| `--text-muted` | `#717786` | `#6E7483` | Metadata labels, timestamps, secondary icons |
| `--accent` | `#059669` | `#10B981` | Active indicator, positive financial delta, key metric highlight |
| `--btn-primary-bg` | `#111318` | `#F3F4F6` | High-contrast monochrome primary CTA (text inverted) |

**Strict Surface Rules:**
- Zero hue gradients, zero colored glows, zero soft pastel background washes (`bg-rose-500/5`, `bg-blue-500/5`) spanning full cards.
- Semantic tones (`emerald` approved/low-risk, `amber` waiting/moderate, `rose` rejected/high-risk) appear **only** as `6px` status dots, subtle text, or compact `1px` outlined pills.

## 3. Typography
- **Interface Sans:** System variable UI sans (`-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`) — no `next/font/google` network fetches.
- **Data / Monospace:** System monospace (`ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`) with `font-variant-numeric: tabular-nums` on all currency, percentages, scores, SKUs, and evidence IDs.
- **Scale & Weights:** Only weights `400` and `500` (`600` sparingly for page titles & totals). Never `700+`. Sentence case everywhere—zero `ALL CAPS` wide-tracked section labels.
  - Page title: `20px / 28px`, weight `600`, tracking `-0.02em`
  - Section title: `14px / 20px`, weight `500`
  - Body & table text: `13px / 20px`, weight `400`
  - Metadata / micro-labels: `12px / 16px`, weight `400` (hard floor `12px`)

## 4. Layout Architecture (Edge-to-Edge Split Workstation)
- **Left Navigation Rail:** Collapsible (`Expanded 220px` / `Collapsed 56px` / `Expand on hover`), `34px` row height, `16px` monochrome icons (`strokeWidth={1.5}`).
- **Accounts Hub (Command & Pipeline):**
  - Clean single-row **Spotlight Command Bar** at top (target company input + inline engine selector + primary monochrome button; optional PDF/URL/notes collapsed cleanly).
  - Single horizontal **4-column hairline-divided KPI strip** (no 4 floating bubbly cards with fake sparklines).
  - **High-density relational table** (Company monogram avatar, Legal/KYC Risk Tier, Operational Footprint, Wedge, right-aligned 3-Yr Sizing, Readiness, Status dot).
- **Account Dossier Workspace (Asymmetric 2-Column Split):**
  - **Left/Main Pane (~68%):** Clean underline tabs (`Strategy & Sizer` · `Stakeholders & Battlecard` · `Pitch Studio (8 Slides)` · `Signals & Docs` · `Outreach & Automation`) + sticky hairline approval/export header.
  - **Right Persistent KYC Inspector Rail (~32%, `320px–360px`):** Always-visible **Corporate KYC Fact Sheet** (Legal Entity, Ownership/Ticker, HQ, Operational Scale, Est. IT Spend, Credit/TOP Risk Rating, Installed Tech Stack, Regulatory Mandates) + inline Field Intel steering box.
- **Pitch Studio (Slide 01–08):**
  - Left vertical thumbnail filmstrip (`01 Cover`, `02 KYC & Footprint`, `03 Signals`, `04 Cost of Inaction`, `05 Architecture`, `06 Commercial Sizing`, `07 Differentiation`, `08 30-60-90 Plan`).
  - Center locked `16:9` high-contrast slide stage + Audience Toggle (`Client-Facing Pitch` vs `Internal Deal Desk Review`).

## 5. Copy & Domain Language
- UI chrome in crisp, concise English; generated enterprise deliverables default to professional **Bahasa Indonesia + Rupiah (`IDR`)** with `EN`/`USD` toggle.
- Zero exclamation marks, zero hype adjectives, zero emojis in UI controls.
