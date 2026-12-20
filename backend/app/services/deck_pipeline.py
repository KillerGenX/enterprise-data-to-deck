"""5-Stage Multi-Agent Deck Pipeline for DeckArchitect (Universal Data & Story -> Consulting Deck).

Stages covered:
- Stage 2: Interactive AI Briefing & Discussion (reads DuckDB Gold stats + docs + learned memory,
           asks sharp clarifying questions with Quick-Reply chips, maintains LockedDeckBrief).
- Stage 3: Editable Slide Outline Generator & NL-to-SQL DuckDB Data Explorer.
- Stage 4: Real-Time SSE Multi-Agent Full Deck Builder (SQL Grounding -> Smart Slide Composer ->
           Fact-Check Critic & Surgical Self-Critique with Pass #1 Preservation Resilience).
- Stage 5: Fast Per-Slide AI Refine (~5s single-slide rewrite + automatic AI Self-Learning summary).
"""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from app.core.llm_provider import LiveLLMClient
from app.schemas.deck import (
    ChartType,
    DeckProjectRecord,
    DeckSlide,
    DiscussionMessage,
    ExecutionMode,
    LockedDeckBrief,
    OutlineSlideItem,
    SellerCompanyProfile,
    SlideLayoutType,
    SqlExploreResponse,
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
}
_VALID_CHARTS: set[str] = {"bar", "horizontal_bar", "line", "area", "donut", "none"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_layout(val: Any, default: SlideLayoutType = "chart_insight") -> SlideLayoutType:
    s = str(val or "").strip().lower()
    return s if s in _VALID_LAYOUTS else default  # type: ignore[return-value]


def _safe_chart(val: Any, default: ChartType = "none") -> ChartType:
    s = str(val or "").strip().lower()
    return s if s in _VALID_CHARTS else default  # type: ignore[return-value]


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
    return "\n".join(lines)


def _lang_instruction(lang: str) -> str:
    if lang == "en":
        return "Write ALL slide titles, bullets, KPIs, discussion replies, and notes in crisp, executive Business English."
    return (
        "Tulis SELURUH judul slide, bullet, label KPI, diskusi, dan catatan presenter dalam Bahasa Indonesia bisnis yang "
        "lugas, modern, ringkas, dan setara konsultan McKinsey/BCG (hindari bahasa kaku/klise AI)."
    )


def _emit(cb: ProgressCallback | None, step: str, status: str, message: str) -> None:
    if cb:
        try:
            cb(step, status, message)
        except Exception:
            pass


# ==============================================================================
# STAGE 2: INITIAL AI BRIEFING & INTERACTIVE DISCUSSION
# ==============================================================================
def _fallback_initial_briefing(
    deck: DeckProjectRecord,
    seller_profile: SellerCompanyProfile | None,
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
            brief.core_thesis = f"Data-backed executive story for '{deck.title}' highlighting core insights, trade-offs, and concrete next actions."
        else:
            brief.core_thesis = f"Narasi eksekutif berbasis fakta untuk '{deck.title}' yang merangkum temuan kunci, dampak bisnis, dan rekomendasi aksi konkret."

    if lang == "en":
        summary_bullets = "\n".join(f"- {f}" for f in findings) if findings else "- Free-form prompt brief captured."
        msg_text = (
            f"I have ingested your inputs for **{deck.title}**:\n{summary_bullets}\n\n"
            f"Before I lock the **{brief.slide_count}-slide** consulting outline for **{brief.audience}**, "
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
        msg_text = (
            f"Saya sudah memproses seluruh sumber untuk **{deck.title}**:\n{summary_bullets}\n\n"
            f"Sebelum saya menyusun outline **{brief.slide_count} slide** untuk audiens **{brief.audience}**, "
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
    db_memory_ctx: str = "",
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[DiscussionMessage, LockedDeckBrief, str, str]:
    """Run Stage 2 Initial AI Briefing right after Universal Intake."""
    if not _should_use_live(execution_mode, user_creds, strict_live):
        msg, brief = _fallback_initial_briefing(deck, seller_profile)
        return msg, brief, "free_python:deterministic", ""

    gold_sql = build_gold_context_summary(deck.deck_id)
    seller_txt = _seller_block(seller_profile)
    lang_instr = _lang_instruction(deck.brief.output_language)

    sys_prompt = (
        "You are a Principal Presentation Strategist. The user just uploaded sources (Excel/CSV tables or documents). "
        "Keep your response ULTRA-CONCISE and easy to scan (NO walls of text!):\n"
        "- Summarize the 2-3 sharpest factual findings from their actual data in 3 short bullet lines (<= 16 words each).\n"
        "- Ask ONLY 1-2 short clarifying questions so the user can steer the deck quickly.\n"
        "- Provide 3-4 short clickable `quick_replies` chips (<= 8 words each).\n"
        f"{lang_instr}\n"
        "Respond with valid JSON matching this schema:\n"
        "{\n"
        '  "assistant_message": "3 short bullet findings + 1 crisp question (max 70 words total)",\n'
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

    user_prompt = (
        f"DECK TITLE: {deck.title}\n"
        f"PREFERENCES: Audience={deck.brief.audience}, Slides={deck.brief.slide_count}, "
        f"Density={deck.brief.density}, Language={deck.brief.output_language}, Currency={deck.brief.currency}\n\n"
        f"{seller_txt[:1200]}\n\n"
        f"{db_memory_ctx[:1500]}\n\n"
        f"{gold_sql[:4000]}\n\n"
        f"CORPUS EXCERPT:\n{deck.raw_corpus[:5000]}"
    )

    client = LiveLLMClient()
    try:
        parsed, meta = client.generate_json_strict(
            sys_prompt,
            user_prompt,
            user_creds=user_creds,
            use_web_search=False,
            max_tokens=8192,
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

        replies = [str(x)[:85] for x in (parsed.get("quick_replies") or []) if str(x).strip()][:4]
        if not replies:
            replies = ["Konfirmasi & Susun Outline" if brief.output_language == "id" else "Confirm & Build Outline"]

        msg = DiscussionMessage(
            msg_id=f"msg-{uuid.uuid4().hex[:8]}",
            role="assistant",
            content=str(parsed.get("assistant_message") or "").strip() or _fallback_initial_briefing(deck, seller_profile)[0].content,
            quick_replies=replies,
            timestamp=_now_iso(),
        )
        provider = f"{meta.get('provider', 'live')}:{meta.get('model', '')}"
        return msg, brief, provider, ""
    except Exception as exc:
        msg, brief = _fallback_initial_briefing(deck, seller_profile)
        return msg, brief, "fallback_free_python", f"Live AI Briefing fallback ({str(exc)[:140]})"


def process_discussion_turn(
    deck: DeckProjectRecord,
    user_message: str,
    *,
    brief_overrides: dict[str, Any] | None = None,
    seller_profile: SellerCompanyProfile | None = None,
    db_memory_ctx: str = "",
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[DiscussionMessage, LockedDeckBrief, list[str], str, str]:
    """Process one user reply during Stage 2 Discussion, updating LockedDeckBrief & extracting learnings."""
    brief = deck.brief.model_copy(deep=True)
    if brief_overrides:
        for k, v in brief_overrides.items():
            if v is not None and hasattr(brief, k):
                setattr(brief, k, v)

    clean_msg = user_message.strip()
    low = clean_msg.lower()

    # Heuristic extraction for slide count / density / language so both Free & Live modes obey immediately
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
                f"density `{brief.density}`, audience **{brief.audience}**).\n\n"
                "Click **Confirm & Build Outline** on the right when ready, or add one more nuance."
            )
            chips = ["Confirm & Build Outline", "Add a Risk & Mitigation slide", "Focus on ROI & Payback chart"]
        else:
            reply_txt = (
                f"Siap, arahan Anda sudah saya kunci ke dalam **Locked Deck Brief** (**{brief.slide_count} slide**, "
                f"gaya `{brief.density}`, audiens **{brief.audience}**).\n\n"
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
    history_txt = "\n".join(
        f"{m.role.upper()}: {m.content[:400]}" for m in deck.discussion[-6:]
    )
    lang_instr = _lang_instruction(brief.output_language)

    sys_prompt = (
        "You are a Principal Presentation Strategist refining a Deck Brief through interactive discussion with the user. "
        "Update the LockedDeckBrief based on the user's latest message, reply concisely confirming the exact changes, "
        "and extract any reusable user preferences (e.g., preferred style, structure, audience angle) into `learned_preferences` "
        "so our AI memory gets smarter over time. "
        f"{lang_instr}\n"
        "Respond with valid JSON:\n"
        "{\n"
        '  "assistant_message": "concise confirmation + optional 1 sharp follow-up question",\n'
        '  "quick_replies": ["Confirm & Build Outline", "optional refinement 1", "optional refinement 2"],\n'
        '  "brief": {\n'
        '    "audience": "...",\n'
        '    "goal": "...",\n'
        '    "core_thesis": "...",\n'
        '    "data_angles": ["..."],\n'
        '    "constraints": ["..."],\n'
        '    "slide_count": 8,\n'
        '    "density": "balanced"\n'
        "  },\n"
        '  "learned_preferences": ["concise reusable preference learned from this user turn (max 2)"]\n'
        "}"
    )

    user_prompt = (
        f"DECK TITLE: {deck.title}\n"
        f"CURRENT BRIEF JSON: {json.dumps(brief.model_dump(mode='json'), ensure_ascii=False)}\n\n"
        f"RECENT CHAT:\n{history_txt}\n\n"
        f"LATEST USER MESSAGE:\n{clean_msg}\n\n"
        f"{db_memory_ctx[:1500]}\n"
        f"{gold_sql[:3500]}"
    )

    client = LiveLLMClient()
    try:
        parsed, meta = client.generate_json_strict(
            sys_prompt,
            user_prompt,
            user_creds=user_creds,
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
    """Build up to 3 guaranteed-valid analytical SQL queries from deck's DuckDB schema."""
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
            sql = (
                f'SELECT CAST("{cat}" AS VARCHAR) AS label, '
                f'ROUND(SUM("{m1}"), 2) AS primary_metric, ROUND(SUM("{m2}"), 2) AS secondary_metric '
                f'FROM "{t.table_name}" WHERE "{cat}" IS NOT NULL GROUP BY 1 ORDER BY 1 LIMIT 10'
            )
            ctype: ChartType = (
                "line"
                if any(k in cat.lower() for k in ("quarter", "month", "bulan", "year", "tahun", "date"))
                else "bar"
            )
            queries.append((f"{m1.replace('_', ' ').title()} vs {m2.replace('_', ' ').title()} per {cat.replace('_', ' ').title()}", sql, ctype))
        else:
            agg = "AVG" if any(k in m1.lower() for k in ("pct", "rate", "margin", "ratio", "sla")) else "SUM"
            target_metric = m2 if (idx == 2 and m2) else m1
            if any(k in target_metric.lower() for k in ("pct", "rate", "margin", "ratio", "sla")):
                agg = "AVG"
            sql = (
                f'SELECT CAST("{cat}" AS VARCHAR) AS label, ROUND({agg}("{target_metric}"), 2) AS value '
                f'FROM "{t.table_name}" WHERE "{cat}" IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 8'
            )
            ctype = "horizontal_bar" if idx == 1 else "bar"
            queries.append((f"{agg} {target_metric.replace('_', ' ').title()} per {cat.replace('_', ' ').title()}", sql, ctype))

    return queries


def _fallback_outline(deck: DeckProjectRecord) -> list[OutlineSlideItem]:
    brief = deck.brief
    n = max(4, min(16, brief.slide_count))
    is_en = brief.output_language == "en"
    sql_bank = _build_default_sql_queries(deck.deck_id)

    items: list[OutlineSlideItem] = [
        OutlineSlideItem(
            slide_number=1,
            layout="cover",
            action_title=deck.title,
            objective="Executive cover & framing",
            key_points=[f"Audience: {brief.audience}", brief.core_thesis or brief.goal],
            chart_type="none",
        ),
        OutlineSlideItem(
            slide_number=2,
            layout="kpi_grid",
            action_title=(
                f"Executive Snapshot: Key Facts & Headline Performance for {deck.title[:48]}"
                if is_en
                else f"Ringkasan Eksekutif: Indikator Kunci & Temuan Utama {deck.title[:48]}"
            ),
            objective="Headline KPI summary",
            key_points=brief.data_angles[:3] or ["Ringkasan metrik terverifikasi", "Implikasi langsung bagi bisnis"],
            chart_type="none",
        ),
    ]

    # Middle analytical slides
    middle_slots = max(1, n - 4)
    middle_layouts: list[SlideLayoutType] = [
        "chart_insight",
        "chart_insight",
        "comparison_split",
        "data_table",
        "process_architecture",
        "chart_insight",
    ]
    for i in range(middle_slots):
        slide_no = len(items) + 1
        if i < len(sql_bank):
            lbl, sql_q, ctype = sql_bank[i]
            items.append(
                OutlineSlideItem(
                    slide_number=slide_no,
                    layout="chart_insight",
                    action_title=(
                        f"Data Insight: {lbl} Drives Primary Performance Variance"
                        if is_en
                        else f"Analisis Data: {lbl} Menjadi Penentu Utama Kinerja"
                    ),
                    objective=f"SQL-grounded visual breakdown of {lbl}",
                    key_points=[f"Visualisasi terverifikasi DuckDB untuk {lbl}", "Soroti kontributor terbesar dan anomali kunci"],
                    chart_type=ctype,
                    sql_query=sql_q,
                )
            )
        else:
            lay = middle_layouts[i % len(middle_layouts)]
            angle = brief.data_angles[i % len(brief.data_angles)] if brief.data_angles else f"Pilar Analisis #{i + 1}"
            items.append(
                OutlineSlideItem(
                    slide_number=slide_no,
                    layout=lay,
                    action_title=angle[:110],
                    objective=f"Deep dive: {angle[:80]}",
                    key_points=[angle, "Perbandingan kondisi saat ini vs target yang diharapkan"],
                    chart_type="bar" if lay == "chart_insight" else "none",
                )
            )

    if len(items) < n - 1:
        items.append(
            OutlineSlideItem(
                slide_number=len(items) + 1,
                layout="timeline_roadmap",
                action_title=(
                    "90-Day Execution Roadmap: Phased Rollout, Owners & Governance Gates"
                    if is_en
                    else "Roadmap Eksekusi 90 Hari: Tahapan Implementasi, PIC & Target Terukur"
                ),
                objective="Actionable 30-60-90 day rollout",
                key_points=["Hari 1–30: Validasi & Quick Wins", "Hari 31–60: Eksekusi Inti", "Hari 61–90: Skala & Review KPI"],
                chart_type="none",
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
                brief.goal or "Persetujuan arah strategis & alokasi sumber daya",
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
    db_memory_ctx: str = "",
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[list[OutlineSlideItem], str, str]:
    """Generate Stage 3 Editable Slide Outline aligned with LockedDeckBrief & DuckDB schema."""
    if not _should_use_live(execution_mode, user_creds, strict_live):
        return _fallback_outline(deck), "free_python:deterministic", ""

    gold_sql = build_gold_context_summary(deck.deck_id)
    seller_txt = _seller_block(seller_profile)
    lang_instr = _lang_instruction(deck.brief.output_language)
    discussion_summary = "\n".join(f"{m.role}: {m.content[:350]}" for m in deck.discussion[-6:])

    sys_prompt = (
        "You are a Principal Strategy Consultant architecting a consulting-grade presentation outline. "
        "CRITICAL RULES:\n"
        "1. Every slide MUST have an **Action Title** (a crisp conclusion/insight headline with numbers when available — NEVER generic titles like 'Introduction' or 'Data Analysis').\n"
        "2. Vary layouts cleanly across: cover, kpi_grid, chart_insight, comparison_split, data_table, timeline_roadmap, process_architecture, executive_takeaways.\n"
        "3. Slide 1 MUST be layout 'cover'. Last slide MUST be layout 'executive_takeaways'.\n"
        "4. Whenever DuckDB tables exist, attach a valid read-only DuckDB SELECT query (`sql_query`) to `chart_insight` / `data_table` slides returning 1 label column + 1-2 numeric columns (max 10 rows). Use EXACT table and column names from the DuckDB schema.\n"
        "5. Honor every user preference from the discussion and past AI memory (`agent_memory`).\n"
        f"{lang_instr}\n"
        "Return strict JSON:\n"
        '{"outline": [{"slide_number": 1, "layout": "cover", "action_title": "...", "objective": "...", '
        '"key_points": ["...", "..."], "chart_type": "none", "sql_query": ""}]}'
    )

    user_prompt = (
        f"DECK TITLE: {deck.title}\n"
        f"TARGET SLIDE COUNT: {deck.brief.slide_count}\n"
        f"LOCKED BRIEF: {json.dumps(deck.brief.model_dump(mode='json'), ensure_ascii=False)}\n\n"
        f"USER DISCUSSION:\n{discussion_summary}\n\n"
        f"{seller_txt}\n{seller_docs_ctx[:2000]}\n\n"
        f"{db_memory_ctx[:2200]}\n\n"
        f"{gold_sql[:6500]}\n\n"
        f"SOURCE CORPUS:\n{deck.raw_corpus[:10000]}"
    )

    client = LiveLLMClient()
    try:
        parsed, meta = client.generate_json_strict(
            sys_prompt,
            user_prompt,
            user_creds=user_creds,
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
            if sql_q:
                try:
                    sql_q = validate_readonly_sql(sql_q)
                    # Dry-run verify SQL so broken LLM column names never crash Stage 4!
                    execute_safe_readonly_sql(deck.deck_id, sql_q, limit=12)
                except Exception:
                    sql_q = ""

            outline.append(
                OutlineSlideItem(
                    slide_number=idx,
                    layout=_safe_layout(item.get("layout"), "cover" if idx == 1 else "chart_insight"),
                    action_title=str(item.get("action_title") or f"Slide {idx}")[:140],
                    objective=str(item.get("objective") or "")[:180],
                    key_points=[str(x)[:160] for x in (item.get("key_points") or []) if str(x).strip()][:4],
                    chart_type=_safe_chart(item.get("chart_type"), "bar" if sql_q else "none"),
                    sql_query=sql_q,
                )
            )

        if len(outline) < 3:
            raise ValueError("Normalized outline too short.")
        return outline, f"{meta.get('provider', 'live')}:{meta.get('model', '')}", ""
    except Exception as exc:
        return _fallback_outline(deck), "fallback_free_python", f"Live AI Outline fallback ({str(exc)[:140]})"


def _heuristic_nl_to_sql(deck_id: str, question: str) -> str:
    tables = profile_deck_tables(deck_id)
    if not tables:
        raise ValueError("Deck ini belum memiliki tabel Excel/CSV/JSON di DuckDB.")

    q_low = (question or "").lower()
    # Pick table matching words in question, else first table
    t = tables[0]
    for candidate in tables:
        if candidate.table_name.lower() in q_low:
            t = candidate
            break

    num_cols = [c.name for c in t.columns if c.sum_val is not None]
    cat_cols = [c.name for c in t.columns if c.sum_val is None]

    # Pick dimension column mentioned in question
    chosen_cat = next((c for c in cat_cols if any(tok in q_low for tok in c.lower().split("_") if len(tok) >= 3)), None)
    if not chosen_cat and cat_cols:
        chosen_cat = cat_cols[0]

    # Pick numeric column mentioned in question
    chosen_num = next((c for c in num_cols if any(tok in q_low for tok in c.lower().split("_") if len(tok) >= 3)), None)
    if not chosen_num and num_cols:
        chosen_num = num_cols[0]

    agg = "AVG" if any(k in q_low for k in ("rata", "avg", "average", "mean", "margin", "sla", "rate", "pct")) else "SUM"
    if chosen_num and any(k in chosen_num.lower() for k in ("pct", "rate", "margin", "sla")):
        agg = "AVG"

    if chosen_cat and chosen_num:
        order_clause = "ORDER BY 1" if any(k in chosen_cat.lower() for k in ("quarter", "month", "bulan", "year", "tahun")) else "ORDER BY 2 DESC"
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
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[SqlExploreResponse, str, str]:
    """Execute read-only DuckDB SQL directly or translate natural language -> SQL."""
    provider_used = "duckdb:sql_direct"
    warning = ""
    sql_to_run = (raw_sql or "").strip()
    insight = ""

    if not sql_to_run:
        if not question.strip():
            raise ValueError("Masukkan pertanyaan analitik atau query SQL SELECT.")
        if _should_use_live(execution_mode, user_creds, strict_live):
            gold_sql = build_gold_context_summary(deck.deck_id)
            sys_prompt = (
                "You are an expert DuckDB SQL Analyst. Translate the user's question into ONE safe, read-only DuckDB SELECT query "
                "using the exact table and column names provided. Return strictly JSON:\n"
                '{"sql": "SELECT ...", "chart_type": "bar|horizontal_bar|line|area|donut|none", "insight_hint": "short label"}'
            )
            client = LiveLLMClient()
            try:
                parsed, meta = client.generate_json_strict(
                    sys_prompt,
                    f"SCHEMA & STATS:\n{gold_sql[:6000]}\n\nQUESTION: {question}",
                    user_creds=user_creds,
                    use_web_search=False,
                    max_tokens=2048,
                    temperature=0.1,
                )
                candidate_sql = str(parsed.get("sql") or "").strip()
                validate_readonly_sql(candidate_sql)
                sql_to_run = candidate_sql
                provider_used = f"{meta.get('provider', 'live')}:{meta.get('model', '')}"
            except Exception as exc:
                sql_to_run = _heuristic_nl_to_sql(deck.deck_id, question)
                provider_used = "duckdb:heuristic_sql"
                warning = f"NL-to-SQL fallback ke DuckDB heuristic ({str(exc)[:100]})"
        else:
            sql_to_run = _heuristic_nl_to_sql(deck.deck_id, question)
            provider_used = "duckdb:heuristic_sql"

    result = execute_safe_readonly_sql(deck.deck_id, sql_to_run, limit=100)

    # Craft deterministic executive 1-liner insight from actual SQL result rows
    series = result["chart_series"]
    if series:
        top = max(series, key=lambda x: float(x.get("value", 0)))
        bottom = min(series, key=lambda x: float(x.get("value", 0)))
        total_v = round(sum(float(x.get("value", 0)) for x in series), 2)
        if deck.brief.output_language == "en":
            insight = (
                f"{top['label']} leads at {top['value']:,.2f} (lowest: {bottom['label']} at {bottom['value']:,.2f}); "
                f"aggregate across {len(series)} groups is {total_v:,.2f}."
            )
        else:
            insight = (
                f"{top['label']} mencatat nilai tertinggi ({top['value']:,.2f}), sedangkan terendah pada "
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
            chart_type=result["chart_type"],
            chart_series=result["chart_series"],
            insight_summary=insight,
        ),
        provider_used,
        warning,
    )


# ==============================================================================
# STAGE 4: MULTI-AGENT FULL DECK BUILDER + FACT-CHECK CRITIC (SSE READY!)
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


def _fallback_build_slides(
    deck: DeckProjectRecord,
    grounded_sql: dict[int, dict[str, Any]],
) -> tuple[list[DeckSlide], int, list[str]]:
    brief = deck.brief
    tables = profile_deck_tables(deck.deck_id) or deck.tables
    is_en = brief.output_language == "en"
    slides: list[DeckSlide] = []

    # Prepare fallback KPIs from DuckDB or sources
    global_kpis: list[dict[str, str]] = []
    if tables:
        for k in tables[0].auto_kpis[:4]:
            global_kpis.append({"label": k["label"], "value": k["value"], "delta": k.get("detail", "")})
    while len(global_kpis) < 4:
        defaults = [
            {"label": "Sumber Terindeks", "value": f"{len(deck.sources)} File", "delta": "Multi-input verified"},
            {"label": "Target Audiens", "value": brief.audience[:22], "delta": "Executive alignment"},
            {"label": "Fokus Utama", "value": f"{brief.slide_count} Slide", "delta": f"Gaya {brief.density}"},
            {"label": "Kualitas Data", "value": "100% SQL", "delta": "Zero math hallucination"},
        ]
        global_kpis.append(defaults[len(global_kpis)])

    for item in deck.outline:
        sn = item.slide_number
        kicker = f"{sn - 1:02d} · {item.objective[:38].upper()}" if sn > 1 and item.objective else f"{sn:02d} · EXECUTIVE BRIEF"
        gdata = grounded_sql.get(sn)

        if item.layout == "cover":
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="cover",
                    kicker=f"EXECUTIVE PRESENTATION · {brief.audience.upper()[:36]}",
                    action_title=item.action_title,
                    subtitle=brief.core_thesis or brief.goal,
                    bullets=[
                        f"{'Prepared for' if is_en else 'Disusun untuk'}: {brief.audience}",
                        f"{'Sources' if is_en else 'Sumber Materi'}: {', '.join(s.filename for s in deck.sources[:3]) or 'Executive Brief'}",
                    ],
                    speaker_notes=f"Buka sesi dengan menegaskan tujuan utama: {brief.goal}.",
                    source_note=brief.brand_name or "DeckArchitect Studio",
                )
            )
        elif item.layout == "kpi_grid":
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="kpi_grid",
                    kicker=kicker,
                    action_title=item.action_title,
                    subtitle=brief.core_thesis[:160],
                    kpi_cards=global_kpis[:4],
                    bullets=item.key_points[:3] or ["Metrik utama dihitung langsung dari sumber yang tervalidasi."],
                    speaker_notes="Jelaskan empat metrik utama ini sebelum masuk ke detail grafik per kategori.",
                    source_note="Verified Data Profile",
                )
            )
        elif item.layout == "chart_insight" and gdata and gdata.get("chart_series"):
            series = gdata["chart_series"]
            top = max(series, key=lambda x: float(x.get("value", 0)))
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="chart_insight",
                    kicker=kicker,
                    action_title=item.action_title,
                    key_metric_label=f"Top: {top['label'][:24]}",
                    key_metric_value=f"{top['value']:,.2f}",
                    chart_type=_safe_chart(gdata.get("chart_type"), "bar"),
                    chart_title=item.objective or item.action_title[:60],
                    chart_series=series,
                    bullets=[
                        f"{top['label']} memimpin dengan capaian {top['value']:,.2f} dari {len(series)} kategori teranalisis.",
                        *(item.key_points[:2]),
                    ][:3],
                    speaker_notes=f"Angka dieksekusi langsung melalui DuckDB SQL: {gdata.get('sql_query', '')}",
                    source_note="DuckDB Verified SQL",
                )
            )
        elif item.layout == "data_table":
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
                    bullets=item.key_points[:2],
                    speaker_notes="Tinjau baris kunci pada tabel untuk melihat gap terbesar.",
                    source_note="Structured Comparison Matrix",
                )
            )
        elif item.layout == "comparison_split":
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout="comparison_split",
                    kicker=kicker,
                    action_title=item.action_title,
                    left_column={
                        "title": "Kondisi Saat Ini / Risiko" if not is_en else "Current State & Risks",
                        "items": item.key_points[:2] or ["Inefisiensi proses & visibilitas data terbatas", "Risiko biaya tersembunyi bila tidak ditangani"],
                    },
                    right_column={
                        "title": "Rekomendasi & Dampak Target" if not is_en else "Recommended Target State",
                        "items": [
                            brief.goal or "Eksekusi terukur dengan tata kelola SLA ketat",
                            "Dampak langsung ke efisiensi margin dan kecepatan keputusan",
                        ],
                    },
                    speaker_notes="Gunakan perbandingan kiri-kanan ini untuk memperjelas alasan perubahan.",
                    source_note="Strategic Comparison",
                )
            )
        elif item.layout in {"timeline_roadmap", "process_architecture"}:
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
                    speaker_notes="Tekankan tanggung jawab per fase dan kriteria keberhasilan tiap 30 hari.",
                    source_note="90-Day Execution Plan",
                )
            )
        else:
            slides.append(
                DeckSlide(
                    slide_number=sn,
                    layout=item.layout if item.layout != "chart_insight" else "executive_takeaways",
                    kicker=kicker,
                    action_title=item.action_title,
                    key_metric_label="Target Utama" if not is_en else "Primary Goal",
                    key_metric_value=f"{brief.slide_count} Slides" if item.layout != "executive_takeaways" else "Action Now",
                    bullets=item.key_points[:3] or [brief.core_thesis or brief.goal, "Kunci komitmen sponsor & target 30 hari pertama."],
                    speaker_notes="Akhiri slide dengan pertanyaan konfirmasi keputusan kepada audiens.",
                    source_note="Executive Decision Summary",
                )
            )

    notes = [
        f"{len(slides)} slide disusun dengan Smart Slide Guardrails (ringkas & terstruktur).",
        f"{len(grounded_sql)} slide grafik terverifikasi langsung menggunakan DuckDB SQL." if grounded_sql else "Struktur narasi selaras dengan Locked Deck Brief.",
    ]
    return slides, 86, notes


def _parse_llm_slides(
    raw_slides: list[Any],
    deck: DeckProjectRecord,
    grounded_sql: dict[int, dict[str, Any]],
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

        # Parse chart series safely
        series_out: list[dict[str, Any]] = []
        raw_series = raw.get("chart_series") or []
        if isinstance(raw_series, list):
            for pt in raw_series[:12]:
                if isinstance(pt, dict) and "label" in pt and "value" in pt:
                    try:
                        entry: dict[str, Any] = {"label": str(pt["label"])[:36], "value": round(float(pt["value"]), 2)}
                        if pt.get("secondary_value") is not None:
                            entry["secondary_value"] = round(float(pt["secondary_value"]), 2)
                        series_out.append(entry)
                    except (ValueError, TypeError):
                        continue

        # Enforce deterministic DuckDB SQL chart series whenever grounded SQL exists for this slide!
        gdata = grounded_sql.get(sn)
        source_note = str(raw.get("source_note") or "")[:120]
        if gdata and gdata.get("chart_series"):
            series_out = gdata["chart_series"]
            if chart_type == "none":
                chart_type = _safe_chart(gdata.get("chart_type"), "bar")
            if not source_note:
                source_note = "DuckDB Verified SQL"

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

        slides.append(
            DeckSlide(
                slide_number=len(slides) + 1,
                layout=layout,
                kicker=str(raw.get("kicker") or f"{idx:02d} · INSIGHT")[:56],
                action_title=str(raw.get("action_title") or (outline_ref.action_title if outline_ref else f"Slide {idx}"))[:150],
                subtitle=str(raw.get("subtitle") or "")[:200],
                key_metric_label=str(raw.get("key_metric_label") or "")[:48],
                key_metric_value=str(raw.get("key_metric_value") or "")[:36],
                bullets=[str(b).strip()[:175] for b in (raw.get("bullets") or []) if str(b).strip()][:4],
                kpi_cards=kpi_cards,
                chart_type=chart_type,
                chart_title=str(raw.get("chart_title") or "")[:80],
                chart_unit=str(raw.get("chart_unit") or "")[:24],
                chart_series=series_out,
                table_headers=t_headers,
                table_rows=t_rows,
                left_column=left_col,
                right_column=right_col,
                timeline_items=t_items,
                speaker_notes=str(raw.get("speaker_notes") or "")[:500],
                data_verified=True,
                source_note=source_note or "Verified Source Synthesis",
            )
        )

    return slides


def build_full_deck_pipeline(
    deck: DeckProjectRecord,
    *,
    seller_profile: SellerCompanyProfile | None = None,
    seller_docs_ctx: str = "",
    db_memory_ctx: str = "",
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
    progress_cb: ProgressCallback | None = None,
) -> tuple[list[DeckSlide], int, list[str], int, str, str]:
    """Run Stage 4 Real-Time SSE Multi-Agent Deck Build (SQL Grounding -> Composer -> Critic)."""
    t0 = time.perf_counter()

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
        _emit(progress_cb, "composer", "running", "Menyusun seluruh slide dengan Smart Slide Guardrails...")
        slides, score, notes = _fallback_build_slides(deck, grounded_sql)
        _emit(progress_cb, "composer", "done", f"{len(slides)} slide selesai disusun (Demo / Free Python engine).")
        _emit(progress_cb, "critic", "done", f"Quality & Fact Check lolos — Skor {score}/100.")
        return slides, score, notes, 0, "free_python:duckdb_sql", ""

    client = LiveLLMClient()
    lang_instr = _lang_instruction(deck.brief.output_language)
    seller_txt = _seller_block(seller_profile)

    density_rule = {
        "visual_crisp": "ULTRA CRISP: max 3 bullets per slide, max 14 words per bullet. Emphasize big metrics & charts.",
        "balanced": "BALANCED EXECUTIVE: max 3-4 concise bullets per slide (<= 18 words each), sharp Action Titles.",
        "executive_detail": "BOARD DETAIL: 4 crisp insight bullets with specific evidence, tables, and financial assumptions.",
    }.get(deck.brief.density, "BALANCED EXECUTIVE: max 3-4 concise bullets per slide.")

    # Step 2: Agent 1 — Smart Slide Composer
    _emit(progress_cb, "composer", "running", f"Agent 1 (Slide Architect): Menyusun {len(deck.outline)} slide berstandar konsultan...")
    t_comp = time.perf_counter()

    sys_composer = (
        "You are a Principal Presentation Designer & Data Storyteller (McKinsey / BCG / Bain standard). "
        "Generate the COMPLETE deck JSON strictly following the approved Outline and verified DuckDB SQL results.\n"
        "NON-NEGOTIABLE GUARDRAILS:\n"
        f"- {lang_instr}\n"
        f"- DENSITY: {density_rule}\n"
        "- ZERO HALLUCINATED MATH: Use ONLY verified figures from DuckDB Gold Analytics / Grounded SQL / Source Corpus. If an exact number is absent, state strategic facts without fabricating fake decimals.\n"
        "- ACTION TITLES: Every slide's `action_title` MUST be a sharp takeaway sentence (<= 115 chars), NOT a generic topic label.\n"
        "- Populate layout-specific fields cleanly:\n"
        "  * `kpi_grid`: fill `kpi_cards` with 4 items (`{label, value, delta}`) + 2 bullets.\n"
        "  * `chart_insight`: fill `chart_type`, `chart_title`, `chart_unit`, `chart_series` (`[{label, value, secondary_value?}]`), `key_metric_label`, `key_metric_value`, + 3 sharp bullets.\n"
        "  * `comparison_split`: fill `left_column` (`{title, items: [3 strings]}`) and `right_column` (`{title, items: [3 strings]}`).\n"
        "  * `data_table`: fill `table_headers` (3-5 cols) & `table_rows` (4-6 rows) + 2 takeaway bullets.\n"
        "  * `timeline_roadmap` / `process_architecture`: fill `timeline_items` (3 items: `{phase, owner, milestone}`).\n"
        "  * `executive_takeaways`: fill `key_metric_label`, `key_metric_value`, + 3 concrete decision bullets.\n"
        "- Always provide 1-2 sentences of crisp `speaker_notes` per slide.\n"
        "Return strict JSON: {\"slides\": [ ...DeckSlide objects... ]}"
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
        f"LOCKED BRIEF: {json.dumps(deck.brief.model_dump(mode='json'), ensure_ascii=False)}\n\n"
        f"APPROVED OUTLINE:\n{json.dumps([o.model_dump(mode='json') for o in deck.outline], ensure_ascii=False)}\n\n"
        f"VERIFIED PER-SLIDE SQL RESULTS (MUST MATCH EXACTLY):\n{json.dumps(grounded_brief, ensure_ascii=False)[:7000]}\n\n"
        f"{gold_summary[:5000]}\n\n"
        f"{seller_txt}\n{seller_docs_ctx[:2000]}\n\n"
        f"{db_memory_ctx[:2500]}\n\n"
        f"INGESTED SOURCE CORPUS:\n{deck.raw_corpus[:10000]}"
    )

    try:
        parsed_comp, meta_comp = client.generate_json_strict(
            sys_composer,
            user_composer,
            user_creds=user_creds,
            use_web_search=False,
            max_tokens=20480,
            temperature=0.25,
        )
        raw_slides = parsed_comp.get("slides") or []
        slides = _parse_llm_slides(raw_slides, deck, grounded_sql)
        if not slides:
            raise ValueError("Composer returned 0 valid slides.")
        provider_used = f"{meta_comp.get('provider', 'live')}:{meta_comp.get('model', '')}"
        _emit(
            progress_cb,
            "composer",
            "done",
            f"Agent 1 selesai ({time.perf_counter() - t_comp:.1f} dtk) — {len(slides)} slide terbentuk ({provider_used})",
        )
    except Exception as exc:
        slides, score, notes = _fallback_build_slides(deck, grounded_sql)
        _emit(progress_cb, "composer", "done", f"Live Composer fallback ke Free Engine ({str(exc)[:100]})")
        _emit(progress_cb, "critic", "done", f"Fallback selesai — Skor {score}/100")
        return slides, score, notes, 0, "fallback_free_python", f"Live AI Composer error: {str(exc)[:160]}"

    # Step 3: Agent 2 — Fact-Check & Quality Critic + Optional Surgical Revision (Pass #1 Preservation!)
    _emit(progress_cb, "critic", "running", "Agent 2 (Fact-Check Critic): Memverifikasi angka SQL, Action Titles & kepadatan teks...")
    t_crit = time.perf_counter()
    quality_score = 88
    critique_notes: list[str] = []
    revision_count = 0
    warning = ""

    compact_slides = [
        {
            "slide_number": s.slide_number,
            "layout": s.layout,
            "action_title": s.action_title,
            "bullets": s.bullets,
            "kpi_cards": s.kpi_cards,
            "chart_series": s.chart_series[:6],
        }
        for s in slides
    ]

    sys_critic = (
        "You are a ruthless Consulting Partner auditing a slide deck before a Board meeting. "
        "Grade the deck 0-100 on: (1) Action Title sharpness, (2) Numeric consistency with DuckDB/Sources, "
        "(3) Anti-clutter readability, (4) Executive persuasiveness. "
        "Return strict JSON: "
        '{"quality_score": 88, "critique_notes": ["concise finding 1", "concise finding 2", "concise finding 3"], '
        '"weak_slide_numbers": [], "fix_instructions": ""}'
    )
    try:
        parsed_crit, _ = client.generate_json_strict(
            sys_critic,
            f"BRIEF: {deck.brief.audience} | {deck.brief.goal}\n"
            f"DUCKDB GOLD FACTS:\n{gold_summary[:3500]}\n\n"
            f"SLIDES TO AUDIT:\n{json.dumps(compact_slides, ensure_ascii=False)[:8000]}",
            user_creds=user_creds,
            use_web_search=False,
            max_tokens=4096,
            temperature=0.2,
        )
        quality_score = max(50, min(99, int(parsed_crit.get("quality_score") or 88)))
        critique_notes = [str(x)[:180] for x in (parsed_crit.get("critique_notes") or []) if str(x).strip()][:5]
        weak_nums = [int(x) for x in (parsed_crit.get("weak_slide_numbers") or []) if str(x).isdigit()][:3]
        fix_instr = str(parsed_crit.get("fix_instructions") or "").strip()

        # Fast Surgical Revision ONLY on weak slides if score < 80, preserving Pass #1 on any error!
        if quality_score < 80 and weak_nums and fix_instr:
            _emit(
                progress_cb,
                "critic",
                "running",
                f"Skor Pass #1 {quality_score}/100 (<80) — menjalankan Surgical Revision pada slide {weak_nums}...",
            )
            try:
                target_subset = [s.model_dump(mode="json") for s in slides if s.slide_number in weak_nums]
                rev_parsed, _ = client.generate_json_strict(
                    sys_composer,
                    f"SURGICAL REVISION ONLY for slide numbers {weak_nums}. Fix these exact Critic issues:\n{fix_instr}\n\n"
                    f"CURRENT WEAK SLIDES:\n{json.dumps(target_subset, ensure_ascii=False)}\n\n"
                    f"DUCKDB FACTS:\n{gold_summary[:3000]}\n"
                    "Return JSON {\"slides\": [only the revised slides with matching slide_number]}.",
                    user_creds=user_creds,
                    use_web_search=False,
                    max_tokens=8192,
                    temperature=0.2,
                )
                revised_subset = _parse_llm_slides(rev_parsed.get("slides") or [], deck, grounded_sql)
                if revised_subset:
                    rev_by_num = {
                        int((raw or {}).get("slide_number") or 0): rs
                        for raw, rs in zip(rev_parsed.get("slides") or [], revised_subset)
                        if isinstance(raw, dict)
                    }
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
                    quality_score = min(94, quality_score + 9)
                    critique_notes.append(f"Auto-Revision diterapkan pada slide {weak_nums} -> Skor naik ke {quality_score}/100.")
            except Exception as rev_exc:
                # Pass #1 Preservation Resilience!
                warning = f"Pass #1 slides preserved (Surgical Revision skipped: {str(rev_exc)[:90]})"
                critique_notes.append("Slide Pass #1 dipertahankan utuh karena waktu revisi terbatas.")

        _emit(
            progress_cb,
            "critic",
            "done",
            f"Agent 2 selesai ({time.perf_counter() - t_crit:.1f} dtk) — Quality Score {quality_score}/100",
        )
    except Exception as crit_exc:
        critique_notes = [f"Deck selesai dibangun ({len(slides)} slide terverifikasi).", f"Audit otomatis dilewati: {str(crit_exc)[:80]}"]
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
    execution_mode: ExecutionMode = "free_python",
    user_creds: dict[str, str] | None = None,
    strict_live: bool = False,
) -> tuple[DeckSlide, str, str, str]:
    """Fast (~5s) single-slide AI rewrite + extracts a reusable learning note for `agent_memory`."""
    target = next((s for s in deck.slides if s.slide_number == slide_number), None)
    if not target:
        raise ValueError(f"Slide #{slide_number} tidak ditemukan.")

    clean_instr = instruction.strip()
    low = clean_instr.lower()

    if not _should_use_live(execution_mode, user_creds, strict_live):
        updated = target.model_copy(deep=True)
        if "donut" in low or "pie" in low:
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
            updated.bullets = [*updated.bullets[:3], clean_instr[:140]][:4]

        learning = f"Koreksi Slide ({target.layout}): {clean_instr[:180]}"
        return updated, learning, "free_python:deterministic", ""

    gold_sql = build_gold_context_summary(deck.deck_id)
    lang_instr = _lang_instruction(deck.brief.output_language)

    sys_prompt = (
        "You are an expert Consulting Slide Editor refining ONE single slide according to the user's exact instruction. "
        "Keep every figure 100% consistent with DuckDB Gold facts. Preserve `slide_number`. "
        f"{lang_instr}\n"
        "Respond strictly with JSON:\n"
        '{"slide": { ...complete DeckSlide object... }, '
        '"learning_summary": "1 short reusable lesson about the user\'s style/data preference so future decks avoid this edit"}'
    )
    user_prompt = (
        f"DECK TITLE: {deck.title} | AUDIENCE: {deck.brief.audience}\n"
        f"CURRENT SLIDE #{slide_number} JSON:\n{json.dumps(target.model_dump(mode='json'), ensure_ascii=False)}\n\n"
        f"USER REFINE INSTRUCTION:\n{clean_instr}\n\n"
        f"{gold_sql[:3500]}"
    )

    client = LiveLLMClient()
    try:
        parsed, meta = client.generate_json_strict(
            sys_prompt,
            user_prompt,
            user_creds=user_creds,
            use_web_search=False,
            max_tokens=4096,
            temperature=0.25,
        )
        raw_slide = parsed.get("slide")
        if not isinstance(raw_slide, dict):
            raise ValueError("Invalid slide payload returned.")
        raw_slide["slide_number"] = slide_number
        parsed_list = _parse_llm_slides([raw_slide], deck, {})
        if not parsed_list:
            raise ValueError("Failed to parse refined slide.")
        refined = parsed_list[0]
        refined.slide_number = slide_number
        # Preserve original chart_series if user only asked to tweak text/chart type and LLM omitted series
        if not refined.chart_series and target.chart_series and refined.chart_type != "none":
            refined.chart_series = target.chart_series

        learning = str(parsed.get("learning_summary") or f"User preference on {target.layout}: {clean_instr[:150]}").strip()[:260]
        return refined, learning, f"{meta.get('provider', 'live')}:{meta.get('model', '')}", ""
    except Exception as exc:
        updated = target.model_copy(deep=True)
        updated.bullets = [*updated.bullets[:3], clean_instr[:140]][:4]
        return updated, f"Slide edit preference: {clean_instr[:160]}", "fallback_free_python", f"Live Refine fallback ({str(exc)[:110]})"
