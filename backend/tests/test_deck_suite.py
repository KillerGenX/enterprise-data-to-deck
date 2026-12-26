"""End-to-End Test Suite for DeckArchitect v1.0 (Universal Data & Story -> Consulting Deck Studio).

Covers:
1. Public Demo Sandbox pre-seeded with real DuckDB dataset & Stage-2 Discussion deck.
2. Multi-user data isolation (`x-workspace-user` starts clean with 0 demo rows).
3. Universal Multi-Input Intake (Excel .xlsx multi-sheet + CSV + narrative prompt -> DuckDB Medallion Silver/Gold).
4. Strict Read-Only DuckDB SQL Guardrail (blocks DROP/DELETE/COPY, runs valid SELECT & NL-to-SQL).
5. Stage 2 Interactive AI Discussion + `deck_preference` AI Self-Learning persistence.
6. Stage 3 Outline generation + Pin SQL Result as Slide.
7. Stage 4 Real-Time SSE Streaming Multi-Agent Build (`text/event-stream`).
8. Stage 5 Per-Slide AI Refine + `deck_correction` AI Self-Learning persistence.
9. Native Editable PowerPoint (.pptx with real charts), Standalone HTML, & PDF binary exports.
10. Shared BYOK Vault (Vertex AI / Gemini) & My Company RAG/Catalog parity.
"""

from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app

client = TestClient(app)


def _make_sample_xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Regional_Sales"
    ws.append(["Region", "Quarter", "Revenue_IDR", "Margin_Pct"])
    ws.append(["Jabodetabek", "Q1", "Rp 1.250.000", "42,5%"])
    ws.append(["Jabodetabek", "Q2", "Rp 1.480.000", "44,0%"])
    ws.append(["Surabaya", "Q1", "Rp 620.000", "38,0%"])
    ws.append(["Surabaya", "Q2", "Rp 710.000", "39,5%"])
    ws.append(["Medan", "Q1", "Rp 410.000", "31,0%"])
    ws.append(["Medan", "Q2", "Rp 395.000", "29,5%"])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def test_health_and_demo_sandbox_duckdb() -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    decks_resp = client.get("/api/v1/decks")
    assert decks_resp.status_code == 200
    body = decks_resp.json()
    assert body["metrics"]["total_decks"] >= 2
    demo_q4 = next((d for d in body["decks"] if d["deck_id"] == "deck-demo-q4-revenue"), None)
    assert demo_q4 is not None
    assert len(demo_q4["tables"]) == 1
    assert demo_q4["tables"][0]["table_name"] == "q1_q4_regional_performance"
    assert demo_q4["tables"][0]["row_count"] == 24
    assert len(demo_q4["slides"]) == 8


def test_demo_exports_pptx_html_pdf() -> None:
    for fmt, magic in (
        ("pptx", b"PK"),
        ("html", b"<!DOCTYPE html>"),
        ("pdf", b"%PDF"),
    ):
        r = client.get(f"/api/v1/decks/deck-demo-q4-revenue/export/{fmt}")
        assert r.status_code == 200, f"Export {fmt} failed: {r.text}"
        assert r.content.startswith(magic)
        assert len(r.content) > 1500


def test_full_5_stage_universal_excel_to_deck_with_learning() -> None:
    import uuid
    headers = {"X-Workspace-User": f"test-architect-{uuid.uuid4().hex[:8]}"}

    # Clean start for isolated user (zero demo clutter!)
    initial = client.get("/api/v1/decks", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["metrics"]["total_decks"] == 0

    # Stage 1: Instant Wizard Intake (`defer_briefing=True`) with Excel (.xlsx) + Prompt brief
    xlsx_bytes = _make_sample_xlsx_bytes()
    intake = client.post(
        "/api/v1/decks/intake",
        headers=headers,
        data={
            "title": "Review Penjualan Regional Semester 1",
            "prompt": "Buat deck Board Review Semester 1 untuk CFO, soroti pertumbuhan Jabodetabek & turunnya margin Medan.",
            "audience": "CFO & Board of Directors",
            "slide_count": "6",
            "output_language": "id",
            "execution_mode": "free_python",
            "defer_briefing": "true",
        },
        files=[("files", ("sales_s1.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
    )
    assert intake.status_code == 200, intake.text
    deck = intake.json()
    deck_id = deck["deck_id"]
    assert deck["status"] == "DISCUSSING"
    assert len(deck["tables"]) == 1
    assert deck["tables"][0]["row_count"] == 6
    assert len(deck["discussion"]) == 0
    # Verify Silver layer cleaned Indonesian currency & percent strings into DOUBLE!
    col_types = {c["name"]: c["dtype"] for c in deck["tables"][0]["columns"]}
    assert col_types["revenue_idr"] in ("DOUBLE", "BIGINT")
    assert col_types["margin_pct"] == "DOUBLE"

    # Stage 2A: Async Initial Briefing endpoint (`/briefing`)
    brief_resp = client.post(
        f"/api/v1/decks/{deck_id}/briefing",
        headers=headers,
        json={"execution_mode": "free_python"},
    )
    assert brief_resp.status_code == 200, brief_resp.text
    deck = brief_resp.json()
    assert len(deck["discussion"]) == 1
    assert len(deck["discussion"][0]["quick_replies"]) >= 2

    # Stage 2: Interactive AI Discussion turn (records `deck_preference` memory!)
    disc = client.post(
        f"/api/v1/decks/{deck_id}/discuss",
        headers=headers,
        json={
            "message": "Fokus perbandingan margin Medan vs Jabodetabek, 6 slide super ringkas Visual Crisp untuk CFO.",
            "execution_mode": "free_python",
        },
    )
    assert disc.status_code == 200, disc.text
    disc_deck = disc.json()
    assert len(disc_deck["discussion"]) == 3
    assert disc_deck["brief"]["density"] == "visual_crisp"
    assert disc_deck["brief"]["slide_count"] == 6

    # Stage 3A: Generate Editable Outline
    out_resp = client.post(
        f"/api/v1/decks/{deck_id}/outline/generate",
        headers=headers,
        json={"execution_mode": "free_python"},
    )
    assert out_resp.status_code == 200, out_resp.text
    outlined = out_resp.json()
    assert outlined["status"] == "OUTLINED"
    assert len(outlined["outline"]) == 6

    # Stage 3B: DuckDB NL-to-SQL Data Explorer + Strict Read-Only Guardrail!
    blocked = client.post(
        f"/api/v1/decks/{deck_id}/data/explore",
        headers=headers,
        json={"raw_sql": "DROP TABLE regional_sales", "execution_mode": "free_python"},
    )
    assert blocked.status_code == 400

    valid_sql = client.post(
        f"/api/v1/decks/{deck_id}/data/explore",
        headers=headers,
        json={"question": "Bandingkan total revenue_idr per region", "execution_mode": "free_python"},
    )
    assert valid_sql.status_code == 200, valid_sql.text
    sql_body = valid_sql.json()
    assert sql_body["row_count"] == 3
    assert len(sql_body["chart_series"]) == 3
    # Jabodetabek = 1,250,000 + 1,480,000 = 2,730,000 exact!
    jabo = next(x for x in sql_body["chart_series"] if x["label"] == "Jabodetabek")
    assert jabo["value"] == 2730000.0

    # Pin SQL Result as a new Slide in Outline
    pin = client.post(
        f"/api/v1/decks/{deck_id}/outline/pin-sql",
        headers=headers,
        json={
            "action_title": "Jabodetabek Menyumbang Rp 2,73 Juta (56% Total Revenue S1)",
            "insight_summary": sql_body["insight_summary"],
            "sql_query": sql_body["sql_executed"],
            "chart_type": "horizontal_bar",
            "chart_series": sql_body["chart_series"],
        },
    )
    assert pin.status_code == 200, pin.text
    assert len(pin.json()["outline"]) == 7

    # Stage 4: Real-Time SSE Streaming Full Deck Build
    sse = client.post(
        f"/api/v1/decks/{deck_id}/generate-stream",
        headers=headers,
        json={"execution_mode": "free_python"},
    )
    assert sse.status_code == 200
    assert "text/event-stream" in sse.headers.get("content-type", "")
    assert "event: progress" in sse.text
    assert "event: complete" in sse.text

    final_deck = client.get(f"/api/v1/decks/{deck_id}", headers=headers).json()
    assert final_deck["status"] == "READY"
    assert len(final_deck["slides"]) == 7
    assert final_deck["quality_score"] >= 80

    # Stage 5: Per-Slide AI Refine + Self-Learning Memory (`deck_correction`)
    ref = client.post(
        f"/api/v1/decks/{deck_id}/slides/3/refine",
        headers=headers,
        json={
            "instruction": "Ubah grafik menjadi donut dan perpendek bullet maksimal 10 kata",
            "execution_mode": "free_python",
            "learn_preference": True,
        },
    )
    assert ref.status_code == 200, ref.text
    assert ref.json()["refined_slide"]["chart_type"] == "donut"
    assert ref.json()["learned_memory"]["memory_type"] == "deck_correction"

    # Verify Continuous Learning Memories were stored (`deck_preference`, `deck_pattern`, `deck_correction`)
    mems = client.get("/api/v1/memory", headers=headers).json()["memories"]
    mem_types = {m["memory_type"] for m in mems}
    assert "deck_preference" in mem_types
    assert "deck_pattern" in mem_types
    assert "deck_correction" in mem_types

    # Verify PPTX Export on newly created custom deck with native charts!
    pptx_dl = client.get(f"/api/v1/decks/{deck_id}/export/pptx", headers=headers)
    assert pptx_dl.status_code == 200
    assert pptx_dl.content.startswith(b"PK")

    # Cleanup
    del_resp = client.delete(f"/api/v1/decks/{deck_id}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True


def test_shared_vault_and_company_hub_parity() -> None:
    headers = {"X-Workspace-User": "test-architect-suite-02"}

    # Save encrypted Vertex AI / Gemini BYOK Vault
    save_v = client.post(
        "/api/v1/vault",
        headers=headers,
        json={
            "default_provider": "gemini",
            "gemini_api_key": "AIzaSySyntheticTestKey1234567890",
            "gemini_model": "gemini-2.5-flash",
        },
    )
    assert save_v.status_code == 200
    assert save_v.json()["has_gemini_key"] is True

    # Save My Company Profile & verify /suite/sync
    prof = client.put(
        "/api/v1/company/profile",
        headers=headers,
        json={
            "company_name": "PT Nusantara Cloud Solutions",
            "business_unit": "Enterprise Data & AI",
            "tagline": "Trusted Enterprise Analytics Partner",
            "core_offerings": ["Data Lakehouse", "Private 5G"],
            "key_differentiators": ["Local Tier-III DC"],
        },
    )
    assert prof.status_code == 200
    sync = client.get("/api/v1/suite/sync", headers=headers).json()
    assert sync["seller_profile"]["company_name"] == "PT Nusantara Cloud Solutions"
