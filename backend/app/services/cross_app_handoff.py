"""Cross-App Handoff Bridge for DeckArchitect v3.0.

Pulls structured project briefs, architecture diagrams, and client-safe commercial
rows directly from sibling apps in the Enterprise AI Solutions Suite:
- App #1: RFP Architect (`public.rfp_projects` / `enterprise-rfp-architect/backend/local_workspace.db`)
- App #2: AccountPilot (`public.agent_accounts` + `agent_runs` / `autonomous-account-strategy-agent/backend/local_agent_workspace.db`)

Confidentiality Rule:
- NEVER expose internal margin/COGS fields (`blended_margin_pct`, `gross_margin_pct`,
  `unit_cogs_idr`, `line_cogs_idr`, `delivery_cost_ratio`, `bid_readiness_score`,
  `llm_provider_used`) when constructing handoff payloads.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings
from app.schemas.deck import HandoffSourceItem

_SIBLING_ROOT = Path(__file__).resolve().parents[4]
_RFP_DB_PATH = _SIBLING_ROOT / "enterprise-rfp-architect" / "backend" / "local_workspace.db"
_AGENT_DB_PATH = _SIBLING_ROOT / "autonomous-account-strategy-agent" / "backend" / "local_agent_workspace.db"

_FORBIDDEN_INTERNAL_KEYS = {
    "blended_margin_pct",
    "gross_margin_pct",
    "unit_cogs_idr",
    "line_cogs_idr",
    "delivery_cost_ratio",
    "bid_readiness_score",
    "llm_provider_used",
    "margin_pct",
    "cogs",
}


# ==============================================================================
# SYNTHETIC DEMO HANDOFF RECORDS (ZERO REAL EMPLOYERS OR PERSONAL EMAILS)
# ==============================================================================
_DEMO_RFP_RECORDS: dict[str, dict[str, Any]] = {
    "demo-rfp-sdwan-001": {
        "meta": HandoffSourceItem(
            source_app="rfp_architect",
            record_id="demo-rfp-sdwan-001",
            title="Managed SD-WAN & Sovereign Cloud 30 Cabang",
            client_name="PT Nusantara Ritel Demo",
            industry="Retail & Distribution",
            summary="Konsolidasi konektivitas 30 gerai aktif-aktif dengan SLA 99,95%, Sovereign DRC Tier-III domestik, dan SOC 24×7 terpadu.",
            value_label="Rp 4,86 M / 3 Thn",
            updated_at="2026-12-20T09:30:00+00:00",
        ),
        "payload": {
            "title": "Proposal Managed SD-WAN & Sovereign Cloud — PT Nusantara Ritel Demo",
            "client_name": "PT Nusantara Ritel Demo",
            "industry": "Retail & Distribution",
            "prompt": (
                "Susun proposal komersial dan teknis eksekutif untuk PT Nusantara Ritel Demo: "
                "modernisasi konektivitas 30 cabang dengan Managed SD-WAN dual-link SLA 99,95%, "
                "migrasi sistem ERP/POS ke Sovereign Hybrid Cloud Tier-III domestik (siap UU PDP), "
                "dan pengamanan SOC 24×7. Soroti efisiensi TCO 22%, pengurangan downtime, dan roadmap 90 hari."
            ),
            "raw_corpus": (
                "RINGKASAN EKSEKUTIF RFP — PT NUSANTARA RITEL DEMO\n"
                "Ruang Lingkup: 30 cabang ritel nasional + 1 Head Office + 1 Sovereign DRC domestik.\n"
                "Masalah Eksisting: Gangguan jaringan rata-rata 14 jam/bulan per gerai, biaya multiprotocol legacy tinggi, "
                "dan tidak adanya visibilitas keamanan terpusat pada transaksi POS.\n"
                "Solusi Usulan:\n"
                "- Managed SD-WAN dual-link (Fiber + 5G backup) SLA 99,95% dengan zero-touch provisioning.\n"
                "- Sovereign Hybrid Cloud & Tier-III DRC domestik sesuai regulasi UU PDP (RTO < 15 menit, RPO < 5 menit).\n"
                "- Managed 24×7 Cyber Defense SOC dengan pemantauan SIEM/EDR terpusat.\n"
                "Target Hasil Bisnis: Penurunan downtime jaringan hingga 75%, efisiensi TCO 3 tahun sebesar 22%, "
                "dan waktu onboarding cabang baru turun dari 3 minggu menjadi 3 hari kerja."
            ),
            "pricing_rows": [
                {"item": "Managed SD-WAN Dual-Link (30 Cabang)", "qty": "30 Site", "billing": "OTC+MRC", "price_label": "Rp 294 Jt / Bln (OTC Rp 555 Jt)"},
                {"item": "Sovereign Hybrid Cloud & Tier-III DRC", "qty": "1 Cluster", "billing": "OTC+MRC", "price_label": "Rp 82 Jt / Bln (OTC Rp 165 Jt)"},
                {"item": "Managed 24×7 Cyber Defense SOC", "qty": "1 Tenant", "billing": "MRC", "price_label": "Rp 54 Jt / Bln"},
                {"item": "Implementasi, Migrasi & UAT Terpadu", "qty": "1 Paket", "billing": "One-Time", "price_label": "Rp 180 Jt"},
            ],
            "mermaid_diagram": (
                "flowchart LR\n"
                '  A["30 Cabang Ritel (POS/ERP)"] --> B["Managed SD-WAN Dual-Link"]\n'
                '  B --> C["Sovereign Cloud & DRC Tier-III"]\n'
                '  C --> D["Managed SOC 24x7 & Zero Trust"]\n'
                '  D --> E["SLA 99.95% & TCO -22%"]'
            ),
            "source_label": "RFP Architect (Demo Synthetic)",
        },
    }
}

_DEMO_AGENT_RECORDS: dict[str, dict[str, Any]] = {
    "demo-acct-mfg-001": {
        "meta": HandoffSourceItem(
            source_app="account_pilot",
            record_id="demo-acct-mfg-001",
            title="Account Strategy: Modernisasi Digital Manufaktur",
            client_name="PT Industri Karya Demo",
            industry="Manufacturing & Industrial",
            summary="Strategi penetrasi akun untuk ekspansi 2 pabrik baru: Private 5G/Edge telemetry, analitik OEE real-time, dan konsolidasi keamanan OT/IT.",
            value_label="Rp 6,40 M Pipeline",
            updated_at="2026-12-22T14:15:00+00:00",
        ),
        "payload": {
            "title": "Strategi Transformasi Pabrik Cerdas — PT Industri Karya Demo",
            "client_name": "PT Industri Karya Demo",
            "industry": "Manufacturing & Industrial",
            "prompt": (
                "Buat pitch eksekutif untuk Direktur Operasi & CIO PT Industri Karya Demo mengenai "
                "modernisasi digital 2 fasilitas produksi: telemetri mesin IoT/Edge berlatensi rendah, "
                "dashboard analitik OEE prediktif untuk menekan unplanned downtime, serta segmentasi keamanan OT/IT. "
                "Tonjolkan studi kasus efisiensi energi & payback di bawah 16 bulan."
            ),
            "raw_corpus": (
                "ACCOUNT STRATEGY BRIEF — PT INDUSTRI KARYA DEMO\n"
                "Profil Akun: Produsen komponen industri dengan 2 pabrik utama di Jawa Barat & Jawa Timur.\n"
                "Sinyal Bisnis Terbaru:\n"
                "- Rencana penambahan lini produksi otomatis pada kuartal depan untuk mengejar permintaan ekspor.\n"
                "- Unplanned downtime mesin mencapai 8,5% jam operasi tahun lalu karena pemeliharaan masih reaktif.\n"
                "- Audit keamanan rantai pasok mengharuskan pemisahan jaringan OT pabrik dari jaringan korporasi IT.\n"
                "Pilar Solusi Prioritas:\n"
                "1. Industrial Rugged Edge Gateway & konektivitas terdedikasi di lantai produksi.\n"
                "2. Platform Analitik OEE & Predictive Maintenance terintegrasi dengan ERP.\n"
                "3. Managed Security OT/IT Segmentation dengan pemantauan anomali 24×7.\n"
                "Target Dampak: Kenaikan OEE sebesar +6–9 poin persentase, pengurangan downtime tak terjadwal 35%, "
                "dan penghematan biaya energi lini produksi sekitar 11% dalam 12 bulan."
            ),
            "pricing_rows": [
                {"item": "Industrial Edge Gateway & Telemetry Kit", "qty": "24 Unit", "billing": "One-Time", "price_label": "Rp 588 Jt"},
                {"item": "Enterprise Data & OEE Analytics Suite", "qty": "1 Suite", "billing": "ARC", "price_label": "Rp 504 Jt / Thn"},
                {"item": "Managed OT/IT Security Monitoring", "qty": "2 Pabrik", "billing": "MRC", "price_label": "Rp 68 Jt / Bln"},
                {"item": "Deployment & Change Management", "qty": "2 Pabrik", "billing": "One-Time", "price_label": "Rp 240 Jt"},
            ],
            "mermaid_diagram": (
                "flowchart LR\n"
                '  A["Mesin & Sensor Lantai Produksi"] --> B["Industrial Edge Gateway"]\n'
                '  B --> C["Segmentasi Keamanan OT/IT"]\n'
                '  C --> D["OEE & Predictive Analytics"]\n'
                '  D --> E["Downtime -35% & OEE +7pp"]'
            ),
            "source_label": "AccountPilot (Demo Synthetic)",
        },
    }
}


def _fmt_idr_short(value: Any) -> str:
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        return ""
    if v <= 0:
        return ""
    if v >= 1_000_000_000:
        return f"Rp {v / 1_000_000_000:,.2f} M".replace(",", "X").replace(".", ",").replace("X", ".")
    if v >= 1_000_000:
        return f"Rp {v / 1_000_000:,.1f} Jt".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"Rp {v:,.0f}".replace(",", ".")


def _safe_json_loads(raw: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if not raw:
        return {}
    try:
        return json.loads(str(raw))
    except Exception:
        return {}


def _strip_internal_fields(obj: Any) -> Any:
    """Recursively strip forbidden margin/COGS/internal keys from any extracted dict/list."""
    if isinstance(obj, dict):
        return {
            k: _strip_internal_fields(v)
            for k, v in obj.items()
            if str(k).lower() not in _FORBIDDEN_INTERNAL_KEYS
        }
    if isinstance(obj, list):
        return [_strip_internal_fields(x) for x in obj]
    return obj


def _extract_rfp_pricing_rows(blueprint: dict[str, Any]) -> list[dict[str, str]]:
    """Extract client-safe pricing rows from an RFP Architect `blueprint_json` (NO margin/COGS!)."""
    rows: list[dict[str, str]] = []
    if not isinstance(blueprint, dict):
        return rows
    candidates = (
        blueprint.get("commercial_items")
        or blueprint.get("line_items")
        or blueprint.get("bom_items")
        or (blueprint.get("commercial") or {}).get("line_items")
        or (blueprint.get("pricing") or {}).get("items")
        or []
    )
    if not isinstance(candidates, list):
        return rows
    for item in candidates[:10]:
        if not isinstance(item, dict):
            continue
        safe = _strip_internal_fields(item)
        name = str(safe.get("service_name") or safe.get("name") or safe.get("item") or safe.get("description") or "Enterprise Service")[:80]
        qty = str(safe.get("qty") or safe.get("quantity") or 1)
        uom = str(safe.get("uom") or safe.get("unit") or "").strip()
        billing = str(safe.get("billing_model") or safe.get("treatment") or "OTC+MRC")[:24]
        otc = float(safe.get("otc_idr") or safe.get("one_time_price_idr") or safe.get("one_time_capex_idr") or 0)
        mrc = float(safe.get("mrc_idr") or safe.get("monthly_price_idr") or safe.get("monthly_opex_idr") or 0)
        total = float(safe.get("line_total_idr") or safe.get("total_price_idr") or safe.get("subtotal_idr") or 0)
        parts: list[str] = []
        if mrc > 0:
            parts.append(f"{_fmt_idr_short(mrc)} / Bln")
        if otc > 0:
            parts.append(f"OTC {_fmt_idr_short(otc)}")
        if not parts and total > 0:
            parts.append(_fmt_idr_short(total))
        rows.append(
            {
                "item": name,
                "qty": f"{qty} {uom}".strip(),
                "billing": billing,
                "price_label": " | ".join(parts) if parts else "Sesuai Scope",
            }
        )
    return rows


def _extract_rfp_mermaid(blueprint: dict[str, Any]) -> str:
    if not isinstance(blueprint, dict):
        return ""
    for key in ("mermaid_diagram", "architecture_mermaid", "solution_diagram"):
        val = blueprint.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:2400]
    arch = blueprint.get("architecture")
    if isinstance(arch, dict):
        for key in ("mermaid", "diagram", "mermaid_diagram"):
            val = arch.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()[:2400]
    return ""


def _build_rfp_corpus(title: str, client_label: str, brief_text: str, blueprint: dict[str, Any]) -> str:
    safe_bp = _strip_internal_fields(blueprint) if isinstance(blueprint, dict) else {}
    lines = [
        f"SUMBER HANDOFF RFP ARCHITECT: {title}",
        f"Klien: {client_label or '-'}",
    ]
    if brief_text:
        lines.append(f"\nRINGKASAN BRIEF:\n{brief_text.strip()[:3500]}")
    exec_sum = safe_bp.get("executive_summary") or (safe_bp.get("summary") if isinstance(safe_bp.get("summary"), str) else "")
    if exec_sum:
        lines.append(f"\nEXECUTIVE SUMMARY:\n{str(exec_sum)[:2500]}")
    recs = safe_bp.get("solution_pillars") or safe_bp.get("recommendations") or []
    if isinstance(recs, list) and recs:
        bullet_txt = []
        for r in recs[:6]:
            if isinstance(r, dict):
                bullet_txt.append(f"- {r.get('title') or r.get('name') or ''}: {r.get('description') or r.get('summary') or ''}")
            else:
                bullet_txt.append(f"- {str(r)[:180]}")
        lines.append("\nPILAR SOLUSI:\n" + "\n".join(bullet_txt))
    return "\n".join(lines)[:12000]


def _extract_agent_pricing_rows(run_payload: dict[str, Any]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    if not isinstance(run_payload, dict):
        return rows
    safe_p = _strip_internal_fields(run_payload)
    opps = safe_p.get("opportunities") or safe_p.get("recommended_solutions") or safe_p.get("plays") or []
    if not isinstance(opps, list):
        return rows
    for op in opps[:8]:
        if not isinstance(op, dict):
            continue
        name = str(op.get("title") or op.get("solution_name") or op.get("name") or "Strategic Play")[:80]
        val = op.get("estimated_value_idr") or op.get("value_idr") or op.get("deal_size_idr") or 0
        billing = str(op.get("billing_model") or op.get("horizon") or "Initiative")[:24]
        rows.append(
            {
                "item": name,
                "qty": "1 Program",
                "billing": billing,
                "price_label": _fmt_idr_short(val) if val else "Estimasi Strategis",
            }
        )
    return rows


def _build_agent_corpus(company_name: str, industry: str, objective: str, notes: str, run_payload: dict[str, Any]) -> str:
    safe_p = _strip_internal_fields(run_payload) if isinstance(run_payload, dict) else {}
    lines = [
        f"SUMBER HANDOFF ACCOUNTPILOT: {company_name}",
        f"Industri: {industry or '-'}",
        f"Objektif Strategis: {objective or '-'}",
    ]
    if notes:
        lines.append(f"\nCATATAN AKUN:\n{notes.strip()[:2000]}")
    exec_sum = safe_p.get("executive_summary") or safe_p.get("account_thesis") or ""
    if exec_sum:
        lines.append(f"\nTESIS STRATEGI AKUN:\n{str(exec_sum)[:2500]}")
    signals = safe_p.get("key_signals") or safe_p.get("pain_points") or []
    if isinstance(signals, list) and signals:
        s_lines = [f"- {str(s.get('title') or s.get('summary') or s)[:180]}" if isinstance(s, dict) else f"- {str(s)[:180]}" for s in signals[:6]]
        lines.append("\nSINYAL & PAIN POINTS:\n" + "\n".join(s_lines))
    return "\n".join(lines)[:12000]


def _sb_headers(access_token: str) -> dict[str, str]:
    settings = get_settings()
    return {
        "apikey": settings.supabase_publishable_key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }


def _demo_items() -> list[HandoffSourceItem]:
    return [
        _DEMO_RFP_RECORDS["demo-rfp-sdwan-001"]["meta"].model_copy(deep=True),
        _DEMO_AGENT_RECORDS["demo-acct-mfg-001"]["meta"].model_copy(deep=True),
    ]


# ==============================================================================
# PUBLIC API
# ==============================================================================
def list_handoff_sources(user_id: str, access_token: str = "") -> list[HandoffSourceItem]:
    """List available handoff sources from RFP Architect & AccountPilot (Supabase -> sibling SQLite -> demo fallback)."""
    items: list[HandoffSourceItem] = []
    seen: set[tuple[str, str]] = set()

    def _add(item: HandoffSourceItem) -> None:
        key = (item.source_app, item.record_id)
        if key not in seen:
            seen.add(key)
            items.append(item)

    if user_id == "demo-public":
        return _demo_items()

    settings = get_settings()

    # 1. Try Supabase RLS tables (when authenticated & configured)
    if settings.supabase_configured and access_token:
        base_url = settings.supabase_url.rstrip("/")
        headers = _sb_headers(access_token)
        try:
            with httpx.Client(timeout=6.0) as client:
                r1 = client.get(
                    f"{base_url}/rest/v1/rfp_projects",
                    params={
                        "select": "id,title,client_label,brief_text,net_tco,updated_at",
                        "order": "updated_at.desc",
                        "limit": "20",
                    },
                    headers=headers,
                )
                if r1.status_code == 200:
                    for row in r1.json() or []:
                        rid = str(row.get("id") or "")
                        if not rid:
                            continue
                        _add(
                            HandoffSourceItem(
                                source_app="rfp_architect",
                                record_id=rid,
                                title=str(row.get("title") or "RFP Project")[:140],
                                client_name=str(row.get("client_label") or "Enterprise Client")[:100],
                                industry="",
                                summary=str(row.get("brief_text") or "")[:200],
                                value_label=_fmt_idr_short(row.get("net_tco")),
                                updated_at=str(row.get("updated_at") or ""),
                            )
                        )
        except Exception:
            pass

        try:
            with httpx.Client(timeout=6.0) as client:
                r2 = client.get(
                    f"{base_url}/rest/v1/agent_accounts",
                    params={
                        "select": "account_id,company_name,industry,objective,updated_at",
                        "order": "updated_at.desc",
                        "limit": "20",
                    },
                    headers=headers,
                )
                if r2.status_code == 200:
                    for row in r2.json() or []:
                        aid = str(row.get("account_id") or "")
                        if not aid:
                            continue
                        _add(
                            HandoffSourceItem(
                                source_app="account_pilot",
                                record_id=aid,
                                title=f"Account Strategy: {str(row.get('company_name') or 'Account')[:110]}",
                                client_name=str(row.get("company_name") or "Enterprise Account")[:100],
                                industry=str(row.get("industry") or "")[:80],
                                summary=str(row.get("objective") or "")[:200],
                                value_label="",
                                updated_at=str(row.get("updated_at") or ""),
                            )
                        )
        except Exception:
            pass

    # 2. Check local sibling SQLite DBs safely (matched strictly to `user_id`)
    if _RFP_DB_PATH.exists():
        try:
            with sqlite3.connect(f"file:{_RFP_DB_PATH.as_posix()}?mode=ro", uri=True) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    """
                    SELECT id, title, client_label, brief_text, net_tco, updated_at
                    FROM rfp_projects
                    WHERE user_id = ?
                    ORDER BY updated_at DESC
                    LIMIT 20
                    """,
                    (user_id,),
                ).fetchall()
                for row in rows:
                    _add(
                        HandoffSourceItem(
                            source_app="rfp_architect",
                            record_id=str(row["id"]),
                            title=str(row["title"] or "RFP Project")[:140],
                            client_name=str(row["client_label"] or "Enterprise Client")[:100],
                            industry="",
                            summary=str(row["brief_text"] or "")[:200],
                            value_label=_fmt_idr_short(row["net_tco"]),
                            updated_at=str(row["updated_at"] or ""),
                        )
                    )
        except Exception:
            pass

    if _AGENT_DB_PATH.exists():
        try:
            with sqlite3.connect(f"file:{_AGENT_DB_PATH.as_posix()}?mode=ro", uri=True) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    """
                    SELECT a.account_id, a.company_name, a.industry, a.objective, a.updated_at,
                           (SELECT r.total_opportunity_idr FROM agent_runs r
                            WHERE r.account_id = a.account_id AND r.user_id = a.user_id
                            ORDER BY r.updated_at DESC LIMIT 1) AS total_opp
                    FROM agent_accounts a
                    WHERE a.user_id = ?
                    ORDER BY a.updated_at DESC
                    LIMIT 20
                    """,
                    (user_id,),
                ).fetchall()
                for row in rows:
                    _add(
                        HandoffSourceItem(
                            source_app="account_pilot",
                            record_id=str(row["account_id"]),
                            title=f"Account Strategy: {str(row['company_name'] or 'Account')[:110]}",
                            client_name=str(row["company_name"] or "Enterprise Account")[:100],
                            industry=str(row["industry"] or "")[:80],
                            summary=str(row["objective"] or "")[:200],
                            value_label=_fmt_idr_short(row["total_opp"]),
                            updated_at=str(row["updated_at"] or ""),
                        )
                    )
        except Exception:
            pass

    # If user has zero live records in either app yet, provide the 2 synthetic demo records
    if not items:
        return _demo_items()

    return items


def load_handoff_payload(
    source_app: str,
    record_id: str,
    user_id: str,
    access_token: str = "",
) -> dict[str, Any]:
    """Load a full, client-safe handoff payload from RFP Architect, AccountPilot, or synthetic demo."""
    app_key = (source_app or "").strip().lower()
    rid = (record_id or "").strip()

    # 1. Synthetic demo shortcut
    if app_key == "rfp_architect" and rid in _DEMO_RFP_RECORDS:
        return dict(_DEMO_RFP_RECORDS[rid]["payload"])
    if app_key == "account_pilot" and rid in _DEMO_AGENT_RECORDS:
        return dict(_DEMO_AGENT_RECORDS[rid]["payload"])

    settings = get_settings()

    # 2. Supabase live lookup
    if settings.supabase_configured and access_token and user_id != "demo-public":
        base_url = settings.supabase_url.rstrip("/")
        headers = _sb_headers(access_token)
        if app_key == "rfp_architect":
            try:
                with httpx.Client(timeout=8.0) as client:
                    resp = client.get(
                        f"{base_url}/rest/v1/rfp_projects",
                        params={"id": f"eq.{rid}", "select": "id,title,client_label,brief_text,blueprint_json,net_tco"},
                        headers=headers,
                    )
                if resp.status_code == 200 and resp.json():
                    row = resp.json()[0]
                    bp = _safe_json_loads(row.get("blueprint_json"))
                    title = str(row.get("title") or "Proposal Solusi Enterprise")
                    client_name = str(row.get("client_label") or "Enterprise Client")
                    brief_text = str(row.get("brief_text") or "")
                    return {
                        "title": title,
                        "client_name": client_name,
                        "industry": str((bp.get("industry") if isinstance(bp, dict) else "") or ""),
                        "prompt": brief_text[:2000] or f"Susun deck eksekutif untuk {title} ({client_name}).",
                        "raw_corpus": _build_rfp_corpus(title, client_name, brief_text, bp),
                        "pricing_rows": _extract_rfp_pricing_rows(bp),
                        "mermaid_diagram": _extract_rfp_mermaid(bp),
                        "source_label": "RFP Architect (Supabase Cloud)",
                    }
            except Exception:
                pass

        if app_key == "account_pilot":
            try:
                with httpx.Client(timeout=8.0) as client:
                    resp = client.get(
                        f"{base_url}/rest/v1/agent_accounts",
                        params={"account_id": f"eq.{rid}", "select": "account_id,company_name,industry,objective,notes"},
                        headers=headers,
                    )
                if resp.status_code == 200 and resp.json():
                    acc = resp.json()[0]
                    run_payload: dict[str, Any] = {}
                    try:
                        with httpx.Client(timeout=8.0) as client:
                            r_run = client.get(
                                f"{base_url}/rest/v1/agent_runs",
                                params={
                                    "account_id": f"eq.{rid}",
                                    "select": "payload_json",
                                    "order": "updated_at.desc",
                                    "limit": "1",
                                },
                                headers=headers,
                            )
                            if r_run.status_code == 200 and r_run.json():
                                run_payload = _safe_json_loads(r_run.json()[0].get("payload_json"))
                    except Exception:
                        pass
                    cname = str(acc.get("company_name") or "Enterprise Account")
                    ind = str(acc.get("industry") or "")
                    obj = str(acc.get("objective") or "")
                    notes = str(acc.get("notes") or "")
                    return {
                        "title": f"Account Strategy Deck — {cname}",
                        "client_name": cname,
                        "industry": ind,
                        "prompt": obj[:2000] or f"Susun deck strategi & pitch eksekutif untuk {cname}.",
                        "raw_corpus": _build_agent_corpus(cname, ind, obj, notes, run_payload),
                        "pricing_rows": _extract_agent_pricing_rows(run_payload),
                        "mermaid_diagram": str((run_payload.get("mermaid_diagram") if isinstance(run_payload, dict) else "") or ""),
                        "source_label": "AccountPilot (Supabase Cloud)",
                    }
            except Exception:
                pass

    # 3. Local sibling SQLite lookup (strictly user-scoped)
    if app_key == "rfp_architect" and _RFP_DB_PATH.exists():
        try:
            with sqlite3.connect(f"file:{_RFP_DB_PATH.as_posix()}?mode=ro", uri=True) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    """
                    SELECT id, title, client_label, brief_text, blueprint_json
                    FROM rfp_projects
                    WHERE id = ? AND user_id = ?
                    """,
                    (rid, user_id),
                ).fetchone()
                if row:
                    bp = _safe_json_loads(row["blueprint_json"])
                    title = str(row["title"] or "Proposal Solusi Enterprise")
                    client_name = str(row["client_label"] or "Enterprise Client")
                    brief_text = str(row["brief_text"] or "")
                    return {
                        "title": title,
                        "client_name": client_name,
                        "industry": str((bp.get("industry") if isinstance(bp, dict) else "") or ""),
                        "prompt": brief_text[:2000] or f"Susun deck eksekutif untuk {title} ({client_name}).",
                        "raw_corpus": _build_rfp_corpus(title, client_name, brief_text, bp),
                        "pricing_rows": _extract_rfp_pricing_rows(bp),
                        "mermaid_diagram": _extract_rfp_mermaid(bp),
                        "source_label": "RFP Architect (Local Workspace)",
                    }
        except Exception:
            pass

    if app_key == "account_pilot" and _AGENT_DB_PATH.exists():
        try:
            with sqlite3.connect(f"file:{_AGENT_DB_PATH.as_posix()}?mode=ro", uri=True) as conn:
                conn.row_factory = sqlite3.Row
                acc = conn.execute(
                    """
                    SELECT account_id, company_name, industry, objective, notes
                    FROM agent_accounts
                    WHERE account_id = ? AND user_id = ?
                    """,
                    (rid, user_id),
                ).fetchone()
                if acc:
                    r_row = conn.execute(
                        """
                        SELECT payload_json FROM agent_runs
                        WHERE account_id = ? AND user_id = ?
                        ORDER BY updated_at DESC LIMIT 1
                        """,
                        (rid, user_id),
                    ).fetchone()
                    run_payload = _safe_json_loads(r_row["payload_json"]) if r_row else {}
                    cname = str(acc["company_name"] or "Enterprise Account")
                    ind = str(acc["industry"] or "")
                    obj = str(acc["objective"] or "")
                    notes = str(acc["notes"] or "")
                    return {
                        "title": f"Account Strategy Deck — {cname}",
                        "client_name": cname,
                        "industry": ind,
                        "prompt": obj[:2000] or f"Susun deck strategi & pitch eksekutif untuk {cname}.",
                        "raw_corpus": _build_agent_corpus(cname, ind, obj, notes, run_payload),
                        "pricing_rows": _extract_agent_pricing_rows(run_payload),
                        "mermaid_diagram": str((run_payload.get("mermaid_diagram") if isinstance(run_payload, dict) else "") or ""),
                        "source_label": "AccountPilot (Local Workspace)",
                    }
        except Exception:
            pass

    raise ValueError(f"Record handoff '{rid}' dari '{source_app}' tidak ditemukan atau tidak memiliki akses.")
