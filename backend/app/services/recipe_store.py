"""Executive Playbook Recipe Store & PPTX Structure Cloner for DeckArchitect v3.0.

Provides:
- 10 curated built-in executive deck playbook recipes spanning all consulting themes
  and v3.0 narrative/visual layouts (`hero_visual_split`, `pricing_tiers`,
  `case_study_spotlight`, `agenda_navigator`, etc.).
- Per-user custom recipe CRUD backed by SQLite (`deck_recipes` table).
- `clone_recipe_from_pptx`: reverse-engineers slide layouts, chart hints, visual
  slots, narrative strategy, and theme tone from any uploaded `.pptx` deck.
"""

from __future__ import annotations

import io
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app.core.config import get_settings
from app.schemas.deck import (
    ChartType,
    DeckRecipe,
    RecipeSlideSlot,
    SlideLayoutType,
    StoryStrategy,
    ThemeId,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    settings = get_settings()
    settings.storage_db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.storage_db_path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS deck_recipes (
            recipe_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, recipe_id)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_deck_recipes_user ON deck_recipes (user_id, created_at DESC)")
    conn.commit()
    return conn


def _slot(
    num: int,
    layout: SlideLayoutType,
    role_title: str,
    guidance: str,
    default_chart: ChartType = "none",
    needs_visual: bool = False,
) -> RecipeSlideSlot:
    return RecipeSlideSlot(
        slide_number=num,
        layout=layout,
        role_title=role_title,
        guidance=guidance,
        default_chart=default_chart,
        needs_visual=needs_visual,
    )


# ==============================================================================
# 10 BUILT-IN EXECUTIVE PLAYBOOK RECIPES (ZERO PLACEHOLDER SLOTS)
# ==============================================================================
_BUILTIN_RECIPES: list[DeckRecipe] = [
    DeckRecipe(
        recipe_id="customer-discovery-pitch",
        name="Customer Discovery Pitch",
        category="Customer Pitch",
        description="Narrative-first cold pitch untuk VP/C-level: menggabungkan visual pembuka kuat, perbandingan masalah vs solusi, bukti studi kasus, opsi paket, dan langkah cepat 90 hari.",
        story_strategy="customer_pitch",
        recommended_theme="obsidian-gold",
        slide_count=8,
        is_builtin=True,
        clarification_questions=[
            "Siapa pengambil keputusan utama di pihak pelanggan (CEO, CIO, VP Ops, atau Procurement)?",
            "Apa 1–2 masalah operasional atau bisnis paling mendesak yang sedang ingin mereka selesaikan?",
            "Apakah ada target ROI, efisiensi biaya, atau benchmark waktu implementasi yang wajib ditonjolkan?",
            "Apakah Anda ingin menampilkan 3 tier harga (Starter/Enterprise/Transform) atau estimasi indikatif?",
        ],
        slots=[
            _slot(1, "cover", "Hook Cover & Value Promise", "Judul berdampak tinggi yang menyoroti hasil bisnis utama bagi pelanggan.", needs_visual=True),
            _slot(2, "agenda_navigator", "Executive Agenda & Context", "3–4 poin agenda yang mengunci relevansi pertemuan dalam 30 detik."),
            _slot(3, "hero_visual_split", "Why Change Now (Problem Framing)", "Visual hero editorial yang membingkai urgensi bisnis dan biaya status quo.", needs_visual=True),
            _slot(4, "comparison_split", "Current Friction vs Target State", "Perbandingan tajam kiri-kanan antara kondisi eksisting dan nilai tambah solusi."),
            _slot(5, "case_study_spotlight", "Proven Customer Proof Point", "Studi kasus terukur lengkap dengan tantangan, solusi, dan 3 metrik dampak nyata."),
            _slot(6, "pricing_tiers", "Flexible Engagement Options", "3 pilihan paket (Foundation, Growth/Recommended, Enterprise) agar mudah disetujui."),
            _slot(7, "timeline_roadmap", "30-60-90 Day Pilot to Scale", "Peta jalan implementasi cepat tanpa mengganggu operasional harian."),
            _slot(8, "executive_takeaways", "Agreed Next Steps & Discovery Gate", "3 keputusan konkret beserta PIC dan target jadwal tindak lanjut."),
        ],
    ),
    DeckRecipe(
        recipe_id="commercial-solution-proposal",
        name="Commercial Solution Proposal",
        category="Commercial Proposal",
        description="Proposal B2B lengkap dari visi bisnis, arsitektur teknis, bukti dampak, paket tiering, rincian BOQ/investasi komersial resmi, hingga roadmap implementasi.",
        story_strategy="customer_pitch",
        recommended_theme="navy-emerald",
        slide_count=10,
        is_builtin=True,
        clarification_questions=[
            "Berapa jumlah cabang/site/pengguna dan durasi kontrak (12/24/36 bulan) yang ditawarkan?",
            "Apakah harga harus merujuk langsung pada katalog produk resmi (OTC + MRC) yang sudah tersimpan?",
            "Apa standar SLA, keamanan, atau kepatuhan regulasi (UU PDP, ISO 27001, OJK) yang wajib dicantumkan?",
            "Apa target Call-to-Action penutup (PoC terbatas, tanda tangan MOU, atau persetujuan anggaran)?",
        ],
        slots=[
            _slot(1, "cover", "Proposal Cover & Client Value", "Cover proposal resmi dengan identitas pelanggan dan janji efisiensi terukur.", needs_visual=True),
            _slot(2, "agenda_navigator", "Proposal Structure & Executive Summary", "Navigasi isi proposal dari tantangan bisnis hingga struktur investasi."),
            _slot(3, "hero_visual_split", "Business Imperative & Scope Vision", "Narasi strategis yang menghubungkan kebutuhan pelanggan ke sasaran transformasi.", needs_visual=True),
            _slot(4, "architecture_diagram", "End-to-End Target Architecture", "Diagram Mermaid modular dari konektivitas/sumber data hingga keamanan dan analitik."),
            _slot(5, "comparison_split", "As-Is Bottlenecks vs Proposed Value", "Menjelaskan lompatan kapabilitas, SLA, dan efisiensi TCO secara berdampingan."),
            _slot(6, "case_study_spotlight", "Reference Deployment & Outcomes", "Bukti keberhasilan implementasi serupa pada industri yang relevan."),
            _slot(7, "pricing_tiers", "Solution Tiering Comparison", "Opsi paket bertingkat untuk memfasilitasi pilihan anggaran pelanggan."),
            _slot(8, "commercial_pricing", "Commercial BOQ & Investment Summary", "Tabel investasi komersial transparan (OTC, MRC, billing model) berbasis katalog resmi."),
            _slot(9, "timeline_roadmap", "Delivery, Migration & SLA Roadmap", "Tahapan survei, implementasi, UAT, go-live, dan handover operasional."),
            _slot(10, "executive_takeaways", "Commercial Approvals & Next Actions", "Ringkasan keputusan untuk CIO, CFO, dan Procurement beserta timeline tanda tangan."),
        ],
    ),
    DeckRecipe(
        recipe_id="executive-qbr-review",
        name="Quarterly Business Review (QBR)",
        category="Customer Success",
        description="Ulasan kuartalan berbasis data nyata untuk mempertahankan kontrak & ekspansi: KPI SLA, grafik combo & waterfall, rincian tabel, matriks prioritas, dan rencana kuartal depan.",
        story_strategy="qbr_success",
        recommended_theme="midnight-cobalt",
        slide_count=9,
        is_builtin=True,
        clarification_questions=[
            "Kuartal berapa yang sedang direview dan metrik SLA/adopsi apa yang paling krusial?",
            "Apakah terdapat insiden besar, kenaikan utilisasi, atau pencapaian target khusus kuartal ini?",
            "Inisiatif optimasi atau peluang ekspansi apa yang ingin didorong untuk kuartal berikutnya?",
        ],
        slots=[
            _slot(1, "cover", "QBR Executive Review Cover", "Sampul ulasan kuartalan yang merangkum periode, akun pelanggan, dan tema utama.", needs_visual=True),
            _slot(2, "agenda_navigator", "Review Agenda & Objectives", "Rangkuman alur evaluasi performa, analisis varians, dan rencana aksi kuartal depan."),
            _slot(3, "kpi_grid", "Quarterly Value & SLA Scorecard", "4 metrik utama: pencapaian SLA, utilisasi, nilai terwujud, dan tren kepuasan."),
            _slot(4, "chart_insight", "Growth & Target Performance (Combo)", "Grafik batang + garis membandingkan performa aktual vs target atau margin.", default_chart="combo"),
            _slot(5, "chart_insight", "Variance & Value Bridge (Waterfall)", "Jembatan perubahan metrik dari baseline kuartal lalu ke capaian terkini.", default_chart="waterfall"),
            _slot(6, "data_table", "Unit / Site Operational Breakdown", "Tabel ringkas performa per wilayah, unit bisnis, atau lini layanan."),
            _slot(7, "matrix_2x2", "Optimization & Risk Priority Matrix", "Pemetaan 2x2 mana quick wins optimasi dan area yang membutuhkan mitigasi."),
            _slot(8, "timeline_roadmap", "Next-Quarter Joint Action Plan", "Komitmen bersama 30-60-90 hari dengan pemilik aksi yang jelas."),
            _slot(9, "executive_takeaways", "Joint Commitments & Next Gate", "Kesepakatan operasional dan jadwal Executive Steering Review berikutnya."),
        ],
    ),
    DeckRecipe(
        recipe_id="cfo-board-finance",
        name="Board & CFO Financial Review",
        category="Board & Finance",
        description="Deck keuangan super presisi untuk Direksi & CFO: seluruh angka terverifikasi DuckDB SQL, jembatan varians EBITDA/margin, tabel segmen, dan keputusan alokasi modal.",
        story_strategy="board_review",
        recommended_theme="nordic-mono",
        slide_count=8,
        is_builtin=True,
        clarification_questions=[
            "Fokus utama rapat Direksi: kinerja pendapatan, efisiensi OpEx, perlindungan margin, atau proyeksi arus kas?",
            "Mata uang pelaporan dan satuan angka apa yang diinginkan (Rp Miliar, Rp Juta, atau USD)?",
            "Apa 2–3 keputusan anggaran atau mitigasi risiko yang wajib disetujui hari ini?",
        ],
        slots=[
            _slot(1, "cover", "Board Financial Readout Cover", "Cover formal ultra-bersih untuk sesi Direksi & Komite Keuangan.", needs_visual=True),
            _slot(2, "kpi_grid", "Financial Headline Scorecard", "4 angka kunci: Revenue, Gross Margin, EBITDA/Variance, dan Cash Efficiency."),
            _slot(3, "chart_insight", "Revenue vs Margin Trend (Combo)", "Perbandingan pertumbuhan skala bisnis terhadap kualitas profitabilitas.", default_chart="combo"),
            _slot(4, "chart_insight", "Variance Bridge Analysis (Waterfall)", "Uraian kuantitatif faktor pendorong positif dan penekan margin.", default_chart="waterfall"),
            _slot(5, "chart_insight", "Top Segment / Region Contribution", "Distribusi kontribusi utama per segmen atau produk.", default_chart="bar"),
            _slot(6, "data_table", "Portfolio Financial Detail Table", "Rincian numerik akurat untuk pemeriksaan silang Direksi."),
            _slot(7, "matrix_2x2", "Capital Allocation & Risk Matrix", "Prioritas investasi berdasarkan rasio dampak finansial terhadap risiko."),
            _slot(8, "executive_takeaways", "Board Resolutions & Sign-Off", "Daftar resolusi anggaran, PIC, tenggat waktu, dan dampak finansialnya."),
        ],
    ),
    DeckRecipe(
        recipe_id="cio-architecture-workshop",
        name="CIO Technical Architecture Workshop",
        category="Technical Architecture",
        description="Blueprint teknis untuk CIO, CTO, dan Enterprise Architect: transisi As-Is ke To-Be, diagram arsitektur end-to-end, alur integrasi, prioritas migrasi beban kerja, dan roadmap cutover.",
        story_strategy="technical_proposal",
        recommended_theme="corporate-dark",
        slide_count=9,
        is_builtin=True,
        clarification_questions=[
            "Sistem eksisting/legacy apa saja yang paling kritis dan wajib diintegrasikan atau dimigrasikan?",
            "Apa target non-fungsional utama (SLA uptime, RTO/RPO, latensi, zero-trust security, residency data)?",
            "Apakah audiens lebih memprioritaskan detail diagram integrasi atau strategi migrasi bertahap tanpa downtime?",
        ],
        slots=[
            _slot(1, "cover", "Architecture Workshop Cover", "Judul blueprint teknis yang langsung merujuk target reliabilitas & modernisasi.", needs_visual=True),
            _slot(2, "agenda_navigator", "Workshop Tracks & Scope", "Struktur diskusi teknis dari assessment hingga kesiapan operasional."),
            _slot(3, "hero_visual_split", "Modernization Drivers & Principles", "Prinsip desain arsitektur: ketahanan, keamanan, interoperabilitas, dan skalabilitas.", needs_visual=True),
            _slot(4, "comparison_split", "As-Is Bottlenecks vs To-Be Blueprint", "Perbandingan teknis arsitektur lama terhadap target desain baru."),
            _slot(5, "architecture_diagram", "Reference Target Architecture", "Diagram Mermaid end-to-end lintas layer jaringan, aplikasi, data, dan keamanan."),
            _slot(6, "process_chevron", "Integration, CI/CD & Cutover Flow", "4–5 tahap alur migrasi terkendali dengan gerbang validasi UAT & rollback."),
            _slot(7, "matrix_2x2", "Workload Migration Priority 2x2", "Pemetaan beban kerja: Quick Wins vs Mission-Critical Waves."),
            _slot(8, "timeline_roadmap", "Phased Rollout & Governance", "Jadwal migrasi bertahap, uji ketahanan DR, dan readiness checklist."),
            _slot(9, "executive_takeaways", "Architecture Decisions & ADR Actions", "Persetujuan prinsip teknis, PIC arsitek, dan jadwal design review."),
        ],
    ),
    DeckRecipe(
        recipe_id="five-slide-exec-brief",
        name="5-Slide Executive Decision Brief",
        category="Executive Brief",
        description="Format super padat Pyramid Principle (maks 10 menit rapat C-level): langsung ke angka inti, visual masalah, opsi perbandingan, dan keputusan yang diminta.",
        story_strategy="board_review",
        recommended_theme="editorial-ivory",
        slide_count=5,
        is_builtin=True,
        clarification_questions=[
            "Apa 1 keputusan terpenting yang harus keluar dari rapat 10–15 menit ini?",
            "Sebutkan 2 opsi utama yang sedang ditimbang (misalnya: Status Quo vs Inisiatif Baru, atau Build vs Buy).",
        ],
        slots=[
            _slot(1, "cover", "Executive Decision Title", "Judul singkat berupa kesimpulan utama (Pyramid Principle).", needs_visual=True),
            _slot(2, "kpi_grid", "Key Evidence at a Glance", "4 angka penentu paling relevan yang mendukung rekomendasi."),
            _slot(3, "hero_visual_split", "Core Insight & Strategic Trade-Off", "Visualisasi ringkas konteks pasar atau akar masalah utama.", needs_visual=True),
            _slot(4, "comparison_split", "Option A vs Recommended Path", "Perbandingan tegas dampak, risiko, biaya, dan kecepatan eksekusi."),
            _slot(5, "executive_takeaways", "Single Decision & Immediate Action", "Permintaan persetujuan eksplisit lengkap dengan PIC dan tenggat waktu."),
        ],
    ),
    DeckRecipe(
        recipe_id="product-launch-keynote",
        name="Keynote Product Vision Deck",
        category="Product & Keynote",
        description="Gaya keynote visual minimalis ala peluncuran produk modern: slide pembuka sinematik, pemisah bab kuat, visual split, alur nilai 4 langkah, studi kasus awal, dan pilihan paket.",
        story_strategy="customer_pitch",
        recommended_theme="terracotta-warm",
        slide_count=7,
        is_builtin=True,
        clarification_questions=[
            "Apa nama produk/inisiatif baru dan siapa segmen pengguna utama yang dituju?",
            "Apa 1 terobosan pembeda yang membuat solusi ini jauh lebih unggul dari alternatif lama?",
            "Apakah ada hasil pilot awal atau paket peluncuran (Early Access / Enterprise) yang ingin ditampilkan?",
        ],
        slots=[
            _slot(1, "cover", "Keynote Title & Bold Promise", "Pembuka sinematik dengan satu pesan visi yang mudah diingat.", needs_visual=True),
            _slot(2, "section_divider", "The Shift Happening Now", "Jeda dramatis untuk memperkenalkan perubahan besar di industri.", needs_visual=True),
            _slot(3, "hero_visual_split", "Introducing the New Standard", "Visual hero produk yang membedah pengalaman inti secara intuitif.", needs_visual=True),
            _slot(4, "process_chevron", "How It Works in 4 Steps", "Alur pemakaian sederhana dari onboarding hingga hasil nyata."),
            _slot(5, "case_study_spotlight", "Early Adopter Impact", "Cerita pengguna awal lengkap dengan metrik efisiensi terukur."),
            _slot(6, "pricing_tiers", "Launch Plans & Availability", "Opsi adopsi yang jelas dari pilot hingga deployment skala perusahaan."),
            _slot(7, "executive_takeaways", "Join the Launch & Call to Action", "Undangan aksi langsung (book demo, pilot, atau aktivasi early access)."),
        ],
    ),
    DeckRecipe(
        recipe_id="renewal-expansion-pitch",
        name="Account Renewal & Upsell Pitch",
        category="Customer Success",
        description="Menjaga perpanjangan akun sekaligus membuka peluang ekspansi: pembuktian nilai historis, studi kasus internal, grafik pertumbuhan pemakaian, opsi upgrade tier, dan roadmap lanjutan.",
        story_strategy="qbr_success",
        recommended_theme="forest-editorial",
        slide_count=8,
        is_builtin=True,
        clarification_questions=[
            "Pencapaian nilai bisnis atau penghematan nyata apa yang sudah dinikmati pelanggan selama masa kontrak berjalan?",
            "Produk tambahan atau peningkatan kapasitas (upsell/cross-sell) apa yang paling relevan ditawarkan?",
            "Apakah ada insentif multi-tahun atau target tanggal perpanjangan kontrak?",
        ],
        slots=[
            _slot(1, "cover", "Partnership Renewal & Growth Cover", "Merayakan kemitraan yang sudah berjalan dan peluang fase berikutnya.", needs_visual=True),
            _slot(2, "kpi_grid", "Value Delivered To Date", "4 bukti dampak terukur sepanjang periode kontrak saat ini."),
            _slot(3, "case_study_spotlight", "Internal Success Spotlight", "Highlight unit bisnis pelanggan yang paling merasakan dampak positif."),
            _slot(4, "chart_insight", "Adoption & Utilization Momentum", "Grafik batang tren peningkatan pemakaian layanan dari waktu ke waktu.", default_chart="bar"),
            _slot(5, "comparison_split", "Current Scope vs Expansion Value", "Menunjukkan manfaat tambahan jika mengaktifkan paket ekspansi."),
            _slot(6, "pricing_tiers", "Renewal & Upgrade Tiers", "Perbandingan opsi Renew Only, Recommended Expansion, dan Enterprise Multi-Year."),
            _slot(7, "timeline_roadmap", "Next-Year Value Realization Plan", "Target kuartalan pasca perpanjangan agar ROI terus naik."),
            _slot(8, "executive_takeaways", "Renewal Alignment & Milestones", "Konfirmasi paket pilihan, jadwal administrasi kontrak, dan kick-off ekspansi."),
        ],
    ),
    DeckRecipe(
        recipe_id="consulting-diagnostic",
        name="Strategic Diagnostic & Opportunity Map",
        category="Strategy & Consulting",
        description="Audit strategis ala konsultan manajemen: agenda terstruktur, scorecard temuan awal, grafik kontributor gap, matriks peluang 2x2, alur perbaikan, dan rencana transformasi 90 hari.",
        story_strategy="auto",
        recommended_theme="clean-slate",
        slide_count=9,
        is_builtin=True,
        clarification_questions=[
            "Area fungsi atau lini bisnis mana yang sedang didiagnosis (komersial, operasional, IT, atau rantai pasok)?",
            "Apa hipotesis awal penyebab utama bottleneck atau kebocoran nilai saat ini?",
            "Apakah data pendukung sudah mencakup metrik per unit/wilayah agar matriks peluang lebih tajam?",
        ],
        slots=[
            _slot(1, "cover", "Diagnostic Assessment Cover", "Judul hasil audit yang menonjolkan besarnya peluang perbaikan.", needs_visual=True),
            _slot(2, "agenda_navigator", "Diagnostic Scope & Methodology", "Ringkasan cakupan data, wawancara, dan kerangka evaluasi."),
            _slot(3, "kpi_grid", "Current-State Diagnostic Scorecard", "4 temuan kuantitatif paling kritis dari baseline operasional."),
            _slot(4, "chart_insight", "Opportunity Size by Segment", "Horizontal bar mengurutkan sumber gap atau potensi nilai terbesar.", default_chart="horizontal_bar"),
            _slot(5, "matrix_2x2", "Impact vs Feasibility Matrix", "Memisahkan Quick Wins berdampak cepat dari proyek transformasi jangka menengah."),
            _slot(6, "process_chevron", "Target Operating Model Redesign", "Alur proses baru yang memangkas hambatan dan mempercepat siklus kerja."),
            _slot(7, "comparison_split", "Legacy Practice vs Best-in-Class", "Kesenjangan kapabilitas kunci yang perlu ditutup."),
            _slot(8, "timeline_roadmap", "90-Day Transformation Wave Plan", "Rangkaian inisiatif gelombang pertama lengkap dengan target hasil."),
            _slot(9, "executive_takeaways", "Steering Decisions & Governance", "Persetujuan prioritas quick wins dan penunjukan sponsor perubahan."),
        ],
    ),
    DeckRecipe(
        recipe_id="investor-vc-seed",
        name="Executive Growth & Investor Narrative",
        category="Growth & Strategy",
        description="Cerita pertumbuhan & visi jangka panjang setara pitch investor/komite investasi: problem visual, pemisah visi, KPI traksi, grafik pertumbuhan area, studi kasus, arsitektur keunggulan, dan roadmap.",
        story_strategy="customer_pitch",
        recommended_theme="obsidian-gold",
        slide_count=10,
        is_builtin=True,
        clarification_questions=[
            "Berapa target pendanaan/investasi yang dibutuhkan dan akan dialokasikan untuk tonggak pencapaian apa saja?",
            "Metrik traksi terkuat apa yang ingin ditonjolkan (ARR, jumlah pelanggan, retensi, atau margin)?",
            "Apa keunggulan struktural (moat teknologi, distribusi, atau regulasi) yang sulit ditiru pesaing?",
        ],
        slots=[
            _slot(1, "cover", "Vision & Growth Narrative Cover", "Satu kalimat kuat yang mendefinisikan kategori dan ambisi pasar.", needs_visual=True),
            _slot(2, "hero_visual_split", "Market Pain & Timing Window", "Mengapa masalah ini besar, mendesak, dan momentumnya terjadi sekarang.", needs_visual=True),
            _slot(3, "section_divider", "Our Unfair Advantage", "Transisi tegas menuju solusi dan keunggulan pembeda.", needs_visual=True),
            _slot(4, "kpi_grid", "Traction & Unit Economics Snapshot", "4 metrik bukti adopsi, pertumbuhan, retensi, dan efisiensi modal."),
            _slot(5, "chart_insight", "Growth Trajectory Over Time (Area)", "Kurva pertumbuhan historis dan proyeksi berbasis data aktual.", default_chart="area"),
            _slot(6, "case_study_spotlight", "Flagship Customer Story", "Studi kasus nyata yang membuktikan product-market fit."),
            _slot(7, "architecture_diagram", "Platform & Defensive Moat", "Diagram arsitektur yang menggambarkan efek jaringan atau keunggulan teknologi."),
            _slot(8, "pricing_tiers", "Monetization & Expansion Model", "Struktur harga dan potensi perluasan nilai per pelanggan."),
            _slot(9, "timeline_roadmap", "12–18 Month Milestone Roadmap", "Penggunaan modal dan target pencapaian utama fase pertumbuhan berikutnya."),
            _slot(10, "executive_takeaways", "Investment Ask & Next Steps", "Ringkasan kebutuhan modal, alokasi strategis, dan jadwal tindak lanjut."),
        ],
    ),
]

_BUILTIN_MAP: dict[str, DeckRecipe] = {r.recipe_id: r for r in _BUILTIN_RECIPES}


# ==============================================================================
# CRUD OPERATIONS
# ==============================================================================
def list_recipes(user_id: str) -> list[DeckRecipe]:
    """Return all 10 built-in recipes plus any custom recipes owned by `user_id`."""
    results: list[DeckRecipe] = [r.model_copy(deep=True) for r in _BUILTIN_RECIPES]
    with _connect() as conn:
        rows = conn.execute(
            "SELECT payload_json FROM deck_recipes WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    for row in rows:
        try:
            data = json.loads(row["payload_json"])
            rec = DeckRecipe.model_validate(data)
            rec.is_builtin = False
            results.append(rec)
        except Exception:
            continue
    return results


def get_recipe(user_id: str, recipe_id: str) -> DeckRecipe | None:
    """Look up a recipe by ID (checks built-in catalog first, then user's SQLite store)."""
    rid = (recipe_id or "").strip()
    if not rid:
        return None
    if rid in _BUILTIN_MAP:
        return _BUILTIN_MAP[rid].model_copy(deep=True)
    with _connect() as conn:
        row = conn.execute(
            "SELECT payload_json FROM deck_recipes WHERE user_id = ? AND recipe_id = ?",
            (user_id, rid),
        ).fetchone()
    if not row:
        return None
    try:
        rec = DeckRecipe.model_validate(json.loads(row["payload_json"]))
        rec.is_builtin = False
        return rec
    except Exception:
        return None


def save_custom_recipe(user_id: str, recipe: DeckRecipe) -> DeckRecipe:
    """Persist a custom recipe into SQLite for `user_id`."""
    rec = recipe.model_copy(deep=True)
    if not rec.recipe_id or rec.recipe_id in _BUILTIN_MAP:
        slug = re.sub(r"[^a-z0-9]+", "-", (rec.name or "custom-recipe").lower()).strip("-")[:32]
        rec.recipe_id = f"custom-{slug}-{uuid.uuid4().hex[:6]}"
    rec.is_builtin = False
    rec.slide_count = len(rec.slots) if rec.slots else max(4, rec.slide_count)
    if not rec.created_at:
        rec.created_at = _now_iso()

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO deck_recipes (recipe_id, user_id, name, category, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, recipe_id) DO UPDATE SET
                name = excluded.name,
                category = excluded.category,
                payload_json = excluded.payload_json
            """,
            (
                rec.recipe_id,
                user_id,
                rec.name[:120],
                rec.category[:60],
                json.dumps(rec.model_dump(mode="json"), ensure_ascii=False),
                rec.created_at,
            ),
        )
        conn.commit()
    return rec


def delete_recipe(user_id: str, recipe_id: str) -> bool:
    """Delete a custom recipe owned by `user_id`. Built-in recipes cannot be deleted."""
    rid = (recipe_id or "").strip()
    if not rid or rid in _BUILTIN_MAP:
        return False
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM deck_recipes WHERE user_id = ? AND recipe_id = ?",
            (user_id, rid),
        )
        conn.commit()
        return cur.rowcount > 0


# ==============================================================================
# PPTX STRUCTURE CLONER (REVERSE-ENGINEERS LAYOUT, CHARTS, VISUALS & THEME)
# ==============================================================================
_PRICING_KEYWORDS = ("price", "pricing", "harga", "investasi", "otc", "mrc", "cost", "biaya", "tier", "paket", "sku", "total", "boq", "idr", "usd", "rp")
_TIMELINE_KEYWORDS = ("roadmap", "timeline", "phase", "fase", "quarter", "kuartal", "hari", "day", "week", "minggu", "jadwal", "milestone", "q1", "q2", "q3", "q4")
_AGENDA_KEYWORDS = ("agenda", "daftar isi", "contents", "outline", "overview", "ringkasan bahasan", "topik")
_CASE_KEYWORDS = ("case study", "studi kasus", "success story", "testimoni", "referensi", "bukti dampak", "hasil implementasi")
_ARCH_KEYWORDS = ("architecture", "arsitektur", "topology", "topologi", "ecosystem", "ekosistem", "integrasi", "blueprint", "network")
_MATRIX_KEYWORDS = ("matrix", "matriks", "2x2", "quadrant", "kuadran", "priorit")


def _infer_chart_type(xl_type: Any) -> ChartType:
    if xl_type is None:
        return "bar"
    name = str(xl_type).upper()
    if "PIE" in name or "DOUGHNUT" in name:
        return "donut"
    if "AREA" in name:
        return "area"
    if "LINE" in name:
        return "line"
    if "BAR_STACKED" in name:
        return "stacked_bar"
    if "COLUMN_STACKED" in name:
        return "stacked_bar"
    if "BAR_" in name:
        return "horizontal_bar"
    return "bar"


def _infer_theme_from_rgb(rgb_counts: list[tuple[int, int, int]]) -> ThemeId:
    """Heuristically map the dominant RGB accent/background colors of a PPTX to our 10 curated themes."""
    if not rgb_counts:
        return "navy-emerald"
    r, g, b = rgb_counts[0]
    brightness = (0.299 * r) + (0.587 * g) + (0.114 * b)
    if brightness < 60:
        if r > b + 20 and g > b:
            return "obsidian-gold"
        if b > r + 25:
            return "midnight-cobalt"
        return "corporate-dark"
    if g > r + 20 and g > b + 15:
        return "forest-editorial"
    if r > g + 35 and r > b + 35:
        return "terracotta-warm"
    if b > r + 25 and b > g + 10:
        return "navy-emerald"
    if brightness > 215:
        return "editorial-ivory"
    if abs(r - g) < 18 and abs(g - b) < 18:
        return "nordic-mono"
    return "clean-slate"


def _sample_dominant_theme_colors(prs: Presentation) -> ThemeId:
    colors: list[tuple[int, int, int]] = []
    for slide in list(prs.slides)[:5]:
        try:
            bg_fill = slide.background.fill
            if bg_fill.type is not None and hasattr(bg_fill, "fore_color") and bg_fill.fore_color.type is not None:
                rgb = bg_fill.fore_color.rgb
                colors.append((rgb[0], rgb[1], rgb[2]))
        except Exception:
            pass
        for shape in slide.shapes:
            try:
                if shape.fill.type is not None and hasattr(shape.fill, "fore_color") and shape.fill.fore_color.type is not None:
                    rgb = shape.fill.fore_color.rgb
                    # Skip pure white / pure black filler boxes
                    if not (rgb[0] > 245 and rgb[1] > 245 and rgb[2] > 245):
                        colors.append((rgb[0], rgb[1], rgb[2]))
            except Exception:
                continue
    if not colors:
        return "navy-emerald"
    # Prefer the most common sampled color
    bucket: dict[tuple[int, int, int], int] = {}
    for c in colors:
        key = (c[0] // 24 * 24, c[1] // 24 * 24, c[2] // 24 * 24)
        bucket[key] = bucket.get(key, 0) + 1
    top_colors = [k for k, _ in sorted(bucket.items(), key=lambda kv: kv[1], reverse=True)]
    return _infer_theme_from_rgb(top_colors)


def _extract_slide_title(slide: Any, fallback_num: int) -> str:
    try:
        if slide.shapes.title and slide.shapes.title.text and slide.shapes.title.text.strip():
            return re.sub(r"\s+", " ", slide.shapes.title.text.strip())[:80]
    except Exception:
        pass
    # Fall back to the highest/largest non-empty text shape
    candidates: list[tuple[float, str]] = []
    for sh in slide.shapes:
        if getattr(sh, "has_text_frame", False):
            txt = re.sub(r"\s+", " ", (sh.text_frame.text or "").strip())
            if txt and len(txt) >= 3:
                top_val = float(getattr(sh, "top", 0) or 0)
                candidates.append((top_val, txt[:80]))
    if candidates:
        candidates.sort(key=lambda x: x[0])
        return candidates[0][1]
    return f"Slide {fallback_num}"


def clone_recipe_from_pptx(
    user_id: str,
    filename: str,
    raw_bytes: bytes,
    custom_name: str = "",
) -> DeckRecipe:
    """Inspect a `.pptx` deck via `python-pptx` and save its inferred structure as a custom `DeckRecipe`."""
    if not raw_bytes:
        raise ValueError("File PPTX kosong.")
    try:
        prs = Presentation(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise ValueError(f"Gagal membaca file PPTX: {str(exc)[:180]}") from exc

    total_slides = len(prs.slides)
    if total_slides == 0:
        raise ValueError("File PPTX tidak memiliki slide.")

    slide_w = float(prs.slide_width or 12192000)
    slide_h = float(prs.slide_height or 6858000)
    slide_area = max(1.0, slide_w * slide_h)

    slots: list[RecipeSlideSlot] = []
    chart_count = 0
    pricing_count = 0
    arch_count = 0
    kpi_count = 0

    for idx, slide in enumerate(prs.slides, start=1):
        role_title = _extract_slide_title(slide, idx)
        all_text_parts: list[str] = []
        has_chart = False
        detected_chart: ChartType = "none"
        has_table = False
        table_text_blob = ""
        large_picture = False
        card_rects: list[tuple[float, float, float, float]] = []
        text_shape_count = 0

        for sh in slide.shapes:
            sh_w = float(getattr(sh, "width", 0) or 0)
            sh_h = float(getattr(sh, "height", 0) or 0)
            sh_left = float(getattr(sh, "left", 0) or 0)
            sh_top = float(getattr(sh, "top", 0) or 0)
            area_ratio = (sh_w * sh_h) / slide_area

            if getattr(sh, "has_chart", False):
                has_chart = True
                try:
                    detected_chart = _infer_chart_type(sh.chart.chart_type)
                except Exception:
                    detected_chart = "bar"

            if getattr(sh, "has_table", False):
                has_table = True
                try:
                    t_cells = [
                        (c.text or "").strip().lower()
                        for r in list(sh.table.rows)[:4]
                        for c in list(r.cells)[:6]
                    ]
                    table_text_blob += " " + " ".join(t_cells)
                except Exception:
                    pass

            if sh.shape_type == MSO_SHAPE_TYPE.PICTURE and area_ratio >= 0.08:
                large_picture = True

            if getattr(sh, "has_text_frame", False):
                txt = (sh.text_frame.text or "").strip()
                if txt:
                    all_text_parts.append(txt)
                    text_shape_count += 1

            # Track medium card-like shapes arranged across columns
            if (
                sh.shape_type in (MSO_SHAPE_TYPE.AUTO_SHAPE, MSO_SHAPE_TYPE.TEXT_BOX)
                and 0.03 <= area_ratio <= 0.38
                and sh_w > 0
                and sh_h > 0
            ):
                card_rects.append((sh_left / slide_w, sh_top / slide_h, sh_w / slide_w, sh_h / slide_h))

        joined_low = (" ".join(all_text_parts) + " " + table_text_blob).lower()
        word_count = len(re.findall(r"\S+", joined_low))

        # Horizontal card count (shapes occupying distinct horizontal slots)
        distinct_x_cols = len({round(r[0] * 4) for r in card_rects})
        has_3plus_cards = len(card_rects) >= 3 and distinct_x_cols >= 3
        has_2col_split = (
            any(r[0] < 0.35 and r[2] >= 0.25 for r in card_rects)
            and any(r[0] >= 0.45 and r[2] >= 0.25 for r in card_rects)
        )

        # Infer layout deterministically
        layout: SlideLayoutType
        c_type: ChartType = "none"
        needs_vis = False
        guidance = f"Adaptasi struktur slide '{role_title}' dari template sumber."

        if idx == 1:
            layout = "cover"
            needs_vis = True
            guidance = "Cover pembuka mengikuti hierarki judul utama & subjudul template."
        elif idx == total_slides and total_slides >= 3:
            layout = "executive_takeaways"
            guidance = "Penutup berisi keputusan kunci, pemilik aksi, dan langkah selanjutnya."
        elif has_chart:
            layout = "chart_insight"
            c_type = detected_chart if detected_chart != "none" else "bar"
            chart_count += 1
            guidance = f"Slide analitik berbasis grafik ({c_type}) yang didukung query data terverifikasi."
        elif has_table:
            if any(k in joined_low for k in _PRICING_KEYWORDS):
                layout = "commercial_pricing"
                pricing_count += 1
                guidance = "Tabel struktur harga/investasi komersial berbasis katalog atau penawaran."
            else:
                layout = "data_table"
                guidance = "Tabel data ringkas untuk perbandingan detail antar kategori/segmen."
        elif any(k in role_title.lower() for k in _AGENDA_KEYWORDS):
            layout = "agenda_navigator"
            guidance = "Daftar agenda/navigasi terstruktur untuk memandu alur diskusi."
        elif any(k in joined_low for k in _CASE_KEYWORDS) and (large_picture or word_count >= 25):
            layout = "case_study_spotlight"
            needs_vis = large_picture
            guidance = "Sorotan studi kasus pelanggan beserta tantangan, solusi, dan dampak terukur."
        elif any(k in joined_low for k in _ARCH_KEYWORDS) and not has_3plus_cards:
            layout = "architecture_diagram"
            arch_count += 1
            guidance = "Diagram alur/arsitektur solusi end-to-end berbasis Mermaid."
        elif any(k in joined_low for k in _MATRIX_KEYWORDS):
            layout = "matrix_2x2"
            guidance = "Matriks prioritas 2x2 untuk memetakan dampak vs kompleksitas."
        elif large_picture:
            layout = "hero_visual_split"
            needs_vis = True
            guidance = "Layout split visual hero + narasi eksekutif ringkas."
        elif has_3plus_cards:
            if any(k in joined_low for k in _PRICING_KEYWORDS):
                layout = "pricing_tiers"
                pricing_count += 1
                guidance = "Perbandingan 3 tier paket harga secara berdampingan."
            elif any(k in joined_low for k in _TIMELINE_KEYWORDS):
                layout = "timeline_roadmap"
                guidance = "Peta jalan bertahap lengkap dengan fase, owner, dan milestone."
            else:
                layout = "kpi_grid"
                kpi_count += 1
                guidance = "Kartu metrik KPI utama atau pilar nilai secara horizontal."
        elif has_2col_split:
            layout = "comparison_split"
            guidance = "Perbandingan dua kolom (As-Is vs To-Be atau Pro vs Kontra)."
        elif word_count <= 14 and text_shape_count <= 3:
            layout = "section_divider"
            needs_vis = True
            guidance = "Slide pemisah bab minimalis untuk memberi ritme presentasi."
        else:
            layout = "comparison_split" if idx % 2 == 0 else "process_chevron"
            guidance = "Penyusunan poin terstruktur mengikuti alur cerita slide asli."

        slots.append(
            _slot(
                idx,
                layout,
                role_title,
                guidance,
                default_chart=c_type,
                needs_visual=needs_vis,
            )
        )

    # Infer story_strategy
    story_strategy: StoryStrategy
    if chart_count >= 2 and pricing_count == 0:
        story_strategy = "board_review"
    elif arch_count >= 1 and pricing_count <= 1:
        story_strategy = "technical_proposal"
    elif kpi_count >= 1 and chart_count >= 1 and pricing_count == 0:
        story_strategy = "qbr_success"
    else:
        story_strategy = "customer_pitch"

    theme_id = _sample_dominant_theme_colors(prs)
    stem = Path(filename or "cloned_deck.pptx").stem
    clean_stem = re.sub(r"[_-]+", " ", stem).strip().title()
    final_name = (custom_name or f"Cloned: {clean_stem}").strip()[:90]

    recipe = DeckRecipe(
        recipe_id=f"custom-clone-{uuid.uuid4().hex[:8]}",
        name=final_name,
        category="Cloned PPTX",
        description=f"Struktur hasil kloning otomatis dari '{filename}' ({total_slides} slide, strategi {story_strategy}, tema {theme_id}).",
        story_strategy=story_strategy,
        recommended_theme=theme_id,
        slide_count=len(slots),
        is_builtin=False,
        clarification_questions=[
            f"Konten apa yang ingin Anda isi mengikuti alur {len(slots)} slide hasil kloning '{clean_stem}'?",
            "Apakah data/tabel pendukung sudah diunggah agar slot grafik terisi angka terverifikasi?",
            "Siapa target audiens utama agar gaya bahasa dan Action Title disesuaikan?",
        ],
        slots=slots,
        created_at=_now_iso(),
    )
    return save_custom_recipe(user_id, recipe)
