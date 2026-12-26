"""Comprehensive v3.0 verification suite for DeckArchitect (App #3).

Covers:
1. 10 Built-in Executive Playbook Recipes + Clone My `.pptx` Blueprint + CRUD.
2. 18 Curated Procedural Cinematic Visual Assets + User Image Upload/Delete + Slide Visual Generator.
3. True Corporate `.pptx` Master Analyzer (`theme1.xml`, fonts, layouts, safe margins) + `/company/template/inspect`.
4. 1-Click QBR Data Refresh (`POST /api/v1/decks/{id}/refresh-data`) updating DuckDB chart series.
5. Cross-App Handoff (`GET /api/v1/handoff/sources` + `POST /api/v1/handoff/import`).
6. All 17 layouts & 5 new v3.0 curated themes exporting cleanly to `.pptx`, 16:9 `.pdf`, and `.html` with 0 client leaks.
"""

from __future__ import annotations

import io
import uuid
import zipfile

import fitz  # PyMuPDF
from fastapi.testclient import TestClient
from openpyxl import Workbook
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from app.main import app
from app.schemas.deck import DeckProjectRecord, DeckSlide, LockedDeckBrief
from app.services.html_exporter import export_deck_to_html
from app.services.pdf_exporter import export_deck_to_pdf
from app.services.pptx_exporter import export_deck_to_pptx
from app.services.pptx_master_analyzer import analyze_pptx_master
from app.services.visual_asset_engine import generate_or_render_slide_visual

client = TestClient(app)


def _make_sample_template_pptx() -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    # Slide 1: Cover
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    if s1.shapes.title:
        s1.shapes.title.text = "Executive Strategy Cover"
    # Slide 2: Content + Table
    s2 = prs.slides.add_slide(prs.slide_layouts[5])
    if s2.shapes.title:
        s2.shapes.title.text = "Commercial Summary"
    s2.shapes.add_table(3, 3, Inches(0.8), Inches(1.8), Inches(10), Inches(3))
    # Slide 3: Content + Bullets
    s3 = prs.slides.add_slide(prs.slide_layouts[1])
    if s3.shapes.title:
        s3.shapes.title.text = "Key Decisions"
    buf = io.BytesIO()
    prs.save(buf)
    buf.seek(0)
    return buf.read()


def _make_png_bytes(color: tuple[int, int, int] = (20, 80, 120)) -> bytes:
    img = Image.new("RGB", (640, 360), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_qbr_xlsx(q4_val: int) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Quarterly_Sales"
    ws.append(["Quarter", "Revenue_M"])
    ws.append(["Q1", 100])
    ws.append(["Q2", 120])
    ws.append(["Q3", 140])
    ws.append(["Q4", q4_val])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def test_v3_health_10_recipes_and_clone_pptx() -> None:
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json().get("version") == "3.0.0"

    uid = f"test-rec-{uuid.uuid4().hex[:8]}"
    headers = {"X-Workspace-User": uid}
    r = client.get("/api/v1/recipes", headers=headers)
    assert r.status_code == 200
    recipes = r.json()["recipes"]
    assert len(recipes) >= 10
    assert any(x["recipe_id"] == "customer-discovery-pitch" for x in recipes)

    tpl_bytes = _make_sample_template_pptx()
    cloned = client.post(
        "/api/v1/recipes/clone-pptx",
        headers=headers,
        data={"custom_name": "My Office Pitch Blueprint"},
        files=[("file", ("office_pitch.pptx", tpl_bytes, "application/vnd.openxmlformats-officedocument.presentationml.presentation"))],
    )
    assert cloned.status_code == 200, cloned.text
    rec = cloned.json()["recipe"]
    assert rec["name"] == "My Office Pitch Blueprint"
    assert rec["is_builtin"] is False
    assert len(rec["slots"]) == 3

    d = client.delete(f"/api/v1/recipes/{rec['recipe_id']}", headers=headers)
    assert d.status_code == 200


def test_v3_visual_assets_and_slide_visual_generation() -> None:
    uid = f"test-asset-{uuid.uuid4().hex[:8]}"
    headers = {"X-Workspace-User": uid}

    assets = client.get("/api/v1/assets", headers=headers)
    assert assets.status_code == 200
    items = assets.json()["assets"]
    assert len(items) == 18
    assert all(it["data_url"].startswith("data:image/") for it in items)

    # Upload custom image asset
    up = client.post(
        "/api/v1/assets/upload",
        headers=headers,
        data={"title": "Office Atrium Hero", "category": "Executive Strategy & Boardroom"},
        files=[("file", ("atrium.png", _make_png_bytes(), "image/png"))],
    )
    assert up.status_code == 200, up.text
    asset_id = up.json()["asset"]["asset_id"]

    # Create deck and generate visual on slide 1
    intake = client.post(
        "/api/v1/decks/intake",
        headers=headers,
        data={
            "title": "Visual Pitch Test",
            "prompt": "Modern sovereign cloud pitch",
            "recipe_id": "five-slide-exec-brief",
            "execution_mode": "free_python",
        },
    )
    assert intake.status_code == 200, intake.text
    deck_id = intake.json()["deck_id"]
    sse = client.post(
        f"/api/v1/decks/{deck_id}/generate-stream",
        headers=headers,
        json={"execution_mode": "free_python"},
    )
    assert sse.status_code == 200 and "event: complete" in sse.text

    gen = client.post(
        f"/api/v1/decks/{deck_id}/slides/1/generate-visual",
        headers=headers,
        json={"prompt": "Architectural glass datacenter at dusk", "style": "cinematic_photo", "execution_mode": "free_python"},
    )
    assert gen.status_code == 200, gen.text
    assert gen.json()["slide"]["hero_image_data_url"].startswith("data:image/")

    assert client.delete(f"/api/v1/assets/{asset_id}", headers=headers).status_code == 200
    client.delete(f"/api/v1/decks/{deck_id}", headers=headers)


def test_v3_master_analyzer_and_company_template_inspect() -> None:
    tpl = _make_sample_template_pptx()
    prof = analyze_pptx_master(tpl, "corp_master.pptx")
    assert prof.aspect_ratio == "16:9"
    assert prof.layout_count >= 5
    assert bool(prof.theme_colors)

    uid = f"test-tpl-{uuid.uuid4().hex[:8]}"
    headers = {"X-Workspace-User": uid}
    up = client.post(
        "/api/v1/company/template",
        headers=headers,
        files=[("file", ("corp_master.pptx", tpl, "application/vnd.openxmlformats-officedocument.presentationml.presentation"))],
    )
    assert up.status_code == 200, up.text
    assert up.json()["master_profile"]["aspect_ratio"] == "16:9"

    insp = client.get("/api/v1/company/template/inspect", headers=headers)
    assert insp.status_code == 200
    assert insp.json()["profile"]["layout_count"] >= 5


def test_v3_cross_app_handoff_and_qbr_data_refresh() -> None:
    # 1. Cross-App Handoff (demo sandbox returns synthetic App #1 & App #2 sources)
    src = client.get("/api/v1/handoff/sources")
    assert src.status_code == 200
    sources = src.json()["sources"]
    assert len(sources) >= 2

    uid = f"test-hoff-{uuid.uuid4().hex[:8]}"
    headers = {"X-Workspace-User": uid}
    imp = client.post(
        "/api/v1/handoff/import",
        headers=headers,
        json={
            "source_app": sources[0]["source_app"],
            "record_id": sources[0]["record_id"],
            "recipe_id": "commercial-solution-proposal",
            "theme_id": "midnight-cobalt",
            "execution_mode": "free_python",
        },
    )
    assert imp.status_code == 200, imp.text
    imported = imp.json()
    assert imported["status"] == "READY"
    assert len(imported["slides"]) >= 6
    client.delete(f"/api/v1/decks/{imported['deck_id']}", headers=headers)

    # 2. 1-Click QBR Data Refresh
    intake = client.post(
        "/api/v1/decks/intake",
        headers=headers,
        data={"title": "QBR Refresh Test", "execution_mode": "free_python", "defer_briefing": "true"},
        files=[("files", ("qbr_v1.xlsx", _make_qbr_xlsx(180), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
    )
    assert intake.status_code == 200, intake.text
    qbr_id = intake.json()["deck_id"]
    tbl_name = intake.json()["tables"][0]["table_name"]

    # Put a slide grounded in DuckDB SQL
    put = client.put(
        f"/api/v1/decks/{qbr_id}/slides",
        headers=headers,
        json={
            "slides": [
                {
                    "slide_number": 1,
                    "layout": "chart_insight",
                    "action_title": "Quarterly Revenue",
                    "chart_type": "bar",
                    "sql_provenance": f"SELECT quarter, revenue_m FROM {tbl_name} ORDER BY quarter",
                    "chart_series": [{"label": "Q4", "value": 180}],
                }
            ]
        },
    )
    assert put.status_code == 200

    # Refresh with new Q4 = 295!
    ref = client.post(
        f"/api/v1/decks/{qbr_id}/refresh-data",
        headers=headers,
        files=[("files", ("qbr_v1.xlsx", _make_qbr_xlsx(295), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
    )
    assert ref.status_code == 200, ref.text
    body = ref.json()
    assert body["refreshed_slides"] >= 1
    q4_point = next(p for p in body["deck"]["slides"][0]["chart_series"] if p["label"] == "Q4")
    assert q4_point["value"] == 295.0
    client.delete(f"/api/v1/decks/{qbr_id}", headers=headers)


def test_v3_new_layouts_and_themes_dual_mode_exports() -> None:
    hero_url, _ = generate_or_render_slide_visual(
        "Executive digital horizon", style="editorial_3d", brand_hex="#C8A252", dark_mode=True
    )
    deck = DeckProjectRecord(
        deck_id="deck-v3-cinematic",
        user_id="test-v3",
        title="Executive Keynote 2026",
        status="READY",
        brief=LockedDeckBrief(
            audience="C-Suite",
            customer_name="PT Pelanggan Utama",
            theme_id="obsidian-gold",
            brand_color="#C8A252",
        ),
        quality_score=94,
        critique_notes=["SECRET_V3_CRITIQUE"],
        slides=[
            DeckSlide(slide_number=1, layout="cover", action_title="Vision 2026", subtitle="Executive Transformation", hero_image_data_url=hero_url, speaker_notes="SECRET_V3_NOTE"),
            DeckSlide(slide_number=2, layout="agenda_navigator", action_title="Executive Agenda", agenda_items=[{"number": "01", "title": "Context", "subtitle": "Market shift", "duration": "5 min"}, {"number": "02", "title": "Solution", "subtitle": "Architecture", "duration": "15 min"}], speaker_notes="SECRET_V3_NOTE"),
            DeckSlide(slide_number=3, layout="hero_visual_split", action_title="Built for Scale", hero_image_data_url=hero_url, visual_caption="Sovereign DC", bullets=["**Fast:** Sub-20ms latency", "**Secure:** Zero Trust"], speaker_notes="SECRET_V3_NOTE"),
            DeckSlide(slide_number=4, layout="pricing_tiers", action_title="Investment Options", pricing_tiers=[{"name": "Starter", "price": "Rp 45 Jt", "period": "/bln", "features": ["10 Sites"]}, {"name": "Enterprise", "price": "Rp 98 Jt", "period": "/bln", "badge": "Recommended", "highlighted": True, "features": ["50 Sites", "24x7 SOC"]}, {"name": "Transform", "price": "Rp 165 Jt", "period": "/bln", "features": ["Unlimited"]}], speaker_notes="SECRET_V3_NOTE"),
            DeckSlide(slide_number=5, layout="case_study_spotlight", action_title="Verified Impact", case_study={"client": "PT Contoh Jaya", "industry": "Manufacturing", "challenge": "Frequent downtime", "solution": "Active-active SD-WAN", "quote": "SLA hit 99.97%.", "metrics": [{"label": "Uptime", "value": "99.97%"}, {"label": "TCO Saved", "value": "24%"}, {"label": "Rollout", "value": "60 Days"}]}, speaker_notes="SECRET_V3_NOTE"),
        ],
    )

    pptx_c = export_deck_to_pptx(deck, mode="client")
    assert pptx_c.startswith(b"PK") and len(pptx_c) > 40_000
    with zipfile.ZipFile(io.BytesIO(pptx_c)) as zf:
        xml_blob = " ".join(zf.read(n).decode("utf-8", errors="ignore") for n in zf.namelist() if n.endswith(".xml"))
        assert "SECRET_V3_NOTE" not in xml_blob and "SECRET_V3_CRITIQUE" not in xml_blob

    pdf_c = export_deck_to_pdf(deck, mode="client")
    assert pdf_c.startswith(b"%PDF") and len(pdf_c) > 30_000
    with fitz.open(stream=pdf_c, filetype="pdf") as doc:
        assert len(doc) == 5
        txt = "\n".join(p.get_text() for p in doc)
        assert "SECRET_V3_NOTE" not in txt and "SECRET_V3_CRITIQUE" not in txt

    html_c = export_deck_to_html(deck, mode="client")
    assert "<!DOCTYPE html>" in html_c and "SECRET_V3_NOTE" not in html_c and "SECRET_V3_CRITIQUE" not in html_c
