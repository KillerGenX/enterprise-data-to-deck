"""Per-User Deck Project Store (Local SQLite + 2-Way Supabase Cloud Sync).

- Authenticated users start clean (zero demo clutter) and sync 2-way with `public.deck_projects`.
- `demo-public` sandbox seeds 2 rich interactive synthetic demos (including a live DuckDB dataset
  for Q1-Q4 Regional Revenue Review AND a Stage-2 AI Discussion deck).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import get_settings
from app.schemas.deck import (
    DeckPortfolioMetrics,
    DeckProjectRecord,
    DeckSlide,
    DeckSourceItem,
    DiscussionMessage,
    LockedDeckBrief,
    OutlineSlideItem,
)
from app.services.duckdb_engine import delete_deck_duckdb, profile_deck_tables, seed_demo_duckdb


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    settings = get_settings()
    settings.storage_db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.storage_db_path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS deck_projects (
            deck_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_deck_projects_user ON deck_projects (user_id, updated_at DESC)")
    try:
        conn.execute("ALTER TABLE deck_projects ADD COLUMN tables_snapshot_json TEXT")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    return conn


def _sb_headers(user_jwt: str) -> dict[str, str]:
    settings = get_settings()
    return {
        "apikey": settings.supabase_publishable_key,
        "Authorization": f"Bearer {user_jwt}",
        "Content-Type": "application/json",
    }


def _sync_push_deck(record: DeckProjectRecord, user_jwt: str | None) -> None:
    settings = get_settings()
    if not (settings.supabase_configured and user_jwt and record.user_id != "demo-public"):
        return
    try:
        headers = {**_sb_headers(user_jwt), "Prefer": "resolution=merge-duplicates,return=minimal"}
        payload = {
            "deck_id": record.deck_id,
            "user_id": record.user_id,
            "title": record.title,
            "status": record.status,
            "quality_score": record.quality_score,
            "audience": record.brief.audience,
            "slide_count": record.brief.slide_count,
            "theme_id": record.brief.theme_id,
            "payload_json": record.model_dump(mode="json"),
            "created_at": record.created_at or _now_iso(),
            "updated_at": record.updated_at or _now_iso(),
        }
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(
                f"{settings.supabase_url.rstrip('/')}/rest/v1/deck_projects?on_conflict=deck_id",
                headers=headers,
                json=payload,
            )
            if resp.status_code >= 300:
                import logging
                logging.getLogger("deck_architect.store").warning(f"Supabase push failed: {resp.status_code} {resp.text}")
    except Exception as e:
        import logging
        logging.getLogger("deck_architect.store").warning(f"Supabase push exception: {e}")


def _sync_delete_deck(deck_id: str, user_id: str, user_jwt: str | None) -> None:
    settings = get_settings()
    if not (settings.supabase_configured and user_jwt and user_id != "demo-public"):
        return
    try:
        with httpx.Client(timeout=8.0) as client:
            client.delete(
                f"{settings.supabase_url.rstrip('/')}/rest/v1/deck_projects",
                params={"deck_id": f"eq.{deck_id}", "user_id": f"eq.{user_id}"},
                headers=_sb_headers(user_jwt),
            )
    except Exception:
        pass


def _sync_pull_user_decks(user_id: str, user_jwt: str | None) -> None:
    settings = get_settings()
    if not (settings.supabase_configured and user_jwt and user_id != "demo-public"):
        return
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                f"{settings.supabase_url.rstrip('/')}/rest/v1/deck_projects",
                params={"select": "*", "user_id": f"eq.{user_id}", "order": "updated_at.desc"},
                headers=_sb_headers(user_jwt),
            )
        if resp.status_code != 200:
            return
        rows = resp.json()
        if not isinstance(rows, list) or not rows:
            return

        with _connect() as conn:
            for item in rows:
                raw_payload = item.get("payload_json")
                if not isinstance(raw_payload, dict):
                    continue
                try:
                    rec = DeckProjectRecord.model_validate(raw_payload)
                except Exception:
                    continue
                existing = conn.execute(
                    "SELECT updated_at FROM deck_projects WHERE deck_id = ?",
                    (rec.deck_id,),
                ).fetchone()
                if existing and str(existing["updated_at"]) >= str(rec.updated_at):
                    continue
                conn.execute(
                    """
                    INSERT OR REPLACE INTO deck_projects
                    (deck_id, user_id, title, status, payload_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec.deck_id,
                        rec.user_id,
                        rec.title,
                        rec.status,
                        json.dumps(rec.model_dump(mode="json"), ensure_ascii=False),
                        rec.created_at or _now_iso(),
                        rec.updated_at or _now_iso(),
                    ),
                )
            conn.commit()
    except Exception:
        pass


def _sync_pull_deck(deck_id: str, user_id: str, user_jwt: str | None) -> None:
    settings = get_settings()
    if not (settings.supabase_configured and user_jwt and user_id != "demo-public"):
        return
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                f"{settings.supabase_url.rstrip('/')}/rest/v1/deck_projects",
                params={"select": "*", "deck_id": f"eq.{deck_id}", "user_id": f"eq.{user_id}"},
                headers=_sb_headers(user_jwt),
            )
        if resp.status_code != 200:
            return
        rows = resp.json()
        if not isinstance(rows, list) or not rows:
            return

        item = rows[0]
        raw_payload = item.get("payload_json")
        if not isinstance(raw_payload, dict):
            return
        try:
            rec = DeckProjectRecord.model_validate(raw_payload)
        except Exception:
            return
        
        with _connect() as conn:
            existing = conn.execute(
                "SELECT updated_at FROM deck_projects WHERE deck_id = ?",
                (rec.deck_id,),
            ).fetchone()
            if existing and str(existing["updated_at"]) >= str(rec.updated_at):
                return
            conn.execute(
                "INSERT OR REPLACE INTO deck_projects (deck_id, user_id, title, status, payload_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (rec.deck_id, rec.user_id, rec.title, rec.status, json.dumps(rec.model_dump(mode="json"), ensure_ascii=False), rec.created_at or _now_iso(), rec.updated_at or _now_iso()),
            )
            conn.commit()
    except Exception:
        pass


def _safe_visual(
    prompt: str,
    style: str = "cinematic_photo",
    brand_hex: str = "#10B981",
    dark_mode: bool = True,
    customer_industry: str = "",
) -> tuple[str, str]:
    try:
        from app.services.visual_asset_engine import generate_or_render_slide_visual

        return generate_or_render_slide_visual(
            prompt=prompt,
            style=style,
            brand_hex=brand_hex,
            dark_mode=dark_mode,
            execution_mode="free_python",
            use_ai_if_available=False,
            customer_industry=customer_industry,
        )
    except Exception:
        return "", "fallback"


def _build_demo_decks() -> list[DeckProjectRecord]:
    now = _now_iso()

    # Demo 1: Full READY deck backed by a real DuckDB Medallion dataset!
    demo1_id = "deck-demo-q4-revenue"
    demo1_tables = seed_demo_duckdb(demo1_id)
    demo1_cover_prompt = (
        "Ultra-crisp executive boardroom skyline at dusk with subtle emerald data glass reflections, "
        "modern corporate financial analytics atmosphere, minimal architectural composition"
    )
    demo1_cover_url, _ = _safe_visual(
        demo1_cover_prompt,
        style="cinematic_photo",
        brand_hex="#10B981",
        dark_mode=True,
        customer_industry="Enterprise Digital & Cloud",
    )

    demo1 = DeckProjectRecord(
        deck_id=demo1_id,
        user_id="demo-public",
        title="Q4 Enterprise Digital Revenue & Margin Review — FY 2026",
        status="READY",
        sources=[
            DeckSourceItem(
                source_id="src-demo-xl",
                filename="FY2026_Enterprise_Revenue_Synthetic.xlsx",
                source_type="excel",
                row_count=24,
                char_count=18400,
                excerpt="Table `q1_q4_regional_performance` (24 rows x 8 cols): quarter, region, product_line, revenue_idr_miliar, target_idr_miliar, gross_margin_pct, active_clients, sla_uptime_pct",
                table_names=["q1_q4_regional_performance"],
            ),
            DeckSourceItem(
                source_id="src-demo-note",
                filename="User Prompt & Brief",
                source_type="text",
                char_count=215,
                excerpt="Susun Board Review Q4 FY2026 dari data Excel performa regional B2B. Soroti pertumbuhan Cloud & Cybersecurity serta penurunan margin Sumatera untuk keputusan alokasi CapEx Q1 2027.",
            ),
        ],
        raw_corpus=(
            "=== USER BRIEF ===\nSusun Board Review Q4 FY2026 dari data Excel performa regional B2B. "
            "Soroti pertumbuhan Cloud & Cybersecurity serta penurunan margin Sumatera untuk keputusan alokasi CapEx Q1 2027."
        ),
        tables=demo1_tables,
        discussion=[
            DiscussionMessage(
                msg_id="msg-d1-1",
                role="assistant",
                content=(
                    "Saya sudah mengindeks dataset `q1_q4_regional_performance` (24 baris, Q1–Q4 2026) ke DuckDB. "
                    "Total revenue FY 2026 mencapai **Rp 718,70 Miliar** (105,6% dari target Rp 680,50 Miliar). "
                    "Cloud & Sovereign DC tumbuh +64% YoY (Q1→Q4), sementara Sumatera mengalami penurunan gross margin dari 31,2% ke 28,9%.\n\n"
                    "Sebelum menyusun outline, sudut pandang mana yang ingin Anda tonjolkan untuk Direksi?"
                ),
                quick_replies=[
                    "Fokus keputusan CapEx Q1 2027 + mitigasi Sumatera",
                    "Bandingkan margin per lini produk secara tajam",
                    "Buat 8 slide super ringkas (Visual Crisp)",
                ],
                timestamp=now,
            ),
            DiscussionMessage(
                msg_id="msg-d1-2",
                role="user",
                content="Fokus keputusan CapEx Q1 2027 + mitigasi Sumatera, 8 slide dengan Action Titles tegas dalam Bahasa Indonesia.",
                timestamp=now,
            ),
            DiscussionMessage(
                msg_id="msg-d1-3",
                role="assistant",
                content="Siap! Brief sudah dikunci untuk BoD dengan fokus alokasi CapEx ke lini high-margin (Cloud & SOC) serta turnaround SLA Sumatera. Outline 8 slide siap dibangun.",
                quick_replies=["Confirm & Build Outline"],
                timestamp=now,
            ),
        ],
        brief=LockedDeckBrief(
            audience="Board of Directors (BoD) & CFO",
            goal="Alokasi CapEx Q1 2027 & Rencana Turnaround Margin Sumatera",
            core_thesis="Pendapatan FY2026 melampaui target 105,6% (Rp 718,7M) didorong lonjakan Cloud & SOC, namun Sumatera butuh perbaikan SLA untuk menghentikan erosi margin.",
            data_angles=[
                "Pertumbuhan revenue Q1–Q4 (Rp 146,5M -> Rp 217,3M)",
                "Perbandingan gross margin antar lini produk (SOC 50,9% vs Private LTE 33,8%)",
                "Kesenjangan pencapaian target & SLA regional Sumatera",
            ],
            constraints=["Bahasa Indonesia eksekutif", "Action Titles wajib berbasis angka SQL", "Zero text clutter"],
            slide_count=8,
            density="balanced",
            output_language="id",
            currency="IDR",
            theme_id="navy-emerald",
            brand_color="#10B981",
            brand_name="Enterprise Analytics Office",
            confirmed=True,
        ),
        outline=[
            OutlineSlideItem(slide_number=1, layout="cover", action_title="Q4 FY2026 Enterprise Digital Performance & Alokasi CapEx 2027", objective="Executive framing", key_points=["Total Revenue Rp 718,7M (105,6% vs Target)", "Board Review — FY 2026"], chart_type="none"),
            OutlineSlideItem(slide_number=2, layout="kpi_grid", action_title="Pendapatan FY2026 Tembus Rp 718,7 Miliar (+48% Q1 ke Q4) dengan Margin Solid 40,2%", objective="Headline KPIs", key_points=["Total Revenue Rp 718,7M", "Pencapaian Target 105,6%", "Rata-rata Gross Margin 40,2%", "Klien Aktif Q4: 337 Enterprise"], chart_type="none"),
            OutlineSlideItem(slide_number=3, layout="chart_insight",
                mermaid_diagram="", action_title="Pertumbuhan Kuartalan Terakselerasi Konsisten dari Rp 146,5M (Q1) ke Rp 217,3M (Q4)", objective="Quarterly trend", key_points=["Q4 tumbuh +48,3% dibanding Q1", "Gap positif vs target melebar di H2 2026"], chart_type="combo", sql_query="SELECT quarter, ROUND(SUM(revenue_idr_miliar), 2) AS revenue, ROUND(SUM(target_idr_miliar), 2) AS target FROM q1_q4_regional_performance GROUP BY quarter ORDER BY quarter"),
            OutlineSlideItem(slide_number=4, layout="chart_insight",
                mermaid_diagram="", action_title="Jabodetabek Menyumbang 48,6% Total Revenue, Sementara Kalimantan Tumbuh Tercepat", objective="Regional mix", key_points=["Jabodetabek Rp 349,2M", "Kalimantan & Sulawesi naik +79% Q1->Q4", "Sumatera tertinggal 10% di bawah target"], chart_type="waterfall", sql_query="SELECT region, ROUND(SUM(revenue_idr_miliar), 2) AS total_revenue FROM q1_q4_regional_performance GROUP BY region ORDER BY total_revenue DESC"),
            OutlineSlideItem(slide_number=5, layout="chart_insight",
                mermaid_diagram="", action_title="Cybersecurity SOC (50,9%) & Cloud DC (46,9%) Jadi Mesin Margin Tertinggi", objective="Product profitability", key_points=["SOC & Cloud menghasilkan margin 12–17 bps di atas Private LTE", "Kapasitas upsell ke base SD-WAN masih sangat besar"], chart_type="bar", sql_query="SELECT product_line, ROUND(AVG(gross_margin_pct), 2) AS avg_margin FROM q1_q4_regional_performance GROUP BY product_line ORDER BY avg_margin DESC"),
            OutlineSlideItem(slide_number=6, layout="matrix_2x2", action_title="Diagnosa Sumatera: Penurunan SLA (99,74%) Memicu Tekanan Margin & Penalti", objective="Root cause & fix", key_points=["SLA turun 10 bps sepanjang 2026", "Rekomendasi ring-fencing backup fiber & automasi NOC"], chart_type="none"),
            OutlineSlideItem(slide_number=7, layout="process_chevron", action_title="Roadmap Eksekusi 90 Hari: Realokasi 65% CapEx ke Cloud/SOC & Stabilisasi Sumatera", objective="90-day plan", key_points=["Hari 1-30: Audit SLA Sumatera & paket bundling SOC", "Hari 31-60: Ekspansi rak Cloud Tier-3", "Hari 61-90: Review margin Q1 2027"], chart_type="none"),
            OutlineSlideItem(slide_number=8, layout="executive_takeaways", action_title="Keputusan Direksi yang Diminta untuk Kick-Off Q1 2027", objective="Board approval", key_points=["Setujui alokasi CapEx Cloud/SOC sebesar 65%", "Mandatkan Task Force SLA Sumatera target >= 99,90%", "Terapkan insentif cross-sell SOC untuk tim akun Jabodetabek"], chart_type="none"),
        ],
        slides=[
            DeckSlide(
                slide_number=1,
                layout="cover",
                kicker="BOARD OF DIRECTORS REVIEW · FY 2026",
                action_title="Enterprise Digital Revenue Tembus Rp 718,7 Miliar — Strategi Alokasi CapEx 2027",
                subtitle="Analisis Terverifikasi DuckDB SQL lintas 5 Regional & 4 Lini Solusi B2B",
                bullets=["Disusun untuk Board of Directors & CFO", "Sumber: FY2026_Enterprise_Revenue_Synthetic.xlsx (24 agregasi kuartalan)"],
                speaker_notes="Buka presentasi dengan menegaskan bahwa seluruh angka di deck ini dihitung langsung oleh DuckDB SQL tanpa pembulatan manual.",
                source_note="DuckDB Gold Table: q1_q4_regional_performance",
                hero_image_data_url=demo1_cover_url,
                hero_image_prompt=demo1_cover_prompt,
                hero_image_style="cinematic_photo",
                visual_caption="Executive Board Review · Enterprise Analytics Office",
            ),
            DeckSlide(
                slide_number=2,
                layout="kpi_grid",
                kicker="01 · HEADLINE PERFORMANCE",
                action_title="Pendapatan FY2026 Melampaui Target 105,6% dengan Momentum Q4 Tertinggi Sepanjang Tahun",
                subtitle="Ringkasan empat indikator utama dari 24 baris performa kuartalan regional",
                kpi_cards=[
                    {"label": "Total Revenue FY2026", "value": "Rp 718,7M", "delta": "+5,6% vs Target Rp 680,5M"},
                    {"label": "Pertumbuhan Q1 → Q4", "value": "+48,3%", "delta": "Rp 146,5M menjadi Rp 217,3M"},
                    {"label": "Rata-Rata Gross Margin", "value": "40,2%", "delta": "Tertinggi: SOC 50,9%"},
                    {"label": "Klien Enterprise Aktif Q4", "value": "337 Akun", "delta": "+41,6% dibanding Q1 (238)"},
                ],
                bullets=[
                    "Semua lini kecuali Private LTE Sumatera berhasil melampaui target kuartalan di H2 2026.",
                    "Kombinasi Cloud & Cybersecurity kini menyumbang margin bruto terbesar per rupiah investasi.",
                ],
                speaker_notes="Soroti bahwa pertumbuhan tidak hanya datang dari volume akun, tetapi juga perbaikan kualitas margin di H2.",
                source_note="DuckDB Verified SQL Aggregation",
            ),
            DeckSlide(
                slide_number=3,
                layout="chart_insight",
                mermaid_diagram="",
                kicker="02 · TRAJEKTORI KUARTALAN",
                action_title="Momentum Kuartalan Menguat Setiap Kuartal: Q4 Mencapai Rp 217,3 Miliar (109,5% Target)",
                key_metric_label="Surplus Q4 vs Target",
                key_metric_value="+Rp 18,8M",
                chart_type="combo",
                chart_title="Revenue vs Target Kuartalan (Miliar IDR)",
                chart_unit="Miliar IDR",
                chart_series=[
                    {"label": "Q1 2026", "value": 146.5, "secondary_value": 144.0},
                    {"label": "Q2 2026", "value": 166.8, "secondary_value": 158.0},
                    {"label": "Q3 2026", "value": 188.1, "secondary_value": 175.5},
                    {"label": "Q4 2026", "value": 217.3, "secondary_value": 198.5},
                ],
                bullets=[
                    "Akselerasi QoQ meningkat dari +13,9% (Q2) menjadi +15,5% (Q4) seiring penutupan kontrak multi-tahun.",
                    "Selisih positif terhadap target melebar 7,5x lipat dari +Rp 2,5M di Q1 menjadi +Rp 18,8M di Q4.",
                    "Run-rate Q4 (Rp 869M annualized) memberi ruang realistis untuk target FY2027 sebesar Rp 900M+.",
                ],
                speaker_notes="Jelaskan kurva revenue yang konsisten berada di atas garis target sejak Q1.",
                source_note="Sumber: Data Kinerja Regional FY 2026",
                sql_provenance="SUM(revenue_idr_miliar), SUM(target_idr_miliar) GROUP BY quarter",
                verification_badge="sql_verified",
                takeaway_callout="Akselerasi Q4 (+48,3% vs Q1) memvalidasi strategi ekspansi H2 dan paket multi-tahun.",
                highlight_label="Q4 2026",
                series_names=["Revenue (Rp M)", "Target (Rp M)"],
            ),
            DeckSlide(
                slide_number=4,
                layout="chart_insight",
                mermaid_diagram="",
                kicker="03 · KONTRIBUSI REGIONAL",
                action_title="Jabodetabek Menopang 48,6% Revenue, Sementara Kalimantan-Sulawesi Tumbuh Tercepat (+79%)",
                key_metric_label="Gap Target Sumatera",
                key_metric_value="-Rp 7,5M",
                chart_type="waterfall",
                chart_title="Total Revenue FY2026 per Regional (Miliar IDR)",
                chart_unit="Miliar IDR",
                chart_series=[
                    {"label": "Jabodetabek", "value": 349.2},
                    {"label": "Jawa Barat & Tengah", "value": 112.4},
                    {"label": "Kalimantan & Sulawesi", "value": 102.7},
                    {"label": "Jawa Timur & Bali", "value": 87.9},
                    {"label": "Sumatera", "value": 66.5},
                ],
                bullets=[
                    "Jabodetabek mencetak Rp 349,2M (SD-WAN Rp 193,9M + Cloud DC Rp 155,3M) dengan SLA >= 99,94%.",
                    "Kalimantan & Sulawesi melonjak dari Rp 18,9M (Q1) ke Rp 33,8M (Q4) berkat proyek Private LTE tambang.",
                    "Sumatera menjadi satu-satunya regional di bawah target tahunan (Rp 66,5M vs Rp 74,0M).",
                ],
                speaker_notes="Arahkan diskusi pada ketimpangan performa Sumatera dibanding Kalimantan meski keduanya menjual Private LTE.",
                source_note="Sumber: Data Kinerja Regional FY 2026",
                sql_provenance="SUM(revenue_idr_miliar) GROUP BY region",
                verification_badge="sql_verified",
                takeaway_callout="Jabodetabek menjadi jangkar 48,6% revenue sementara Kalimantan mencatat pertumbuhan tercepat.",
                highlight_label="Jabodetabek",
                series_names=["Revenue (Rp M)"],
            ),
            DeckSlide(
                slide_number=5,
                layout="chart_insight",
                mermaid_diagram="",
                kicker="04 · PROFITABILITAS PRODUK",
                action_title="Cybersecurity SOC (50,9%) & Cloud DC (46,9%) Menghasilkan Margin 13–17 Poin di Atas Private LTE",
                key_metric_label="Margin Tertinggi",
                key_metric_value="50,9%",
                chart_type="bar",
                chart_title="Rata-Rata Gross Margin per Lini Solusi (%)",
                chart_unit="%",
                chart_series=[
                    {"label": "Cybersecurity SOC", "value": 50.85},
                    {"label": "Cloud & Sovereign DC", "value": 46.85},
                    {"label": "Managed SD-WAN", "value": 38.41},
                    {"label": "Private LTE & IoT", "value": 33.64},
                ],
                bullets=[
                    "Bundling Cybersecurity SOC ke 88 klien SD-WAN Jabodetabek berpotensi menambah Rp 42M revenue bermargin 50%+.",
                    "Cloud & Sovereign DC mencatat peningkatan margin bertahap dari 44,2% (Q1) ke 49,4% (Q4) karena utilisasi rak.",
                    "Private LTE memerlukan disiplin seleksi site dan SLA agar biaya maintenance lapangan tidak menggerus margin.",
                ],
                speaker_notes="Gunakan grafik ini sebagai dasar rekomendasi pengalihan 65% CapEx baru ke Cloud dan SOC.",
                source_note="Verifikasi Sistem", sql_provenance="AVG(gross_margin_pct) GROUP BY product_line", verification_badge="sql_verified", takeaway_callout="Insight callout", highlight_label="Key Info", series_names=["A", "B"],
            ),
            DeckSlide(
                slide_number=6,
                layout="matrix_2x2",
                kicker="05 · DIAGNOSA & INTERVENSI",
                action_title="Turnaround Regional Sumatera: Pemulihan SLA ke >=99,90% Krusial Menghentikan Erosi Margin",
                left_column={
                    "title": "Akar Masalah Sumatera (Data FY2026)",
                    "items": [
                        "SLA Uptime merosot 4 kuartal beruntun: 99,84% (Q1) → 99,74% (Q4).",
                        "Gross margin tergerus dari 31,2% ke 28,9% akibat biaya kunjungan teknisi & kredit penalti.",
                        "Pertambahan klien stagnan (+4 akun sepanjang tahun vs +16 akun di Kalimantan).",
                    ],
                },
                right_column={
                    "title": "Rencana Intervensi Q1–Q2 2027",
                    "items": [
                        "Pasang redundant backhaul & monitoring prediktif pada 8 site penyumbang tiket tertinggi.",
                        "Terapkan batas minimum kontrak 36 bulan & standarisasi perangkat CPE lapangan.",
                        "Target pemulihan Q2 2027: SLA >= 99,90% dan margin kembali di atas 33,5%.",
                    ],
                },
                speaker_notes="Kontraskan kondisi saat ini di kiri dan paket aksi terukur di kanan.",
                source_note="DuckDB Regional Anomaly Slice: region = 'Sumatera'",
            ),
            DeckSlide(
                slide_number=7,
                layout="process_chevron",
                kicker="06 · RENCANA EKSEKUSI 90 HARI",
                action_title="Eksekusi Terukur 90 Hari: Ekspansi High-Margin & Stabilisasi Operasional Regional",
                timeline_items=[
                    {
                        "phase": "Hari 1–30 · Quick Wins & Audit",
                        "owner": "VP Engineering & Commercial",
                        "milestone": "Audit 8 site Sumatera, kunci paket bundling SD-WAN + SOC, dan rilis skema insentif cross-sell Q1.",
                    },
                    {
                        "phase": "Hari 31–60 · Deploy Kapasitas",
                        "owner": "Cloud & Network Ops",
                        "milestone": "Aktifkan ekspansi kapasitas Cloud & Sovereign DC Jabodetabek + upgrade redundancy backhaul Sumatera.",
                    },
                    {
                        "phase": "Hari 61–90 · Scale & Gate Review",
                        "owner": "CFO & Regional Directors",
                        "milestone": "Konversi 25 klien SD-WAN ke bundling SOC; evaluasi SLA Sumatera (>=99,90%) sebelum pencairan CapEx tahap 2.",
                    },
                ],
                speaker_notes="Tekankan mekanisme gate review di hari ke-90 agar CapEx terkendali.",
                source_note="Enterprise Governance Framework",
            ),
            DeckSlide(
                slide_number=8,
                layout="executive_takeaways",
                kicker="07 · KEPUTUSAN DIREKSI",
                action_title="Tiga Keputusan Strategis untuk Disetujui Direksi Hari Ini",
                key_metric_label="Proyeksi Revenue FY2027",
                key_metric_value="Rp 910M+",
                bullets=[
                    "SETUJUI alokasi 65% CapEx FY2027 untuk ekspansi Cloud & Sovereign DC serta otomasi platform Cybersecurity SOC.",
                    "MANDATKAN Task Force Pemulihan SLA Sumatera selama 60 hari dengan target wajib >= 99,90% & margin >= 33,5%.",
                    "LUNCURKAN program cross-sell SOC ke 151 akun SD-WAN aktif (Jabodetabek & Jawa) untuk mendorong margin korporat ke 43%.",
                ],
                speaker_notes="Tutup dengan meminta persetujuan eksplisit pada 3 butir keputusan di layar.",
                source_note="DeckArchitect Verified Decision Pack",
            ),
        ],
        quality_score=93,
        critique_notes=[
            "Seluruh 12 metrik utama terverifikasi 100% terhadap tabel DuckDB `q1_q4_regional_performance`.",
            "Semua 8 judul slide menggunakan Action Title berbasis insight & angka.",
            "Kepadatan teks memenuhi Smart Slide Guardrail (<= 3 bullet per slide).",
        ],
        memory_sources_used=["DuckDB Gold Analytics (q1_q4_regional_performance)"],
        llm_provider_used="demo_sandbox:duckdb_sql",
        created_at=now,
        updated_at=now,
    )

    # Demo 2: Upgraded Customer Cloud & AI Pitch Deck showcasing v3.0 visual studio layouts!
    demo2_cover_prompt = (
        "Futuristic smart manufacturing facility connected with cobalt-blue private 5G telemetry streams, "
        "clean glass cloud command center, cinematic enterprise technology photography"
    )
    demo2_hero_prompt = (
        "Isometric editorial 3D illustration of sovereign hybrid cloud rack clusters linked to automated factory robotics "
        "and real-time AI edge sensors, cobalt blue and emerald accents"
    )
    demo2_case_prompt = (
        "Architectural technical blueprint of multi-plant industrial private LTE network topology with redundant fiber rings, "
        "edge compute nodes, and zero-downtime failover"
    )
    demo2_cover_url, _ = _safe_visual(
        demo2_cover_prompt,
        style="cinematic_photo",
        brand_hex="#2563EB",
        dark_mode=True,
        customer_industry="Manufacturing & Smart Industry",
    )
    demo2_hero_url, _ = _safe_visual(
        demo2_hero_prompt,
        style="editorial_3d",
        brand_hex="#2563EB",
        dark_mode=False,
        customer_industry="Manufacturing & Smart Industry",
    )
    demo2_case_url, _ = _safe_visual(
        demo2_case_prompt,
        style="architectural_blueprint",
        brand_hex="#2563EB",
        dark_mode=False,
        customer_industry="Manufacturing & Smart Industry",
    )

    demo2 = DeckProjectRecord(
        deck_id="deck-demo-smart-factory",
        user_id="demo-public",
        title="Customer Cloud & AI Pitch Deck — PT Nusantara Manufaktur",
        status="READY",
        sources=[
            DeckSourceItem(
                source_id="src-demo2-notes",
                filename="User Prompt & Brief",
                source_type="text",
                char_count=412,
                excerpt="Hasil meeting dengan CIO & Plant Head PT Nusantara Manufaktur (3 pabrik di Cikarang & Karawang). Masalah utama: downtime mesin produksi 14 jam/bulan karena Wi-Fi gudang putus-putus, ingin proposal Cloud AI + Private LTE/5G + Edge Telemetry, budget indikatif Rp 12-18M kontrak 36 bulan OpEx.",
            )
        ],
        raw_corpus=(
            "=== USER BRIEF ===\nHasil meeting dengan CIO & Plant Head PT Nusantara Manufaktur (3 pabrik di Cikarang & Karawang). "
            "Masalah utama: downtime mesin produksi 14 jam/bulan karena Wi-Fi gudang putus-putus (kerugian estimasi Rp 850 Juta/bulan), "
            "ingin proposal Sovereign Cloud, Edge AI Analytics, & Private LTE/5G Telemetry, budget indikatif Rp 12-18M kontrak 36 bulan skema OpEx. "
            "Pesaing utama menawarkan Wi-Fi 6E biasa yang lebih murah 30%."
        ),
        discussion=[
            DiscussionMessage(
                msg_id="msg-d2-1",
                role="assistant",
                content=(
                    "Saya sudah membaca catatan meeting PT Nusantara Manufaktur (3 pabrik Cikarang & Karawang). "
                    "Temuan kunci yang sangat kuat untuk bahan pitch:\n"
                    "- **Pain Point Finansial:** Downtime 14 jam/bulan menyebabkan kerugian ~Rp 850 Juta/bulan (**Rp 10,2 Miliar/tahun**).\n"
                    "- **Budget & Skema:** Rp 12–18 Miliar kontrak 36 bulan berbasis OpEx.\n"
                    "- **Tantangan Kompetitor:** Ada tawaran Wi-Fi 6E yang 30% lebih murah.\n\n"
                    "Sebelum saya susun outline slide, ada 2 hal penting yang ingin saya konfirmasi:"
                ),
                quick_replies=[
                    "Tonjolkan ROI & perbandingan TCO vs Wi-Fi 6E untuk CFO",
                    "Fokus arsitektur teknis Cloud AI & PoC 1 pabrik dulu",
                    "Gabungkan keduanya dalam 8 slide Executive Pitch",
                ],
                timestamp=now,
            ),
            DiscussionMessage(
                msg_id="msg-d2-2",
                role="user",
                content="Gabungkan keduanya dalam 8 slide Executive Pitch dengan Pricing Tiers OpEx dan Case Study manufaktur.",
                timestamp=now,
            ),
            DiscussionMessage(
                msg_id="msg-d2-3",
                role="assistant",
                content="Siap! Deck Customer Cloud & AI Pitch 8 slide selesai dibangun lengkap dengan Agenda Navigator, Hero Visual Split, Pricing Tiers 3 paket, dan Case Study Spotlight.",
                quick_replies=["Open Studio"],
                timestamp=now,
            ),
        ],
        brief=LockedDeckBrief(
            audience="CIO, CFO & Plant Operations Director",
            goal="Memenangkan persetujuan PoC & kontrak 36 bulan OpEx Cloud AI + Private LTE/5G",
            core_thesis="Kerugian downtime Rp 10,2M/tahun membuat Wi-Fi 6E murahan jauh lebih mahal secara TCO dibanding solusi Cloud AI & Private LTE/5G terkelola.",
            data_angles=[
                "Cost of Inaction: Rp 850 Juta/bulan vs biaya OpEx bulanan solusi",
                "Head-to-head reliabilitas & latency: Private LTE/5G vs Wi-Fi 6E",
                "Roadmap pilot 1 pabrik (Cikarang) tanpa mengganggu lini produksi",
            ],
            constraints=["Bahasa Indonesia eksekutif", "Sertakan skema OpEx 36 bulan"],
            slide_count=8,
            density="balanced",
            output_language="id",
            currency="IDR",
            theme_id="midnight-cobalt",
            brand_color="#2563EB",
            brand_name="Enterprise Solution Architecture",
            story_strategy="customer_pitch",
            customer_name="PT Nusantara Manufaktur",
            customer_industry="Manufacturing & Smart Industry",
            call_to_action="Setujui Pilot 60 Hari di Pabrik Cikarang Unit 1",
            recipe_id="commercial-solution-proposal",
            confirmed=True,
        ),
        outline=[
            OutlineSlideItem(slide_number=1, layout="cover", action_title="Transformasi Sovereign Cloud, Edge AI & Private 5G untuk 3 Pabrik", objective="Hook cover", key_points=["Zero-downtime industrial connectivity", "Kontrak OpEx 36 bulan"], chart_type="none"),
            OutlineSlideItem(slide_number=2, layout="agenda_navigator", action_title="Struktur Pembahasan Eksekutif & Target Keputusan Hari Ini", objective="Executive agenda", key_points=["Diagnosa Downtime", "Arsitektur Cloud AI", "Skema Harga", "Case Study & Pilot"], chart_type="none"),
            OutlineSlideItem(slide_number=3, layout="hero_visual_split", action_title="Mengapa Downtime Rp 10,2 Miliar/Tahun Butuh Fondasi Cloud AI + Private 5G", objective="Hero problem-solution visual", key_points=["Latency < 15ms", "SLA 99,95%", "Prediksi kerusakan mesin real-time"], chart_type="none"),
            OutlineSlideItem(slide_number=4, layout="architecture_diagram", action_title="Arsitektur Terpadu: Sensor Lantai Pabrik ke Sovereign AI Cloud", objective="Technical architecture", key_points=["Edge gateway", "Private 5G core", "AI predictive maintenance"], chart_type="none"),
            OutlineSlideItem(slide_number=5, layout="comparison_split", action_title="Perbandingan TCO 36 Bulan: Private 5G Terkelola vs Wi-Fi 6E Standar", objective="TCO differentiation", key_points=["Wi-Fi 6E rentan interferensi logam", "Private 5G menekan kerugian downtime 82%"], chart_type="none"),
            OutlineSlideItem(slide_number=6, layout="pricing_tiers", action_title="Tiga Opsi Investasi OpEx 36 Bulan yang Transparan & Skalabel", objective="Commercial pricing tiers", key_points=["Starter Pilot", "Growth Multi-Plant", "Enterprise Full AI"], chart_type="none"),
            OutlineSlideItem(slide_number=7, layout="case_study_spotlight", action_title="Studi Kasus Serupa: Penurunan Downtime 78% dalam 6 Bulan", objective="Proof point case study", key_points=["4 pabrik otomotif", "ROI 11 bulan", "SLA tercapai 99,96%"], chart_type="none"),
            OutlineSlideItem(slide_number=8, layout="executive_takeaways", action_title="Rekomendasi Langkah Berikutnya: Kick-Off Pilot 60 Hari Cikarang", objective="Decision CTA", key_points=["Validasi site survey", "Freeze KPI SLA", "Sign-off MoU pilot"], chart_type="none"),
        ],
        slides=[
            DeckSlide(
                slide_number=1,
                layout="cover",
                kicker="CUSTOMER CLOUD & AI PITCH · PT NUSANTARA MANUFAKTUR",
                action_title="Transformasi Smart Factory: Sovereign Cloud, Edge AI & Private 5G",
                subtitle="Menghilangkan Downtime 14 Jam/Bulan & Menghemat Rp 8,4 Miliar/Tahun di 3 Pabrik Cikarang–Karawang",
                bullets=[
                    "Disusun untuk CIO, CFO & Plant Operations Director",
                    "Skema Managed OpEx 36 Bulan dengan SLA End-to-End 99,95%",
                ],
                speaker_notes="Buka dengan angka Cost of Inaction Rp 10,2 Miliar/tahun agar diskusi berfokus pada ROI, bukan sekadar harga awal.",
                source_note="Briefing Discovery · PT Nusantara Manufaktur",
                verification_badge="doc_grounded",
                hero_image_data_url=demo2_cover_url,
                hero_image_prompt=demo2_cover_prompt,
                hero_image_style="cinematic_photo",
                visual_caption="Smart Manufacturing · Sovereign Cloud & Private 5G",
            ),
            DeckSlide(
                slide_number=2,
                layout="agenda_navigator",
                kicker="01 · AGENDA EKSEKUTIF",
                action_title="Empat Bab Strategis Menuju Persetujuan Pilot 60 Hari",
                subtitle="Alur diskusi 30 menit untuk Direksi Keuangan, TI, dan Operasional Pabrik",
                agenda_items=[
                    {"number": "01", "title": "Cost of Inaction & Urgensi Bisnis", "detail": "Akar masalah downtime 14 jam/bulan senilai Rp 850 Juta/bulan.", "duration": "5 mnt"},
                    {"number": "02", "title": "Solusi Cloud AI & Private 5G", "detail": "Arsitektur edge-to-cloud latency rendah dan perbandingan vs Wi-Fi 6E.", "duration": "10 mnt"},
                    {"number": "03", "title": "Opsi Komersial OpEx 36 Bulan", "detail": "Tiga paket investasi fleksibel sesuai cakupan 1–3 pabrik.", "duration": "8 mnt"},
                    {"number": "04", "title": "Bukti Case Study & Jadwal Pilot", "detail": "Benchmark industri manufaktur serta rencana kick-off Cikarang.", "duration": "7 mnt"},
                ],
                speaker_notes="Pastikan audiens setuju pada target akhir rapat: persetujuan PoC 60 hari di pabrik Cikarang Unit 1.",
                source_note="DeckArchitect Proposal Blueprint",
                verification_badge="doc_grounded",
            ),
            DeckSlide(
                slide_number=3,
                layout="hero_visual_split",
                kicker="02 · VALUE PROPOSITION",
                action_title="Menutup Celah Kerugian Rp 10,2 Miliar/Tahun dengan Konektivitas Deterministik & Edge AI",
                subtitle="Mengubah jaringan gudang yang rapuh menjadi platform otomasi industri berstandar misi-kritis",
                kpi_cards=[
                    {"label": "Target Reduksi Downtime", "value": "-78%", "delta": "14 jam → <3 jam/bln"},
                    {"label": "Latency End-to-End", "value": "<15 ms", "delta": "Deterministik 24x7"},
                    {"label": "Payback Period", "value": "11 Bln", "delta": "Basis OpEx 36 bulan"},
                ],
                bullets=[
                    "AI predictive telemetry mendeteksi anomali getaran & suhu mesin sebelum terjadi stop produksi.",
                    "Cakupan Private LTE/5G kebal interferensi rak baja dan pergerakan forklift berkecepatan tinggi.",
                    "Seluruh data produksi diproses di Sovereign Cloud domestik sesuai standar kepatuhan industri.",
                ],
                speaker_notes="Tekankan bagaimana solusi ini menggabungkan jaringan nirkabel deterministik dengan analitik AI prediktif.",
                source_note="Discovery Assessment · Cikarang & Karawang Plants",
                verification_badge="doc_grounded",
                hero_image_data_url=demo2_hero_url,
                hero_image_prompt=demo2_hero_prompt,
                hero_image_style="editorial_3d",
                visual_caption="Edge AI Telemetry & Sovereign Hybrid Cloud Fabric",
            ),
            DeckSlide(
                slide_number=4,
                layout="architecture_diagram",
                kicker="03 · ARSITEKTUR SOLUSI",
                action_title="Arsitektur Edge-to-Cloud Terpadu: Telemetri Real-Time Tanpa Mengganggu Lini Produksi",
                mermaid_diagram=(
                    "flowchart LR\n"
                    "  A[Sensor Mesin & PLC] --> B[Private 5G Radio & Core]\n"
                    "  B --> C[Edge AI Gateway]\n"
                    "  C --> D[Sovereign Hybrid Cloud]\n"
                    "  D --> E[Predictive Maintenance Dashboard]\n"
                    "  D --> F[SOC & NOC 24x7 Terkelola]"
                ),
                bullets=[
                    "Integrasi non-intrusif melalui industrial edge gateway (Modbus / OPC-UA / MQTT).",
                    "Pemisahan traffic OT & IT menjaga keamanan siber lantai pabrik dari ancaman ransomware.",
                    "Redundansi core ganda memastikan failover otomatis di bawah 500 milidetik.",
                ],
                speaker_notes="Jelaskan bahwa pemasangan tidak menghentikan mesin produksi karena berjalan paralel di atas spektrum terdedikasi.",
                source_note="Reference Industrial IoT Blueprint",
                verification_badge="catalog_grounded",
            ),
            DeckSlide(
                slide_number=5,
                layout="comparison_split",
                kicker="04 · PERBANDINGAN TCO",
                action_title="Mengapa Wi-Fi 6E yang 30% Lebih Murah Justru Berbiaya Lebih Tinggi dalam 36 Bulan",
                left_column={
                    "title": "Wi-Fi 6E Standar (Risiko Tinggi)",
                    "items": [
                        "Sinyal melemah & roaming putus di koridor rak logam dan area outdoor.",
                        "Membutuhkan 3x lebih banyak access point dan kabel untuk coverage setara.",
                        "Potensi downtime berulang tetap membebani biaya hingga Rp 25–30 Miliar / 3 tahun.",
                    ],
                },
                right_column={
                    "title": "Private LTE/5G + Edge AI (Terjamin SLA)",
                    "items": [
                        "Handover mulus tanpa putus untuk AGV, scanner, dan sensor mesin bergerak.",
                        "SLA end-to-end 99,95% termasuk monitoring NOC/SOC 24x7 dan penggantian perangkat.",
                        "Proyeksi penghematan downtime bersih hingga Rp 8,4 Miliar per tahun.",
                    ],
                },
                speaker_notes="Jawab langsung keberatan CFO soal penawaran kompetitor Wi-Fi 6E yang terlihat murah di depan.",
                source_note="36-Month TCO Modeling (Synthetic Benchmark)",
                verification_badge="doc_grounded",
            ),
            DeckSlide(
                slide_number=6,
                layout="pricing_tiers",
                kicker="05 · OPSI KOMERSIAL OPEX 36 BULAN",
                action_title="Tiga Paket Investasi Transparan Selaras Anggaran Rp 12–18 Miliar / 36 Bulan",
                subtitle="Seluruh harga indikatif sudah termasuk perangkat, instalasi, dan managed service 24x7",
                pricing_tiers=[
                    {
                        "name": "Pilot Starter",
                        "badge": "1 Pabrik",
                        "price": "Rp 3,9 M",
                        "period": "per tahun · OpEx",
                        "highlight": False,
                        "features": [
                            "Coverage Private LTE/5G Pabrik Cikarang Unit 1",
                            "Edge Telemetry Gateway untuk 25 mesin prioritas",
                            "Dashboard OEE & alerting downtime real-time",
                            "SLA Terkelola 99,90% & support jam kerja 24x7",
                        ],
                    },
                    {
                        "name": "Growth Multi-Plant",
                        "badge": "Direkomendasikan",
                        "price": "Rp 4,9 M",
                        "period": "per tahun · OpEx",
                        "highlight": True,
                        "features": [
                            "Seluruh 3 pabrik (Cikarang 1, 2 & Karawang)",
                            "Sovereign Hybrid Cloud + AI Predictive Maintenance",
                            "Integrasi penuh ERP/MES & alarm prediktif otomatis",
                            "SLA Terkelola 99,95% + engineer on-site prioritas",
                        ],
                    },
                    {
                        "name": "Enterprise Autonomous",
                        "badge": "Full AI Suite",
                        "price": "Rp 5,9 M",
                        "period": "per tahun · OpEx",
                        "highlight": False,
                        "features": [
                            "Semua fitur Growth + Private 5G Core redundant geo",
                            "Computer vision QA produk di 6 lini produksi",
                            "Managed OT/IT SOC 24x7 & audit kepatuhan tahunan",
                            "Dedicated Solution Architect & quarterly optimization",
                        ],
                    },
                ],
                speaker_notes="Arahkan rekomendasi ke paket Growth Multi-Plant (Rp 14,7M / 36 bulan) yang tepat di tengah anggaran Rp 12–18M.",
                source_note="Indicative Commercial Structuring (OpEx 36 Months)",
                verification_badge="catalog_grounded",
            ),
            DeckSlide(
                slide_number=7,
                layout="case_study_spotlight",
                kicker="06 · BUKTI IMPLEMENTASI INDUSTRI",
                action_title="Case Study Manufaktur Presisi: Downtime Turun 78% dalam 6 Bulan Pertama",
                case_study={
                    "client": "Produsen Komponen Otomotif Nasional (4 Pabrik, Jawa Barat)",
                    "industry": "Automotive & Discrete Manufacturing",
                    "challenge": "Konektivitas gudang & lini perakitan sering drop akibat interferensi mesin las dan struktur baja, menimbulkan kehilangan 16 jam produksi/bulan.",
                    "solution": "Deployment Private LTE/5G terpadu dengan Edge AI Telemetry dan Sovereign Cloud dashboard prediktif dalam 10 minggu tanpa henti produksi.",
                    "metrics": [
                        {"value": "-78%", "label": "Downtime Produksi"},
                        {"value": "99,96%", "label": "SLA Uptime Aktual"},
                        {"value": "11 Bln", "label": "Payback Period"},
                    ],
                    "quote": "Integrasi Edge AI di atas jaringan terdedikasi membuat tim pabrik mendeteksi potensi kerusakan bearing 48 jam lebih awal.",
                },
                speaker_notes="Gunakan studi kasus ini untuk menurunkan risiko yang dirasakan Plant Operations Director.",
                source_note="Synthetic Industrial Benchmark Case Study",
                verification_badge="doc_grounded",
                hero_image_data_url=demo2_case_url,
                hero_image_prompt=demo2_case_prompt,
                hero_image_style="architectural_blueprint",
                visual_caption="Multi-Plant Redundant Topology Blueprint",
            ),
            DeckSlide(
                slide_number=8,
                layout="executive_takeaways",
                kicker="07 · KEPUTUSAN & LANGKAH BERIKUTNYA",
                action_title="Kick-Off Pilot Terukur 60 Hari untuk Memvalidasi ROI Sebelum Ekspansi Penuh",
                key_metric_label="Target Penghematan Tahunan",
                key_metric_value="Rp 8,4M+",
                bullets=[
                    "SETUJUI pelaksanaan Site Survey RF & Audit OT di Pabrik Cikarang Unit 1 pada Minggu ke-1.",
                    "KUNCI indikator keberhasilan Pilot 60 Hari: latency <15ms, zero roaming drop, & reduksi downtime >=50%.",
                    "JADWALKAN review komersial paket Growth Multi-Plant bersama CFO & Procurement setelah gate pilot lolos.",
                ],
                speaker_notes="Tutup dengan tanggal konkret untuk site survey bersama tim plant engineering.",
                source_note="DeckArchitect Executive Decision Pack",
                verification_badge="doc_grounded",
            ),
        ],
        quality_score=94,
        critique_notes=[
            "Seluruh 4 layout visual baru v3.0 (agenda_navigator, hero_visual_split, pricing_tiers, case_study_spotlight) aktif dengan artwork studio.",
            "Rekomendasi komersial Rp 14,7M / 36 bulan tepat berada di rentang anggaran Rp 12–18M.",
            "Action Titles terfokus pada nilai bisnis ROI dan mitigasi downtime.",
        ],
        memory_sources_used=["Synthetic Proposal Blueprint (Manufacturing Cloud & AI)"],
        llm_provider_used="demo_sandbox:v3_studio",
        created_at=now,
        updated_at=now,
    )

    return [demo1, demo2]


def _ensure_demo_seeded(conn: sqlite3.Connection) -> None:
    count = conn.execute(
        "SELECT COUNT(*) FROM deck_projects WHERE user_id = 'demo-public'"
    ).fetchone()[0]
    if count > 0:
        # Ensure DuckDB file exists for demo1 even if duckdb_stores was cleared
        seed_demo_duckdb("deck-demo-q4-revenue")
        return

    for rec in _build_demo_decks():
        conn.execute(
            """
            INSERT OR REPLACE INTO deck_projects
            (deck_id, user_id, title, status, payload_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.deck_id,
                rec.user_id,
                rec.title,
                rec.status,
                json.dumps(rec.model_dump(mode="json"), ensure_ascii=False),
                rec.created_at,
                rec.updated_at,
            ),
        )
    conn.commit()


def save_duckdb_snapshot(deck_id: str, snapshot: list[dict[str, Any]]) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE deck_projects SET tables_snapshot_json = ? WHERE deck_id = ?",
            (json.dumps(snapshot, ensure_ascii=False), deck_id)
        )
        conn.commit()

def get_duckdb_snapshot(deck_id: str) -> list[dict[str, Any]] | None:
    with _connect() as conn:
        row = conn.execute("SELECT tables_snapshot_json FROM deck_projects WHERE deck_id = ?", (deck_id,)).fetchone()
        if row and row["tables_snapshot_json"]:
            try:
                return json.loads(row["tables_snapshot_json"])
            except Exception:
                return None
    return None

def list_decks(user_id: str, user_jwt: str | None = None) -> list[DeckProjectRecord]:
    if user_id != "demo-public":
        _sync_pull_user_decks(user_id, user_jwt)
    with _connect() as conn:
        if user_id == "demo-public":
            _ensure_demo_seeded(conn)
        rows = conn.execute(
            "SELECT payload_json FROM deck_projects WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()

    results: list[DeckProjectRecord] = []
    for row in rows:
        try:
            rec = DeckProjectRecord.model_validate(json.loads(row["payload_json"]))
            results.append(rec)
        except Exception:
            continue
    return results


def get_deck(deck_id: str, user_id: str, user_jwt: str | None = None) -> DeckProjectRecord | None:
    if user_id != "demo-public":
        _sync_pull_deck(deck_id, user_id, user_jwt)
    with _connect() as conn:
        if user_id == "demo-public":
            _ensure_demo_seeded(conn)
        row = conn.execute(
            "SELECT payload_json FROM deck_projects WHERE deck_id = ? AND user_id = ?",
            (deck_id, user_id),
        ).fetchone()
    if not row:
        return None
    rec = DeckProjectRecord.model_validate(json.loads(row["payload_json"]))
    from app.services.duckdb_engine import profile_deck_tables, ensure_deck_duckdb_hydrated
    try:
        live_tables = profile_deck_tables(deck_id)
    except Exception:
        live_tables = []
        
    if not live_tables:
        snap = get_duckdb_snapshot(deck_id)
        if snap:
            ensure_deck_duckdb_hydrated(deck_id, snap)
            live_tables = profile_deck_tables(deck_id)
            
    if live_tables:
        rec.tables = live_tables
    return rec


def save_deck(record: DeckProjectRecord, user_jwt: str | None = None) -> DeckProjectRecord:
    now = _now_iso()
    if not record.created_at:
        record.created_at = now
    record.updated_at = now

    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO deck_projects
            (deck_id, user_id, title, status, payload_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.deck_id,
                record.user_id,
                record.title,
                record.status,
                json.dumps(record.model_dump(mode="json"), ensure_ascii=False),
                record.created_at,
                record.updated_at,
            ),
        )
        conn.commit()

    _sync_push_deck(record, user_jwt)
    return record


def delete_deck(deck_id: str, user_id: str, user_jwt: str | None = None) -> bool:
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM deck_projects WHERE deck_id = ? AND user_id = ?",
            (deck_id, user_id),
        )
        conn.commit()
        deleted = cur.rowcount > 0
    if deleted:
        delete_deck_duckdb(deck_id)
        _sync_delete_deck(deck_id, user_id, user_jwt)
    return deleted


def compute_portfolio_metrics(decks: list[DeckProjectRecord]) -> DeckPortfolioMetrics:
    total = len(decks)
    ready = sum(1 for d in decks if d.status == "READY")
    total_slides = sum(len(d.slides) for d in decks)
    total_datasets = sum(len(d.tables) for d in decks)
    scores = [d.quality_score for d in decks if d.quality_score is not None]
    avg_score = round(sum(scores) / len(scores)) if scores else None
    return DeckPortfolioMetrics(
        total_decks=total,
        ready_decks=ready,
        total_slides_generated=total_slides,
        total_datasets_indexed=total_datasets,
        avg_quality_score=avg_score,
    )
