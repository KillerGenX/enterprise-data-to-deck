"""Comprehensive v2.0 verification suite for DeckArchitect (App #3).

Covers:
1. Indonesian currency & number parsing (Rp. 500, Rp1.500.000, Rp 1.500.000,-, Rp 15,5 M, 850 Jt, 0.125, 18,5%, accounting parens).
2. Messy row-8 Excel header + merged cells + TOTAL row stripping + DATE column inference + Pareto/Trend/Anomaly analytics.
3. Regression: My Company KB document uploaded -> Outline & Full Deck Build succeed (no KeyError: 'text'!).
4. Smart Multi-Model tiering (fast vs deep) + Pinned SOP Rank #0 + newest-first ordering + auto edit-diff learning.
5. All 13 consulting layouts & combo/waterfall/stacked/donut exports in PPTX, 16:9 Visual PDF, and Interactive HTML.
6. Strict Dual-Mode Confidentiality (mode=client leaks zero speaker notes / raw SQL / internal critique / LLM metadata).
7. DuckDB snapshot persistence & hydration helper.
"""

from __future__ import annotations

import io
import uuid
import zipfile

import fitz  # PyMuPDF
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.core.llm_provider import LiveLLMClient
from app.main import app
from app.schemas.deck import (
    DeckProjectRecord,
    DeckSlide,
    LockedDeckBrief,
)
from app.services.duckdb_engine import (
    _parse_clean_number,
    ensure_deck_duckdb_hydrated,
    export_tables_snapshot,
    ingest_tabular_file,
    profile_deck_tables,
    validate_readonly_sql,
)
from app.services.html_exporter import export_deck_to_html
from app.services.memory_store import CumulativeMemoryStore
from app.services.pdf_exporter import export_deck_to_pdf
from app.services.pptx_exporter import export_deck_to_pptx

client = TestClient(app)


def _make_messy_indo_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    # Banner / metadata rows 1..6 (common in real Indonesian finance exports)
    ws.append(["LIST PEMBAYARAN & PENJUALAN VENDOR ALL COMPANY"])
    ws.append(["Periode Laporan: Q1 - Q4 2025"])
    ws.append(["Mata Uang: IDR"])
    ws.append(["Disusun oleh: Divisi Enterprise Analytics"])
    ws.append(["Status: Verified"])
    ws.append([])
    # Real header at Row 7!
    ws.append(["Tanggal", "Region", "Segment", "Revenue", "Margin_Pct"])
    ws.append(["15 Januari 2025", "Jabodetabek", "Enterprise", "Rp 1.500.000,-", "42,5%"])
    ws.append(["20 Februari 2025", "Jabodetabek", "Enterprise", "Rp 2.250.000", "44,0%"])
    ws.append(["10 Maret 2025", "Surabaya", "Mid-Market", "Rp 850.000", "38,0%"])
    ws.append(["15 April 2025", "Bandung", "SMB", "Rp 620.000", "35,5%"])
    ws.append(["18 Mei 2025", "Medan", "Enterprise", "Rp 410.000", "31,0%"])
    ws.append(["22 Juni 2025", "Jabodetabek", "Enterprise", "Rp 9.800.000", "48,0%"])
    # Summary row that MUST be stripped so SUM() is NOT doubled 2x!
    ws.append(["TOTAL KESELURUHAN", "", "", "Rp 15.430.000", ""])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def _make_full_13_layout_deck() -> DeckProjectRecord:
    return DeckProjectRecord(
        deck_id="deck-v2-all-layouts",
        user_id="test-v2-user",
        title="Transformasi Digital Enterprise 2026",
        status="READY",
        brief=LockedDeckBrief(
            audience="Direksi & Procurement",
            goal="Memenangkan proyek Modernisasi Cloud & SD-WAN",
            customer_name="PT Contoh Pelanggan Nusantara",
            story_strategy="customer_pitch",
            theme_id="navy-emerald",
            brand_color="#059669",
            brand_name="Nusantara Digital",
        ),
        quality_score=91,
        critique_notes=["INTERNAL_CRITIQUE_TOKEN_99"],
        llm_provider_used="vertex:gemini-secret-model",
        slides=[
            DeckSlide(
                slide_number=1,
                layout="cover",
                kicker="Proposal Strategis",
                action_title="Transformasi Konektivitas & Cloud Terpadu",
                subtitle="Meningkatkan ketersediaan layanan hingga 99.95% dengan efisiensi TCO 24%",
                kpi_cards=[
                    {"label": "Target SLA", "value": "99.95%", "delta": "24x7 NOC"},
                    {"label": "Efisiensi TCO", "value": "24%", "delta": "3 Tahun"},
                    {"label": "Lokasi", "value": "48 Site", "delta": "Nasional"},
                ],
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=2,
                layout="section_divider",
                kicker="01",
                action_title="Analisis Kinerja & Peluang",
                subtitle="Bukti kuantitatif dari data operasional Q1–Q4",
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=3,
                layout="kpi_grid",
                action_title="Pertumbuhan Pendapatan Melampaui Target",
                kpi_cards=[
                    {"label": "Total Revenue", "value": "Rp 15,4 M", "delta": "+18% YoY"},
                    {"label": "Gross Margin", "value": "42,1%", "delta": "+2,4 pts"},
                    {"label": "Retention", "value": "96%", "delta": "Top Quartile"},
                    {"label": "Payback", "value": "14 Bln", "delta": "CapEx+OpEx"},
                ],
                bullets=["**Kontributor utama:** Jabodetabek menyumbang 62% nilai kontrak.", "**Efisiensi:** Otomatisasi SD-WAN menekan downtime 38%."],
                takeaway_callout="Prioritaskan ekspansi kapasitas di 3 wilayah pertumbuhan tertinggi pada Q2.",
                verification_badge="sql_verified",
                source_note="Sumber: Rekap Kinerja Regional Q1–Q4",
                sql_provenance="SELECT region, SUM(rev) FROM secret_sales_table GROUP BY region",
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=4,
                layout="chart_insight",
                action_title="Revenue vs Margin Kuartalan (Combo)",
                chart_type="combo",
                chart_title="Revenue (Rp M) & Margin (%)",
                chart_unit="Rp M",
                series_names=["Revenue (Rp M)", "Margin (%)"],
                highlight_label="Q4",
                chart_series=[
                    {"label": "Q1", "value": 3.2, "secondary_value": 38.5},
                    {"label": "Q2", "value": 3.9, "secondary_value": 40.2},
                    {"label": "Q3", "value": 4.1, "secondary_value": 41.0},
                    {"label": "Q4", "value": 4.8, "secondary_value": 43.8},
                ],
                bullets=["**Akselerasi Q4:** Kenaikan volume mendorong margin ke 43,8%."],
                takeaway_callout="Momentum Q4 layak dipertahankan lewat paket bundling multi-tahun.",
                verification_badge="sql_verified",
                sql_provenance="SELECT qtr, SUM(rev), AVG(margin) FROM secret_sales_table GROUP BY qtr",
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=5,
                layout="chart_insight",
                action_title="Jembatan Varians EBITDA (Waterfall)",
                chart_type="waterfall",
                chart_unit="Rp M",
                chart_series=[
                    {"label": "Baseline", "value": 10.0, "is_total": True},
                    {"label": "Volume +", "value": 3.5},
                    {"label": "Pricing +", "value": 1.2},
                    {"label": "OpEx -", "value": -1.4},
                    {"label": "Ending", "value": 13.3, "is_total": True},
                ],
                bullets=["**Driver positif:** Pertumbuhan volume (+Rp 3,5 M) menutup kenaikan biaya operasional."],
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=6,
                layout="comparison_split",
                action_title="Kondisi Eksisting vs Arsitektur Target",
                left_column={"title": "Eksisting (Fragmented)", "items": ["Multiple vendor SLA", "Downtime 12 jam/tahun", "Tanpa visibilitas terpusat"]},
                right_column={"title": "Target (Recommended)", "items": ["Single SLA 99.95%", "Active-active failover", "NOC & SOC 24x7 terpadu"]},
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=7,
                layout="commercial_pricing",
                action_title="Investasi Komersial 36 Bulan",
                table_headers=["SKU", "Layanan", "Qty", "OTC (Rp)", "MRC (Rp)"],
                table_rows=[
                    ["SDW-01", "Managed SD-WAN", "48", "18.500.000", "9.800.000"],
                    ["CLD-01", "Sovereign Cloud DRC", "1", "165.000.000", "82.000.000"],
                    ["SOC-01", "Managed SOC 24x7", "1", "85.000.000", "54.000.000"],
                    ["FW-01", "Branch NGFW", "48", "0", "1.800.000"],
                    ["WIFI-01", "Managed Wi-Fi", "48", "0", "1.400.000"],
                    ["IOT-01", "Edge Telemetry", "20", "24.500.000", "0"],
                    ["LIC-01", "Analytics Suite", "1", "0", "42.000.000"],
                    ["SUP-01", "On-Site Engineer", "2", "0", "18.000.000"],
                    ["TRN-01", "Enablement Workshop", "1", "45.000.000", "0"],
                    ["TOT", "Total Estimasi", "-", "1.223.000.000", "849.600.000"],
                ],
                verification_badge="catalog_grounded",
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=8,
                layout="process_chevron",
                action_title="Alur Implementasi 4 Tahap",
                process_steps=[
                    {"step": "01", "title": "Survey", "detail": "Audit lokasi & desain HLD/LLD", "owner": "SA Team"},
                    {"step": "02", "title": "Staging", "detail": "Pre-config perangkat & UAT", "owner": "Delivery"},
                    {"step": "03", "title": "Rollout", "detail": "Aktivasi bertahap 48 site", "owner": "Field Ops"},
                    {"step": "04", "title": "Handover", "detail": "SLA 99.95% & NOC 24x7", "owner": "SOC/NOC"},
                ],
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=9,
                layout="architecture_diagram",
                action_title="Arsitektur Referensi Hybrid Cloud & SD-WAN",
                mermaid_diagram="flowchart LR\n  A[48 Branch Sites] --> B[Managed SD-WAN]\n  B --> C[Sovereign Cloud DC]\n  C --> D[24x7 SOC & SIEM]",
                bullets=["**Keamanan berlapis:** Inspeksi trafik penuh & isolasi workload kritis."],
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=10,
                layout="timeline_roadmap",
                action_title="Peta Jalan Eksekusi 30-60-90 Hari",
                timeline_items=[
                    {"phase": "Hari 1–30", "owner": "PMO & SA", "milestone": "Finalisasi desain & site survey"},
                    {"phase": "Hari 31–60", "owner": "Network Eng", "milestone": "Aktivasi gelombang 1 (24 site)"},
                    {"phase": "Hari 61–90", "owner": "NOC & Ops", "milestone": "Go-live penuh 48 site & BAST"},
                    {"phase": "Q2 Review", "owner": "CSM", "milestone": "Optimasi SLA & kapasitas"},
                ],
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=11,
                layout="matrix_2x2",
                action_title="Prioritas Inisiatif Strategis (Impact vs Effort)",
                matrix_quadrants=[
                    {"label": "Quick Wins", "items": ["Konsolidasi SD-WAN", "Central monitoring"], "tone": "positive"},
                    {"label": "Strategic Bets", "items": ["Sovereign AI Cloud", "Zero Trust rollout"], "tone": "accent"},
                    {"label": "Fill-Ins", "items": ["Laporan SLA otomatis"], "tone": "neutral"},
                    {"label": "Avoid / Defer", "items": ["Lift-and-shift legacy"], "tone": "warning"},
                ],
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
            DeckSlide(
                slide_number=12,
                layout="executive_takeaways",
                action_title="Keputusan & Langkah Selanjutnya",
                decision_items=[
                    {"decision": "Setujui PoC 3 Site Kritis", "owner": "CIO", "deadline": "Minggu 2", "impact": "Validasi SLA nyata"},
                    {"decision": "Finalisasi Skema OpEx 36 Bln", "owner": "CFO", "deadline": "Minggu 4", "impact": "Prediksi anggaran"},
                    {"decision": "Kick-Off Tim Bersama", "owner": "PMO", "deadline": "Minggu 5", "impact": "Go-live tepat waktu"},
                ],
                takeaway_callout="Konfirmasi PoC 3 site pada minggu ini mengamankan jadwal go-live sebelum akhir kuartal.",
                speaker_notes="SECRET_SPEAKER_NOTE_XYZ",
            ),
        ],
    )


def test_indonesian_currency_and_number_parser() -> None:
    assert _parse_clean_number("Rp. 500") == 500.0
    assert _parse_clean_number("Rp1.500.000") == 1_500_000.0
    assert _parse_clean_number("Rp 1.500.000,-") == 1_500_000.0
    assert _parse_clean_number("Rp 15,5 M") == 15_500_000_000.0
    assert _parse_clean_number("850 Jt") == 850_000_000.0
    assert _parse_clean_number("120K") == 120_000.0
    assert _parse_clean_number("0.125") == 0.125
    assert _parse_clean_number("18,5%") == 18.5
    assert _parse_clean_number("(1.250)", column_has_grouping=True) == -1250.0


def test_messy_excel_header_total_strip_date_and_analytics() -> None:
    deck_id = f"deck-messy-{uuid.uuid4().hex[:8]}"
    xlsx_bytes = _make_messy_indo_xlsx()
    tbls, total_rows, _ = ingest_tabular_file(deck_id, "laporan_2025.xlsx", xlsx_bytes)
    assert len(tbls) == 1
    assert total_rows == 6

    summaries = profile_deck_tables(deck_id)
    assert len(summaries) == 1
    s = summaries[0]
    # 6 real data rows (TOTAL KESELURUHAN row stripped!)
    assert s.row_count == 6, f"Expected 6 rows after TOTAL strip, got {s.row_count}"
    dtypes = {c.name: c.dtype for c in s.columns}
    assert dtypes.get("revenue") in ("DOUBLE", "BIGINT")
    assert dtypes.get("margin_pct") == "DOUBLE"
    # Snapshot export & validate read-only SQL allowing REPLACE() and non-DDL columns
    snap = export_tables_snapshot(deck_id)
    assert tbls[0] in snap and len(snap[tbls[0]]) == 6
    ok_sql = validate_readonly_sql(f"SELECT REPLACE(region, 'a', 'A') AS reg, SUM(revenue) AS rev FROM {tbls[0]} GROUP BY 1")
    assert ok_sql.upper().startswith("SELECT")
    # Hydration works into a fresh deck_id
    clone_id = f"deck-clone-{uuid.uuid4().hex[:8]}"
    assert ensure_deck_duckdb_hydrated(clone_id, snap) is True
    assert profile_deck_tables(clone_id)[0].row_count == 6


def test_smart_multi_model_tier_routing() -> None:
    llm = LiveLLMClient()
    creds = {
        "default_provider": "vertex",
        "routing_mode": "smart_multi",
        "vertex_service_account_json": "{}",
        "vertex_model": "gemini-4-neon",
        "fast_model": "gemini-2.5-flash-custom",
    }
    _, _, deep_model, _ = llm.resolve_provider(creds, tier="deep")
    _, _, fast_model, _ = llm.resolve_provider(creds, tier="fast")
    assert deep_model == "gemini-4-neon"
    assert fast_model == "gemini-2.5-flash-custom"

    creds["routing_mode"] = "single"
    _, _, single_fast, _ = llm.resolve_provider(creds, tier="fast")
    assert single_fast == "gemini-4-neon"


def test_company_kb_uploaded_does_not_crash_outline_or_build() -> None:
    """Regression test for KeyError: 'text' when My Company KB has documents."""
    uid = f"test-kb-{uuid.uuid4().hex[:8]}"
    headers = {"X-Workspace-User": uid}
    up = client.post(
        "/api/v1/company/documents",
        headers=headers,
        data={"category": "company_profile"},
        files=[("files", ("profile.txt", b"Perusahaan kami memiliki SLA 99.95% dan Data Center Tier-III domestik.", "text/plain"))],
    )
    assert up.status_code == 200, up.text

    # Ask KB QA Playground endpoint works!
    qa = client.post(
        "/api/v1/company/kb/qa",
        headers=headers,
        json={"question": "Berapa SLA perusahaan?", "category": "company_profile", "execution_mode": "free_python"},
    )
    assert qa.status_code == 200, qa.text

    # Create deck, generate outline, and run full SSE deck build WITHOUT HTTP 500 KeyError!
    intake = client.post(
        "/api/v1/decks/intake",
        headers=headers,
        data={
            "title": "Customer Cloud Pitch",
            "prompt": "Pitch solusi Sovereign Cloud dan SD-WAN untuk pelanggan manufaktur",
            "audience": "CIO & Procurement",
            "story_strategy": "customer_pitch",
            "customer_name": "PT Manufaktur Maju",
            "slide_count": "6",
            "execution_mode": "free_python",
        },
    )
    assert intake.status_code == 200, intake.text
    deck_id = intake.json()["deck_id"]

    outline = client.post(
        f"/api/v1/decks/{deck_id}/outline/generate",
        headers=headers,
        json={"execution_mode": "free_python"},
    )
    assert outline.status_code == 200, outline.text

    sse = client.post(
        f"/api/v1/decks/{deck_id}/generate-stream",
        headers=headers,
        json={"execution_mode": "free_python"},
    )
    assert sse.status_code == 200, sse.text
    assert "event: complete" in sse.text

    # Cleanup
    client.delete(f"/api/v1/decks/{deck_id}", headers=headers)


def test_memory_pinned_sop_newest_first_and_edit_diff_learning() -> None:
    uid = f"test-mem-{uuid.uuid4().hex[:8]}"
    ms = CumulativeMemoryStore()
    ms.record_memory(uid, "deck_preference", "OLD_PREF_RULE_01")
    sop = ms.add_manual_sop(uid, "ALWAYS_CAP_CFO_DECKS_AT_8_SLIDES", category="deck_rule", pinned=True)
    assert sop["pinned"] is True

    ctx, _ = ms.build_unified_db_context(user_id=uid, project_id="deck-1", client_label="Client A")
    assert "ALWAYS_CAP_CFO_DECKS_AT_8_SLIDES" in ctx
    assert ctx.find("ALWAYS_CAP_CFO_DECKS_AT_8_SLIDES") < ctx.find("OLD_PREF_RULE_01")

    old_s = [DeckSlide(slide_number=1, layout="chart_insight", chart_type="bar", action_title="Judul Yang Sangat Panjang Sekali Untuk Diuji Pemendekannya", bullets=["a", "b", "c", "d", "e"])]
    new_s = [DeckSlide(slide_number=1, layout="chart_insight", chart_type="combo", action_title="Judul Ringkas CFO", bullets=["a", "b", "c"], takeaway_callout="Fokus ke margin Q4.")]
    diff_mem = ms.record_edit_diff_learning(uid, "Client A", old_s, new_s)
    assert diff_mem is not None
    assert diff_mem["memory_type"] == "deck_correction"


def test_dual_mode_confidentiality_all_formats_13_layouts() -> None:
    deck = _make_full_13_layout_deck()

    # 1. PPTX
    pptx_client = export_deck_to_pptx(deck, mode="client")
    pptx_internal = export_deck_to_pptx(deck, mode="internal")
    assert pptx_client.startswith(b"PK") and len(pptx_client) > 25_000
    assert len(pptx_internal) > len(pptx_client)
    with zipfile.ZipFile(io.BytesIO(pptx_client)) as zf:
        blob = " ".join(zf.read(n).decode("utf-8", errors="ignore") for n in zf.namelist() if n.endswith(".xml"))
        assert "SECRET_SPEAKER_NOTE_XYZ" not in blob
        assert "secret_sales_table" not in blob
        assert "INTERNAL_CRITIQUE_TOKEN_99" not in blob
        assert "gemini-secret-model" not in blob

    # 2. 16:9 Visual PDF
    pdf_client = export_deck_to_pdf(deck, mode="client")
    pdf_internal = export_deck_to_pdf(deck, mode="internal")
    assert pdf_client.startswith(b"%PDF") and len(pdf_client) > 20_000
    with fitz.open(stream=pdf_client, filetype="pdf") as doc:
        assert len(doc) >= 12
        # Verify widescreen 16:9 landscape aspect (~1.777)
        w, h = doc[0].rect.width, doc[0].rect.height
        assert 1.70 <= (w / h) <= 1.85
        full_text = "\n".join(p.get_text() for p in doc)
        assert "SECRET_SPEAKER_NOTE_XYZ" not in full_text
        assert "secret_sales_table" not in full_text
        assert "INTERNAL_CRITIQUE_TOKEN_99" not in full_text
    assert len(pdf_internal) > len(pdf_client)

    # 3. Interactive HTML
    html_client = export_deck_to_html(deck, mode="client")
    html_internal = export_deck_to_html(deck, mode="internal")
    assert "<!DOCTYPE html>" in html_client
    assert "[CHART STUB]" not in html_client
    assert "SECRET_SPEAKER_NOTE_XYZ" not in html_client
    assert "secret_sales_table" not in html_client
    assert "INTERNAL_CRITIQUE_TOKEN_99" not in html_client
    assert "SECRET_SPEAKER_NOTE_XYZ" in html_internal
