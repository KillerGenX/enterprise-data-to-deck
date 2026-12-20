"""Cross-App Shared Supabase Bridge (`product_catalog` + `kb_documents`) synced with App #2 AccountPilot."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings, get_settings

DEMO_RATE_CARD_SKUS: list[dict[str, Any]] = [
    {
        "service_id": "CONN-SDWAN-01",
        "name": "Managed Enterprise SD-WAN & Dedicated Fiber Redundancy",
        "treatment": "Connectivity",
        "billing_model": "OTC+MRC",
        "uom": "Site / Bulan",
        "otc_idr": 18_500_000,
        "mrc_idr": 9_800_000,
        "margin_pct": 42,
        "notes": "Dual-link SLA 99.95% dengan monitoring NOC 24x7",
    },
    {
        "service_id": "CLD-SOV-01",
        "name": "Sovereign Hybrid Cloud & Tier-III DRC (UU PDP Ready)",
        "treatment": "Cloud & DC",
        "billing_model": "OTC+MRC",
        "uom": "Klaster / Bulan",
        "otc_idr": 165_000_000,
        "mrc_idr": 82_000_000,
        "margin_pct": 45,
        "notes": "Data center lokal domestik siap audit OJK/POJK & UU PDP",
    },
    {
        "service_id": "ICT-SOC-01",
        "name": "Managed 24x7 Cyber Defense SOC & Zero Trust Security",
        "treatment": "ICT Service",
        "billing_model": "MRC (OpEx)",
        "uom": "Tenant / Bulan",
        "otc_idr": 85_000_000,
        "mrc_idr": 54_000_000,
        "margin_pct": 50,
        "notes": "SIEM + EDR + Incident Response lokal 24x7",
    },
    {
        "service_id": "LIC-DATA-01",
        "name": "Enterprise Data Governance & AI Analytics Suite License",
        "treatment": "License Software",
        "billing_model": "ARC",
        "uom": "Suite / Tahun",
        "otc_idr": 0,
        "mrc_idr": 42_000_000,
        "margin_pct": 22,
        "notes": "Lisensi reseller tahunan (ARC) setara Rp 504 Jt/tahun",
    },
    {
        "service_id": "HW-EDGE-01",
        "name": "Industrial Rugged Edge Gateway & Private 5G CPE",
        "treatment": "Hardware / CPE",
        "billing_model": "One-Time",
        "uom": "Unit",
        "otc_idr": 24_500_000,
        "mrc_idr": 0,
        "margin_pct": 28,
        "notes": "Perangkat industrial IP67 termasuk garansi 3 tahun",
    },
]


class SharedSuiteBridge:
    """Reads shared `product_catalog` & `kb_documents` from Supabase RLS (shared across App #1 & App #2)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _headers(self, access_token: str) -> dict[str, str]:
        return {
            "apikey": self.settings.supabase_publishable_key,
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    def fetch_shared_rate_card(self, user_id: str, access_token: str = "") -> tuple[list[dict[str, Any]], str]:
        if user_id == "demo-public":
            return DEMO_RATE_CARD_SKUS, "demo_sandbox"

        if not (self.settings.supabase_configured and access_token):
            return [], "offline_local"

        url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/product_catalog?select=service_id,treatment,billing_model,payload_json,updated_at"
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(url, headers=self._headers(access_token))
            if resp.status_code == 200:
                rows = resp.json()
                normalized: list[dict[str, Any]] = []
                for r in rows:
                    payload = r.get("payload_json") or {}
                    normalized.append(
                        {
                            "service_id": r.get("service_id") or payload.get("service_id", "SKU"),
                            "name": payload.get("name") or payload.get("service_name") or r.get("service_id", "Enterprise Service"),
                            "treatment": r.get("treatment") or payload.get("treatment", "ICT Service"),
                            "billing_model": r.get("billing_model") or payload.get("billing_model", "OTC+MRC"),
                            "uom": payload.get("uom") or payload.get("unit") or "Unit / Bulan",
                            "otc_idr": float(payload.get("otc_idr") or payload.get("one_time_capex_idr") or 0),
                            "mrc_idr": float(payload.get("mrc_idr") or payload.get("monthly_opex_idr") or 0),
                            "margin_pct": float(payload.get("margin_pct") or round((1.0 - float(payload.get("delivery_cost_ratio", 0.62))) * 100, 1)),
                            "notes": str(payload.get("notes") or payload.get("description") or ""),
                        }
                    )
                return normalized, "supabase_live"
        except Exception:
            pass
        return [], "supabase_unreachable"

    def fetch_shared_kb_documents(self, user_id: str, access_token: str = "") -> tuple[list[dict[str, Any]], str]:
        if user_id == "demo-public":
            return (
                [
                    {
                        "doc_id": "DEMO-KB-01",
                        "filename": "Enterprise_Sovereign_Cloud_Reference_Architecture.pdf",
                        "source_type": "pdf",
                        "page_count": 18,
                        "chunk_count": 42,
                        "embedding_mode": "chunked_rag",
                    },
                    {
                        "doc_id": "DEMO-KB-02",
                        "filename": "Managed_SDWAN_and_SOC_SLA_Playbook_ID.docx",
                        "source_type": "docx",
                        "page_count": 11,
                        "chunk_count": 26,
                        "embedding_mode": "chunked_rag",
                    },
                ],
                "demo_sandbox",
            )

        if not (self.settings.supabase_configured and access_token):
            return [], "offline_local"

        url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/kb_documents?select=doc_id,filename,source_type,page_count,chunk_count,embedding_mode,created_at&order=created_at.desc"
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(url, headers=self._headers(access_token))
            if resp.status_code == 200:
                return resp.json(), "supabase_live"
        except Exception:
            pass
        return [], "supabase_unreachable"
