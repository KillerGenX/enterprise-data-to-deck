"""Unified `My Company` Context Store — Seller Profile, Chunked RAG KB (`kb_chunks`), & Universal AI Catalog Importer.

100% synced 2-way with App #2 (AccountPilot) via shared Supabase RLS tables:
- `public.seller_profiles`
- `public.kb_documents` & `public.kb_chunks`
- `public.product_catalog`
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import sqlite3
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

from app.core.config import Settings, get_settings
from app.core.llm_provider import LiveLLMClient
from app.schemas.deck import MasterTemplateProfile, SellerCatalogItemCreate, SellerCompanyProfile
from app.services.shared_suite_store import SharedSuiteBridge

DEMO_SELLER_PROFILE = SellerCompanyProfile(
    company_name="Nusantara Digital Business (Demo)",
    business_unit="Enterprise Solutions & ICT",
    tagline="Konektivitas Nasional, Sovereign Cloud, & Managed Security untuk Korporasi Indonesia",
    core_offerings=[
        "Managed SD-WAN & Dedicated Fiber Multi-Lokasi",
        "Private LTE / 5G Industri & Industrial IoT",
        "Sovereign Hybrid Cloud & Data Center Tier-III/IV Domestik",
        "Managed Security Operations Center (SOC) 24x7",
    ],
    key_differentiators=[
        "Jaringan backbone nasional dengan dukungan engineer on-site 24x7",
        "Data 100% berada di dalam negeri sesuai UU PDP & regulasi sektoral",
        "Satu kontrak SLA terpadu dengan skema pembayaran Rupiah (OpEx)",
    ],
    certifications_sla="ISO 27001 · Tier-III/IV Data Center · SLA hingga 99.95%",
    presenter_team="Tim Enterprise Solution Architecture",
    updated_at="",
)

_STOPWORDS = {
    "dan", "yang", "untuk", "dari", "pada", "dengan", "atau", "dalam", "akan", "tidak", "dapat",
    "ini", "itu", "oleh", "sebagai", "serta", "juga", "the", "and", "for", "with", "from", "that",
    "this", "are", "was", "were", "has", "have", "per", "pt", "tbk",
}


def _tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9][a-z0-9\-/+]{1,}", (text or "").lower())
    return [w for w in words if w not in _STOPWORDS and len(w) >= 2]


def _chunk_text(text: str, max_chars: int = 920, overlap: int = 120) -> list[str]:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + max_chars)
        if end < len(cleaned):
            cut = cleaned.rfind(" ", start + max_chars // 2, end)
            if cut > start:
                end = cut
        part = cleaned[start:end].strip()
        if part:
            chunks.append(part)
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return chunks


def extract_document_pages(filename: str, raw: bytes) -> tuple[list[tuple[int, str]], int]:
    """Parse PDF, DOCX, PPTX, XLSX, CSV, or TXT into (page_number, text) pairs."""
    ext = Path(filename).suffix.lower()
    pages_out: list[tuple[int, str]] = []

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw))
        for idx, page in enumerate(reader.pages[:60], start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages_out.append((idx, txt))
        return pages_out, max(1, len(reader.pages))

    if ext == ".docx":
        doc = Document(io.BytesIO(raw))
        blocks: list[str] = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for tbl in doc.tables:
            for row in tbl.rows:
                vals = [c.text.strip().replace("\n", " ") for c in row.cells if c.text.strip()]
                if vals:
                    blocks.append(" | ".join(vals))
        joined = "\n".join(blocks)
        if joined:
            for idx, part in enumerate(_chunk_text(joined, max_chars=1800, overlap=0), start=1):
                pages_out.append((idx, part))
        return pages_out, max(1, len(pages_out))

    if ext == ".pptx":
        prs = Presentation(io.BytesIO(raw))
        for idx, slide in enumerate(prs.slides[:60], start=1):
            bits: list[str] = []
            for shp in slide.shapes:
                if getattr(shp, "has_text_frame", False) and shp.text_frame:
                    t = shp.text_frame.text.strip()
                    if t:
                        bits.append(t)
                if getattr(shp, "has_table", False) and shp.table:
                    for row in shp.table.rows:
                        vals = [cell.text.strip().replace("\n", " ") for cell in row.cells if cell.text.strip()]
                        if vals:
                            bits.append(" | ".join(vals))
            if bits:
                pages_out.append((idx, "\n".join(bits)))
        return pages_out, max(1, len(prs.slides))

    if ext in (".xlsx", ".xlsm"):
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        for idx, ws in enumerate(wb.worksheets[:10], start=1):
            lines: list[str] = [f"[Sheet: {ws.title}]"]
            for row in ws.iter_rows(max_row=250, values_only=True):
                vals = [str(v).strip() for v in row if v is not None and str(v).strip()]
                if vals:
                    lines.append(" | ".join(vals))
            if len(lines) > 1:
                pages_out.append((idx, "\n".join(lines)))
        return pages_out, max(1, len(wb.worksheets))

    text = raw.decode("utf-8", errors="ignore").strip()
    if text:
        for idx, part in enumerate(_chunk_text(text, max_chars=1800, overlap=0), start=1):
            pages_out.append((idx, part))
    return pages_out, max(1, len(pages_out))


class SellerContextStore:
    """Stores per-user company profile, chunked RAG KB, and product catalog synced with Supabase."""

    def __init__(self, db_path: Path | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path = db_path or self.settings.storage_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.suite = SharedSuiteBridge(settings=self.settings)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS seller_profiles (
                    user_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS seller_company_docs (
                    category TEXT DEFAULT 'general',
                    doc_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 1,
                    extracted_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS seller_kb_chunks (
                    category TEXT DEFAULT 'general',
                    chunk_id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    page_number INTEGER NOT NULL DEFAULT 1,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_seller_kb_chunks_user
                    ON seller_kb_chunks (user_id, doc_id);
                CREATE TABLE IF NOT EXISTS seller_catalog_skus (
                    user_id TEXT NOT NULL,
                    service_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, service_id)
                );
                """
            )
            for stmt in (
                "ALTER TABLE seller_company_docs ADD COLUMN category TEXT NOT NULL DEFAULT 'general'",
                "ALTER TABLE seller_kb_chunks ADD COLUMN category TEXT NOT NULL DEFAULT 'general'",
            ):
                try:
                    conn.execute(stmt)
                except sqlite3.OperationalError:
                    pass

    def _sb_headers(self, access_token: str) -> dict[str, str]:
        return {
            "apikey": self.settings.supabase_publishable_key,
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        }

    # 1. Company Profile
    def get_profile_with_status(self, user_id: str, access_token: str = "") -> tuple[SellerCompanyProfile, str]:
        if user_id == "demo-public":
            return DEMO_SELLER_PROFILE, "demo_sandbox"

        sync_status = "local_only"
        if access_token and self.settings.supabase_configured:
            try:
                url = (
                    f"{self.settings.supabase_url.rstrip('/')}/rest/v1/seller_profiles"
                    f"?select=company_name,business_unit,payload_json,updated_at&limit=1"
                )
                with httpx.Client(timeout=6.0) as client:
                    resp = client.get(url, headers=self._sb_headers(access_token))
                if resp.status_code == 200:
                    sync_status = "supabase_live"
                    rows = resp.json() or []
                    if rows:
                        row = rows[0]
                        payload = row.get("payload_json") or {}
                        if isinstance(payload, str):
                            payload = json.loads(payload)
                        merged = {
                            **payload,
                            "company_name": payload.get("company_name") or row.get("company_name") or "",
                            "business_unit": payload.get("business_unit") or row.get("business_unit") or "",
                            "updated_at": str(row.get("updated_at") or payload.get("updated_at") or ""),
                        }
                        prof = SellerCompanyProfile.model_validate(merged)
                        with self._connect() as conn:
                            conn.execute(
                                """
                                INSERT INTO seller_profiles (user_id, payload_json, updated_at)
                                VALUES (?, ?, ?)
                                ON CONFLICT(user_id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at
                                """,
                                (user_id, prof.model_dump_json(), prof.updated_at or datetime.now(timezone.utc).isoformat()),
                            )
                        return prof, sync_status
                elif resp.status_code in (400, 404):
                    sync_status = "schema_missing"
            except Exception:
                sync_status = "local_only"

        with self._connect() as conn:
            row = conn.execute("SELECT payload_json FROM seller_profiles WHERE user_id = ?", (user_id,)).fetchone()
        if row:
            try:
                return SellerCompanyProfile.model_validate(json.loads(row["payload_json"])), sync_status
            except Exception:
                pass
        return SellerCompanyProfile(), sync_status

    def get_profile(self, user_id: str, access_token: str = "") -> SellerCompanyProfile:
        prof, _ = self.get_profile_with_status(user_id, access_token=access_token)
        return prof

    def save_profile(
        self,
        user_id: str,
        profile: SellerCompanyProfile,
        access_token: str = "",
    ) -> tuple[SellerCompanyProfile, str]:
        now = datetime.now(timezone.utc).isoformat()
        clean = profile.model_copy(
            update={
                "company_name": profile.company_name.strip(),
                "business_unit": profile.business_unit.strip(),
                "tagline": profile.tagline.strip(),
                "core_offerings": [x.strip() for x in profile.core_offerings if x.strip()][:12],
                "key_differentiators": [x.strip() for x in profile.key_differentiators if x.strip()][:10],
                "certifications_sla": profile.certifications_sla.strip(),
                "presenter_team": profile.presenter_team.strip() or "Tim Enterprise Solution",
                "updated_at": now,
            }
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO seller_profiles (user_id, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at
                """,
                (user_id, clean.model_dump_json(), now),
            )

        sync_status = "demo_sandbox" if user_id == "demo-public" else "local_only"
        if user_id != "demo-public" and access_token and self.settings.supabase_configured:
            try:
                url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/seller_profiles"
                with httpx.Client(timeout=6.0) as client:
                    resp = client.post(
                        url,
                        headers=self._sb_headers(access_token),
                        json={
                            "user_id": user_id,
                            "company_name": clean.company_name,
                            "business_unit": clean.business_unit,
                            "payload_json": clean.model_dump(),
                            "updated_at": now,
                        },
                    )
                if resp.status_code in (200, 201, 204):
                    sync_status = "supabase_live"
                elif resp.status_code in (400, 404):
                    sync_status = "schema_missing"
            except Exception:
                sync_status = "local_only"

        return clean, sync_status

    def auto_research_company_profile(
        self,
        company_name: str,
        website_url: str,
        user_creds: dict[str, str],
    ) -> dict[str, Any]:
        """1-Box AI Auto-Research for user's own company profile."""
        llm = LiveLLMClient()
        if not llm.is_live_ready(user_creds):
            raise ValueError("Simpan API Key / Google Cloud Vertex AI di menu API Keys terlebih dahulu untuk AI Auto-Research.")

        sys_prompt = (
            "Kamu adalah Enterprise B2B Market Researcher. Susun profil perusahaan penjual yang faktual, ringkas, "
            "dan akurat untuk konteks penyusunan proposal RFP/KAK/TOR di Indonesia. Kembalikan HANYA 1 JSON valid."
        )
        usr_prompt = (
            f"Nama Perusahaan: {company_name}\nWebsite: {website_url or '-'}\n\n"
            "Kembalikan JSON persis seperti berikut:\n"
            "{\n"
            '  "company_name": "Nama resmi perusahaan",\n'
            '  "business_unit": "Unit bisnis B2B / Enterprise utama",\n'
            '  "tagline": "1 kalimat proposisi nilai B2B",\n'
            '  "core_offerings": ["4-6 produk/layanan B2B inti"],\n'
            '  "key_differentiators": ["3-5 keunggulan utama vs kompetitor"],\n'
            '  "certifications_sla": "Sertifikasi utama, SLA, dan standar kepatuhan",\n'
            '  "presenter_team": "Tim Enterprise Solution Architecture"\n'
            "}"
        )
        parsed, meta = llm.generate_json_strict(
            sys_prompt, usr_prompt, user_creds=user_creds, use_web_search=True, max_tokens=4096, temperature=0.2
        )
        profile = SellerCompanyProfile(
            company_name=str(parsed.get("company_name") or company_name)[:160],
            business_unit=str(parsed.get("business_unit") or "Enterprise Solutions")[:160],
            tagline=str(parsed.get("tagline") or "")[:240],
            core_offerings=[str(x).strip() for x in (parsed.get("core_offerings") or []) if str(x).strip()][:10],
            key_differentiators=[str(x).strip() for x in (parsed.get("key_differentiators") or []) if str(x).strip()][:8],
            certifications_sla=str(parsed.get("certifications_sla") or "ISO 27001 · SLA 99.9%")[:280],
            presenter_team=str(parsed.get("presenter_team") or "Tim Enterprise Solution Architecture")[:120],
        )
        return {
            "seller_profile": profile,
            "model_used": f"{meta.get('provider', 'byok')}:{meta.get('model', 'live')}",
        }

    # 2. Chunked RAG KB
    def add_company_document(
        self,
        user_id: str,
        filename: str,
        raw: bytes,
        access_token: str = "",
        category: str = "general",
    ) -> dict[str, Any]:
        pages_pairs, page_count = extract_document_pages(filename, raw)
        doc_id = f"cdoc-{uuid.uuid4().hex[:10]}"
        ext = Path(filename).suffix.lower().lstrip(".") or "doc"
        now = datetime.now(timezone.utc).isoformat()

        chunks_to_store: list[dict[str, Any]] = []
        full_texts: list[str] = []
        for pno, ptext in pages_pairs:
            full_texts.append(f"[Hal {pno}] {ptext}")
            for sub in _chunk_text(ptext, max_chars=920, overlap=120):
                chunks_to_store.append(
                    {
                        "chunk_id": f"{doc_id}-c{len(chunks_to_store) + 1:03d}",
                        "doc_id": doc_id,
                        "user_id": user_id,
                        "filename": filename,
                        "page_number": pno,
                        "content": sub,
                        "created_at": now,
                        "category": category,
                    }
                )
                if len(chunks_to_store) >= 120:
                    break
            if len(chunks_to_store) >= 120:
                break

        full_text = "\n".join(full_texts)[:24000].strip()
        if not chunks_to_store:
            fallback_txt = f"Dokumen perusahaan diunggah: {filename}."
            full_text = fallback_txt
            chunks_to_store.append(
                {
                    "chunk_id": f"{doc_id}-c001",
                    "doc_id": doc_id,
                    "user_id": user_id,
                    "filename": filename,
                    "page_number": 1,
                    "content": fallback_txt,
                    "created_at": now,
                        "category": category,
                }
            )

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO seller_company_docs (doc_id, user_id, filename, source_type, page_count, extracted_text, created_at, category)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (doc_id, user_id, filename, ext, max(1, page_count), full_text, now, category),
            )
            conn.executemany(
                """
                INSERT INTO seller_kb_chunks (chunk_id, doc_id, user_id, filename, page_number, content, created_at, category)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (c["chunk_id"], c["doc_id"], c["user_id"], c["filename"], c["page_number"], c["content"], c["created_at"], category)
                    for c in chunks_to_store
                ],
            )

        synced_chunks = False
        if user_id != "demo-public" and access_token and self.settings.supabase_configured:
            try:
                base = self.settings.supabase_url.rstrip("/")
                headers = self._sb_headers(access_token)
                with httpx.Client(timeout=10.0) as client:
                    r_doc = client.post(
                        f"{base}/rest/v1/kb_documents",
                        headers=headers,
                        json={
                            "doc_id": doc_id,
                            "user_id": user_id,
                            "filename": filename,
                            "source_type": ext,
                            "page_count": max(1, page_count),
                            "chunk_count": len(chunks_to_store),
                            "embedding_mode": "local_free",
                            "created_at": now,
                        },
                    )
                    if r_doc.status_code in (200, 201, 204):
                        for i in range(0, len(chunks_to_store), 40):
                            r_ch = client.post(f"{base}/rest/v1/kb_chunks", headers=headers, json=chunks_to_store[i : i + 40])
                            if r_ch.status_code in (200, 201, 204):
                                synced_chunks = True
            except Exception:
                synced_chunks = False

        return {
            "doc_id": doc_id,
            "filename": filename,
            "source_type": ext,
            "page_count": max(1, page_count),
            "chunk_count": len(chunks_to_store),
            "synced_to_supabase": synced_chunks,
            "preview": chunks_to_store[0]["content"][:280],
            "created_at": now,
                        "category": category,
        }

    def delete_company_document(self, user_id: str, doc_id: str, access_token: str = "") -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM seller_kb_chunks WHERE user_id = ? AND doc_id = ?", (user_id, doc_id))
            cur = conn.execute("DELETE FROM seller_company_docs WHERE user_id = ? AND doc_id = ?", (user_id, doc_id))
            deleted = cur.rowcount > 0
        if user_id != "demo-public" and access_token and self.settings.supabase_configured:
            try:
                url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/kb_documents?doc_id=eq.{doc_id}"
                with httpx.Client(timeout=5.0) as client:
                    r = client.delete(url, headers=self._sb_headers(access_token))
                    if r.status_code in (200, 204):
                        deleted = True
            except Exception:
                pass
        return deleted

    def list_company_documents(self, user_id: str, access_token: str = "") -> tuple[list[dict[str, Any]], str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM seller_company_docs WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
            ).fetchall()
            chunk_counts = dict(
                conn.execute(
                    "SELECT doc_id, COUNT(*) FROM seller_kb_chunks WHERE user_id = ? GROUP BY doc_id", (user_id,)
                ).fetchall()
            )
        local_docs = [
            {
                "doc_id": r["doc_id"],
                "filename": r["filename"],
                "source_type": r["source_type"],
                "page_count": int(r["page_count"]),
                "chunk_count": int(chunk_counts.get(r["doc_id"]) or 1),
                "embedding_mode": "chunked_rag",
                "preview": r["extracted_text"][:280],
                "local": True,
            }
            for r in rows
        ]
        shared_docs, src = self.suite.fetch_shared_kb_documents(user_id, access_token)
        seen = {d["doc_id"] for d in local_docs}
        merged = list(local_docs)
        for sd in shared_docs:
            if sd.get("doc_id") not in seen:
                merged.append({**sd, "local": False})
        return merged, ("local+supabase" if local_docs and src == "supabase_live" else ("local_saved" if local_docs else src))

    def _load_all_chunks(self, user_id: str, access_token: str = "") -> list[dict[str, Any]]:
        chunks_map: dict[str, dict[str, Any]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT chunk_id, doc_id, filename, page_number, content FROM seller_kb_chunks WHERE user_id = ? ORDER BY created_at DESC LIMIT 400",
                (user_id,),
            ).fetchall()
            for r in rows:
                chunks_map[r["chunk_id"]] = {
                    "chunk_id": r["chunk_id"],
                    "doc_id": r["doc_id"],
                    "filename": r["filename"],
                    "page_number": int(r["page_number"]),
                    "content": r["content"],
                    "source": "local",
                }

        if user_id != "demo-public" and access_token and self.settings.supabase_configured:
            try:
                url = (
                    f"{self.settings.supabase_url.rstrip('/')}/rest/v1/kb_chunks"
                    f"?select=chunk_id,doc_id,filename,page_number,content&order=created_at.desc&limit=400"
                )
                with httpx.Client(timeout=6.0) as client:
                    resp = client.get(url, headers=self._sb_headers(access_token))
                if resp.status_code == 200:
                    for r in resp.json() or []:
                        cid = str(r.get("chunk_id") or "")
                        if cid and cid not in chunks_map and r.get("content"):
                            chunks_map[cid] = {
                                "chunk_id": cid,
                                "doc_id": str(r.get("doc_id") or ""),
                                "filename": str(r.get("filename") or "kb_doc"),
                                "page_number": int(r.get("page_number") or 1),
                                "content": str(r.get("content")),
                                "source": "supabase",
                            }
            except Exception:
                pass
        return list(chunks_map.values())

    def search_kb_chunks(
        self,
        user_id: str,
        query: str,
        access_token: str = "",
        top_k: int = 8,
        category: str = "",
    ) -> list[dict[str, Any]]:
        from app.services.hybrid_rag import HybridRagStore
        hrag = HybridRagStore(db_path=self.db_path, settings=self.settings)
        # Delegate to hybrid rag
        local_chunks = self._load_all_chunks(user_id, access_token=access_token)
        hits = hrag.search_company_kb_hybrid(
            user_id=user_id,
            query=query,
            access_token=access_token,
            category=category,
            top_k=top_k,
            local_chunks=local_chunks,
        )
        # Ensure returned dicts contain "content"
        for hit in hits:
            if "content" not in hit:
                hit["content"] = hit.get("text") or ""
        return hits
    def get_company_docs_prompt_context(self, user_id: str, query: str = "", access_token: str = "", top_k: int = 8) -> str:
        hits = self.search_kb_chunks(user_id, query=query, access_token=access_token, top_k=top_k, category="")
        if not hits:
            return ""
        return "\n".join(f"- [{h['filename']} · Hal {h['page_number']}]: {h['content'][:680]}" for h in hits)

    # 3. Product Catalog CRUD + Universal AI Extractor
    def add_catalog_item(
        self,
        user_id: str,
        req: SellerCatalogItemCreate,
        access_token: str = "",
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        sid = req.service_id.strip() or f"SKU-{req.treatment[:3].upper()}-{uuid.uuid4().hex[:4].upper()}"
        item = {
            "service_id": sid,
            "name": req.name.strip(),
            "treatment": req.treatment,
            "billing_model": req.billing_model.strip() or "OTC+MRC",
            "uom": req.uom.strip() or "Unit / Bulan",
            "otc_idr": float(req.otc_idr),
            "mrc_idr": float(req.mrc_idr),
            "margin_pct": float(req.margin_pct),
            "notes": req.notes.strip(),
        }
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO seller_catalog_skus (user_id, service_id, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, service_id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at
                """,
                (user_id, sid, json.dumps(item), now),
            )
        if user_id != "demo-public" and access_token and self.settings.supabase_configured:
            try:
                url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/product_catalog"
                with httpx.Client(timeout=6.0) as client:
                    client.post(
                        url,
                        headers=self._sb_headers(access_token),
                        json={
                            "user_id": user_id,
                            "service_id": sid,
                            "treatment": item["treatment"],
                            "billing_model": item["billing_model"],
                            "payload_json": item,
                            "updated_at": now,
                        },
                    )
            except Exception:
                pass
        return item

    def delete_catalog_item(self, user_id: str, service_id: str, access_token: str = "") -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM seller_catalog_skus WHERE user_id = ? AND service_id = ?", (user_id, service_id))
            deleted = cur.rowcount > 0
        if user_id != "demo-public" and access_token and self.settings.supabase_configured:
            try:
                url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/product_catalog?service_id=eq.{service_id}"
                with httpx.Client(timeout=5.0) as client:
                    client.delete(url, headers=self._sb_headers(access_token))
            except Exception:
                pass
        return deleted

    def extract_catalog_items_universal(
        self,
        *,
        filename: str = "",
        raw_bytes: bytes | None = None,
        pasted_text: str = "",
        user_creds: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        raw_corpus = ""
        if raw_bytes and filename:
            pages, _ = extract_document_pages(filename, raw_bytes)
            raw_corpus = "\n\n".join(f"[Hal/Sheet {p}] {txt}" for p, txt in pages)
        elif pasted_text.strip():
            raw_corpus = pasted_text.strip()

        if not raw_corpus.strip():
            raise ValueError("Tidak ada teks/tabel yang terbaca dari file atau teks yang dimasukkan.")

        valid_treatments = {"Connectivity", "Cloud & DC", "ICT Service", "License Software", "Hardware / CPE"}
        llm = LiveLLMClient()
        if llm.is_live_ready(user_creds):
            sys_prompt = (
                "Kamu adalah Commercial Pricing & Product Catalog Specialist B2B Enterprise di Indonesia. "
                "Ekstrak SEMUA produk/layanan dan harganya dari dokumen quotation PDF, Excel BoQ, Word proposal, PPTX, atau chat/email "
                "menjadi daftar Product Catalog & Pricing terstruktur.\n"
                "ATURAN:\n"
                "1. Harga `otc_idr` & `mrc_idr` wajib dalam RUPIAH PENUH (misal Rp 15 Juta -> 15000000). Jika USD, konversi x 16000.\n"
                "2. Jika hanya harga tahunan (ARC), set billing_model='ARC' dan mrc_idr=harga_tahunan/12.\n"
                "3. Jika sekali beli/pasang, set billing_model='One-Time', otc_idr=harga, mrc_idr=0.\n"
                "4. Klasifikasikan `treatment`: Connectivity | Cloud & DC | ICT Service | License Software | Hardware / CPE.\n"
                "Jawab HANYA 1 JSON valid."
            )
            usr_prompt = (
                f"Sumber: {filename or 'Teks Penawaran'}\n\n=== ISI DOKUMEN ===\n{raw_corpus[:18000]}\n\n"
                "Kembalikan JSON:\n"
                '{"summary": "1 kalimat ringkasan", "items": [{"service_id": "SKU-01", "name": "Nama produk", '
                '"treatment": "Connectivity | Cloud & DC | ICT Service | License Software | Hardware / CPE", '
                '"billing_model": "OTC+MRC | MRC (OpEx) | ARC | One-Time | Man-Day", "uom": "Site / Bulan", '
                '"otc_idr": 0, "mrc_idr": 0, "margin_pct": 38, "notes": "Spesifikasi singkat"}]}'
            )
            parsed, meta = llm.generate_json_strict(
                sys_prompt, usr_prompt, user_creds=user_creds, use_web_search=False, max_tokens=16384, temperature=0.15
            )
            raw_items = parsed.get("items") if isinstance(parsed.get("items"), list) else []
            extracted: list[dict[str, Any]] = []
            for idx, it in enumerate(raw_items[:60], start=1):
                if not isinstance(it, dict) or not it.get("name"):
                    continue
                tr = str(it.get("treatment") or "ICT Service")
                if tr not in valid_treatments:
                    tr = "ICT Service"
                extracted.append(
                    {
                        "service_id": str(it.get("service_id") or f"SKU-{tr[:3].upper()}-{idx:02d}")[:32],
                        "name": str(it["name"]).strip()[:150],
                        "treatment": tr,
                        "billing_model": str(it.get("billing_model") or "OTC+MRC")[:20],
                        "uom": str(it.get("uom") or "Unit / Bulan")[:40],
                        "otc_idr": max(0.0, float(it.get("otc_idr") or 0)),
                        "mrc_idr": max(0.0, float(it.get("mrc_idr") or 0)),
                        "margin_pct": max(0.0, min(95.0, float(it.get("margin_pct") or 38))),
                        "notes": str(it.get("notes") or "")[:240],
                    }
                )
            return {
                "summary": str(parsed.get("summary") or f"Berhasil mengekstrak {len(extracted)} produk."),
                "source_name": filename or "Pasted quotation",
                "model_used": f"{meta.get('provider', 'byok')}:{meta.get('model', 'live')}",
                "items": extracted,
            }

        if raw_bytes and filename and Path(filename).suffix.lower() in (".csv", ".xlsx", ".xlsm"):
            rows_parsed = self._parse_tabular_catalog_rows(filename, raw_bytes)
            return {
                "summary": f"Diekstrak secara tabular ({len(rows_parsed)} item) dari {filename}.",
                "source_name": filename,
                "model_used": "tabular-parser",
                "items": rows_parsed,
            }

        raise ValueError("Tambahkan API Key / Google Cloud Vertex AI di menu API Keys untuk mengekstrak katalog dari PDF, Word, PPTX, atau teks bebas.")

    def _parse_tabular_catalog_rows(self, filename: str, raw: bytes) -> list[dict[str, Any]]:
        ext = Path(filename).suffix.lower()
        rows_data: list[dict[str, str]] = []
        if ext == ".csv":
            reader = csv.DictReader(io.StringIO(raw.decode("utf-8", errors="ignore")))
            rows_data = [{str(k or "").strip().lower(): str(v or "").strip() for k, v in r.items()} for r in reader]
        elif ext in (".xlsx", ".xlsm"):
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            ws = wb.active
            if ws:
                it = ws.iter_rows(values_only=True)
                headers = [str(h or "").strip().lower() for h in next(it, ())]
                for vals in it:
                    if not any(vals):
                        continue
                    rows_data.append(
                        {headers[i]: str(vals[i] if i < len(vals) and vals[i] is not None else "").strip() for i in range(len(headers)) if headers[i]}
                    )

        valid_treatments = {"Connectivity", "Cloud & DC", "ICT Service", "License Software", "Hardware / CPE"}

        def _num(v: str) -> float:
            cleaned = "".join(ch for ch in v if ch.isdigit() or ch == ".")
            try:
                return float(cleaned) if cleaned else 0.0
            except ValueError:
                return 0.0

        items: list[dict[str, Any]] = []
        for idx, row in enumerate(rows_data[:100], start=1):
            name = row.get("name") or row.get("product") or row.get("service_name") or row.get("nama") or ""
            if len(name) < 2:
                continue
            raw_t = row.get("treatment") or row.get("category") or row.get("kategori") or "ICT Service"
            matched_t = "ICT Service"
            for vt in valid_treatments:
                if raw_t.lower() in vt.lower() or vt.lower().split()[0] in raw_t.lower():
                    matched_t = vt
                    break
            items.append(
                {
                    "service_id": row.get("service_id") or row.get("sku") or f"SKU-{matched_t[:3].upper()}-{idx:02d}",
                    "name": name,
                    "treatment": matched_t,
                    "billing_model": row.get("billing_model") or row.get("billing") or "OTC+MRC",
                    "uom": row.get("uom") or row.get("unit") or "Unit / Bulan",
                    "otc_idr": _num(row.get("otc_idr") or row.get("otc") or "0"),
                    "mrc_idr": _num(row.get("mrc_idr") or row.get("mrc") or row.get("harga") or "0"),
                    "margin_pct": _num(row.get("margin_pct") or row.get("margin") or "38") or 38.0,
                    "notes": row.get("notes") or row.get("keterangan") or "",
                }
            )
        return items

    def list_effective_rate_card(self, user_id: str, access_token: str = "") -> tuple[list[dict[str, Any]], str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM seller_catalog_skus WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        local_skus = [json.loads(r["payload_json"]) for r in rows]
        shared_skus, src = self.suite.fetch_shared_rate_card(user_id, access_token)
        seen = {s["service_id"] for s in local_skus}
        merged = list(local_skus)
        for s in shared_skus:
            if s.get("service_id") not in seen:
                merged.append(s)
        return merged, ("local+supabase" if local_skus and src == "supabase_live" else ("local_saved" if local_skus else src))

    def answer_kb_question(self, user_id: str, question: str, category: str = "", user_creds: dict[str, str] | None = None, access_token: str = "", execution_mode: str = "free_python") -> dict[str, Any]:
        hits = self.search_kb_chunks(user_id, query=question, access_token=access_token, top_k=6, category=category)
        if not hits:
            return {"answer": "Tidak ditemukan konteks yang relevan di Knowledge Base.", "sources": []}
        
        ctx = "\n".join(f"- [{h['filename']} · Hal {h['page_number']}]: {h['content'][:680]}" for h in hits)
        llm = LiveLLMClient()
        
        sys_prompt = "Kamu adalah AI Assistant untuk RAG Q&A. Jawab pertanyaan HANYA berdasarkan konteks dokumen yang diberikan. Jika tidak ada di konteks, bilang tidak tahu."
        usr_prompt = f"Konteks:\n{ctx}\n\nPertanyaan: {question}"
        
        if execution_mode == "live_byok" and llm.is_live_ready(user_creds or {}):
            answer, _ = llm.generate_text(sys_prompt, usr_prompt, user_creds=user_creds)
        else:
            answer = "Jawaban mock RAG karena mode free_python."
            
        return {
            "answer": answer,
            "sources": [{"filename": h["filename"], "page": h.get("page_number", 1)} for h in hits]
        }

    def save_company_template(self, user_id: str, filename: str, raw_bytes: bytes) -> str:
        tpl_dir = self.settings.template_dir / "company"
        tpl_dir.mkdir(parents=True, exist_ok=True)
        safe_uid = re.sub(r"[^a-zA-Z0-9_-]", "_", (user_id or "user").strip()) or "user"
        raw_name = Path(filename or "template.pptx").name
        safe_file = re.sub(r"[^a-zA-Z0-9._-]", "_", raw_name).strip("._") or "template.pptx"
        if not safe_file.lower().endswith(".pptx"):
            safe_file = f"{safe_file}.pptx"
        safe_name = f"{safe_uid}_{safe_file}"

        # Clean up previous template(s) and cached profile(s) for this user
        for existing in list(tpl_dir.iterdir()):
            if existing.is_file() and (
                existing.name.startswith(f"{safe_uid}_") or existing.name.startswith(f"{user_id}_")
            ):
                if existing.name != safe_name and existing.name != f"{safe_name}.profile.json":
                    try:
                        existing.unlink()
                    except OSError:
                        pass

        out_path = tpl_dir / safe_name
        out_path.write_bytes(raw_bytes)

        # Automatically analyze Master Template DNA & cache sidecar profile JSON
        try:
            from app.services.pptx_master_analyzer import analyze_pptx_master

            profile = analyze_pptx_master(raw_bytes, filename=filename or safe_file)
            profile_path = tpl_dir / f"{safe_name}.profile.json"
            profile_path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        except Exception:
            pass

        return str(out_path)

    def get_company_template_path(self, user_id: str) -> Path | None:
        tpl_dir = self.settings.template_dir / "company"
        if not tpl_dir.exists():
            return None
        safe_uid = re.sub(r"[^a-zA-Z0-9_-]", "_", (user_id or "user").strip()) or "user"
        candidates: list[Path] = []
        for f in tpl_dir.iterdir():
            if not f.is_file() or f.suffix.lower() != ".pptx":
                continue
            if f.name.startswith(f"{safe_uid}_") or f.name.startswith(f"{user_id}_"):
                candidates.append(f)
        if not candidates:
            return None
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return candidates[0]

    def inspect_company_template(self, user_id: str) -> MasterTemplateProfile | None:
        tpl_path = self.get_company_template_path(user_id)
        if tpl_path is None or not tpl_path.exists():
            return None
        profile_path = tpl_path.with_name(f"{tpl_path.name}.profile.json")
        if profile_path.exists():
            try:
                return MasterTemplateProfile.model_validate_json(profile_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        try:
            from app.services.pptx_master_analyzer import analyze_pptx_master

            raw_bytes = tpl_path.read_bytes()
            profile = analyze_pptx_master(raw_bytes, filename=tpl_path.name)
            profile_path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
            return profile
        except Exception:
            return None
