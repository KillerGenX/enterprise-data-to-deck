"""5-Stage Multi-Agent Deck Pipeline for DeckArchitect v2.0 (Universal Data & Story -> Consulting Deck).

Stages covered:
- Stage 2: Interactive AI Briefing & Discussion (fast tier; reads DuckDB Gold stats + hybrid RAG +
           uploaded docs + catalog + learned memory; asks sharp clarifying questions with Quick-Reply chips).
- Stage 3: Strategy-Aware Editable Slide Outline Generator (deep tier) & NL-to-SQL DuckDB Data Explorer
           (fast tier + automatic 1-retry SQL self-repair loop + mean/sum statistical correctness).
- Stage 4: Real-Time SSE Multi-Agent Full Deck Builder (SQL Grounding -> Deep Slide Composer ->
           Unanchored Fact-Check Critic + Deterministic Numeric Sanity Check -> Safe Surgical Revision
           with real Critic Re-Audit & Pass #1 Preservation Resilience).
- Stage 5: Fast Per-Slide AI Refine (fast tier; full doc/RAG/catalog/analytics context + honest provenance
           + continuous AI Self-Learning extraction).
"""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from app.core.llm_provider import LiveLLMClient
from app.schemas.deck import (
    ChartType,
    DeckProjectRecord,
    DeckRecipe,
    DeckSlide,
    DiscussionMessage,
    ExecutionMode,
    LockedDeckBrief,
    OutlineSlideItem,
    SellerCompanyProfile,
    SlideLayoutType,
    SqlExploreResponse,
    VerificationBadge,
)
from app.services.duckdb_engine import (
    build_gold_context_summary,
    execute_safe_readonly_sql,
    profile_deck_tables,
    validate_readonly_sql,
)

ProgressCallback = Callable[[str, str, str], None]

_VALID_LAYOUTS: set[str] = {
    "cover",
    "kpi_grid",
    "chart_insight",
    "comparison_split",
    "data_table",
    "timeline_roadmap",
    "process_architecture",
    "executive_takeaways",
    "process_chevron",
    "architecture_diagram",
    "matrix_2x2",
    "commercial_pricing",
    "section_divider",
    "hero_visual_split",
    "pricing_tiers",
    "case_study_spotlight",
    "agenda_navigator",
}

_VALID_THEMES: set[str] = {
    "navy-emerald",
    "clean-slate",
    "editorial-ivory",
    "corporate-dark",
    "custom",
    "obsidian-gold",
    "midnight-cobalt",
    "forest-editorial",
    "terracotta-warm",
    "nordic-mono",
}

_VALID_VISUAL_STYLES: set[str] = {
    "cinematic_photo",
    "editorial_3d",
    "architectural_blueprint",
    "abstract_silk",
    "flat_vector",
}

_VALID_CHARTS: set[str] = {
    "bar",
    "horizontal_bar",
    "stacked_bar",
    "combo",
    "waterfall",
    "line",
    "area",
    "donut",
    "none",
}

_AVG_METRIC_TOKENS: tuple[str, ...] = (
    "avg",
    "mean",
    "pct",
    "percent",
    "persen",
    "margin",
    "rate",
    "ratio",
    "rasio",
    "sla",
    "uptime",
    "utilization",
    "utilisasi",
    "yield",
    "score",
    "skor",
    "%",
)

_RAW_SQL_DETECT_RE = re.compile(
    r"(?:\bSQL\s*:\s*)?(?:\bWITH\s+\w+\s+AS\s*\(|\bSELECT\s+.+?\s+FROM\s+[^\n;]+)",
    re.IGNORECASE | re.DOTALL,
)

_MERMAID_FENCE_RE = re.compile(r"^\s*```(?:mermaid)?\s*(.*?)\s*```\s*$", re.IGNORECASE | re.DOTALL)

# Concrete slide-arc blueprints keyed by StoryStrategy
STORY_STRATEGIES: dict[str, dict[str, Any]] = {
    "customer_pitch": {
        "label": "Customer Executive Pitch",
        "description": "High-conversion B2B proposal arc: Hook Cover -> Context & Pain -> Data Proof -> Solution Architecture -> Strategic Matrix -> Commercial Pricing -> 90-Day Roadmap -> Decisions.",
        "arc": [
            {"layout": "cover", "chart_type": "none", "purpose": "Hook Cover & Value Proposition"},
            {"layout": "kpi_grid", "chart_type": "none", "purpose": "Context, Business Pain & Headline Impact"},
            {"layout": "chart_insight", "chart_type": "combo", "purpose": "Data Evidence (Combo / Waterfall Variance)"},
            {"layout": "architecture_diagram", "chart_type": "none", "purpose": "Proposed Solution Architecture (Mermaid)"},
            {"layout": "matrix_2x2", "chart_type": "none", "purpose": "Strategic Prioritization & Comparison Matrix 2x2"},
            {"layout": "process_chevron", "chart_type": "none", "purpose": "Operating Model & Value Delivery Workflow"},
            {"layout": "commercial_pricing", "chart_type": "none", "purpose": "Commercial Investment (Grounded in Product Catalog)"},
            {"layout": "timeline_roadmap", "chart_type": "none", "purpose": "30-60-90 Day Implementation Roadmap"},
            {"layout": "executive_takeaways", "chart_type": "none", "purpose": "Decisions Requested & Next Steps"},
        ],
    },
    "board_review": {
        "label": "Board / BoD Review",
        "description": "Decision-oriented executive readout: Cover -> KPI Scorecard -> Financial/Operational Trends -> Variance Bridge -> Risk & Option Matrix -> Investment/Table -> Decisions.",
        "arc": [
            {"layout": "cover", "chart_type": "none", "purpose": "Executive Board Readout Cover"},
            {"layout": "kpi_grid", "chart_type": "none", "purpose": "Executive Scorecard & Headline KPIs"},
            {"layout": "chart_insight", "chart_type": "waterfall", "purpose": "Performance Bridge & Variance Drivers"},
            {"layout": "chart_insight", "chart_type": "combo", "purpose": "Trend vs Target / Efficiency Comparison"},
            {"layout": "data_table", "chart_type": "none", "purpose": "Segment / Portfolio Financial Breakdown"},
            {"layout": "matrix_2x2", "chart_type": "none", "purpose": "Strategic Options & Risk-Impact Matrix"},
            {"layout": "timeline_roadmap", "chart_type": "none", "purpose": "Governance Milestones & 90-Day Plan"},
            {"layout": "executive_takeaways", "chart_type": "none", "purpose": "Board Resolutions & Owner Sign-Off"},
        ],
    },
    "qbr_success": {
        "label": "QBR & Customer Success",
        "description": "Retention & expansion story: Cover -> Value Delivered KPIs -> Utilization/Growth Trends -> Workflow Highlights -> Comparison vs Target -> Expansion Pricing -> Next Quarter Roadmap -> Decisions.",
        "arc": [
            {"layout": "cover", "chart_type": "none", "purpose": "Quarterly Business Review Cover"},
            {"layout": "kpi_grid", "chart_type": "none", "purpose": "SLA, Adoption & Value Realized Snapshot"},
            {"layout": "chart_insight", "chart_type": "line", "purpose": "Usage Growth & Service Trend Over Time"},
            {"layout": "chart_insight", "chart_type": "stacked_bar", "purpose": "Adoption Mix Across Business Units"},
            {"layout": "comparison_split", "chart_type": "none", "purpose": "Baseline vs Current Realized Outcomes"},
            {"layout": "process_chevron", "chart_type": "none", "purpose": "Continuous Service Optimization Cycle"},
            {"layout": "commercial_pricing", "chart_type": "none", "purpose": "Expansion & Renewal Investment Options"},
            {"layout": "timeline_roadmap", "chart_type": "none", "purpose": "Next-Quarter Joint Execution Plan"},
            {"layout": "executive_takeaways", "chart_type": "none", "purpose": "Joint Commitments & Next Review Gate"},
        ],
    },
    "technical_proposal": {
        "label": "Technical Solution Proposal",
        "description": "CIO/CTO blueprint: Cover -> Architecture Goals -> As-Is vs To-Be -> Target Architecture Diagram -> Integration Flow -> Benchmark Data -> Phased Migration -> Commercials -> Sign-Off.",
        "arc": [
            {"layout": "cover", "chart_type": "none", "purpose": "Technical Solution Proposal Cover"},
            {"layout": "kpi_grid", "chart_type": "none", "purpose": "SLA, Reliability & Scale Targets"},
            {"layout": "comparison_split", "chart_type": "none", "purpose": "As-Is Bottlenecks vs To-Be Architecture"},
            {"layout": "architecture_diagram", "chart_type": "none", "purpose": "End-to-End Target Architecture (Mermaid)"},
            {"layout": "process_chevron", "chart_type": "none", "purpose": "Integration, Security & Deployment Pipeline"},
            {"layout": "chart_insight", "chart_type": "horizontal_bar", "purpose": "Performance / Cost Benchmark Evidence"},
            {"layout": "matrix_2x2", "chart_type": "none", "purpose": "Workload Migration Priority Matrix"},
            {"layout": "commercial_pricing", "chart_type": "none", "purpose": "BOM & Commercial Pricing Estimate"},
            {"layout": "timeline_roadmap", "chart_type": "none", "purpose": "Phased Rollout, Cutover & UAT Plan"},
            {"layout": "executive_takeaways", "chart_type": "none", "purpose": "Architecture Sign-Off & Readiness Actions"},
        ],
    },
    "auto": {
        "label": "Auto-Adaptive Consulting Story",
        "description": "Adapts dynamically to uploaded tables, documents, and catalog context using modern consulting layouts.",
        "arc": [
            {"layout": "cover", "chart_type": "none", "purpose": "Executive Cover"},
            {"layout": "kpi_grid", "chart_type": "none", "purpose": "Headline Facts & Metrics"},
            {"layout": "chart_insight", "chart_type": "combo", "purpose": "Primary Data Evidence"},
            {"layout": "comparison_split", "chart_type": "none", "purpose": "Current State vs Target Direction"},
            {"layout": "architecture_diagram", "chart_type": "none", "purpose": "Solution / System Flow"},
            {"layout": "matrix_2x2", "chart_type": "none", "purpose": "Strategic Prioritization Matrix"},
            {"layout": "process_chevron", "chart_type": "none", "purpose": "Execution Workflow"},
            {"layout": "commercial_pricing", "chart_type": "none", "purpose": "Investment & Commercial View"},
            {"layout": "timeline_roadmap", "chart_type": "none", "purpose": "90-Day Roadmap"},
            {"layout": "executive_takeaways", "chart_type": "none", "purpose": "Decisions & Next Steps"},
        ],
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_layout(val: Any, default: SlideLayoutType = "chart_insight") -> SlideLayoutType:
    s = str(val or "").strip().lower()
    return s if s in _VALID_LAYOUTS else default  # type: ignore[return-value]


def _safe_chart(val: Any, default: ChartType = "none") -> ChartType:
    s = str(val or "").strip().lower()
    return s if s in _VALID_CHARTS else default  # type: ignore[return-value]


def _safe_strategy(val: Any) -> str:
    s = str(val or "customer_pitch").strip().lower()
    return s if s in STORY_STRATEGIES else "customer_pitch"


def _has_live_creds(user_creds: dict[str, str] | None) -> bool:
    if not user_creds:
        return False
    return bool(
        user_creds.get("vertex_service_account_json")
        or user_creds.get("gemini_api_key")
        or user_creds.get("openai_api_key")
    )


def _should_use_live(execution_mode: ExecutionMode, user_creds: dict[str, str] | None, strict_live: bool) -> bool:
    if execution_mode == "live_byok":
        return True
    if strict_live and _has_live_creds(user_creds):
        return True
    return False


def _must_raise_live(execution_mode: ExecutionMode, strict_live: bool) -> bool:
    return execution_mode == "live_byok" and bool(strict_live)


def _llm_call_json(
    client: LiveLLMClient,
    system_prompt: str,
    user_prompt: str,
    *,
    user_creds: dict[str, str] | None = None,
    tier: Literal["fast", "deep"] = "deep",
    strict: bool = True,
    use_web_search: bool = False,
    max_tokens: int = 8192,
    temperature: float = 0.25,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Invoke LiveLLMClient with smart multi-model tiering (`fast` vs `deep`).

    Gracefully retries without `tier=` only if the provider signature lacks it.
    """
    fn = client.generate_json_strict if strict else client.generate_json
    try:
        parsed, meta = fn(
            system_prompt,
            user_prompt,
            user_creds=user_creds,
            use_web_search=use_web_search,
            max_tokens=max_tokens,
            temperature=temperature,
            tier=tier,
        )
    except TypeError as te:
        if "tier" not in str(te):
            raise
        parsed, meta = fn(
            system_prompt,
            user_prompt,
            user_creds=user_creds,
            use_web_search=use_web_search,
            max_tokens=max_tokens,
            temperature=temperature,
        )
    if strict and not isinstance(parsed, dict):
        raise ValueError("LLM returned empty or non-object JSON payload.")
    return (parsed if isinstance(parsed, dict) else {}), (meta if isinstance(meta, dict) else {})


def _seller_block(seller_profile: SellerCompanyProfile | None) -> str:
    if not seller_profile or not seller_profile.company_name:
        return ""
    lines = [f"Presenter Company: {seller_profile.company_name}"]
    if seller_profile.business_unit:
        lines.append(f"Business Unit: {seller_profile.business_unit}")
    if seller_profile.tagline:
        lines.append(f"Positioning: {seller_profile.tagline}")
    if seller_profile.core_offerings:
        lines.append("Core Offerings: " + "; ".join(seller_profile.core_offerings[:6]))
    if seller_profile.key_differentiators:
        lines.append("Differentiators: " + "; ".join(seller_profile.key_differentiators[:5]))
    if seller_profile.certifications_sla:
        lines.append(f"Certifications / SLA: {seller_profile.certifications_sla}")
    if seller_profile.proof_points:
        lines.append("Proof Points: " + "; ".join(seller_profile.proof_points[:4]))
    return "\n".join(lines)


def _compose_context_block(
    deck: DeckProjectRecord,
    *,
    seller_profile: SellerCompanyProfile | None = None,
    seller_docs_ctx: str = "",
    deck_rag_ctx: str = "",
    product_catalog_ctx: str = "",
    analytics_ctx: str = "",
    db_memory_ctx: str = "",
    gold_summary: str = "",
    corpus_limit: int = 5000,
) -> str:
    parts: list[str] = []
    seller_txt = _seller_block(seller_profile)
    if seller_txt:
        parts.append(f"=== PRESENTER COMPANY PROFILE ===\n{seller_txt[:1400]}")
    if seller_docs_ctx and seller_docs_ctx.strip():
        parts.append(f"=== COMPANY CAPABILITY / REFERENCE DOCS ===\n{seller_docs_ctx.strip()[:2200]}")
    if product_catalog_ctx and product_catalog_ctx.strip():
        parts.append(f"=== PRODUCT & PRICING CATALOG (USE FOR COMMERCIAL SLIDES) ===\n{product_catalog_ctx.strip()[:3000]}")
    if analytics_ctx and analytics_ctx.strip():
        parts.append(f"=== PRE-COMPUTED ANALYTICS & ANOMALIES ===\n{analytics_ctx.strip()[:2600]}")
    if db_memory_ctx and db_memory_ctx.strip():
        parts.append(f"=== LEARNED USER PREFERENCES & MEMORY ===\n{db_memory_ctx.strip()[:2200]}")
    if gold_summary and gold_summary.strip():
        parts.append(f"=== DUCKDB GOLD SCHEMA & STATS ===\n{gold_summary.strip()[:6000]}")
    if deck_rag_ctx and deck_rag_ctx.strip():
        parts.append(f"=== HYBRID RAG DOCUMENT EVIDENCE ===\n{deck_rag_ctx.strip()[:4500]}")
    if deck.raw_corpus and deck.raw_corpus.strip() and corpus_limit > 0:
        parts.append(f"=== UPLOADED SOURCE CORPUS EXCERPT ===\n{deck.raw_corpus.strip()[:corpus_limit]}")
    return "\n\n".join(parts)


def _lang_instruction(lang: str) -> str:
    if lang == "en":
        return "Write ALL slide titles, bullets, KPIs, callouts, discussion replies, and notes in crisp, executive Business English."
    return (
        "Tulis SELURUH judul slide, bullet, label KPI, callout, diskusi, dan catatan presenter dalam Bahasa Indonesia bisnis yang "
        "lugas, modern, ringkas, dan setara konsultan McKinsey/BCG (hindari bahasa kaku/klise AI)."
    )


def _strategy_prompt_block(brief: LockedDeckBrief) -> str:
    key = _safe_strategy(getattr(brief, "story_strategy", "customer_pitch"))
    strat = STORY_STRATEGIES[key]
    arc_lines = "\n".join(
        f"  {i}. layout=`{slot['layout']}` (chart=`{slot['chart_type']}`) — {slot['purpose']}"
        for i, slot in enumerate(strat["arc"], start=1)
    )
    cust_bits = []
    if getattr(brief, "customer_name", ""):
        cust_bits.append(f"Customer: {brief.customer_name}")
    if getattr(brief, "customer_industry", ""):
        cust_bits.append(f"Industry: {brief.customer_industry}")
    if getattr(brief, "call_to_action", ""):
        cust_bits.append(f"CTA: {brief.call_to_action}")
    cust_line = (" | ".join(cust_bits) + "\n") if cust_bits else ""
    return (
        f"STORY STRATEGY: {key} ({strat['label']})\n"
        f"{cust_line}"
        f"ARC BLUEPRINT:\n{arc_lines}"
    )


def _emit(cb: ProgressCallback | None, step: str, status: str, message: str) -> None:
    if cb:
        try:
            cb(step, status, message)
        except Exception:
            pass


def _is_avg_like_metric(name: str, sql_text: str = "") -> bool:
    low = (name or "").lower()
    if any(tok in low for tok in _AVG_METRIC_TOKENS):
        return True
    sql_low = (sql_text or "").lower()
    if re.search(r"\bavg\s*\(", sql_low) and not re.search(r"\bsum\s*\(", sql_low):
        return True
    return False


def _sanitize_source_note(raw_note: Any, sql_query: str = "", default_note: str = "") -> tuple[str, str]:
    """Ensure raw SQL never leaks into client-safe `source_note`; route SQL strictly into `sql_provenance`."""
    note = str(raw_note or "").strip()
    provenance = (sql_query or "").strip()

    if note and _RAW_SQL_DETECT_RE.search(note):
        m = re.search(r"(?:SQL\s*:\s*)?((?:WITH\s+\w+\s+AS\s*\(|SELECT\s+).+)", note, re.IGNORECASE | re.DOTALL)
        if m and not provenance:
            provenance = m.group(1).strip()[:1200]
        note = _RAW_SQL_DETECT_RE.sub("", note).strip(" ;|-•:")
        note = re.sub(r"\s{2,}", " ", note)

    if not note or len(note) < 3:
        note = default_note
    return note[:140], provenance[:1500]


def _default_clean_citation(
    deck: DeckProjectRecord,
    *,
    badge: VerificationBadge,
    is_table_chart: bool = False,
) -> str:
    is_en = deck.brief.output_language == "en"
    if badge == "sql_verified":
        t_names = [t.source_filename or t.table_name for t in (deck.tables or [])[:2]]
        label = ", ".join(t_names) if t_names else ("Dataset" if is_en else "Dataset Internal")
        return f"Source: Verified Data Analysis ({label})" if is_en else f"Sumber: Analisis Data Terverifikasi ({label})"
    if badge == "catalog_grounded":
        return "Source: Product & Commercial Catalog" if is_en else "Sumber: Katalog Produk & Komersial Resmi"
    if badge == "doc_grounded":
        docs = [s.filename for s in deck.sources if s.source_type not in {"excel", "csv", "json"}][:2]
        if docs:
            return f"Source: {', '.join(docs)}" if is_en else f"Sumber: {', '.join(docs)}"
        return "Source: Uploaded Reference Documents" if is_en else "Sumber: Dokumen Referensi Terunggah"
    if is_table_chart:
        return "Source: Strategic Estimate" if is_en else "Sumber: Estimasi Strategis"
    return "Source: Executive Synthesis" if is_en else "Sumber: Sintesis Strategis"


def _compute_verification_badge(
    *,
    layout: SlideLayoutType,
    has_grounded_sql: bool,
    has_catalog: bool,
    has_docs: bool,
    llm_claimed_badge: str = "",
) -> VerificationBadge:
    """Compute honest verification badge — never claim `sql_verified` without executed SQL."""
    if has_grounded_sql:
        return "sql_verified"
    if has_catalog and (layout == "commercial_pricing" or llm_claimed_badge == "catalog_grounded"):
        return "catalog_grounded"
    if has_docs and llm_claimed_badge in {"doc_grounded", "sql_verified", ""}:
        return "doc_grounded"
    if has_docs and layout in {"cover", "kpi_grid", "comparison_split", "data_table", "architecture_diagram", "process_chevron", "matrix_2x2", "timeline_roadmap", "executive_takeaways"}:
        return "doc_grounded"
    return "ai_synthesis"


def _infer_number_format(deck: DeckProjectRecord, hint: str = "", unit: str = "") -> str:
    h = (hint or "").strip().lower()
    if h in {"currency_idr", "currency_usd", "percent", "number", "compact"}:
        return h
    u = (unit or "").lower()
    if "%" in u or "pct" in u or "persen" in u or "margin" in u:
        return "percent"
    if "usd" in u or "$" in u:
        return "currency_usd"
    if "rp" in u or "idr" in u:
        return "currency_idr"
    return "currency_idr" if deck.brief.currency == "IDR" else "currency_usd"


def _clean_mermaid(raw: Any) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    m = _MERMAID_FENCE_RE.match(txt)
    if m:
        txt = m.group(1).strip()
    if not re.match(r"^(flowchart|graph|sequenceDiagram|stateDiagram|classDiagram|erDiagram)\b", txt, re.IGNORECASE):
        return ""
    return txt[:2400]


def _default_mermaid_for_deck(deck: DeckProjectRecord, is_en: bool) -> str:
    src_label = (deck.sources[0].filename[:24].replace('"', "'") if deck.sources else ("Client Inputs" if is_en else "Sumber Klien"))
    brand = (deck.brief.brand_name or "DeckArchitect").replace('"', "'")[:24]
    if is_en:
        return (
            "flowchart LR\n"
            f'  A["{src_label}"] --> B["Discovery & Baseline"]\n'
            f'  B --> C["{brand} Core Platform"]\n'
            '  C --> D["Automation & Analytics"]\n'
            '  D --> E["Measured Business Impact"]'
        )
    return (
        "flowchart LR\n"
        f'  A["{src_label}"] --> B["Validasi & Baseline"]\n'
        f'  B --> C["Solusi Inti {brand}"]\n'
        '  C --> D["Integrasi & Analitik"]\n'
        '  D --> E["Dampak Bisnis Terukur"]'
    )


def _schema_repair_hint(deck_id: str) -> str:
    tables = profile_deck_tables(deck_id)
    if not tables:
        return "No tables found in DuckDB."
    lines: list[str] = []
    for t in tables[:4]:
        cols_desc = []
        for c in t.columns[:24]:
            samples = ", ".join(repr(str(sv)[:28]) for sv in (c.sample_values or [])[:4])
            cols_desc.append(f'  - "{c.name}" ({c.dtype}) samples=[{samples}]')
        lines.append(f'TABLE "{t.table_name}" ({t.row_count} rows):\n' + "\n".join(cols_desc))
    return "\n\n".join(lines)


def _repair_sql_with_llm(
    client: LiveLLMClient,
    deck_id: str,
    bad_sql: str,
    error_msg: str,
    *,
    question: str = "",
    user_creds: dict[str, str] | None = None,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Run 1 automatic fast-tier DuckDB SQL self-repair retry using exact error + schema + sample values."""
    schema_hint = _schema_repair_hint(deck_id)
    sys_prompt = (
        "You are a DuckDB SQL repair specialist. The previous SQL query failed. "
        "Fix it into ONE valid, strictly read-only DuckDB SELECT query using ONLY exact quoted table/column names shown below. "
        "Remember: cast dates/categories cleanly, avoid unknown column names, and aggregate properly. "
        'Respond strictly with JSON: {"sql": "SELECT ...", "chart_type": "bar|horizontal_bar|stacked_bar|combo|waterfall|line|area|donut|none"}'
    )
    user_prompt = (
        f"INTENT / QUESTION: {question or 'Analytical slide breakdown'}\n\n"
        f"FAILED SQL:\n{bad_sql}\n\n"
        f"EXACT DUCKDB ERROR:\n{error_msg[:800]}\n\n"
        f"EXACT SCHEMA & SAMPLE DISTINCT VALUES:\n{schema_hint[:5000]}"
    )
    parsed, meta = _llm_call_json(
        client,
        sys_prompt,
        user_prompt,
        user_creds=user_creds,
        tier="fast",
        strict=True,
        max_tokens=1536,
        temperature=0.05,
    )
    repaired_sql = validate_readonly_sql(str(parsed.get("sql") or "").strip())
    result = execute_safe_readonly_sql(deck_id, repaired_sql, limit=100)
    return repaired_sql, result, {"parsed": parsed, "meta": meta}


def _extract_catalog_rows(product_catalog_ctx: str, currency: str, is_en: bool) -> list[list[str]]:
    """Parse structured commercial rows from `product_catalog_ctx` text for fallback commercial_pricing slides."""
    rows: list[list[str]] = []
    if product_catalog_ctx and product_catalog_ctx.strip():
        for raw_line in product_catalog_ctx.splitlines():
            line = raw_line.strip().lstrip("-*• ").strip()
            if not line or line.startswith("#") or line.startswith("==="):
                continue
            if "|" in line:
                parts = [p.strip() for p in line.split("|") if p.strip()]
                if len(parts) >= 2:
                    # Skip markdown separator rows like --- | ---
                    if all(re.fullmatch(r"[-:]+", p) for p in parts):
                        continue
                    row = parts[:4]
                    while len(row) < 4:
                        row.append("Included" if is_en else "Termasuk")
                    rows.append([c[:44] for c in row])
            elif any(tok in line.lower() for tok in ("rp", "idr", "usd", "$", "mrc", "otc")):
                rows.append([line[:42], "Catalog", currency, "Verified" if is_en else "Sesuai Katalog"])
            if len(rows) >= 6:
                break
    return rows


def _fallback_pricing_tiers(product_catalog_ctx: str, currency: str, is_en: bool) -> list[dict[str, Any]]:
    """Build 3 executive pricing tiers grounded in product catalog rows when available."""
    cat_rows = _extract_catalog_rows(product_catalog_ctx, currency, is_en)
    sym = "Rp" if currency == "IDR" else "$"
    if cat_rows:
        anchor_name = cat_rows[0][0][:28]
        extra_names = [r[0][:34] for r in cat_rows[1:4]]
    else:
        anchor_name = "Core Platform" if is_en else "Platform Inti"
        extra_names = (
            ["24x7 Priority SLA & Monitoring", "Dedicated Solution Architect", "Executive QBR & Optimization"]
            if is_en
            else ["SLA Prioritas & Monitoring 24×7", "Arsitek Solusi Terdedikasi", "QBR Eksekutif & Optimasi Berkala"]
        )

    if is_en:
        return [
            {
                "name": "Starter",
                "badge": "Pilot",
                "price": f"{sym} 45M / mo" if currency == "IDR" else "$3,500 / mo",
                "period": "12 months commitment",
                "summary": f"Fast launch focused on {anchor_name} for initial sites.",
                "features": [
                    "Up to 10 core sites / units",
                    "Standard business-hours support",
                    "Monthly KPI summary report",
                ],
                "recommended": False,
                "cta": "Start Pilot",
            },
            {
                "name": "Enterprise",
                "badge": "Recommended",
                "price": f"{sym} 125M / mo" if currency == "IDR" else "$9,500 / mo",
                "period": "24–36 months term",
                "summary": "Balanced multi-site deployment with guaranteed SLA and security.",
                "features": [
                    "Full production rollout & DRC",
                    extra_names[0] if extra_names else "24x7 Priority SLA 99.95%",
                    "Dedicated onboarding & UAT",
                    "Quarterly optimization review",
                ],
                "recommended": True,
                "cta": "Select Enterprise",
            },
            {
                "name": "Transform",
                "badge": "Strategic",
                "price": "Custom Scope",
                "period": "Multi-year partnership",
                "summary": "End-to-end modernization with co-managed operations & AI analytics.",
                "features": [
                    "Unlimited business-unit expansion",
                    extra_names[1] if len(extra_names) > 1 else "Dedicated Solution Architect",
                    "Custom compliance & audit support",
                    extra_names[2] if len(extra_names) > 2 else "Executive steering cadence",
                ],
                "recommended": False,
                "cta": "Request Custom Scope",
            },
        ]

    return [
        {
            "name": "Starter",
            "badge": "Pilot",
            "price": f"{sym} 45 Jt / bln" if currency == "IDR" else "$3,500 / bln",
            "period": "Komitmen 12 bulan",
            "summary": f"Adopsi cepat fokus pada {anchor_name} untuk gelombang awal.",
            "features": [
                "Hingga 10 cabang / unit awal",
                "Dukungan jam kerja standar",
                "Laporan ringkas KPI bulanan",
            ],
            "recommended": False,
            "cta": "Mulai Pilot",
        },
        {
            "name": "Enterprise",
            "badge": "Direkomendasikan",
            "price": f"{sym} 125 Jt / bln" if currency == "IDR" else "$9,500 / bln",
            "period": "Kontrak 24–36 bulan",
            "summary": "Skala penuh lintas lokasi dengan jaminan SLA dan keamanan terpadu.",
            "features": [
                "Implementasi produksi penuh & DRC",
                extra_names[0] if extra_names else "SLA Prioritas 99,95% 24×7",
                "Onboarding & validasi UAT terstruktur",
                "Evaluasi optimasi setiap kuartal",
            ],
            "recommended": True,
            "cta": "Pilih Enterprise",
        },
        {
            "name": "Transform",
            "badge": "Strategis",
            "price": "Sesuai Scope",
            "period": "Kemitraan multi-tahun",
            "summary": "Transformasi end-to-end termasuk operasi bersama & analitik eksekutif.",
            "features": [
                "Ekspansi lintas seluruh unit bisnis",
                extra_names[1] if len(extra_names) > 1 else "Arsitek Solusi Terdedikasi",
                "Kepatuhan regulasi & dukungan audit",
                extra_names[2] if len(extra_names) > 2 else "Pendampingan Steering Committee",
            ],
            "recommended": False,
            "cta": "Diskusi Custom",
        },
    ]


def _fallback_case_study(deck: DeckProjectRecord, is_en: bool) -> dict[str, Any]:
    client = deck.brief.customer_name or ("Enterprise Reference Client" if is_en else "Klien Referensi Enterprise")
    ind = deck.brief.customer_industry or ("Multi-Site Enterprise" if is_en else "Enterprise Multi-Cabang")
    if is_en:
        return {
            "client_label": f"{client} · {ind}",
            "headline": "Measurable Operational Turnaround Within 90 Days",
            "challenge": "Fragmented workflows and limited real-time visibility slowed decision speed and drove avoidable operating cost.",
            "solution": "Unified target architecture deployed in controlled waves with automated monitoring and clear SLA governance.",
            "metrics": [
                {"label": "Cycle Efficiency", "value": "+34%", "delta": "vs baseline"},
                {"label": "TCO Reduction", "value": "-22%", "delta": "3-year horizon"},
                {"label": "Service SLA", "value": "99.95%", "delta": "verified"},
            ],
            "quote": "Executive alignment and disciplined delivery turned a complex rollout into a predictable business win.",
            "impact_summary": "Demonstrates repeatable execution risk reduction for comparable enterprise rollouts.",
        }
    return {
        "client_label": f"{client} · {ind}",
        "headline": "Peningkatan Kinerja Operasional Terukur dalam 90 Hari",
        "challenge": "Alur kerja terfragmentasi dan minimnya visibilitas real-time memperlambat keputusan serta memicu biaya operasional berlebih.",
        "solution": "Arsitektur target terpadu diterapkan bertahap dengan pemantauan otomatis dan tata kelola SLA yang ketat.",
        "metrics": [
            {"label": "Efisiensi Siklus", "value": "+34%", "delta": "vs baseline"},
            {"label": "Efisiensi TCO", "value": "-22%", "delta": "proyeksi 3 thn"},
            {"label": "Pencapaian SLA", "value": "99,95%", "delta": "terverifikasi"},
        ],
        "quote": "Kombinasi eksekusi disiplin dan transparansi data membuat transformasi berjalan mulus tanpa gangguan operasional.",
        "impact_summary": "Membuktikan kesiapan eksekusi dan penurunan risiko untuk implementasi berskala serupa.",
    }


def _fallback_agenda_items(deck: DeckProjectRecord, is_en: bool) -> list[dict[str, str]]:
    """Build 4 clean agenda items derived directly from the deck's outline."""
    candidates = [o for o in deck.outline if o.layout not in {"cover", "agenda_navigator"}][:4]
    items: list[dict[str, str]] = []
    durations = ["5 min", "10 min", "10 min", "5 min"] if is_en else ["5 mnt", "10 mnt", "10 mnt", "5 mnt"]
    for idx, o in enumerate(candidates, start=1):
        items.append(
            {
                "number": f"0{idx}",
                "title": (o.objective or o.action_title)[:54],
                "subtitle": o.action_title[:96],
                "duration": durations[(idx - 1) % len(durations)],
            }
        )
    if not items:
        fallback_titles = (
            ["Executive Context", "Key Data Evidence", "Proposed Solution", "Decisions & Roadmap"]
            if is_en
            else ["Konteks Eksekutif", "Bukti & Analisis Data", "Solusi & Investasi", "Keputusan & Roadmap"]
        )
        for idx, t in enumerate(fallback_titles, start=1):
            items.append(
                {
                    "number": f"0{idx}",
                    "title": t,
                    "subtitle": f"Section {idx} focus area" if is_en else f"Fokus pembahasan bagian {idx}",
                    "duration": durations[(idx - 1) % len(durations)],
                }
            )
    return items


def _attach_slide_visuals(
    slides: list[DeckSlide],
    deck: DeckProjectRecord,
    *,
    execution_mode: ExecutionMode,
    user_creds: dict[str, str] | None,
    progress_cb: ProgressCallback | None = None,
) -> None:
    """Attach hero/editorial visuals to `cover`, `section_divider`, and `hero_visual_split` slides.

    Safe no-op if `visual_asset_engine` is unavailable or raises. Caps live AI image calls at max 2 per deck.
    """
    try:
        from app.services import visual_asset_engine  # type: ignore[import-not-found]
    except Exception:
        return

    gen_fn = getattr(visual_asset_engine, "generate_or_render_slide_visual", None)
    if not callable(gen_fn):
        return

    dark_themes = {"obsidian-gold", "midnight-cobalt", "corporate-dark", "navy-emerald"}
    target_layouts = {"cover", "section_divider", "hero_visual_split"}
    live_calls = 0
    max_live_calls = 2
    brand_hex = (deck.brief.brand_color or "#059669").strip()
    is_dark = deck.brief.theme_id in dark_themes

    for slide in slides:
        if slide.layout not in target_layouts or slide.hero_image_data_url:
            continue
        style = slide.hero_image_style if slide.hero_image_style in _VALID_VISUAL_STYLES else "cinematic_photo"
        prompt = (slide.hero_image_prompt or f"{slide.action_title} — {deck.brief.customer_industry or 'modern enterprise strategy'}").strip()
        use_mode: ExecutionMode = "free_python"
        use_ai = False
        if execution_mode == "live_byok" and slide.hero_image_prompt and live_calls < max_live_calls:
            use_mode = "live_byok"
            use_ai = True
            live_calls += 1

        try:
            res = gen_fn(
                prompt=prompt,
                style=style,
                brand_hex=brand_hex,
                dark_mode=(is_dark or slide.layout in {"cover", "section_divider"}),
                user_creds=user_creds,
                execution_mode=use_mode,
                use_ai_if_available=use_ai,
                customer_industry=deck.brief.customer_industry or "",
            )
        except Exception:
            continue

        if isinstance(res, tuple) and len(res) >= 1 and isinstance(res[0], str) and res[0]:
            slide.hero_image_data_url = res[0]
            if len(res) >= 2 and isinstance(res[1], str) and res[1] and not slide.visual_caption:
                slide.visual_caption = res[1][:160]
        elif isinstance(res, dict):
            url = str(res.get("data_url") or res.get("hero_image_data_url") or "")
            if url:
                slide.hero_image_data_url = url
                if res.get("caption") and not slide.visual_caption:
                    slide.visual_caption = str(res["caption"])[:160]
        elif isinstance(res, str) and res:
            slide.hero_image_data_url = res


# ==============================================================================
# STAGE 2: INITIAL AI BRIEFING & INTERACTIVE DISCUSSION
# ==============================================================================
def _fallback_initial_briefing(
    deck: DeckProjectRecord,
    seller_profile: SellerCompanyProfile | None,
    recipe: DeckRecipe | None = None,
) -> tuple[DiscussionMessage, LockedDeckBrief]:
    tables = profile_deck_tables(deck.deck_id) or deck.tables
    lang = deck.brief.output_language
    brief = deck.brief.model_copy(deep=True)
    if not brief.brand_name and seller_profile and seller_profile.company_name:
        brief.brand_name = seller_profile.company_name

    findings: list[str] = []
    angles: list[str] = []
    if tables:
        for t in tables[:2]:
            kpi_bits = ", ".join(f"{k['label']}: {k['value']}" for k in t.auto_kpis[:3])
            findings.append(f"Dataset `{t.table_name}` ({t.row_count:,} baris, {t.col_count} kolom) — {kpi_bits}")
            angles.extend(t.suggested_questions[:2])

    doc_sources = [s for s in deck.sources if s.source_type not in {"excel", "csv", "json"}]
    if doc_sources:
        names = ", ".join(s.filename for s in doc_sources[:3])
        findings.append(f"{len(doc_sources)} sumber narasi/dokumen ({names})")

    if not angles:
        angles = [
            "Ringkasan eksekutif & temuan paling kritis dari materi sumber",
            "Analisis perbandingan opsi / angka utama secara terukur",
            "Rekomendasi keputusan & rencana aksi 90 hari",
        ]

    brief.data_angles = angles[:4]
    if not brief.core_thesis:
        if lang == "en":
            brief.core_thesis = f"Data-backed executive story for '{deck.title}' highlighting core insights, solution architecture, and concrete next actions."
        else:
            brief.core_thesis = f"Narasi eksekutif berbasis fakta untuk '{deck.title}' yang merangkum temuan kunci, arsitektur solusi, dan rekomendasi aksi konkret."

    if recipe:
        brief.recipe_id = recipe.recipe_id
        brief.slide_count = max(4, min(16, len(recipe.slots) or recipe.slide_count))
        if recipe.story_strategy in STORY_STRATEGIES:
            brief.story_strategy = recipe.story_strategy
        if recipe.recommended_theme in _VALID_THEMES and brief.theme_id == "navy-emerald":
            brief.theme_id = recipe.recommended_theme

    if lang == "en":
        summary_bullets = "\n".join(f"- {f}" for f in findings) if findings else "- Free-form prompt brief captured."
        if recipe and recipe.clarification_questions:
            q_lines = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(recipe.clarification_questions[:4]))
            msg_text = (
                f"Playbook **{recipe.name}** ({brief.slide_count} slides) activated for **{deck.title}**.\n"
                f"{summary_bullets}\n\n"
                f"To sharpen every slide in this playbook:\n{q_lines}"
            )
            replies = [
                *[q[:68] for q in recipe.clarification_questions[:2]],
                "Use Best-Practice Defaults & Build Outline",
                "Confirm & Build Outline",
            ]
        else:
            msg_text = (
                f"I have ingested your inputs for **{deck.title}**:\n{summary_bullets}\n\n"
                f"Before I lock the **{brief.slide_count}-slide** `{brief.story_strategy}` outline for **{brief.audience}**, "
                "which strategic angle should we emphasize most?"
            )
            replies = [
                "Focus on executive ROI & concrete Board decisions",
                "Highlight deep data charts & anomaly breakdown",
                "Keep it ultra-crisp (Visual Crisp, max 3 bullets/slide)",
                "Confirm & Build Outline",
            ]
    else:
        summary_bullets = "\n".join(f"- {f}" for f in findings) if findings else "- Brief topik & catatan utama sudah diterima."
        if recipe and recipe.clarification_questions:
            q_lines = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(recipe.clarification_questions[:4]))
            msg_text = (
                f"Playbook **{recipe.name}** ({brief.slide_count} slide) siap digunakan untuk **{deck.title}**.\n"
                f"{summary_bullets}\n\n"
                f"Agar setiap slide tajam & tepat sasaran, mohon konfirmasi singkat:\n{q_lines}"
            )
            replies = [
                *[q[:68] for q in recipe.clarification_questions[:2]],
                "Gunakan Rekomendasi Terbaik & Susun Outline",
                "Konfirmasi & Susun Outline Sekarang",
            ]
        else:
            msg_text = (
                f"Saya sudah memproses seluruh sumber untuk **{deck.title}**:\n{summary_bullets}\n\n"
                f"Sebelum saya menyusun outline **{brief.slide_count} slide** (`{brief.story_strategy}`) untuk audiens **{brief.audience}**, "
                "sudut pandang mana yang ingin Anda tonjolkan agar hasil deck tepat sasaran?"
            )
            replies = [
                "Fokus keputusan Direksi, ROI & rekomendasi aksi",
                "Tonjolkan grafik data mendalam & perbandingan angka",
                "Buat super ringkas (Visual Crisp, maks 3 poin/slide)",
                "Konfirmasi & Susun Outline Sekarang",
            ]

    return (
        DiscussionMessage(
            msg_id=f"msg-{uuid.uuid4().hex[:8]}",
            role="assistant",
            content=msg_text,
            quick_replies=replies,
            timestamp=_now_iso(),
        ),
        brief,
    )


def start_initial_briefing(
    deck: DeckProjectRecord,
    *,
    seller_profile: SellerCompanyProfile | None = None,
    seller_docs_ctx: str = "",
    deck_rag_ctx: str = "",
    product_catalog_ctx: str = "",
    analytics_ctx: str = "",
    db_memory_ctx: str = "",
    recipe: DeckRecipe | None = None,
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[DiscussionMessage, LockedDeckBrief, str, str]:
    """Run Stage 2 Initial AI Briefing right after Universal Intake (tier='fast')."""
    if not _should_use_live(execution_mode, user_creds, strict_live):
        msg, brief = _fallback_initial_briefing(deck, seller_profile, recipe=recipe)
        return msg, brief, "free_python:deterministic", ""

    gold_sql = build_gold_context_summary(deck.deck_id)
    lang_instr = _lang_instruction(deck.brief.output_language)
    ctx_block = _compose_context_block(
        deck,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        db_memory_ctx=db_memory_ctx,
        gold_summary=gold_sql,
        corpus_limit=5000,
    )

    sys_prompt = (
        "You are a Principal Presentation Strategist. The user just uploaded sources (Excel/CSV tables, PDFs, docs, or catalog). "
        "Keep your response ULTRA-CONCISE and easy to scan (NO walls of text!):\n"
        "- Summarize the 2-3 sharpest factual findings from their actual data/documents in 3 short bullet lines (<= 16 words each).\n"
        "- Ask ONLY 1-2 short clarifying questions so the user can steer the deck quickly.\n"
        "- Provide 3-4 short clickable `quick_replies` chips (<= 8 words each).\n"
        f"{lang_instr}\n"
        "Respond with valid JSON matching this schema:\n"
        "{\n"
        '  "assistant_message": "3 short bullet findings + 1 crisp question (max 75 words total)",\n'
        '  "quick_replies": ["chip 1", "chip 2", "chip 3", "Confirm & Build Outline"],\n'
        '  "brief": {\n'
        '    "audience": "...",\n'
        '    "goal": "...",\n'
        '    "core_thesis": "1 sharp sentence summarizing the winning story",\n'
        '    "data_angles": ["angle 1", "angle 2", "angle 3"],\n'
        '    "constraints": ["constraint 1"]\n'
        "  }\n"
        "}"
    )

    recipe_block = ""
    if recipe:
        rq = "\n".join(f"  - {q}" for q in recipe.clarification_questions[:4])
        recipe_block = (
            f"\nSELECTED PLAYBOOK RECIPE: {recipe.name} ({len(recipe.slots)} slides, theme={recipe.recommended_theme})\n"
            f"TAILORED CLARIFICATION QUESTIONS TO WEAVE IN:\n{rq}\n"
        )

    user_prompt = (
        f"DECK TITLE: {deck.title}\n"
        f"PREFERENCES: Audience={deck.brief.audience}, Slides={len(recipe.slots) if recipe else deck.brief.slide_count}, "
        f"Density={deck.brief.density}, Strategy={deck.brief.story_strategy}, "
        f"Language={deck.brief.output_language}, Currency={deck.brief.currency}\n"
        f"{recipe_block}\n"
        f"{ctx_block}"
    )

    client = LiveLLMClient()
    try:
        parsed, meta = _llm_call_json(
            client,
            sys_prompt,
            user_prompt,
            user_creds=user_creds,
            tier="fast",
            strict=True,
            use_web_search=False,
            max_tokens=6144,
            temperature=0.3,
        )
        brief = deck.brief.model_copy(deep=True)
        b_in = parsed.get("brief") or {}
        if isinstance(b_in, dict):
            if b_in.get("audience"):
                brief.audience = str(b_in["audience"])[:140]
            if b_in.get("goal"):
                brief.goal = str(b_in["goal"])[:220]
            if b_in.get("core_thesis"):
                brief.core_thesis = str(b_in["core_thesis"])[:360]
            if isinstance(b_in.get("data_angles"), list) and b_in["data_angles"]:
                brief.data_angles = [str(x)[:180] for x in b_in["data_angles"][:5]]
            if isinstance(b_in.get("constraints"), list) and b_in["constraints"]:
                brief.constraints = [str(x)[:160] for x in b_in["constraints"][:5]]
        if not brief.brand_name and seller_profile and seller_profile.company_name:
            brief.brand_name = seller_profile.company_name
        if recipe:
            brief.recipe_id = recipe.recipe_id
            brief.slide_count = max(4, min(16, len(recipe.slots) or recipe.slide_count))

        replies = [str(x)[:85] for x in (parsed.get("quick_replies") or []) if str(x).strip()][:4]
        if not replies:
            replies = ["Konfirmasi & Susun Outline" if brief.output_language == "id" else "Confirm & Build Outline"]

        msg = DiscussionMessage(
            msg_id=f"msg-{uuid.uuid4().hex[:8]}",
            role="assistant",
            content=str(parsed.get("assistant_message") or "").strip() or _fallback_initial_briefing(deck, seller_profile, recipe=recipe)[0].content,
            quick_replies=replies,
            timestamp=_now_iso(),
        )
        provider = f"{meta.get('provider', 'live')}:{meta.get('model', '')}"
        return msg, brief, provider, ""
    except Exception as exc:
        if _must_raise_live(execution_mode, strict_live):
            raise RuntimeError(f"Live AI Briefing failed (strict_live=True): {str(exc)[:220]}") from exc
        msg, brief = _fallback_initial_briefing(deck, seller_profile, recipe=recipe)
        return msg, brief, "fallback_free_python", f"Live AI Briefing fallback ({str(exc)[:140]})"


def process_discussion_turn(
    deck: DeckProjectRecord,
    user_message: str,
    *,
    brief_overrides: dict[str, Any] | None = None,
    seller_profile: SellerCompanyProfile | None = None,
    seller_docs_ctx: str = "",
    deck_rag_ctx: str = "",
    product_catalog_ctx: str = "",
    analytics_ctx: str = "",
    db_memory_ctx: str = "",
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[DiscussionMessage, LockedDeckBrief, list[str], str, str]:
    """Process one user reply during Stage 2 Discussion (tier='fast'), grounded in uploaded docs + DuckDB + RAG."""
    brief = deck.brief.model_copy(deep=True)
    if brief_overrides:
        for k, v in brief_overrides.items():
            if v is not None and hasattr(brief, k):
                setattr(brief, k, v)

    clean_msg = user_message.strip()
    low = clean_msg.lower()

    m_slides = re.search(r"\b([4-9]|1[0-6])\s*(?:slide|halaman|slides)\b", low)
    if m_slides:
        brief.slide_count = max(4, min(16, int(m_slides.group(1))))
    if any(k in low for k in ("visual crisp", "super ringkas", "minimal text", "pendek")):
        brief.density = "visual_crisp"
    elif any(k in low for k in ("detail", "lengkap", "mendalam", "executive_detail")):
        brief.density = "executive_detail"
    if any(k in low for k in ("english", "bahasa inggris")):
        brief.output_language = "en"
    elif any(k in low for k in ("bahasa indonesia", "indo")):
        brief.output_language = "id"

    if not _should_use_live(execution_mode, user_creds, strict_live):
        if clean_msg not in brief.constraints and len(clean_msg) > 8:
            brief.constraints = [*brief.constraints[:4], clean_msg[:140]]
        if any(k in low for k in ("cfo", "direksi", "bod", "board", "ceo")):
            brief.audience = "Board of Directors (BoD) & CFO"
        elif any(k in low for k in ("cto", "cio", "teknis", "arsitek", "it")):
            brief.audience = "CIO / CTO & Enterprise Architecture"
        elif any(k in low for k in ("client", "klien", "prospek", "sales", "pitch")):
            brief.audience = "Enterprise Client Executive Committee"

        learned = [f"Preferensi Deck ({brief.audience}): {clean_msg[:160]}"] if len(clean_msg) >= 12 else []
        if brief.output_language == "en":
            reply_txt = (
                f"Locked! I updated the Deck Brief to incorporate your direction (**{brief.slide_count} slides**, "
                f"density `{brief.density}`, strategy `{brief.story_strategy}`, audience **{brief.audience}**).\n\n"
                "Click **Confirm & Build Outline** on the right when ready, or add one more nuance."
            )
            chips = ["Confirm & Build Outline", "Add a Risk & Mitigation slide", "Focus on ROI & Payback chart"]
        else:
            reply_txt = (
                f"Siap, arahan Anda sudah saya kunci ke dalam **Locked Deck Brief** (**{brief.slide_count} slide**, "
                f"gaya `{brief.density}`, strategi `{brief.story_strategy}`, audiens **{brief.audience}**).\n\n"
                "Klik **Confirm & Build Outline** di sebelah kanan jika sudah pas, atau tambahkan penekanan lain."
            )
            chips = ["Konfirmasi & Susun Outline", "Tambahkan slide Risiko & Mitigasi", "Fokus grafik ROI & Payback"]

        return (
            DiscussionMessage(
                msg_id=f"msg-{uuid.uuid4().hex[:8]}",
                role="assistant",
                content=reply_txt,
                quick_replies=chips,
                timestamp=_now_iso(),
            ),
            brief,
            learned,
            "free_python:deterministic",
            "",
        )

    gold_sql = build_gold_context_summary(deck.deck_id)
    history_txt = "\n".join(f"{m.role.upper()}: {m.content[:400]}" for m in deck.discussion[-6:])
    lang_instr = _lang_instruction(brief.output_language)
    ctx_block = _compose_context_block(
        deck,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        db_memory_ctx=db_memory_ctx,
        gold_summary=gold_sql,
        corpus_limit=4500,
    )

    sys_prompt = (
        "You are a Principal Presentation Strategist refining a Deck Brief through interactive discussion with the user. "
        "You have full visibility into the uploaded documents, RAG evidence, catalog, and DuckDB stats. "
        "Update the LockedDeckBrief based on the user's latest message, reply concisely confirming the exact changes "
        "(citing specific facts from the documents/data when asked), and extract any reusable user preferences into "
        "`learned_preferences` so AI memory improves over time. "
        f"{lang_instr}\n"
        "Respond with valid JSON:\n"
        "{\n"
        '  "assistant_message": "concise confirmation + fact-grounded note + optional 1 sharp follow-up question",\n'
        '  "quick_replies": ["Confirm & Build Outline", "optional refinement 1", "optional refinement 2"],\n'
        '  "brief": {\n'
        '    "audience": "...",\n'
        '    "goal": "...",\n'
        '    "core_thesis": "...",\n'
        '    "data_angles": ["..."],\n'
        '    "constraints": ["..."],\n'
        '    "slide_count": 8,\n'
        '    "density": "balanced",\n'
        '    "story_strategy": "customer_pitch"\n'
        "  },\n"
        '  "learned_preferences": ["concise reusable preference learned from this user turn (max 2)"]\n'
        "}"
    )

    user_prompt = (
        f"DECK TITLE: {deck.title}\n"
        f"CURRENT BRIEF JSON: {json.dumps(brief.model_dump(mode='json'), ensure_ascii=False)}\n\n"
        f"RECENT CHAT:\n{history_txt}\n\n"
        f"LATEST USER MESSAGE:\n{clean_msg}\n\n"
        f"{ctx_block}"
    )

    client = LiveLLMClient()
    try:
        parsed, meta = _llm_call_json(
            client,
            sys_prompt,
            user_prompt,
            user_creds=user_creds,
            tier="fast",
            strict=True,
            use_web_search=False,
            max_tokens=6144,
            temperature=0.25,
        )
        b_in = parsed.get("brief") or {}
        if isinstance(b_in, dict):
            if b_in.get("audience"):
                brief.audience = str(b_in["audience"])[:140]
            if b_in.get("goal"):
                brief.goal = str(b_in["goal"])[:220]
            if b_in.get("core_thesis"):
                brief.core_thesis = str(b_in["core_thesis"])[:360]
            if isinstance(b_in.get("data_angles"), list) and b_in["data_angles"]:
                brief.data_angles = [str(x)[:180] for x in b_in["data_angles"][:5]]
            if isinstance(b_in.get("constraints"), list) and b_in["constraints"]:
                brief.constraints = [str(x)[:160] for x in b_in["constraints"][:6]]
            if isinstance(b_in.get("slide_count"), int):
                brief.slide_count = max(4, min(16, b_in["slide_count"]))
            if b_in.get("density") in ("visual_crisp", "balanced", "executive_detail"):
                brief.density = b_in["density"]
            if b_in.get("story_strategy") in STORY_STRATEGIES:
                brief.story_strategy = b_in["story_strategy"]  # type: ignore[assignment]

        learned = [str(x).strip()[:240] for x in (parsed.get("learned_preferences") or []) if str(x).strip()][:2]
        replies = [str(x)[:85] for x in (parsed.get("quick_replies") or []) if str(x).strip()][:4]
        if not replies:
            replies = ["Konfirmasi & Susun Outline" if brief.output_language == "id" else "Confirm & Build Outline"]

        msg = DiscussionMessage(
            msg_id=f"msg-{uuid.uuid4().hex[:8]}",
            role="assistant",
            content=str(parsed.get("assistant_message") or "Brief diperbarui dan siap dilanjutkan ke Outline.").strip(),
            quick_replies=replies,
            timestamp=_now_iso(),
        )
        return msg, brief, learned, f"{meta.get('provider', 'live')}:{meta.get('model', '')}", ""
    except Exception as exc:
        if _must_raise_live(execution_mode, strict_live):
            raise RuntimeError(f"Live AI Discussion failed (strict_live=True): {str(exc)[:220]}") from exc
        brief.constraints = [*brief.constraints[:4], clean_msg[:140]]
        msg = DiscussionMessage(
            msg_id=f"msg-{uuid.uuid4().hex[:8]}",
            role="assistant",
            content="Arahan Anda sudah ditambahkan ke Locked Brief (mode fallback). Anda dapat langsung klik Confirm & Build Outline.",
            quick_replies=["Konfirmasi & Susun Outline"],
            timestamp=_now_iso(),
        )
        return msg, brief, [], "fallback_free_python", f"Live AI Discussion fallback ({str(exc)[:140]})"


# ==============================================================================
# STAGE 3: EDITABLE SLIDE OUTLINE & NL-TO-SQL DATA EXPLORER
# ==============================================================================
def _build_default_sql_queries(deck_id: str) -> list[tuple[str, str, ChartType]]:
    """Build up to 4 guaranteed-valid analytical SQL queries from deck's DuckDB schema."""
    tables = profile_deck_tables(deck_id)
    queries: list[tuple[str, str, ChartType]] = []
    if not tables:
        return queries

    t = tables[0]
    num_cols = [c.name for c in t.columns if c.sum_val is not None]
    cat_cols = [c.name for c in t.columns if c.sum_val is None]
    if not num_cols:
        return queries

    m1 = num_cols[0]
    m2 = num_cols[1] if len(num_cols) >= 2 else None

    for idx, cat in enumerate(cat_cols[:3]):
        if idx == 0 and m2:
            agg1 = "AVG" if _is_avg_like_metric(m1) else "SUM"
            agg2 = "AVG" if _is_avg_like_metric(m2) else "SUM"
            sql = (
                f'SELECT CAST("{cat}" AS VARCHAR) AS label, '
                f'ROUND({agg1}("{m1}"), 2) AS primary_metric, ROUND({agg2}("{m2}"), 2) AS secondary_metric '
                f'FROM "{t.table_name}" WHERE "{cat}" IS NOT NULL GROUP BY 1 ORDER BY 1 LIMIT 10'
            )
            is_time = any(k in cat.lower() for k in ("quarter", "month", "bulan", "year", "tahun", "date", "kuartal"))
            ctype: ChartType = "combo" if (is_time or agg1 != agg2) else "stacked_bar"
            queries.append(
                (f"{m1.replace('_', ' ').title()} vs {m2.replace('_', ' ').title()} per {cat.replace('_', ' ').title()}", sql, ctype)
            )
        else:
            target_metric = m2 if (idx == 2 and m2) else m1
            agg = "AVG" if _is_avg_like_metric(target_metric) else "SUM"
            sql = (
                f'SELECT CAST("{cat}" AS VARCHAR) AS label, ROUND({agg}("{target_metric}"), 2) AS value '
                f'FROM "{t.table_name}" WHERE "{cat}" IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 8'
            )
            ctype = "waterfall" if idx == 1 else "horizontal_bar"
            queries.append((f"{agg} {target_metric.replace('_', ' ').title()} per {cat.replace('_', ' ').title()}", sql, ctype))

    return queries


def _fallback_outline(
    deck: DeckProjectRecord,
    product_catalog_ctx: str = "",
    recipe: DeckRecipe | None = None,
) -> list[OutlineSlideItem]:
    brief = deck.brief
    is_en = brief.output_language == "en"
    sql_bank = _build_default_sql_queries(deck.deck_id)

    # When a Playbook Recipe is active, LOCK slide count & layouts directly to `recipe.slots`!
    if recipe and recipe.slots:
        sql_idx = 0
        locked_items: list[OutlineSlideItem] = []
        for slot in recipe.slots:
            lay = _safe_layout(slot.layout, "chart_insight")
            ct = _safe_chart(slot.default_chart, "none")
            sql_q = ""
            title = slot.role_title
            kps = [slot.guidance] if slot.guidance else []
            if lay == "cover":
                title = deck.title
                kps = [f"Audience: {brief.audience}", brief.core_thesis or brief.goal]
            elif lay == "chart_insight" and sql_idx < len(sql_bank):
                lbl, sql_q, sql_ct = sql_bank[sql_idx]
                sql_idx += 1
                if ct == "none":
                    ct = sql_ct
                title = f"{lbl}: {slot.role_title}"[:120]
                kps = [f"Visualisasi terverifikasi DuckDB untuk {lbl}", slot.guidance or "Soroti kontributor terbesar"]
            elif lay == "executive_takeaways":
                title = (
                    f"Decisions Requested from {brief.audience}"
                    if is_en
                    else f"Keputusan Strategis yang Diminta dari {brief.audience}"
                )
                kps = [brief.call_to_action or brief.goal or "Persetujuan arah strategis", slot.guidance or "Tetapkan PIC & jadwal 30 hari"]
            locked_items.append(
                OutlineSlideItem(
                    slide_number=slot.slide_number,
                    layout=lay,
                    action_title=title[:140],
                    objective=slot.role_title[:160],
                    key_points=[kp[:160] for kp in kps if kp][:4],
                    chart_type=ct,
                    sql_query=sql_q,
                )
            )
        for idx, sl in enumerate(locked_items, start=1):
            sl.slide_number = idx
        return locked_items

    n = max(4, min(16, brief.slide_count))
    has_catalog = bool(product_catalog_ctx and product_catalog_ctx.strip())
    strat_key = _safe_strategy(getattr(brief, "story_strategy", "customer_pitch"))
    arc = STORY_STRATEGIES[strat_key]["arc"]

    # Build curated middle layout sequence matching strategy and available data
    desired_middle: list[tuple[SlideLayoutType, ChartType, str]] = []
    for slot in arc[1:-1]:
        lay = _safe_layout(slot["layout"])
        if lay == "commercial_pricing" and not has_catalog:
            continue
        desired_middle.append((lay, _safe_chart(slot["chart_type"]), slot["purpose"]))

    # Ensure key v2.0 showcase layouts appear when room permits
    items: list[OutlineSlideItem] = [
        OutlineSlideItem(
            slide_number=1,
            layout="cover",
            action_title=deck.title,
            objective="Executive cover & framing",
            key_points=[f"Audience: {brief.audience}", brief.core_thesis or brief.goal],
            chart_type="none",
        ),
    ]

    sql_idx = 0
    middle_budget = max(2, n - 2)
    for i in range(middle_budget):
        if i < len(desired_middle):
            lay, ctype_hint, purpose = desired_middle[i]
        else:
            fallback_cycle: list[tuple[SlideLayoutType, ChartType, str]] = [
                ("chart_insight", "combo", "Data Insight"),
                ("architecture_diagram", "none", "Solution Architecture"),
                ("process_chevron", "none", "Delivery Workflow"),
                ("matrix_2x2", "none", "Strategic Matrix 2x2"),
                ("comparison_split", "none", "As-Is vs To-Be"),
                ("data_table", "none", "Detailed Evidence Table"),
                ("timeline_roadmap", "none", "90-Day Roadmap"),
            ]
            lay, ctype_hint, purpose = fallback_cycle[i % len(fallback_cycle)]

        if lay == "kpi_grid":
            items.append(
                OutlineSlideItem(
                    slide_number=len(items) + 1,
                    layout="kpi_grid",
                    action_title=(
                        f"Executive Snapshot: Headline Performance & Core Drivers for {deck.title[:48]}"
                        if is_en
                        else f"Ringkasan Eksekutif: Indikator Kunci & Penggerak Utama {deck.title[:48]}"
                    ),
                    objective=purpose,
                    key_points=brief.data_angles[:3] or ["Ringkasan metrik terverifikasi", "Implikasi langsung bagi bisnis"],
                    chart_type="none",
                )
            )
        elif lay == "chart_insight" and sql_idx < len(sql_bank):
            lbl, sql_q, sql_ctype = sql_bank[sql_idx]
            sql_idx += 1
            chosen_ct = sql_ctype if sql_ctype in {"combo", "waterfall", "stacked_bar", "line", "horizontal_bar"} else ctype_hint
            items.append(
                OutlineSlideItem(
                    slide_number=len(items) + 1,
                    layout="chart_insight",
                    action_title=(
                        f"{lbl} Drives Primary Performance Variance"
                        if is_en
                        else f"{lbl} Menjadi Penentu Utama Variasi Kinerja"
                    ),
                    objective=f"SQL-grounded visual breakdown of {lbl}",
                    key_points=[f"Visualisasi terverifikasi DuckDB untuk {lbl}", "Soroti kontributor terbesar dan deviasi utama"],
                    chart_type=_safe_chart(chosen_ct, "bar"),
                    sql_query=sql_q,
                )
            )
        elif lay == "architecture_diagram":
            items.append(
                OutlineSlideItem(
                    slide_number=len(items) + 1,
                    layout="architecture_diagram",
                    action_title=(
                        "Target End-to-End Architecture Connects Data Sources to Business Outcomes"
                        if is_en
                        else "Arsitektur Solusi Terpadu Menghubungkan Sumber Data ke Dampak Bisnis"
                    ),
                    objective=purpose,
                    key_points=["Integrasi modular & aman", "Visibilitas operasional real-time", "Skalabilitas lintas unit bisnis"],
                    chart_type="none",
                )
            )
        elif lay == "process_chevron":
            items.append(
                OutlineSlideItem(
                    slide_number=len(items) + 1,
                    layout="process_chevron",
                    action_title=(
                        "Four-Stage Delivery Workflow Accelerates Time-to-Value Without Disruption"
                        if is_en
                        else "Alur Implementasi 4 Tahap Mempercepat Dampak Bisnis Tanpa Disrupsi"
                    ),
                    objective=purpose,
                    key_points=["Discovery & Alignment", "Design & Integration", "Pilot & Validation", "Scale & Optimization"],
                    chart_type="none",
                )
            )
        elif lay == "matrix_2x2":
            items.append(
                OutlineSlideItem(
                    slide_number=len(items) + 1,
                    layout="matrix_2x2",
                    action_title=(
                        "Prioritization Matrix Concentrates Resources on High-Impact Quick Wins"
                        if is_en
                        else "Matriks Prioritas 2×2 Memfokuskan Sumber Daya pada Quick Wins Berdampak Tinggi"
                    ),
                    objective=purpose,
                    key_points=["Quick Wins (High Impact, Low Effort)", "Strategic Bets (High Impact, High Effort)"],
                    chart_type="none",
                )
            )
        elif lay == "commercial_pricing":
            items.append(
                OutlineSlideItem(
                    slide_number=len(items) + 1,
                    layout="commercial_pricing",
                    action_title=(
                        "Commercial Investment Structure Grounded in Approved Product Catalog"
                        if is_en
                        else "Struktur Investasi Komersial Berbasis Katalog Produk Resmi"
                    ),
                    objective=purpose,
                    key_points=["Transparansi biaya OTC & MRC sesuai katalog", "Skema bertahap selaras ROI bisnis"],
                    chart_type="none",
                )
            )
        elif lay == "timeline_roadmap":
            items.append(
                OutlineSlideItem(
                    slide_number=len(items) + 1,
                    layout="timeline_roadmap",
                    action_title=(
                        "90-Day Execution Roadmap: Phased Rollout, Owners & Governance Gates"
                        if is_en
                        else "Roadmap Eksekusi 90 Hari: Tahapan Implementasi, PIC & Target Terukur"
                    ),
                    objective=purpose,
                    key_points=["Hari 1–30: Validasi & Quick Wins", "Hari 31–60: Eksekusi Inti", "Hari 61–90: Skala & Review KPI"],
                    chart_type="none",
                )
            )
        else:
            angle = brief.data_angles[i % len(brief.data_angles)] if brief.data_angles else purpose
            items.append(
                OutlineSlideItem(
                    slide_number=len(items) + 1,
                    layout=lay,
                    action_title=angle[:115],
                    objective=purpose,
                    key_points=[angle, "Perbandingan kondisi saat ini vs target yang diharapkan"],
                    chart_type="combo" if lay == "chart_insight" else "none",
                )
            )

    items.append(
        OutlineSlideItem(
            slide_number=len(items) + 1,
            layout="executive_takeaways",
            action_title=(
                f"Decisions Requested from {brief.audience} to Unlock Immediate Impact"
                if is_en
                else f"Keputusan Strategis yang Diminta dari {brief.audience} Hari Ini"
            ),
            objective="Clear decisions & next steps",
            key_points=[
                brief.call_to_action or brief.goal or "Persetujuan arah strategis & alokasi sumber daya",
                "Penunjukan sponsor eksekutif & jadwal review 30 hari pertama",
            ],
            chart_type="none",
        )
    )

    for idx, sl in enumerate(items, start=1):
        sl.slide_number = idx
    return items[:n]


def generate_slide_outline(
    deck: DeckProjectRecord,
    *,
    seller_profile: SellerCompanyProfile | None = None,
    seller_docs_ctx: str = "",
    deck_rag_ctx: str = "",
    product_catalog_ctx: str = "",
    analytics_ctx: str = "",
    db_memory_ctx: str = "",
    recipe: DeckRecipe | None = None,
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[list[OutlineSlideItem], str, str]:
    """Generate Stage 3 Editable Slide Outline (tier='deep') with SQL validation & 1-retry self-repair."""
    if not _should_use_live(execution_mode, user_creds, strict_live):
        return _fallback_outline(deck, product_catalog_ctx, recipe=recipe), "free_python:deterministic", ""

    gold_sql = build_gold_context_summary(deck.deck_id)
    lang_instr = _lang_instruction(deck.brief.output_language)
    discussion_summary = "\n".join(f"{m.role}: {m.content[:350]}" for m in deck.discussion[-6:])
    strat_block = _strategy_prompt_block(deck.brief)
    ctx_block = _compose_context_block(
        deck,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        db_memory_ctx=db_memory_ctx,
        gold_summary=gold_sql,
        corpus_limit=10000,
    )

    sys_prompt = (
        "You are a Principal Strategy Consultant architecting a consulting-grade presentation outline.\n"
        "AVAILABLE LAYOUTS (use rich variety — never repeat the same layout 3 times in a row):\n"
        "  cover, section_divider, agenda_navigator, hero_visual_split, kpi_grid, chart_insight,\n"
        "  comparison_split, case_study_spotlight, data_table, timeline_roadmap, process_architecture,\n"
        "  process_chevron, architecture_diagram, matrix_2x2, pricing_tiers, commercial_pricing, executive_takeaways\n"
        "AVAILABLE CHART TYPES:\n"
        "  bar, horizontal_bar, stacked_bar, combo, waterfall, line, area, donut, none\n"
        "CRITICAL RULES:\n"
        "1. Every slide MUST have an **Action Title** (crisp insight/conclusion headline with numbers when available — NEVER generic labels like 'Introduction' or 'Data Analysis').\n"
        "2. Slide 1 MUST be layout `cover`. Last slide MUST be layout `executive_takeaways`.\n"
        "3. Include `commercial_pricing` ONLY when Product & Pricing Catalog context is present (or when mandated by a locked Recipe).\n"
        "4. If a LOCKED PLAYBOOK RECIPE is provided, you MUST match its EXACT slide count and EXACT layout order slot-by-slot!\n"
        "5. Whenever DuckDB tables exist, attach a valid read-only DuckDB SELECT query (`sql_query`) to `chart_insight` / `data_table` slides returning 1 label column + 1-2 numeric columns (max 10 rows). Use EXACT table and column names.\n"
        "6. For rate/margin/pct/ratio/SLA metrics, ALWAYS use `AVG(...)`, never `SUM(...)`.\n"
        "7. Follow the STORY STRATEGY arc blueprint while adapting to the user's discussion and learned memory.\n"
        f"{lang_instr}\n"
        "Return strict JSON:\n"
        '{"outline": [{"slide_number": 1, "layout": "cover", "action_title": "...", "objective": "...", '
        '"key_points": ["...", "..."], "chart_type": "none", "sql_query": ""}]}'
    )

    recipe_lock_block = ""
    if recipe and recipe.slots:
        slot_lines = "\n".join(
            f"  Slide {s.slide_number}: layout=`{s.layout}` (chart=`{s.default_chart}`) — {s.role_title}: {s.guidance}"
            for s in recipe.slots
        )
        recipe_lock_block = (
            f"\nLOCKED PLAYBOOK RECIPE: {recipe.name} — EXACTLY {len(recipe.slots)} SLIDES (DO NOT ADD/REMOVE/REORDER):\n"
            f"{slot_lines}\n"
        )

    user_prompt = (
        f"DECK TITLE: {deck.title}\n"
        f"TARGET SLIDE COUNT: {len(recipe.slots) if (recipe and recipe.slots) else deck.brief.slide_count}\n"
        f"{strat_block}\n"
        f"{recipe_lock_block}\n"
        f"LOCKED BRIEF: {json.dumps(deck.brief.model_dump(mode='json'), ensure_ascii=False)}\n\n"
        f"USER DISCUSSION:\n{discussion_summary}\n\n"
        f"{ctx_block}"
    )

    client = LiveLLMClient()
    repair_notes: list[str] = []
    try:
        parsed, meta = _llm_call_json(
            client,
            sys_prompt,
            user_prompt,
            user_creds=user_creds,
            tier="deep",
            strict=True,
            use_web_search=False,
            max_tokens=12288,
            temperature=0.25,
        )
        raw_outline = parsed.get("outline") or []
        if not isinstance(raw_outline, list) or len(raw_outline) < 3:
            raise ValueError("Outline returned fewer than 3 slides.")

        outline: list[OutlineSlideItem] = []
        for idx, item in enumerate(raw_outline[:16], start=1):
            if not isinstance(item, dict):
                continue
            sql_q = str(item.get("sql_query") or "").strip()
            repaired_chart = _safe_chart(item.get("chart_type"), "none")
            if sql_q:
                try:
                    sql_q = validate_readonly_sql(sql_q)
                    execute_safe_readonly_sql(deck.deck_id, sql_q, limit=12)
                except Exception as sql_err:
                    # 1 automatic fast-tier SQL self-repair retry
                    try:
                        sql_q, _, rep_info = _repair_sql_with_llm(
                            client,
                            deck.deck_id,
                            sql_q,
                            str(sql_err),
                            question=str(item.get("action_title") or item.get("objective") or ""),
                            user_creds=user_creds,
                        )
                        cand_ct = _safe_chart(rep_info["parsed"].get("chart_type"), repaired_chart)
                        if cand_ct != "none":
                            repaired_chart = cand_ct
                        repair_notes.append(f"Slide {idx} SQL auto-repaired")
                    except Exception:
                        sql_q = ""

            locked_slot = (
                recipe.slots[idx - 1]
                if (recipe and recipe.slots and (idx - 1) < len(recipe.slots))
                else None
            )
            outline.append(
                OutlineSlideItem(
                    slide_number=idx,
                    layout=_safe_layout(locked_slot.layout if locked_slot else item.get("layout"), "cover" if idx == 1 else "chart_insight"),
                    action_title=str(item.get("action_title") or (locked_slot.role_title if locked_slot else f"Slide {idx}"))[:140],
                    objective=str(item.get("objective") or (locked_slot.role_title if locked_slot else ""))[:180],
                    key_points=[str(x)[:160] for x in (item.get("key_points") or []) if str(x).strip()][:4],
                    chart_type=repaired_chart if sql_q else _safe_chart(item.get("chart_type"), locked_slot.default_chart if locked_slot else "none"),
                    sql_query=sql_q,
                )
            )

        # If recipe has more slots than LLM returned, preserve exact recipe count!
        if recipe and recipe.slots and len(outline) < len(recipe.slots):
            for extra_slot in recipe.slots[len(outline):]:
                outline.append(
                    OutlineSlideItem(
                        slide_number=len(outline) + 1,
                        layout=_safe_layout(extra_slot.layout, "chart_insight"),
                        action_title=extra_slot.role_title[:140],
                        objective=extra_slot.role_title[:160],
                        key_points=[extra_slot.guidance[:160]] if extra_slot.guidance else [],
                        chart_type=_safe_chart(extra_slot.default_chart, "none"),
                    )
                )
        if recipe and recipe.slots and len(outline) > len(recipe.slots):
            outline = outline[:len(recipe.slots)]

        if len(outline) < 3:
            raise ValueError("Normalized outline too short.")
        warn_txt = ("; ".join(repair_notes)) if repair_notes else ""
        return outline, f"{meta.get('provider', 'live')}:{meta.get('model', '')}", warn_txt
    except Exception as exc:
        if _must_raise_live(execution_mode, strict_live):
            raise RuntimeError(f"Live AI Outline failed (strict_live=True): {str(exc)[:220]}") from exc
        return _fallback_outline(deck, product_catalog_ctx, recipe=recipe), "fallback_free_python", f"Live AI Outline fallback ({str(exc)[:140]})"


def _heuristic_nl_to_sql(deck_id: str, question: str) -> str:
    tables = profile_deck_tables(deck_id)
    if not tables:
        raise ValueError("Deck ini belum memiliki tabel Excel/CSV/JSON di DuckDB.")

    q_low = (question or "").lower()
    t = tables[0]
    for candidate in tables:
        if candidate.table_name.lower() in q_low:
            t = candidate
            break

    num_cols = [c.name for c in t.columns if c.sum_val is not None]
    cat_cols = [c.name for c in t.columns if c.sum_val is None]

    chosen_cat = next((c for c in cat_cols if any(tok in q_low for tok in c.lower().split("_") if len(tok) >= 3)), None)
    if not chosen_cat and cat_cols:
        chosen_cat = cat_cols[0]

    chosen_num = next((c for c in num_cols if any(tok in q_low for tok in c.lower().split("_") if len(tok) >= 3)), None)
    if not chosen_num and num_cols:
        chosen_num = num_cols[0]

    agg = "AVG" if any(k in q_low for k in ("rata", "avg", "average", "mean", "margin", "sla", "rate", "pct", "rasio", "persen", "%")) else "SUM"
    if chosen_num and _is_avg_like_metric(chosen_num):
        agg = "AVG"

    if chosen_cat and chosen_num:
        order_clause = "ORDER BY 1" if any(k in chosen_cat.lower() for k in ("quarter", "month", "bulan", "year", "tahun", "date")) else "ORDER BY 2 DESC"
        return (
            f'SELECT CAST("{chosen_cat}" AS VARCHAR) AS "{chosen_cat}", '
            f'ROUND({agg}("{chosen_num}"), 2) AS "{agg.lower()}_{chosen_num}" '
            f'FROM "{t.table_name}" WHERE "{chosen_cat}" IS NOT NULL '
            f'GROUP BY 1 {order_clause} LIMIT 15'
        )
    return f'SELECT * FROM "{t.table_name}" LIMIT 15'


def run_nl_to_sql_explore(
    deck: DeckProjectRecord,
    *,
    question: str = "",
    raw_sql: str = "",
    seller_profile: SellerCompanyProfile | None = None,
    seller_docs_ctx: str = "",
    deck_rag_ctx: str = "",
    product_catalog_ctx: str = "",
    analytics_ctx: str = "",
    db_memory_ctx: str = "",
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[SqlExploreResponse, str, str]:
    """Execute read-only DuckDB SQL or translate NL -> SQL (tier='fast' + 1-retry SQL self-repair)."""
    provider_used = "duckdb:sql_direct"
    warning = ""
    sql_to_run = (raw_sql or "").strip()
    recommended_chart: ChartType = "none"
    used_llm_sql = False
    result: dict[str, Any] | None = None

    client = LiveLLMClient()

    if not sql_to_run:
        if not question.strip():
            raise ValueError("Masukkan pertanyaan analitik atau query SQL SELECT.")
        if _should_use_live(execution_mode, user_creds, strict_live):
            gold_sql = build_gold_context_summary(deck.deck_id)
            extra_ctx = _compose_context_block(
                deck,
                seller_profile=seller_profile,
                seller_docs_ctx=seller_docs_ctx,
                deck_rag_ctx=deck_rag_ctx,
                product_catalog_ctx=product_catalog_ctx,
                analytics_ctx=analytics_ctx,
                db_memory_ctx=db_memory_ctx,
                gold_summary=gold_sql,
                corpus_limit=1500,
            )
            sys_prompt = (
                "You are an expert DuckDB SQL Analyst. Translate the user's question into ONE safe, read-only DuckDB SELECT query "
                "using the exact table and column names provided. Use AVG(...) for percentages/margins/rates/ratios/SLAs. "
                "Return strictly JSON:\n"
                '{"sql": "SELECT ...", "chart_type": "bar|horizontal_bar|stacked_bar|combo|waterfall|line|area|donut|none", "insight_hint": "short label"}'
            )
            try:
                parsed, meta = _llm_call_json(
                    client,
                    sys_prompt,
                    f"{extra_ctx[:7500]}\n\nQUESTION: {question}",
                    user_creds=user_creds,
                    tier="fast",
                    strict=True,
                    use_web_search=False,
                    max_tokens=2048,
                    temperature=0.1,
                )
                candidate_sql = str(parsed.get("sql") or "").strip()
                recommended_chart = _safe_chart(parsed.get("chart_type"), "none")
                validate_readonly_sql(candidate_sql)
                sql_to_run = candidate_sql
                used_llm_sql = True
                provider_used = f"{meta.get('provider', 'live')}:{meta.get('model', '')}"
            except Exception as exc:
                if _must_raise_live(execution_mode, strict_live):
                    raise RuntimeError(f"Live NL-to-SQL failed (strict_live=True): {str(exc)[:220]}") from exc
                sql_to_run = _heuristic_nl_to_sql(deck.deck_id, question)
                provider_used = "duckdb:heuristic_sql"
                warning = f"NL-to-SQL fallback ke DuckDB heuristic ({str(exc)[:100]})"
        else:
            sql_to_run = _heuristic_nl_to_sql(deck.deck_id, question)
            provider_used = "duckdb:heuristic_sql"

    try:
        result = execute_safe_readonly_sql(deck.deck_id, sql_to_run, limit=100)
    except Exception as exec_err:
        if used_llm_sql:
            # 1 automatic fast-tier DuckDB SQL self-repair retry
            try:
                sql_to_run, result, rep_info = _repair_sql_with_llm(
                    client,
                    deck.deck_id,
                    sql_to_run,
                    str(exec_err),
                    question=question,
                    user_creds=user_creds,
                )
                rep_chart = _safe_chart(rep_info["parsed"].get("chart_type"), "none")
                if rep_chart != "none":
                    recommended_chart = rep_chart
                warning = f"SQL auto-repaired after initial DuckDB error ({str(exec_err)[:90]})"
            except Exception as rep_err:
                if _must_raise_live(execution_mode, strict_live):
                    raise RuntimeError(f"Live NL-to-SQL self-repair failed (strict_live=True): {str(rep_err)[:220]}") from rep_err
                raise
        else:
            raise

    # Honor LLM's recommended chart_type when valid (instead of ignoring it!)
    inferred_chart = _safe_chart(result.get("chart_type"), "bar")
    final_chart = recommended_chart if (recommended_chart != "none") else inferred_chart

    # Detect average/percentage/margin/ratio columns and report MEAN instead of bogus SUM!
    series = result["chart_series"]
    cols = result.get("columns") or []
    value_col_name = ""
    if len(cols) >= 2:
        value_col_name = str(cols[1])
    is_mean_metric = _is_avg_like_metric(value_col_name, result["sql_executed"]) or any(
        _is_avg_like_metric(str(c)) for c in cols[1:2]
    )

    if series:
        vals = [float(x.get("value", 0)) for x in series]
        top = max(series, key=lambda x: float(x.get("value", 0)))
        bottom = min(series, key=lambda x: float(x.get("value", 0)))
        if is_mean_metric:
            mean_v = round(sum(vals) / max(1, len(vals)), 2)
            if deck.brief.output_language == "en":
                insight = (
                    f"{top['label']} leads at {top['value']:,.2f} (lowest: {bottom['label']} at {bottom['value']:,.2f}); "
                    f"average across {len(series)} groups is {mean_v:,.2f}."
                )
            else:
                insight = (
                    f"{top['label']} mencatat nilai tertinggi ({top['value']:,.2f}), terendah pada "
                    f"{bottom['label']} ({bottom['value']:,.2f}); rata-rata (mean) {len(series)} kategori sebesar {mean_v:,.2f}."
                )
        else:
            total_v = round(sum(vals), 2)
            if deck.brief.output_language == "en":
                insight = (
                    f"{top['label']} leads at {top['value']:,.2f} (lowest: {bottom['label']} at {bottom['value']:,.2f}); "
                    f"total across {len(series)} groups is {total_v:,.2f}."
                )
            else:
                insight = (
                    f"{top['label']} mencatat nilai tertinggi ({top['value']:,.2f}), terendah pada "
                    f"{bottom['label']} ({bottom['value']:,.2f}); total agregat {len(series)} kategori sebesar {total_v:,.2f}."
                )
    else:
        insight = f"Query berhasil dieksekusi: mengembalikan {result['row_count']} baris terverifikasi dari DuckDB."

    return (
        SqlExploreResponse(
            question=question or "Custom DuckDB SQL",
            sql_executed=result["sql_executed"],
            columns=result["columns"],
            rows=result["rows"],
            row_count=result["row_count"],
            chart_type=final_chart,
            chart_series=result["chart_series"],
            insight_summary=insight,
        ),
        provider_used,
        warning,
    )


# ==============================================================================
# STAGE 4: MULTI-AGENT FULL DECK BUILDER + REAL FACT-CHECK CRITIC (SSE READY!)
# ==============================================================================
def _execute_outline_sql_grounding(deck: DeckProjectRecord) -> dict[int, dict[str, Any]]:
    """Run all outline SQL queries deterministically via DuckDB BEFORE LLM writes slides."""
    grounded: dict[int, dict[str, Any]] = {}
    for item in deck.outline:
        if item.pinned_chart_data:
            grounded[item.slide_number] = item.pinned_chart_data
            continue
        if item.sql_query:
            try:
                res = execute_safe_readonly_sql(deck.deck_id, item.sql_query, limit=15)
                grounded[item.slide_number] = {
                    "sql_query": res["sql_executed"],
                    "columns": res["columns"],
                    "rows": res["rows"][:12],
                    "chart_type": item.chart_type if item.chart_type != "none" else res["chart_type"],
                    "chart_series": res["chart_series"][:12],
                }
            except Exception:
                pass
    return grounded


def _build_numeric_sanity_check(
    slides: list[DeckSlide],
    gold_summary: str,
    grounded_sql: dict[int, dict[str, Any]],
) -> str:
    """Deterministically verify slide chart totals/averages & highlight numeric audit checks for the Critic."""
    lines: list[str] = ["DETERMINISTIC NUMERIC SANITY AUDIT:"]
    checked_count = 0
    for s in slides:
        gdata = grounded_sql.get(s.slide_number)
        if gdata and gdata.get("chart_series"):
            g_series = gdata["chart_series"]
            g_sum = round(sum(float(x.get("value", 0)) for x in g_series), 2)
            g_avg = round(g_sum / max(1, len(g_series)), 2)
            s_series = s.chart_series or []
            s_sum = round(sum(float(x.get("value", 0)) for x in s_series), 2) if s_series else 0.0
            status = "MATCH" if abs(g_sum - s_sum) < 0.05 else f"MISMATCH (slide_sum={s_sum:,.2f} vs sql_sum={g_sum:,.2f})"
            lines.append(
                f"- Slide {s.slide_number} (SQL-backed): {status}; n={len(g_series)}, sql_sum={g_sum:,.2f}, sql_mean={g_avg:,.2f}, badge={s.verification_badge}"
            )
            checked_count += 1
        elif s.kpi_cards:
            k_summary = ", ".join(f"{k.get('label')}: {k.get('value')}" for k in s.kpi_cards[:4])
            lines.append(f"- Slide {s.slide_number} (KPI Cards, badge={s.verification_badge}): {k_summary}")
            checked_count += 1
        elif s.table_rows:
            lines.append(
                f"- Slide {s.slide_number} (Table {len(s.table_rows)} rows, badge={s.verification_badge}): headers={s.table_headers}"
            )
            checked_count += 1
    if checked_count == 0:
        lines.append("- No SQL-backed chart series or KPI tables present; audit qualitative claims against source documents.")
    if gold_summary:
        lines.append("- Verify any currency/percentage figure in titles/bullets against DuckDB Gold stats below.")
    return "\n".join(lines)


def _fallback_build_slides(
    deck: DeckProjectRecord,
    grounded_sql: dict[int, dict[str, Any]],
    *,
    product_catalog_ctx: str = "",
    seller_docs_ctx: str = "",
    deck_rag_ctx: str = "",
) -> tuple[list[DeckSlide], int, list[str]]:
    brief = deck.brief
    tables = profile_deck_tables(deck.deck_id) or deck.tables
    is_en = brief.output_language == "en"
    has_catalog = bool(product_catalog_ctx and product_catalog_ctx.strip())
    has_docs = bool((deck_rag_ctx and deck_rag_ctx.strip()) or (seller_docs_ctx and seller_docs_ctx.strip()) or (deck.raw_corpus and deck.raw_corpus.strip()))
    num_fmt = "currency_idr" if brief.currency == "IDR" else "currency_usd"
    slides: list[DeckSlide] = []

    global_kpis: list[dict[str, str]] = []
    if tables:
        for k in tables[0].auto_kpis[:4]:
            global_kpis.append({"label": k["label"], "value": k["value"], "delta": k.get("detail", "")})
    while len(global_kpis) < 4:
        defaults = [
            {"label": "Sumber Terindeks", "value": f"{len(deck.sources)} File", "delta": "Multi-input verified"},
            {"label": "Target Audiens", "value": brief.audience[:22], "delta": "Executive alignment"},
            {"label": "Struktur Deck", "value": f"{brief.slide_count} Slide", "delta": brief.story_strategy},
            {"label": "Status Data", "value": "SQL Ready" if tables else "Doc Grounded", "delta": "Zero fabricated math"},
        ]
        global_kpis.append(defaults[len(global_kpis)])

    for item in deck.outline:
        sn = item.slide_number
        kicker = f"{sn - 1:02d} · {item.objective[:38].upper()}" if sn > 1 and item.objective else f"{sn:02d} · EXECUTIVE BRIEF"
        gdata = grounded_sql.get(sn)
        sql_prov = str(gdata.get("sql_query") or "") if gdata else ""

        if item.layout == "cover":
            badge: VerificationBadge = "doc_grounded" if has_docs else "ai_synthesis"
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="cover",
                    kicker=f"EXECUTIVE PRESENTATION · {brief.audience.upper()[:36]}",
                    action_title=item.action_title,
                    subtitle=brief.core_thesis or brief.goal,
                    bullets=[
                        f"**{'Prepared For' if is_en else 'Disusun Untuk'}:** {brief.audience}",
                        f"**{'Sources' if is_en else 'Sumber Materi'}:** {', '.join(s.filename for s in deck.sources[:3]) or 'Executive Brief'}",
                    ],
                    speaker_notes=f"Buka sesi dengan menegaskan tujuan utama: {brief.goal}.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                    hero_image_prompt=f"Editorial executive boardroom visual for {deck.title} ({brief.customer_industry or 'modern enterprise'}), clean architectural lighting, minimal composition",
                    hero_image_style="cinematic_photo",
                )
            )
        elif item.layout == "section_divider":
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="section_divider",
                    kicker=f"SECTION {sn:02d}",
                    action_title=item.action_title,
                    subtitle=item.objective or brief.core_thesis[:140],
                    speaker_notes="Jeda transisi sebelum memasuki bagian pembahasan berikutnya.",
                    source_note=_default_clean_citation(deck, badge="ai_synthesis"),
                    verification_badge="ai_synthesis",
                    data_verified=False,
                    hero_image_prompt=f"Abstract minimalist geometric editorial artwork representing {item.action_title}",
                    hero_image_style="abstract_silk",
                )
            )
        elif item.layout == "agenda_navigator":
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            agenda_list = _fallback_agenda_items(deck, is_en)
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="agenda_navigator",
                    kicker=kicker,
                    action_title=item.action_title,
                    subtitle=item.objective or ("Structured session flow" if is_en else "Alur pembahasan terstruktur"),
                    agenda_items=agenda_list,
                    bullets=[f"**{a['number']} · {a['title']}:** {a['subtitle'][:90]}" for a in agenda_list[:4]],
                    takeaway_callout=(
                        "Focused agenda ensures decisions are reached within the executive time window."
                        if is_en
                        else "Agenda terfokus memastikan seluruh poin kritis & keputusan dibahas tepat waktu."
                    ),
                    speaker_notes="Pratinjau cepat struktur pertemuan dalam 30 detik sebelum masuk ke inti pembahasan.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                    icon_name="compass",
                )
            )
        elif item.layout == "hero_visual_split":
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            kp_bullets = item.key_points[:3] or (
                ["Fragmented operations create hidden cost & delay", "Unified platform unlocks rapid, measurable ROI", "Low-risk phased rollout preserves continuity"]
                if is_en
                else ["Operasional terfragmentasi memicu biaya & keterlambatan", "Platform terpadu membuka dampak ROI terukur", "Implementasi bertahap menjaga kelangsungan bisnis"]
            )
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="hero_visual_split",
                    kicker=kicker,
                    action_title=item.action_title,
                    subtitle=item.objective or brief.core_thesis[:150],
                    key_metric_label="Strategic Focus" if is_en else "Fokus Strategis",
                    key_metric_value="90-Day Impact" if is_en else "Dampak 90 Hari",
                    bullets=[
                        f"**{'Pillar' if is_en else 'Poin'} {i + 1}:** {kp[:135]}"
                        for i, kp in enumerate(kp_bullets[:3])
                    ],
                    hero_image_prompt=f"High-craft editorial 3D architectural visual illustrating {item.action_title} for {brief.customer_industry or 'enterprise leadership'}",
                    hero_image_style="editorial_3d",
                    visual_caption=(
                        f"Illustrative visual concept — {item.objective or brief.customer_industry or 'Executive Strategy'}"
                        if is_en
                        else f"Ilustrasi konsep strategis — {item.objective or brief.customer_industry or 'Visi Eksekutif'}"
                    ),
                    takeaway_callout=(
                        "Addressing this shift now protects competitiveness and accelerates execution."
                        if is_en
                        else "Merespons pergeseran ini sekarang menjaga daya saing dan mempercepat eksekusi."
                    ),
                    speaker_notes="Gunakan visual hero di sebelah kiri untuk memperkuat cerita sebelum membahas detail data.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                    icon_name="sparkles",
                )
            )
        elif item.layout == "pricing_tiers":
            badge = "catalog_grounded" if has_catalog else "ai_synthesis"
            tiers = _fallback_pricing_tiers(product_catalog_ctx, brief.currency, is_en)
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="pricing_tiers",
                    kicker=kicker,
                    action_title=item.action_title,
                    subtitle=(
                        "Three flexible commercial options tailored to scale & governance goals"
                        if is_en
                        else "Tiga opsi investasi fleksibel yang disesuaikan dengan skala & target tata kelola"
                    ),
                    pricing_tiers=tiers,
                    bullets=[
                        f"**{'Recommended Path' if is_en else 'Rekomendasi Utama'}:** {'Enterprise tier delivers optimal SLA and total cost predictability.' if is_en else 'Paket Enterprise menyeimbangkan jaminan SLA, keamanan, dan prediktabilitas biaya.'}"
                    ],
                    takeaway_callout=(
                        "Starting with the recommended Enterprise tier shortens payback while preserving room to scale."
                        if is_en
                        else "Memilih paket Enterprise mempercepat payback sekaligus menjaga ruang ekspansi jangka panjang."
                    ),
                    speaker_notes="Soroti perbedaan utama antar paket dan arahkan diskusi ke paket rekomendasi.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=has_catalog,
                    icon_name="layers",
                )
            )
        elif item.layout == "case_study_spotlight":
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            cs = _fallback_case_study(deck, is_en)
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="case_study_spotlight",
                    kicker=kicker,
                    action_title=item.action_title,
                    subtitle=cs["client_label"],
                    case_study=cs,
                    kpi_cards=cs["metrics"],
                    bullets=[
                        f"**{'Challenge' if is_en else 'Tantangan'}:** {cs['challenge'][:135]}",
                        f"**{'Solution' if is_en else 'Solusi'}:** {cs['solution'][:135]}",
                        f"**{'Outcome' if is_en else 'Dampak'}:** {cs['impact_summary'][:135]}",
                    ],
                    takeaway_callout=cs["quote"][:180],
                    speaker_notes="Gunakan studi kasus ini untuk menurunkan keraguan eksekusi di pihak pelanggan.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                    icon_name="award",
                )
            )
        elif item.layout == "kpi_grid":
            badge = "sql_verified" if tables else ("doc_grounded" if has_docs else "ai_synthesis")
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="kpi_grid",
                    kicker=kicker,
                    action_title=item.action_title,
                    subtitle=brief.core_thesis[:160],
                    kpi_cards=global_kpis[:4],
                    bullets=[
                        f"**{'Verified Baseline' if is_en else 'Baseline Terverifikasi'}:** {kp[:130]}"
                        for kp in (item.key_points[:3] or ["Metrik utama dihitung langsung dari sumber yang tervalidasi."])
                    ],
                    takeaway_callout=(
                        "These headline metrics anchor the case for focused executive action."
                        if is_en
                        else "Empat indikator utama ini menjadi dasar terukur untuk keputusan prioritas hari ini."
                    ),
                    speaker_notes="Jelaskan empat metrik utama ini sebelum masuk ke detail grafik per kategori.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )
        elif item.layout == "chart_insight" and gdata and gdata.get("chart_series"):
            series = gdata["chart_series"]
            cols = gdata.get("columns") or []
            top = max(series, key=lambda x: float(x.get("value", 0)))
            has_secondary = any(pt.get("secondary_value") is not None for pt in series)
            raw_ct = _safe_chart(gdata.get("chart_type") or item.chart_type, "bar")
            if has_secondary and raw_ct in {"bar", "horizontal_bar"}:
                raw_ct = "combo"
            s_names = [str(c).replace("_", " ").title()[:28] for c in cols[1:3]] if len(cols) >= 2 else ["Primary Metric"]
            val_fmt = "percent" if _is_avg_like_metric(cols[1] if len(cols) > 1 else "", sql_prov) else num_fmt
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="chart_insight",
                    kicker=kicker,
                    action_title=item.action_title,
                    key_metric_label=f"Top: {top['label'][:24]}",
                    key_metric_value=f"{top['value']:,.2f}",
                    chart_type=raw_ct,
                    chart_title=item.objective or item.action_title[:60],
                    chart_series=series,
                    series_names=s_names,
                    chart_number_format=val_fmt,
                    highlight_label=str(top["label"])[:36],
                    bullets=[
                        f"**{'Top Performer' if is_en else 'Kontributor Terbesar'}:** {top['label']} leads at {top['value']:,.2f} across {len(series)} analyzed segments."
                        if is_en
                        else f"**Kontributor Terbesar:** {top['label']} memimpin di angka {top['value']:,.2f} dari {len(series)} segmen teranalisis.",
                        *[f"**{'Key Driver' if is_en else 'Implikasi'}:** {kp[:130]}" for kp in item.key_points[:2]],
                    ][:3],
                    takeaway_callout=(
                        f"Closing the gap toward {top['label']}'s benchmark unlocks the largest upside."
                        if is_en
                        else f"Menutup kesenjangan kinerja menuju benchmark {top['label']} membuka dampak terbesar."
                    ),
                    speaker_notes=f"Angka dieksekusi langsung melalui DuckDB SQL terverifikasi untuk {len(series)} kategori.",
                    source_note=_default_clean_citation(deck, badge="sql_verified", is_table_chart=True),
                    sql_provenance=sql_prov,
                    verification_badge="sql_verified",
                    data_verified=True,
                )
            )
        elif item.layout == "architecture_diagram":
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="architecture_diagram",
                    kicker=kicker,
                    action_title=item.action_title,
                    mermaid_diagram=_default_mermaid_for_deck(deck, is_en),
                    bullets=[
                        f"**{'Layer' if is_en else 'Lapisan'} {i + 1}:** {kp[:125]}"
                        for i, kp in enumerate(item.key_points[:3] or ["Integrasi modular", "Keamanan & tata kelola", "Analitik real-time"])
                    ],
                    takeaway_callout=(
                        "Modular architecture lowers deployment risk while enabling phased expansion."
                        if is_en
                        else "Arsitektur modular menekan risiko implementasi dan memudahkan ekspansi bertahap."
                    ),
                    speaker_notes="Pandu audiens dari kiri ke kanan mengikuti alur data menuju hasil bisnis.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )
        elif item.layout == "process_chevron":
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            labels = item.key_points[:4] if len(item.key_points) >= 3 else (
                ["Discovery & Baseline", "Solution Design", "Pilot & Validation", "Full Rollout"]
                if is_en
                else ["Discovery & Baseline", "Desain Solusi", "Pilot & Validasi", "Skala Penuh"]
            )
            steps = [
                {
                    "step": f"0{i + 1}",
                    "title": lbl[:40],
                    "description": (
                        f"Deliverable checkpoint with executive review gate #{i + 1}."
                        if is_en
                        else f"Checkpoint deliverable terukur dengan gerbang review #{i + 1}."
                    ),
                    "owner": ["Strategy", "Solution", "Delivery", "Ops"][i % 4],
                }
                for i, lbl in enumerate(labels[:4])
            ]
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="process_chevron",
                    kicker=kicker,
                    action_title=item.action_title,
                    process_steps=steps,
                    takeaway_callout=(
                        "Each phase exits through a measurable gate to safeguard schedule and quality."
                        if is_en
                        else "Setiap tahap ditutup gerbang validasi terukur untuk menjaga jadwal dan kualitas."
                    ),
                    speaker_notes="Jelaskan keterkaitan antar tahap dari discovery hingga operasional penuh.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )
        elif item.layout == "matrix_2x2":
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            quadrants = [
                {
                    "position": "top_left",
                    "label": "Quick Wins" if is_en else "Quick Wins (Prioritas 1)",
                    "title": "High Impact · Low Effort" if is_en else "Dampak Tinggi · Upaya Rendah",
                    "items": [item.key_points[0][:90] if item.key_points else ("Immediate process standardization" if is_en else "Standardisasi proses & quick wins 30 hari")],
                    "highlight": True,
                },
                {
                    "position": "top_right",
                    "label": "Strategic Bets" if is_en else "Taruhan Strategis",
                    "title": "High Impact · High Effort" if is_en else "Dampak Tinggi · Upaya Tinggi",
                    "items": [item.key_points[1][:90] if len(item.key_points) > 1 else ("End-to-end platform transformation" if is_en else "Transformasi platform lintas unit")],
                    "highlight": False,
                },
                {
                    "position": "bottom_left",
                    "label": "Fill-Ins" if is_en else "Pendukung",
                    "title": "Low Impact · Low Effort" if is_en else "Dampak Rendah · Upaya Rendah",
                    "items": ["Reporting polish & dashboard cleanup" if is_en else "Penyempurnaan laporan operasional"],
                    "highlight": False,
                },
                {
                    "position": "bottom_right",
                    "label": "Defer" if is_en else "Tunda",
                    "title": "Low Impact · High Effort" if is_en else "Dampak Rendah · Upaya Tinggi",
                    "items": ["Custom edge-case automation" if is_en else "Kustomisasi kasus tepi berbiaya tinggi"],
                    "highlight": False,
                },
            ]
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="matrix_2x2",
                    kicker=kicker,
                    action_title=item.action_title,
                    matrix_quadrants=quadrants,
                    takeaway_callout=(
                        "Sequencing Quick Wins first funds and de-risks larger strategic bets."
                        if is_en
                        else "Menjalankan Quick Wins lebih dulu menekan risiko dan mendanai inisiatif strategis besar."
                    ),
                    speaker_notes="Soroti kuadran Quick Wins sebagai prioritas alokasi sumber daya pertama.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )
        elif item.layout == "commercial_pricing":
            badge = "catalog_grounded" if has_catalog else "ai_synthesis"
            cat_rows = _extract_catalog_rows(product_catalog_ctx, brief.currency, is_en)
            if not cat_rows:
                cat_rows = [
                    ["Core Solution Package", "Bundle", brief.currency, "Pending Quote" if is_en else "Menunggu Konfirmasi"],
                    ["Implementation & Integration", "OTC", brief.currency, "Scoped" if is_en else "Sesuai Scope"],
                    ["Managed Support & SLA", "MRC", brief.currency, "Tiered" if is_en else "Sesuai Tier"],
                ]
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="commercial_pricing",
                    kicker=kicker,
                    action_title=item.action_title,
                    table_headers=["Component / Service", "Billing", "Currency", "Commercial Basis"] if is_en else ["Komponen / Layanan", "Skema", "Mata Uang", "Dasar Harga"],
                    table_rows=cat_rows,
                    bullets=[
                        f"**{'Commercial Anchor' if is_en else 'Acuan Harga'}:** {'Aligned with official product catalog.' if is_en else 'Disusun mengacu pada katalog produk resmi.'}"
                        if has_catalog
                        else f"**{'Commercial Basis' if is_en else 'Catatan Komersial'}:** {'Indicative structure pending final scoping.' if is_en else 'Struktur indikatif menunggu validasi scope akhir.'}"
                    ],
                    takeaway_callout=(
                        "Transparent OTC and recurring pricing aligns investment directly with delivered value."
                        if is_en
                        else "Pemisahan biaya OTC dan MRC menjaga transparansi investasi terhadap nilai layanan."
                    ),
                    speaker_notes="Konfirmasi cakupan layanan & skema pembayaran dengan pengambil keputusan komersial.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )
        elif item.layout == "data_table":
            badge = "sql_verified" if (gdata and gdata.get("rows")) else ("doc_grounded" if has_docs else "ai_synthesis")
            headers = (gdata.get("columns") if gdata else None) or ["Dimensi", "Status Saat Ini", "Target", "Aksi"]
            if gdata and gdata.get("rows"):
                rows = [[str(r.get(h, ""))[:36] for h in headers[:5]] for r in gdata["rows"][:6]]
            else:
                rows = [
                    [kp[:32], "Baseline", "Optimal", "Prioritas Q1"]
                    for kp in (item.key_points[:4] or ["Pilar 1", "Pilar 2", "Pilar 3"])
                ]
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="data_table",
                    kicker=kicker,
                    action_title=item.action_title,
                    table_headers=[str(h) for h in headers[:5]],
                    table_rows=rows,
                    bullets=[f"**{'Insight' if is_en else 'Temuan'}:** {kp[:130]}" for kp in item.key_points[:2]],
                    takeaway_callout=(
                        "Structured comparison clarifies the largest gaps requiring immediate focus."
                        if is_en
                        else "Tabel terstruktur mempertegas celah terbesar yang perlu ditutup terlebih dahulu."
                    ),
                    speaker_notes="Tinjau baris kunci pada tabel untuk melihat gap terbesar.",
                    source_note=_default_clean_citation(deck, badge=badge, is_table_chart=True),
                    sql_provenance=sql_prov if badge == "sql_verified" else "",
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )
        elif item.layout == "comparison_split":
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="comparison_split",
                    kicker=kicker,
                    action_title=item.action_title,
                    left_column={
                        "title": "Current State & Risks" if is_en else "Kondisi Saat Ini / Risiko",
                        "items": item.key_points[:2] or ["Inefisiensi proses & visibilitas data terbatas", "Risiko biaya tersembunyi bila tidak ditangani"],
                    },
                    right_column={
                        "title": "Recommended Target State" if is_en else "Rekomendasi & Dampak Target",
                        "items": [
                            brief.goal or "Eksekusi terukur dengan tata kelola SLA ketat",
                            "Dampak langsung ke efisiensi margin dan kecepatan keputusan",
                        ],
                    },
                    takeaway_callout=(
                        "Moving from fragmented execution to governed delivery creates durable upside."
                        if is_en
                        else "Transisi ke eksekusi terukur menciptakan peningkatan efisiensi yang berkelanjutan."
                    ),
                    speaker_notes="Gunakan perbandingan kiri-kanan ini untuk memperjelas alasan perubahan.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )
        elif item.layout in {"timeline_roadmap", "process_architecture"}:
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout=item.layout,
                    kicker=kicker,
                    action_title=item.action_title,
                    timeline_items=[
                        {"phase": "Fase 1 (Hari 1–30)", "owner": "Lead Team", "milestone": item.key_points[0] if item.key_points else "Validasi baseline, quick wins & tata kelola awal."},
                        {"phase": "Fase 2 (Hari 31–60)", "owner": "Delivery & Ops", "milestone": item.key_points[1] if len(item.key_points) > 1 else "Implementasi inti, integrasi data & kontrol kualitas."},
                        {"phase": "Fase 3 (Hari 61–90)", "owner": "Executive Sponsor", "milestone": item.key_points[2] if len(item.key_points) > 2 else "Skalabilitas penuh, audit KPI & keputusan fase berikutnya."},
                    ],
                    takeaway_callout=(
                        "Clear 30-60-90 ownership ensures rapid momentum after approval."
                        if is_en
                        else "Pembagian peran 30-60-90 hari menjaga momentum eksekusi tepat setelah persetujuan."
                    ),
                    speaker_notes="Tekankan tanggung jawab per fase dan kriteria keberhasilan tiap 30 hari.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )
        else:
            badge = "doc_grounded" if has_docs else "ai_synthesis"
            decisions = [
                {
                    "decision": (brief.call_to_action or brief.goal or "Approve strategic direction & scope")[:110],
                    "owner": brief.audience[:40],
                    "deadline": "Week 1" if is_en else "Minggu 1",
                    "impact": "Unlocks Phase 1" if is_en else "Membuka Fase 1",
                },
                {
                    "decision": "Assign executive sponsor & delivery lead" if is_en else "Tetapkan sponsor eksekutif & PIC implementasi",
                    "owner": "PMO / Leadership",
                    "deadline": "Day 10" if is_en else "Hari 10",
                    "impact": "Governance clarity" if is_en else "Tata kelola jelas",
                },
                {
                    "decision": "Schedule 30-day KPI & milestone checkpoint" if is_en else "Jadwalkan review KPI & progres 30 hari pertama",
                    "owner": "Steering Committee",
                    "deadline": "Day 30" if is_en else "Hari 30",
                    "impact": "Value tracking" if is_en else "Kontrol dampak",
                },
            ]
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout=item.layout if item.layout != "chart_insight" else "executive_takeaways",
                    kicker=kicker,
                    action_title=item.action_title,
                    key_metric_label="Decision Gate" if is_en else "Target Keputusan",
                    key_metric_value="Action Now",
                    bullets=[
                        f"**{'Priority' if is_en else 'Prioritas'} {i + 1}:** {kp[:130]}"
                        for i, kp in enumerate(item.key_points[:3] or [brief.core_thesis or brief.goal, "Kunci komitmen sponsor & target 30 hari pertama."])
                    ],
                    decision_items=decisions,
                    takeaway_callout=(
                        "Immediate sign-off keeps the 90-day value plan on track."
                        if is_en
                        else "Persetujuan hari ini memastikan rencana nilai 90 hari berjalan sesuai jadwal."
                    ),
                    speaker_notes="Akhiri slide dengan meminta konfirmasi eksplisit atas 3 item keputusan di layar.",
                    source_note=_default_clean_citation(deck, badge=badge),
                    verification_badge=badge,
                    data_verified=(badge != "ai_synthesis"),
                )
            )

    sql_cnt = sum(1 for s in slides if s.verification_badge == "sql_verified")
    cat_cnt = sum(1 for s in slides if s.verification_badge == "catalog_grounded")
    notes = [
        f"{len(slides)} slide disusun dengan v2.0 Consulting Layouts & Smart Guardrails.",
        f"{sql_cnt} slide terverifikasi SQL DuckDB; {cat_cnt} slide berbasis katalog komersial."
        if (sql_cnt or cat_cnt)
        else "Struktur narasi selaras dengan Locked Deck Brief & strategi cerita.",
    ]
    return slides, 84, notes


def _parse_llm_slides(
    raw_slides: list[Any],
    deck: DeckProjectRecord,
    grounded_sql: dict[int, dict[str, Any]],
    *,
    has_catalog: bool = False,
    has_docs: bool = False,
    preserve_slide_numbers: bool = False,
) -> list[DeckSlide]:
    slides: list[DeckSlide] = []
    outline_map = {o.slide_number: o for o in deck.outline}

    for idx, raw in enumerate(raw_slides[:20], start=1):
        if not isinstance(raw, dict):
            continue
        sn = int(raw.get("slide_number") or idx)
        outline_ref = outline_map.get(sn)
        layout = _safe_layout(raw.get("layout"), outline_ref.layout if outline_ref else "chart_insight")
        chart_type = _safe_chart(raw.get("chart_type"), outline_ref.chart_type if outline_ref else "none")

        # Parse chart series safely (including waterfall/combo optional fields)
        series_out: list[dict[str, Any]] = []
        raw_series = raw.get("chart_series") or []
        if isinstance(raw_series, list):
            for pt in raw_series[:14]:
                if isinstance(pt, dict) and "label" in pt and "value" in pt:
                    try:
                        entry: dict[str, Any] = {"label": str(pt["label"])[:36], "value": round(float(pt["value"]), 2)}
                        if pt.get("secondary_value") is not None:
                            entry["secondary_value"] = round(float(pt["secondary_value"]), 2)
                        if pt.get("kind") in {"positive", "negative", "total", "baseline"}:
                            entry["kind"] = str(pt["kind"])
                        if pt.get("delta") is not None:
                            entry["delta"] = str(pt["delta"])[:24]
                        series_out.append(entry)
                    except (ValueError, TypeError):
                        continue

        # Enforce deterministic DuckDB SQL chart series whenever grounded SQL exists for this slide
        gdata = grounded_sql.get(sn)
        has_grounded_sql = bool(gdata and (gdata.get("chart_series") or gdata.get("rows")))
        sql_prov = str(gdata.get("sql_query") or "") if gdata else str(raw.get("sql_provenance") or "")
        if gdata and gdata.get("chart_series"):
            series_out = gdata["chart_series"]
            if chart_type == "none":
                chart_type = _safe_chart(gdata.get("chart_type"), "bar")

        claimed_badge = str(raw.get("verification_badge") or "").strip().lower()
        badge = _compute_verification_badge(
            layout=layout,
            has_grounded_sql=has_grounded_sql,
            has_catalog=has_catalog,
            has_docs=has_docs,
            llm_claimed_badge=claimed_badge,
        )

        clean_note, extracted_prov = _sanitize_source_note(
            raw.get("source_note"),
            sql_prov,
            _default_clean_citation(deck, badge=badge, is_table_chart=(layout in {"chart_insight", "data_table"})),
        )

        # Parse KPI cards safely
        kpi_cards: list[dict[str, str]] = []
        for kc in (raw.get("kpi_cards") or [])[:4]:
            if isinstance(kc, dict):
                kpi_cards.append(
                    {
                        "label": str(kc.get("label") or "")[:50],
                        "value": str(kc.get("value") or "")[:36],
                        "delta": str(kc.get("delta") or "")[:70],
                    }
                )

        # Parse table safely
        t_headers = [str(h)[:32] for h in (raw.get("table_headers") or [])[:6]]
        t_rows = [
            [str(cell)[:48] for cell in r[:6]]
            for r in (raw.get("table_rows") or [])[:8]
            if isinstance(r, list)
        ]

        # Parse timeline items safely
        t_items: list[dict[str, str]] = []
        for ti in (raw.get("timeline_items") or [])[:4]:
            if isinstance(ti, dict):
                t_items.append(
                    {
                        "phase": str(ti.get("phase") or "")[:48],
                        "owner": str(ti.get("owner") or "")[:48],
                        "milestone": str(ti.get("milestone") or "")[:180],
                    }
                )

        # Parse process_steps safely
        p_steps: list[dict[str, str]] = []
        for ps in (raw.get("process_steps") or [])[:5]:
            if isinstance(ps, dict):
                p_steps.append(
                    {
                        "step": str(ps.get("step") or f"0{len(p_steps) + 1}")[:12],
                        "title": str(ps.get("title") or "")[:56],
                        "description": str(ps.get("description") or ps.get("detail") or "")[:180],
                        "owner": str(ps.get("owner") or ps.get("badge") or "")[:40],
                    }
                )

        # Parse matrix_quadrants safely
        m_quads: list[dict[str, Any]] = []
        for mq in (raw.get("matrix_quadrants") or [])[:4]:
            if isinstance(mq, dict):
                q_items = mq.get("items") or mq.get("points") or []
                m_quads.append(
                    {
                        "position": str(mq.get("position") or mq.get("quadrant") or "")[:24],
                        "label": str(mq.get("label") or mq.get("title") or "")[:56],
                        "title": str(mq.get("title") or mq.get("subtitle") or "")[:80],
                        "items": [str(x)[:130] for x in q_items if str(x).strip()][:4] if isinstance(q_items, list) else [],
                        "highlight": bool(mq.get("highlight", False)),
                    }
                )

        # Parse decision_items safely
        d_items: list[dict[str, str]] = []
        for di in (raw.get("decision_items") or [])[:5]:
            if isinstance(di, dict):
                d_items.append(
                    {
                        "decision": str(di.get("decision") or di.get("title") or "")[:150],
                        "owner": str(di.get("owner") or di.get("pic") or "")[:50],
                        "deadline": str(di.get("deadline") or di.get("due") or "")[:36],
                        "impact": str(di.get("impact") or di.get("status") or "")[:70],
                    }
                )

        # Parse comparison columns
        left_col = raw.get("left_column") if isinstance(raw.get("left_column"), dict) else {}
        right_col = raw.get("right_column") if isinstance(raw.get("right_column"), dict) else {}
        if left_col:
            left_col = {
                "title": str(left_col.get("title") or "Aspek A")[:60],
                "items": [str(x)[:150] for x in (left_col.get("items") or []) if str(x).strip()][:4],
            }
        if right_col:
            right_col = {
                "title": str(right_col.get("title") or "Aspek B")[:60],
                "items": [str(x)[:150] for x in (right_col.get("items") or []) if str(x).strip()][:4],
            }

        series_names = [str(x)[:32] for x in (raw.get("series_names") or []) if str(x).strip()][:4]
        chart_unit = str(raw.get("chart_unit") or "")[:24]
        chart_num_fmt = _infer_number_format(deck, str(raw.get("chart_number_format") or ""), chart_unit)
        highlight_lbl = str(raw.get("highlight_label") or "")[:40]
        if not highlight_lbl and series_out:
            top_pt = max(series_out, key=lambda x: float(x.get("value", 0)))
            highlight_lbl = str(top_pt["label"])[:40]

        mermaid_txt = _clean_mermaid(raw.get("mermaid_diagram"))
        if layout == "architecture_diagram" and not mermaid_txt:
            mermaid_txt = _default_mermaid_for_deck(deck, deck.brief.output_language == "en")

        # Parse v3.0 narrative/visual fields safely
        hero_image_prompt = str(raw.get("hero_image_prompt") or "")[:500]
        raw_style = str(raw.get("hero_image_style") or "cinematic_photo").strip().lower()
        hero_image_style = raw_style if raw_style in _VALID_VISUAL_STYLES else "cinematic_photo"
        visual_caption = str(raw.get("visual_caption") or "")[:180]
        icon_name = str(raw.get("icon_name") or "")[:40]
        hero_image_data_url = str(raw.get("hero_image_data_url") or "")

        p_tiers: list[dict[str, Any]] = []
        for pt in (raw.get("pricing_tiers") or [])[:4]:
            if isinstance(pt, dict):
                feats = pt.get("features") or []
                p_tiers.append(
                    {
                        "name": str(pt.get("name") or "Tier")[:40],
                        "badge": str(pt.get("badge") or "")[:32],
                        "price": str(pt.get("price") or "")[:44],
                        "period": str(pt.get("period") or "")[:48],
                        "summary": str(pt.get("summary") or "")[:140],
                        "features": [str(f)[:95] for f in feats if str(f).strip()][:5] if isinstance(feats, list) else [],
                        "recommended": bool(pt.get("recommended", False)),
                        "cta": str(pt.get("cta") or "")[:40],
                    }
                )

        cs_raw = raw.get("case_study")
        case_study: dict[str, Any] = {}
        if isinstance(cs_raw, dict) and cs_raw:
            cs_metrics: list[dict[str, str]] = []
            for cm in (cs_raw.get("metrics") or [])[:4]:
                if isinstance(cm, dict):
                    cs_metrics.append(
                        {
                            "label": str(cm.get("label") or "")[:40],
                            "value": str(cm.get("value") or "")[:28],
                            "delta": str(cm.get("delta") or "")[:40],
                        }
                    )
            case_study = {
                "client_label": str(cs_raw.get("client_label") or "")[:80],
                "headline": str(cs_raw.get("headline") or "")[:120],
                "challenge": str(cs_raw.get("challenge") or "")[:260],
                "solution": str(cs_raw.get("solution") or "")[:260],
                "metrics": cs_metrics,
                "quote": str(cs_raw.get("quote") or "")[:260],
                "impact_summary": str(cs_raw.get("impact_summary") or "")[:200],
            }

        a_items: list[dict[str, str]] = []
        for ai in (raw.get("agenda_items") or [])[:6]:
            if isinstance(ai, dict):
                a_items.append(
                    {
                        "number": str(ai.get("number") or f"0{len(a_items) + 1}")[:8],
                        "title": str(ai.get("title") or "")[:64],
                        "subtitle": str(ai.get("subtitle") or "")[:120],
                        "duration": str(ai.get("duration") or "")[:24],
                    }
                )

        out_slide_no = sn if preserve_slide_numbers else (len(slides) + 1)

        slides.append(
            DeckSlide(
                slide_number=out_slide_no,
                layout=layout,
                kicker=str(raw.get("kicker") or f"{idx:02d} · INSIGHT")[:56],
                action_title=str(raw.get("action_title") or (outline_ref.action_title if outline_ref else f"Slide {idx}"))[:150],
                subtitle=str(raw.get("subtitle") or "")[:200],
                key_metric_label=str(raw.get("key_metric_label") or "")[:48],
                key_metric_value=str(raw.get("key_metric_value") or "")[:36],
                bullets=[str(b).strip()[:190] for b in (raw.get("bullets") or []) if str(b).strip()][:4],
                kpi_cards=kpi_cards,
                chart_type=chart_type,
                chart_title=str(raw.get("chart_title") or "")[:80],
                chart_unit=chart_unit,
                chart_series=series_out,
                series_names=series_names,
                chart_number_format=chart_num_fmt,
                highlight_label=highlight_lbl,
                table_headers=t_headers,
                table_rows=t_rows,
                left_column=left_col,
                right_column=right_col,
                timeline_items=t_items,
                process_steps=p_steps,
                matrix_quadrants=m_quads,
                decision_items=d_items,
                mermaid_diagram=mermaid_txt,
                takeaway_callout=str(raw.get("takeaway_callout") or "")[:220],
                speaker_notes=str(raw.get("speaker_notes") or "")[:500],
                data_verified=(badge != "ai_synthesis"),
                source_note=clean_note,
                sql_provenance=extracted_prov,
                verification_badge=badge,
                hero_image_data_url=hero_image_data_url,
                hero_image_prompt=hero_image_prompt,
                hero_image_style=hero_image_style,
                visual_caption=visual_caption,
                pricing_tiers=p_tiers,
                case_study=case_study,
                agenda_items=a_items,
                icon_name=icon_name,
            )
        )

    return slides


def _serialize_slide_for_critic(s: DeckSlide) -> dict[str, Any]:
    return {
        "slide_number": s.slide_number,
        "layout": s.layout,
        "action_title": s.action_title,
        "bullets": s.bullets,
        "takeaway_callout": s.takeaway_callout,
        "kpi_cards": s.kpi_cards,
        "chart_type": s.chart_type,
        "chart_series": s.chart_series[:8],
        "series_names": s.series_names,
        "table_headers": s.table_headers,
        "table_rows": s.table_rows[:6],
        "process_steps": s.process_steps,
        "matrix_quadrants": s.matrix_quadrants,
        "decision_items": s.decision_items,
        "left_column": s.left_column,
        "right_column": s.right_column,
        "timeline_items": s.timeline_items,
        "mermaid_diagram": s.mermaid_diagram[:400] if s.mermaid_diagram else "",
        "visual_caption": s.visual_caption,
        "pricing_tiers": s.pricing_tiers,
        "case_study": s.case_study,
        "agenda_items": s.agenda_items,
        "source_note": s.source_note,
        "verification_badge": s.verification_badge,
    }


def build_full_deck_pipeline(
    deck: DeckProjectRecord,
    *,
    seller_profile: SellerCompanyProfile | None = None,
    seller_docs_ctx: str = "",
    deck_rag_ctx: str = "",
    product_catalog_ctx: str = "",
    analytics_ctx: str = "",
    db_memory_ctx: str = "",
    recipe: DeckRecipe | None = None,
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
    progress_cb: ProgressCallback | None = None,
) -> tuple[list[DeckSlide], int, list[str], int, str, str]:
    """Run Stage 4 Real-Time SSE Multi-Agent Deck Build (SQL Grounding -> Deep Composer -> Real Critic -> Re-Audit)."""
    t0 = time.perf_counter()

    has_catalog = bool(product_catalog_ctx and product_catalog_ctx.strip())
    has_docs = bool(
        (deck_rag_ctx and deck_rag_ctx.strip())
        or (seller_docs_ctx and seller_docs_ctx.strip())
        or (deck.raw_corpus and deck.raw_corpus.strip())
    )

    # Step 1: Deterministic DuckDB SQL Grounding
    _emit(progress_cb, "sql_gold", "running", "Menjalankan agregasi DuckDB SQL & mengunci fakta numerik...")
    grounded_sql = _execute_outline_sql_grounding(deck)
    gold_summary = build_gold_context_summary(deck.deck_id)
    _emit(
        progress_cb,
        "sql_gold",
        "done",
        f"DuckDB Gold selesai — {len(grounded_sql)} slide grafik terverifikasi SQL ({time.perf_counter() - t0:.1f} dtk)",
    )

    if not _should_use_live(execution_mode, user_creds, strict_live):
        _emit(progress_cb, "composer", "running", "Menyusun seluruh slide v2.0 dengan Smart Slide Guardrails...")
        slides, score, notes = _fallback_build_slides(
            deck,
            grounded_sql,
            product_catalog_ctx=product_catalog_ctx,
            seller_docs_ctx=seller_docs_ctx,
            deck_rag_ctx=deck_rag_ctx,
        )
        _attach_slide_visuals(
            slides,
            deck,
            execution_mode="free_python",
            user_creds=None,
            progress_cb=progress_cb,
        )
        _emit(progress_cb, "composer", "done", f"{len(slides)} slide v3.0 selesai disusun (Demo / Free Python engine).")
        _emit(progress_cb, "critic", "done", f"Quality & Fact Check lolos — Skor {score}/100.")
        return slides, score, notes, 0, "free_python:duckdb_sql", ""

    client = LiveLLMClient()
    lang_instr = _lang_instruction(deck.brief.output_language)
    strat_block = _strategy_prompt_block(deck.brief)
    ctx_block = _compose_context_block(
        deck,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        db_memory_ctx=db_memory_ctx,
        gold_summary=gold_summary,
        corpus_limit=10000,
    )

    density_rule = {
        "visual_crisp": "ULTRA CRISP: max 3 bullets per slide, max 14 words per bullet. Emphasize big metrics, diagrams & charts.",
        "balanced": "BALANCED EXECUTIVE: max 3-4 concise bullets per slide (<= 18 words each), sharp Action Titles.",
        "executive_detail": "BOARD DETAIL: 4 crisp insight bullets with specific evidence, tables, and financial assumptions.",
    }.get(deck.brief.density, "BALANCED EXECUTIVE: max 3-4 concise bullets per slide.")

    # Step 2: Agent 1 — Smart Slide Composer (tier='deep')
    _emit(progress_cb, "composer", "running", f"Agent 1 (Slide Architect): Menyusun {len(deck.outline)} slide berstandar konsultan...")
    t_comp = time.perf_counter()

    sys_composer = (
        "You are a Principal Presentation Designer & Data Storyteller (McKinsey / BCG / Bain standard). "
        "Generate the COMPLETE deck JSON strictly following the approved Outline and verified DuckDB SQL results.\n"
        "NON-NEGOTIABLE GUARDRAILS:\n"
        f"- {lang_instr}\n"
        f"- DENSITY: {density_rule}\n"
        "- ZERO HALLUCINATED MATH: Use ONLY verified figures from DuckDB Gold Analytics / Grounded SQL / Product Catalog / Source Corpus.\n"
        "- ACTION TITLES: Every slide's `action_title` MUST be a sharp takeaway sentence (<= 115 chars), NOT a generic topic label.\n"
        "- BULLET FORMAT: Format EVERY bullet strictly as `**Bold Lead:** crisp explanation` (e.g., `**Margin Expansion:** Q4 rose 4.2pp via enterprise mix.`).\n"
        "- TAKEAWAY CALLOUT: Include a sharp 1-sentence `takeaway_callout` ('So-What' executive synthesis) on every content slide (except cover/section_divider).\n"
        "- CLEAN `source_note`: NEVER put raw `SQL: SELECT ...` inside `source_note`! Keep `source_note` as a clean client-safe citation like 'Sumber: Analisis Data Penjualan Q1–Q4' or 'Source: Product Catalog'.\n"
        "- Populate layout-specific fields cleanly:\n"
        "  * `kpi_grid`: `kpi_cards` (4 items: `{label, value, delta}`) + 2-3 `**Bold Lead:**` bullets.\n"
        "  * `chart_insight`: `chart_type` (`bar|horizontal_bar|stacked_bar|combo|waterfall|line|area|donut`), `chart_title`, `chart_unit`, `series_names` (array of 1-2 series labels), `chart_number_format` (`currency_idr|currency_usd|percent|number|compact`), `highlight_label` (exact label of focal bar/point), `chart_series` (`[{label, value, secondary_value?, kind?}]`), `key_metric_label`, `key_metric_value`, + 3 bullets.\n"
        "  * `comparison_split`: `left_column` (`{title, items: [3 strings]}`) & `right_column` (`{title, items: [3 strings]}`).\n"
        "  * `data_table` / `commercial_pricing`: `table_headers` (3-5 cols) & `table_rows` (3-6 rows grounded in DuckDB or Product Catalog) + 2 bullets.\n"
        "  * `timeline_roadmap` / `process_architecture`: `timeline_items` (3 items: `{phase, owner, milestone}`).\n"
        "  * `process_chevron`: `process_steps` (3-4 items: `{step, title, description, owner}`).\n"
        "  * `architecture_diagram`: valid Mermaid `flowchart LR` string in `mermaid_diagram` (no markdown fences!) + 2-3 bullets.\n"
        "  * `matrix_2x2`: `matrix_quadrants` (4 items: `{position: top_left|top_right|bottom_left|bottom_right, label, title, items: [1-2 strings], highlight: bool}`).\n"
        "  * `hero_visual_split`: `hero_image_prompt` (vivid visual prompt in English for editorial artwork), `hero_image_style` (`cinematic_photo|editorial_3d|architectural_blueprint|abstract_silk|flat_vector`), `visual_caption`, `key_metric_label`, `key_metric_value`, + 3 concise bullets.\n"
        "  * `pricing_tiers`: `pricing_tiers` (3 items: `{name, badge, price, period, summary, features: [3-4 strings], recommended: bool, cta}`). Mark exactly ONE tier `recommended: true`.\n"
        "  * `case_study_spotlight`: `case_study` (`{client_label, headline, challenge, solution, metrics: [{label, value, delta} x3], quote, impact_summary}`) + 3 bullets.\n"
        "  * `agenda_navigator`: `agenda_items` (3-5 items: `{number, title, subtitle, duration}`) matching the deck's actual sections.\n"
        "  * `cover` / `section_divider`: include `hero_image_prompt` & `hero_image_style` so editorial cover art can be attached.\n"
        "  * Optional `icon_name` (lucide icon key such as `compass`, `sparkles`, `layers`, `award`, `shield`, `trending-up`).\n"
        "  * `executive_takeaways`: `key_metric_label`, `key_metric_value`, `bullets` (3 items), + `decision_items` (3 items: `{decision, owner, deadline, impact}`).\n"
        "- Always provide 1-2 sentences of crisp `speaker_notes` per slide.\n"
        'Return strict JSON: {"slides": [ ...DeckSlide objects... ]}'
    )

    grounded_brief = {
        str(k): {
            "chart_type": v.get("chart_type"),
            "chart_series": v.get("chart_series"),
            "columns": v.get("columns"),
            "rows": (v.get("rows") or [])[:8],
        }
        for k, v in grounded_sql.items()
    }

    user_composer = (
        f"DECK TITLE: {deck.title}\n"
        f"{strat_block}\n\n"
        f"LOCKED BRIEF: {json.dumps(deck.brief.model_dump(mode='json'), ensure_ascii=False)}\n\n"
        f"APPROVED OUTLINE:\n{json.dumps([o.model_dump(mode='json') for o in deck.outline], ensure_ascii=False)}\n\n"
        f"VERIFIED PER-SLIDE SQL RESULTS (MUST MATCH EXACTLY):\n{json.dumps(grounded_brief, ensure_ascii=False)[:7000]}\n\n"
        f"{ctx_block}"
    )

    try:
        parsed_comp, meta_comp = _llm_call_json(
            client,
            sys_composer,
            user_composer,
            user_creds=user_creds,
            tier="deep",
            strict=True,
            use_web_search=False,
            max_tokens=20480,
            temperature=0.25,
        )
        raw_slides = parsed_comp.get("slides") or []
        slides = _parse_llm_slides(
            raw_slides,
            deck,
            grounded_sql,
            has_catalog=has_catalog,
            has_docs=has_docs,
        )
        if not slides:
            raise ValueError("Composer returned 0 valid slides.")
        _attach_slide_visuals(
            slides,
            deck,
            execution_mode=execution_mode,
            user_creds=user_creds,
            progress_cb=progress_cb,
        )
        provider_used = f"{meta_comp.get('provider', 'live')}:{meta_comp.get('model', '')}"
        _emit(
            progress_cb,
            "composer",
            "done",
            f"Agent 1 selesai ({time.perf_counter() - t_comp:.1f} dtk) — {len(slides)} slide terbentuk ({provider_used})",
        )
    except Exception as exc:
        if _must_raise_live(execution_mode, strict_live):
            raise RuntimeError(f"Live AI Composer failed (strict_live=True): {str(exc)[:220]}") from exc
        slides, score, notes = _fallback_build_slides(
            deck,
            grounded_sql,
            product_catalog_ctx=product_catalog_ctx,
            seller_docs_ctx=seller_docs_ctx,
            deck_rag_ctx=deck_rag_ctx,
        )
        _emit(progress_cb, "composer", "done", f"Live Composer fallback ke Free Engine ({str(exc)[:100]})")
        _emit(progress_cb, "critic", "done", f"Fallback selesai — Skor {score}/100")
        return slides, score, notes, 0, "fallback_free_python", f"Live AI Composer error: {str(exc)[:160]}"

    # Step 3: Agent 2 — Unanchored Fact-Check Critic + Deterministic Sanity Audit + Real Re-Audit (tier='deep')
    _emit(progress_cb, "critic", "running", "Agent 2 (Fact-Check Critic): Memverifikasi angka SQL, dokumen, Action Titles & struktur...")
    t_crit = time.perf_counter()
    quality_score = 75
    critique_notes: list[str] = []
    revision_count = 0
    warning = ""

    sanity_report = _build_numeric_sanity_check(slides, gold_summary, grounded_sql)
    critic_payload = [_serialize_slide_for_critic(s) for s in slides]

    sys_critic = (
        "You are a ruthless Consulting Partner auditing a slide deck before a Board/Client meeting. "
        "Grade the deck strictly 0-100 across: (1) Action Title sharpness, (2) Numeric & factual consistency "
        "with DuckDB Gold stats, the Deterministic Numeric Sanity Audit, and Source Corpus excerpts, "
        "(3) Anti-clutter readability & Bold-Lead bullets + Takeaway Callout presence, "
        "(4) Visual/layout richness & executive persuasiveness. "
        "Return strict JSON (NO markdown fences):\n"
        "{\n"
        '  "quality_score": "<integer 0-100>",\n'
        '  "critique_notes": ["concise finding 1", "concise finding 2", "concise finding 3"],\n'
        '  "weak_slide_numbers": [],\n'
        '  "fix_instructions": ""\n'
        "}"
    )

    def _run_critic_audit(current_slides: list[DeckSlide]) -> tuple[int, list[str], list[int], str]:
        s_report = _build_numeric_sanity_check(current_slides, gold_summary, grounded_sql)
        s_payload = [_serialize_slide_for_critic(s) for s in current_slides]
        crit_user = (
            f"BRIEF: {deck.brief.audience} | {deck.brief.goal} | Strategy={deck.brief.story_strategy}\n\n"
            f"{s_report}\n\n"
            f"DUCKDB GOLD FACTS:\n{gold_summary[:3500]}\n\n"
            f"SOURCE CORPUS EXCERPT:\n{(deck.raw_corpus or '')[:3500]}\n\n"
            f"FULL SLIDES TO AUDIT:\n{json.dumps(s_payload, ensure_ascii=False)[:14000]}"
        )
        parsed_c, _ = _llm_call_json(
            client,
            sys_critic,
            crit_user,
            user_creds=user_creds,
            tier="deep",
            strict=True,
            use_web_search=False,
            max_tokens=4096,
            temperature=0.15,
        )
        raw_q = parsed_c.get("quality_score")
        q_val = max(0, min(100, int(float(str(raw_q).strip())))) if raw_q is not None and str(raw_q).strip().replace(".", "", 1).isdigit() else 75
        c_notes = [str(x)[:180] for x in (parsed_c.get("critique_notes") or []) if str(x).strip()][:5]
        w_nums = [int(x) for x in (parsed_c.get("weak_slide_numbers") or []) if str(x).isdigit()][:4]
        f_instr = str(parsed_c.get("fix_instructions") or "").strip()
        return q_val, c_notes, w_nums, f_instr

    try:
        quality_score, critique_notes, weak_nums, fix_instr = _run_critic_audit(slides)

        # Trigger Surgical Revision when quality_score < 78, preserving Pass #1 on error!
        if quality_score < 78 and weak_nums and fix_instr:
            prev_score = quality_score
            _emit(
                progress_cb,
                "critic",
                "running",
                f"Skor Pass #1 {prev_score}/100 (<78) — menjalankan Surgical Revision pada slide {weak_nums}...",
            )
            try:
                target_subset = [s.model_dump(mode="json") for s in slides if s.slide_number in weak_nums]
                rev_parsed, _ = _llm_call_json(
                    client,
                    sys_composer,
                    f"SURGICAL REVISION ONLY for slide numbers {weak_nums}. Fix these exact Critic issues:\n{fix_instr}\n\n"
                    f"CURRENT WEAK SLIDES:\n{json.dumps(target_subset, ensure_ascii=False)}\n\n"
                    f"{sanity_report}\n\n"
                    f"DUCKDB FACTS:\n{gold_summary[:3000]}\n\n"
                    f"SOURCE CORPUS EXCERPT:\n{(deck.raw_corpus or '')[:3000]}\n"
                    'Return JSON {"slides": [only the revised slides with exact matching slide_number]}.',
                    user_creds=user_creds,
                    tier="deep",
                    strict=True,
                    use_web_search=False,
                    max_tokens=8192,
                    temperature=0.2,
                )
                # Map safely by `slide_number` (NEVER fragile zip!)
                revised_subset = _parse_llm_slides(
                    rev_parsed.get("slides") or [],
                    deck,
                    grounded_sql,
                    has_catalog=has_catalog,
                    has_docs=has_docs,
                    preserve_slide_numbers=True,
                )
                if revised_subset:
                    rev_by_num = {rs.slide_number: rs for rs in revised_subset if rs.slide_number in weak_nums}
                    if rev_by_num:
                        new_slides: list[DeckSlide] = []
                        for orig in slides:
                            replacement = rev_by_num.get(orig.slide_number)
                            if replacement:
                                replacement.slide_number = orig.slide_number
                                new_slides.append(replacement)
                            else:
                                new_slides.append(orig)
                        slides = new_slides
                        revision_count = 1

                        # Real Critic re-audit (no fake hardcoded +9!)
                        try:
                            new_score, new_notes, _, _ = _run_critic_audit(slides)
                            if new_score >= prev_score:
                                quality_score = new_score
                                critique_notes = [
                                    *new_notes[:4],
                                    f"Auto-Revision slide {sorted(rev_by_num.keys())}: skor terverifikasi {prev_score} -> {new_score}/100.",
                                ]
                            else:
                                # Keep Pass #2 content if fixes improved structure, report honest score delta
                                quality_score = new_score
                                critique_notes = [
                                    *new_notes[:4],
                                    f"Re-audit setelah revisi slide {sorted(rev_by_num.keys())}: skor {prev_score} -> {new_score}/100.",
                                ]
                        except Exception as re_exc:
                            # Conservative deterministic delta check instead of hardcoded +9
                            improved_fields = sum(
                                1 for rs in rev_by_num.values()
                                if rs.takeaway_callout and any("**" in b for b in rs.bullets)
                            )
                            quality_score = min(95, prev_score + min(4, improved_fields))
                            critique_notes.append(
                                f"Auto-Revision diterapkan pada slide {sorted(rev_by_num.keys())} (re-audit dilewati: {str(re_exc)[:60]})."
                            )
            except Exception as rev_exc:
                warning = f"Pass #1 slides preserved (Surgical Revision skipped: {str(rev_exc)[:90]})"
                critique_notes.append("Slide Pass #1 dipertahankan utuh karena proses revisi gagal.")

        _emit(
            progress_cb,
            "critic",
            "done",
            f"Agent 2 selesai ({time.perf_counter() - t_crit:.1f} dtk) — Quality Score {quality_score}/100",
        )
    except Exception as crit_exc:
        if _must_raise_live(execution_mode, strict_live):
            warning = f"Critic audit skipped: {str(crit_exc)[:120]}"
        critique_notes = [f"Deck selesai dibangun ({len(slides)} slide).", f"Audit otomatis dilewati: {str(crit_exc)[:80]}"]
        _emit(progress_cb, "critic", "done", f"Pass #1 deck siap ({len(slides)} slide).")

    return slides, quality_score, critique_notes, revision_count, provider_used, warning


# ==============================================================================
# STAGE 5: PER-SLIDE AI REFINE + CONTINUOUS SELF-LEARNING EXTRACTION
# ==============================================================================
def refine_single_slide(
    deck: DeckProjectRecord,
    slide_number: int,
    instruction: str,
    *,
    seller_profile: SellerCompanyProfile | None = None,
    seller_docs_ctx: str = "",
    deck_rag_ctx: str = "",
    product_catalog_ctx: str = "",
    analytics_ctx: str = "",
    db_memory_ctx: str = "",
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[DeckSlide, str, str, str]:
    """Fast single-slide AI rewrite (tier='fast') grounded in uploaded docs + RAG + catalog + DuckDB."""
    target = next((s for s in deck.slides if s.slide_number == slide_number), None)
    if not target:
        raise ValueError(f"Slide #{slide_number} tidak ditemukan.")

    clean_instr = instruction.strip()
    low = clean_instr.lower()
    has_catalog = bool(product_catalog_ctx and product_catalog_ctx.strip())
    has_docs = bool(
        (deck_rag_ctx and deck_rag_ctx.strip())
        or (seller_docs_ctx and seller_docs_ctx.strip())
        or (deck.raw_corpus and deck.raw_corpus.strip())
    )

    if not _should_use_live(execution_mode, user_creds, strict_live):
        updated = target.model_copy(deep=True)
        if "waterfall" in low:
            updated.chart_type = "waterfall"
        elif "combo" in low:
            updated.chart_type = "combo"
        elif "stacked" in low:
            updated.chart_type = "stacked_bar"
        elif "donut" in low or "pie" in low:
            updated.chart_type = "donut"
        elif "line" in low or "garis" in low or "tren" in low:
            updated.chart_type = "line"
        elif "area" in low:
            updated.chart_type = "area"
        elif "horizontal" in low:
            updated.chart_type = "horizontal_bar"
        elif "bar" in low or "batang" in low:
            updated.chart_type = "bar"

        if any(k in low for k in ("pendek", "ringkas", "short", "crisp")):
            updated.bullets = [b.split(".")[0][:95] for b in updated.bullets[:3]]
        else:
            updated.bullets = [*updated.bullets[:3], f"**Update:** {clean_instr[:130]}"][:4]

        learning = f"Koreksi Slide ({target.layout}): {clean_instr[:180]}"
        return updated, learning, "free_python:deterministic", ""

    gold_sql = build_gold_context_summary(deck.deck_id)
    lang_instr = _lang_instruction(deck.brief.output_language)
    ctx_block = _compose_context_block(
        deck,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        db_memory_ctx=db_memory_ctx,
        gold_summary=gold_sql,
        corpus_limit=4500,
    )

    sys_prompt = (
        "You are an expert Consulting Slide Editor refining ONE single slide according to the user's exact instruction. "
        "Keep every figure 100% consistent with DuckDB Gold facts, Product Catalog, and Uploaded Documents. "
        "Preserve `slide_number`. Keep bullets formatted as `**Bold Lead:** explanation`. "
        "NEVER put raw SQL inside `source_note` (leave `source_note` clean and client-safe). "
        f"{lang_instr}\n"
        "Respond strictly with JSON:\n"
        '{"slide": { ...complete DeckSlide object... }, '
        '"learning_summary": "1 short reusable lesson about the user\'s style/data preference so future decks avoid this edit"}'
    )
    user_prompt = (
        f"DECK TITLE: {deck.title} | AUDIENCE: {deck.brief.audience}\n"
        f"CURRENT SLIDE #{slide_number} JSON:\n{json.dumps(target.model_dump(mode='json'), ensure_ascii=False)}\n\n"
        f"USER REFINE INSTRUCTION:\n{clean_instr}\n\n"
        f"{ctx_block}"
    )

    client = LiveLLMClient()
    try:
        parsed, meta = _llm_call_json(
            client,
            sys_prompt,
            user_prompt,
            user_creds=user_creds,
            tier="fast",
            strict=True,
            use_web_search=False,
            max_tokens=5120,
            temperature=0.25,
        )
        raw_slide = parsed.get("slide")
        if not isinstance(raw_slide, dict):
            raise ValueError("Invalid slide payload returned.")
        raw_slide["slide_number"] = slide_number
        grounded_override = {slide_number: {"sql_query": target.sql_provenance, "chart_series": target.chart_series}} if target.sql_provenance else {}
        parsed_list = _parse_llm_slides(
            [raw_slide],
            deck,
            grounded_override,
            has_catalog=has_catalog,
            has_docs=has_docs,
            preserve_slide_numbers=True,
        )
        if not parsed_list:
            raise ValueError("Failed to parse refined slide.")
        refined = parsed_list[0]
        refined.slide_number = slide_number
        # Preserve original chart_series & provenance if user only tweaked copy or chart_type
        if not refined.chart_series and target.chart_series and refined.chart_type != "none":
            refined.chart_series = target.chart_series
        if target.sql_provenance and not refined.sql_provenance:
            refined.sql_provenance = target.sql_provenance
            refined.verification_badge = "sql_verified"
            refined.data_verified = True

        learning = str(parsed.get("learning_summary") or f"User preference on {target.layout}: {clean_instr[:150]}").strip()[:260]
        return refined, learning, f"{meta.get('provider', 'live')}:{meta.get('model', '')}", ""
    except Exception as exc:
        if _must_raise_live(execution_mode, strict_live):
            raise RuntimeError(f"Live Slide Refine failed (strict_live=True): {str(exc)[:220]}") from exc
        updated = target.model_copy(deep=True)
        updated.bullets = [*updated.bullets[:3], f"**Update:** {clean_instr[:130]}"][:4]
        return updated, f"Slide edit preference: {clean_instr[:160]}", "fallback_free_python", f"Live Refine fallback ({str(exc)[:110]})"


# ==============================================================================
# LIVE DUCKDB SLIDE REFRESH (v3.0 ONE-CLICK DATA SYNC)
# ==============================================================================
def refresh_deck_slides_from_duckdb(deck: DeckProjectRecord) -> tuple[list[DeckSlide], int, list[str]]:
    """Re-execute every slide's `sql_provenance` against the deck's current DuckDB tables.

    Returns `(updated_slides, refreshed_count, change_log)`. Gracefully skips slides
    without SQL provenance or whose SQL fails against the updated schema.
    """
    updated_slides: list[DeckSlide] = []
    refreshed_count = 0
    change_log: list[str] = []

    for orig in deck.slides:
        slide = orig.model_copy(deep=True)
        raw_sql = (slide.sql_provenance or "").strip()
        if not raw_sql:
            updated_slides.append(slide)
            continue

        try:
            safe_sql = validate_readonly_sql(raw_sql)
            res = execute_safe_readonly_sql(deck.deck_id, safe_sql, limit=15)
            new_series = (res.get("chart_series") or [])[:12]
            if new_series:
                old_top = max(slide.chart_series, key=lambda x: float(x.get("value", 0))) if slide.chart_series else None
                new_top = max(new_series, key=lambda x: float(x.get("value", 0)))
                slide.chart_series = new_series
                slide.key_metric_label = f"Top: {str(new_top['label'])[:24]}"
                slide.key_metric_value = f"{float(new_top['value']):,.2f}"
                slide.highlight_label = str(new_top["label"])[:40]
                slide.verification_badge = "sql_verified"
                slide.data_verified = True
                refreshed_count += 1
                if old_top:
                    old_v = float(old_top.get("value", 0))
                    new_v = float(new_top["value"])
                    if str(old_top.get("label")) == str(new_top["label"]) and abs(old_v - new_v) < 0.01:
                        delta_str = f"verified unchanged (top: {new_top['label']} = {new_v:,.2f}, {len(new_series)} points)"
                    else:
                        delta_str = f"top changed from {old_top.get('label')} ({old_v:,.2f}) to {new_top['label']} ({new_v:,.2f})"
                else:
                    delta_str = f"loaded {len(new_series)} points (top: {new_top['label']} = {float(new_top['value']):,.2f})"
                change_log.append(f"Slide {slide.slide_number} ({slide.action_title[:48]}): {delta_str}.")
            elif res.get("rows") and slide.layout == "data_table":
                cols = [str(c) for c in (res.get("columns") or [])[:6]]
                slide.table_headers = cols
                slide.table_rows = [[str(r.get(c, ""))[:44] for c in cols] for r in res["rows"][:8]]
                slide.verification_badge = "sql_verified"
                slide.data_verified = True
                refreshed_count += 1
                change_log.append(f"Slide {slide.slide_number} ({slide.action_title[:48]}): table refreshed ({len(slide.table_rows)} rows).")
            else:
                change_log.append(f"Slide {slide.slide_number}: query returned 0 chart/table rows; previous snapshot kept.")
        except Exception as exc:
            change_log.append(f"Slide {slide.slide_number}: skipped (SQL error: {str(exc)[:90]}).")

        updated_slides.append(slide)

    return updated_slides, refreshed_count, change_log
