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
            "payload_json": record.model_dump(mode="json"),
            "created_at": record.created_at or _now_iso(),
            "updated_at": record.updated_at or _now_iso(),
        }
        with httpx.Client(timeout=8.0) as client:
            client.post(
                f"{settings.supabase_url.rstrip('/')}/rest/v1/deck_projects?on_conflict=deck_id",
                headers=headers,
                json=payload,
            )
    except Exception:
        pass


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


def _build_demo_decks() -> list[DeckProjectRecord]:
    now = _now_iso()

    # Demo 1: Full READY deck backed by a real DuckDB Medallion dataset!
    demo1_id = "deck-demo-q4-revenue"
    demo1_tables = seed_demo_duckdb(demo1_id)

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
            OutlineSlideItem(slide_number=3, layout="chart_insight", action_title="Pertumbuhan Kuartalan Terakselerasi Konsisten dari Rp 146,5M (Q1) ke Rp 217,3M (Q4)", objective="Quarterly trend", key_points=["Q4 tumbuh +48,3% dibanding Q1", "Gap positif vs target melebar di H2 2026"], chart_type="line", sql_query="SELECT quarter, ROUND(SUM(revenue_idr_miliar), 2) AS revenue, ROUND(SUM(target_idr_miliar), 2) AS target FROM q1_q4_regional_performance GROUP BY quarter ORDER BY quarter"),
            OutlineSlideItem(slide_number=4, layout="chart_insight", action_title="Jabodetabek Menyumbang 48,6% Total Revenue, Sementara Kalimantan Tumbuh Tercepat", objective="Regional mix", key_points=["Jabodetabek Rp 349,2M", "Kalimantan & Sulawesi naik +79% Q1->Q4", "Sumatera tertinggal 10% di bawah target"], chart_type="horizontal_bar", sql_query="SELECT region, ROUND(SUM(revenue_idr_miliar), 2) AS total_revenue FROM q1_q4_regional_performance GROUP BY region ORDER BY total_revenue DESC"),
            OutlineSlideItem(slide_number=5, layout="chart_insight", action_title="Cybersecurity SOC (50,9%) & Cloud DC (46,9%) Jadi Mesin Margin Tertinggi", objective="Product profitability", key_points=["SOC & Cloud menghasilkan margin 12–17 bps di atas Private LTE", "Kapasitas upsell ke base SD-WAN masih sangat besar"], chart_type="bar", sql_query="SELECT product_line, ROUND(AVG(gross_margin_pct), 2) AS avg_margin FROM q1_q4_regional_performance GROUP BY product_line ORDER BY avg_margin DESC"),
            OutlineSlideItem(slide_number=6, layout="comparison_split", action_title="Diagnosa Sumatera: Penurunan SLA (99,74%) Memicu Tekanan Margin & Penalti", objective="Root cause & fix", key_points=["SLA turun 10 bps sepanjang 2026", "Rekomendasi ring-fencing backup fiber & automasi NOC"], chart_type="none"),
            OutlineSlideItem(slide_number=7, layout="timeline_roadmap", action_title="Roadmap Eksekusi 90 Hari: Realokasi 65% CapEx ke Cloud/SOC & Stabilisasi Sumatera", objective="90-day plan", key_points=["Hari 1-30: Audit SLA Sumatera & paket bundling SOC", "Hari 31-60: Ekspansi rak Cloud Tier-3", "Hari 61-90: Review margin Q1 2027"], chart_type="none"),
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
                kicker="02 · TRAJEKTORI KUARTALAN",
                action_title="Momentum Kuartalan Menguat Setiap Kuartal: Q4 Mencapai Rp 217,3 Miliar (109,5% Target)",
                key_metric_label="Surplus Q4 vs Target",
                key_metric_value="+Rp 18,8M",
                chart_type="line",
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
                source_note="SQL: SUM(revenue_idr_miliar), SUM(target_idr_miliar) GROUP BY quarter",
            ),
            DeckSlide(
                slide_number=4,
                layout="chart_insight",
                kicker="03 · KONTRIBUSI REGIONAL",
                action_title="Jabodetabek Menopang 48,6% Revenue, Sementara Kalimantan-Sulawesi Tumbuh Tercepat (+79%)",
                key_metric_label="Gap Target Sumatera",
                key_metric_value="-Rp 7,5M",
                chart_type="horizontal_bar",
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
                source_note="SQL: SUM(revenue_idr_miliar) GROUP BY region",
            ),
            DeckSlide(
                slide_number=5,
                layout="chart_insight",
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
                source_note="SQL: AVG(gross_margin_pct) GROUP BY product_line",
            ),
            DeckSlide(
                slide_number=6,
                layout="comparison_split",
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
                layout="timeline_roadmap",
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

    # Demo 2: Interactive Stage 2 AI Discussion example so Demo users can experience the discussion flow!
    demo2 = DeckProjectRecord(
        deck_id="deck-demo-smart-factory",
        user_id="demo-public",
        title="Proposal Transformasi Smart Factory & Private 5G — PT Nusantara Manufaktur",
        status="DISCUSSING",
        sources=[
            DeckSourceItem(
                source_id="src-demo2-notes",
                filename="User Prompt & Brief",
                source_type="text",
                char_count=380,
                excerpt="Hasil meeting dengan CIO & Plant Head PT Nusantara Manufaktur (3 pabrik di Cikarang & Karawang). Masalah utama: downtime mesin produksi 14 jam/bulan karena Wi-Fi gudang putus-putus, ingin proposal Private LTE/5G + Edge Telemetry, budget indikatif Rp 12-18M kontrak 36 bulan OpEx.",
            )
        ],
        raw_corpus=(
            "=== USER BRIEF ===\nHasil meeting dengan CIO & Plant Head PT Nusantara Manufaktur (3 pabrik di Cikarang & Karawang). "
            "Masalah utama: downtime mesin produksi 14 jam/bulan karena Wi-Fi gudang putus-putus (kerugian estimasi Rp 850 Juta/bulan), "
            "ingin proposal Private LTE/5G + Edge Telemetry, budget indikatif Rp 12-18M kontrak 36 bulan skema OpEx. "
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
                    "Fokus arsitektur teknis Private 5G & PoC 1 pabrik dulu",
                    "Gabungkan keduanya dalam 8 slide Executive Pitch",
                ],
                timestamp=now,
            )
        ],
        brief=LockedDeckBrief(
            audience="CIO, CFO & Plant Operations Director",
            goal="Memenangkan persetujuan PoC & kontrak 36 bulan OpEx Private LTE/5G",
            core_thesis="Kerugian downtime Rp 10,2M/tahun membuat Wi-Fi 6E murahan jauh lebih mahal secara TCO dibanding Private LTE/5G terkelola.",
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
            theme_id="navy-emerald",
            brand_color="#10B981",
            brand_name="Enterprise Solution Architecture",
            confirmed=False,
        ),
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
        _sync_pull_user_decks(user_id, user_jwt)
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
    # Refresh live DuckDB table profiles if the local DuckDB file exists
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
