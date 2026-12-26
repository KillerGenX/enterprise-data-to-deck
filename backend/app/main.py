"""FastAPI entrypoint for DeckArchitect v1.0 — Universal Data & Story to Consulting Deck Studio (App #3).

Unified Enterprise AI Solutions Suite:
- 5-Stage Universal Flow: Universal Intake -> Interactive AI Discussion -> Editable Outline + DuckDB SQL Explorer
  -> Real-Time SSE Multi-Agent Build & Fact-Check Critic -> Live 16:9 Slide Studio + Per-Slide AI Refine.
- DuckDB Medallion Data Engineering Engine (multi-sheet Excel, CSV, JSON -> strictly read-only SQL).
- 100% Pure Live AI for Supabase logins (Google Cloud Vertex AI SA JSON, Gemini AI Studio, OpenAI-Compatible)
  + isolated Public Demo Sandbox (Rp 0) with pre-loaded DuckDB dataset.
- 2-Way Supabase Cloud Sync + Continuous AI Self-Learning (`public.deck_projects` + shared `public.agent_memory`).
- Native Editable PowerPoint (.pptx with real charts + corporate template support), Standalone HTML, & PDF Handout.
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

from app.core.config import get_settings
from app.core.llm_provider import LiveLLMClient, discover_available_models
from app.core.security import AuthenticatedUser, CredentialVault, resolve_user
from app.schemas.deck import (
    BriefUpdateRequest,
    ByokVaultSaveRequest,
    CatalogBulkSaveRequest,
    CatalogExtractTextRequest,
    CompanyAutoResearchRequest,
    DeckProjectRecord,
    DeckRecipe,
    DeckSlide,
    DeckSourceItem,
    DiscussionMessage,
    DiscussionReplyRequest,
    ExecutionMode,
    ExportMode,
    GenerateStageRequest,
    GenerateVisualRequest,
    HandoffImportRequest,
    KbQaRequest,
    KbSearchRequest,
    LockedDeckBrief,
    ManualSopCreateRequest,
    MemoryPinRequest,
    OutlineSaveRequest,
    OutlineSlideItem,
    PinSqlSlideRequest,
    SellerCatalogItemCreate,
    SellerCompanyProfile,
    SlideAddRequest,
    SlideRefineRequest,
    SlideReorderRequest,
    SlidesSaveRequest,
    SqlExploreRequest,
    VaultModelScanRequest,
)
from app.services.cross_app_handoff import (
    list_handoff_sources,
    load_handoff_payload,
)
from app.services.deck_pipeline import (
    build_full_deck_pipeline,
    generate_slide_outline,
    process_discussion_turn,
    refine_single_slide,
    refresh_deck_slides_from_duckdb,
    run_nl_to_sql_explore,
    start_initial_briefing,
)
from app.services.deck_store import (
    compute_portfolio_metrics,
    delete_deck,
    get_deck,
    list_decks,
    save_deck,
    save_duckdb_snapshot,
)
from app.services.duckdb_engine import export_tables_snapshot, profile_deck_tables
from app.services.html_exporter import export_deck_to_html
from app.services.hybrid_rag import HybridRagStore
from app.services.memory_store import CumulativeMemoryStore
from app.services.pdf_exporter import export_deck_to_pdf
from app.services.pptx_exporter import export_deck_to_pptx
from app.services.pptx_master_analyzer import analyze_pptx_master
from app.services.recipe_store import (
    clone_recipe_from_pptx,
    delete_recipe,
    get_recipe,
    list_recipes,
    save_custom_recipe,
)
from app.services.seller_context_store import SellerContextStore
from app.services.universal_ingestor import ingest_universal_inputs
from app.services.visual_asset_engine import (
    delete_user_asset,
    generate_or_render_slide_visual,
    list_assets,
    save_user_asset,
)

settings = get_settings()
_vault_singleton = CredentialVault()
_seller_ctx_singleton = SellerContextStore()
_memory_store_singleton = CumulativeMemoryStore()
_rag_store_singleton = HybridRagStore()

_VALID_THEMES = {
    "navy-emerald",
    "clean-slate",
    "editorial-ivory",
    "corporate-dark",
    "custom",
    "obsidian-gold",
    "midnight-cobalt",
    "forest-editorial",
    "terracotta-warm",
    "nordic-mono",
}
_VALID_STRATEGIES = {
    "auto",
    "customer_pitch",
    "board_review",
    "qbr_success",
    "technical_proposal",
}


def get_vault() -> CredentialVault:
    return _vault_singleton


def get_seller_ctx() -> SellerContextStore:
    return _seller_ctx_singleton


def get_memory_store() -> CumulativeMemoryStore:
    return _memory_store_singleton


def _build_rich_contexts(
    record: DeckProjectRecord,
    user: AuthenticatedUser,
    seller_ctx: SellerContextStore,
    query_hint: str = "",
) -> tuple[str, str, str]:
    """Assemble (deck_rag_ctx, product_catalog_ctx, analytics_ctx) cleanly for any pipeline stage."""
    q = (query_hint or record.title or record.brief.goal or "").strip()
    rag_hits = _rag_store_singleton.search_deck_chunks(record.deck_id, q, top_k=6)
    if not rag_hits and record.raw_corpus.strip():
        _rag_store_singleton.index_deck_documents(
            record.deck_id,
            user.user_id,
            [s.model_dump() for s in record.sources],
            record.raw_corpus,
        )
        rag_hits = _rag_store_singleton.search_deck_chunks(record.deck_id, q, top_k=6)
    deck_rag_ctx = "\n".join(
        f"- [{h.get('filename', 'doc')} p.{h.get('page_number', 1)}] {str(h.get('content', ''))[:700]}"
        for h in rag_hits
    )

    try:
        catalog_items, _ = seller_ctx.list_effective_rate_card(user.user_id, user.access_token)
    except Exception:
        catalog_items = []
    if catalog_items:
        cat_lines = []
        for it in catalog_items[:25]:
            name = it.get("name") or it.get("service_id") or "SKU"
            otc = float(it.get("otc_idr") or 0)
            mrc = float(it.get("mrc_idr") or 0)
            uom = it.get("uom") or "Unit"
            margin = it.get("margin_pct")
            treat = it.get("treatment") or "ICT Service"
            cat_lines.append(
                f"- [{it.get('service_id', 'SKU')}] {name} ({treat}) | UoM: {uom} | OTC: Rp {otc:,.0f} | MRC: Rp {mrc:,.0f} | Margin: {margin}%"
            )
        product_catalog_ctx = "\n".join(cat_lines)
    else:
        product_catalog_ctx = ""

    an_lines: list[str] = []
    for tbl in (record.tables or [])[:6]:
        ai = tbl.analytics_insights or {}
        for item in (ai.get("pareto") or [])[:2]:
            if isinstance(item, dict) and item.get("summary"):
                an_lines.append(f"- [{tbl.table_name} Pareto] {item['summary']}")
        for item in (ai.get("trends") or [])[:2]:
            if isinstance(item, dict) and item.get("summary"):
                an_lines.append(f"- [{tbl.table_name} Trend] {item['summary']}")
        for item in (ai.get("anomalies") or [])[:2]:
            if isinstance(item, dict) and item.get("summary"):
                an_lines.append(f"- [{tbl.table_name} Anomaly] {item['summary']}")
        for jc in (ai.get("join_candidates") or [])[:2]:
            an_lines.append(f"- [Join Candidate] {jc}")
        for w in (tbl.data_warnings or [])[:2]:
            an_lines.append(f"- [{tbl.table_name} Data Notice] {w}")
    analytics_ctx = "\n".join(an_lines)
    return deck_rag_ctx, product_catalog_ctx, analytics_ctx


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "DeckArchitect (App #3): Universal Any-Input to Consulting PowerPoint Studio powered by "
        "DuckDB Medallion SQL, Interactive AI Discussion, Editable Outline, Real-Time SSE Multi-Agent Build, "
        "Continuous AI Learning Memory, & Native Editable PPTX Charts."
    ),
)

cors_origins = settings.cors_origins_list
allow_all = "*" in cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if allow_all else cors_origins,
    allow_credentials=not allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_supabase_live_session(user: AuthenticatedUser) -> bool:
    return bool(user.is_authenticated and user.access_token)


def _resolve_execution_policy(
    requested_mode: ExecutionMode,
    user: AuthenticatedUser,
    vault: CredentialVault,
) -> tuple[ExecutionMode, bool, dict[str, str]]:
    """Enforce Pure Live AI for Supabase logins when creds exist; allow free_python in Demo Sandbox."""
    if _is_supabase_live_session(user):
        creds = vault.get_decrypted_credentials(user.user_id, access_token=user.access_token)
        if not LiveLLMClient().is_live_ready(creds):
            raise HTTPException(
                status_code=400,
                detail="Mode login Supabase membutuhkan Live AI. Simpan API Key / Google Cloud Vertex AI di menu API Keys terlebih dahulu.",
            )
        return "live_byok", True, creds

    if requested_mode == "live_byok":
        creds = vault.get_decrypted_credentials(user.user_id, access_token=user.access_token)
        if not LiveLLMClient().is_live_ready(creds):
            raise HTTPException(
                status_code=400,
                detail="API Key BYOK / Vertex AI belum tersimpan di menu API Keys.",
            )
        return "live_byok", True, creds

    return "free_python", False, {}


def _safe_filename(title: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", (title or "DeckArchitect").strip()).strip("_")[:64] or "DeckArchitect"
    return f"{slug}.{ext}"


def _require_deck(deck_id: str, user: AuthenticatedUser) -> DeckProjectRecord:
    rec = get_deck(deck_id, user.user_id, user.access_token)
    if not rec:
        raise HTTPException(status_code=404, detail="Deck project tidak ditemukan.")
    return rec


# ==============================================================================
# HEALTH CHECK
# ==============================================================================
@app.get("/api/v1/health")
@app.get("/health")
async def health_check(user: AuthenticatedUser = Depends(resolve_user)) -> dict[str, Any]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": "3.0.0",
        "supabase_configured": settings.supabase_configured,
        "user": {
            "user_id": user.user_id,
            "email": user.email,
            "mode": "live_rls" if user.is_authenticated else "demo_sandbox",
        },
    }


# ==============================================================================
# UNIFIED `MY COMPANY` HUB & AI LEARNING MEMORY (100% SYNCED WITH APP #1 & #2!)
# ==============================================================================
@app.get("/api/v1/suite/sync")
async def get_suite_sync(
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    profile, prof_status = seller_ctx.get_profile_with_status(user.user_id, user.access_token)
    rate_card, rc_src = seller_ctx.list_effective_rate_card(user.user_id, user.access_token)
    kb_docs, kb_src = seller_ctx.list_company_documents(user.user_id, user.access_token)
    memories, mem_status = mem_store.list_memories(user.user_id, user.access_token, limit=30)
    return {
        "seller_profile": profile.model_dump(),
        "profile_sync_status": prof_status,
        "rate_card_source": rc_src,
        "rate_card_count": len(rate_card),
        "rate_card": rate_card,
        "kb_source": kb_src,
        "kb_count": len(kb_docs),
        "kb_documents": kb_docs,
        "memory_sync_status": mem_status,
        "memories_count": len(memories),
        "memories": memories,
    }


@app.post("/api/v1/company/auto-research")
async def auto_research_company(
    req: CompanyAutoResearchRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    creds = vault.get_decrypted_credentials(user.user_id, access_token=user.access_token)
    try:
        res = await asyncio.to_thread(
            seller_ctx.auto_research_company_profile,
            req.company_name,
            req.website_url,
            creds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=f"Live AI Error: {exc}") from exc

    saved, sync_status = seller_ctx.save_profile(user.user_id, res["seller_profile"], access_token=user.access_token)
    mem_store.record_memory(
        user.user_id,
        "company_update",
        f"Profil perusahaan diriset AI: {saved.company_name} ({saved.business_unit})",
        company_name=saved.company_name,
        access_token=user.access_token,
    )
    return {
        "seller_profile": saved.model_dump(),
        "profile_sync_status": sync_status,
        "model_used": res["model_used"],
    }


@app.put("/api/v1/company/profile")
async def save_company_profile(
    req: SellerCompanyProfile,
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    saved, sync_status = seller_ctx.save_profile(user.user_id, req, access_token=user.access_token)
    if saved.company_name:
        mem_store.record_memory(
            user.user_id,
            "company_update",
            f"Profil perusahaan diperbarui: {saved.company_name} ({saved.business_unit})",
            company_name=saved.company_name,
            access_token=user.access_token,
        )
    return {"seller_profile": saved.model_dump(), "profile_sync_status": sync_status}


@app.post("/api/v1/company/documents")
async def upload_company_documents(
    files: list[UploadFile] = File(...),
    category: str = Form(default="general"),
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    added = []
    for f in files:
        raw = await f.read()
        doc = seller_ctx.add_company_document(user.user_id, f.filename or "company_doc.pdf", raw, user.access_token, category=category)
        added.append(doc)
        mem_store.record_memory(
            user.user_id,
            "company_update",
            f"Dokumen RAG diunggah ({doc['filename']}): {doc.get('preview', '')[:180]}",
            access_token=user.access_token,
        )
    docs, src = seller_ctx.list_company_documents(user.user_id, user.access_token)
    return {"added": added, "kb_source": src, "kb_count": len(docs), "kb_documents": docs}


@app.delete("/api/v1/company/documents/{doc_id}")
async def delete_company_document(
    doc_id: str,
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    ok = seller_ctx.delete_company_document(user.user_id, doc_id, user.access_token)
    if not ok:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"deleted": True, "doc_id": doc_id}


@app.post("/api/v1/company/kb/search")
async def search_company_kb(
    req: KbSearchRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    hits = seller_ctx.search_kb_chunks(user.user_id, req.query, access_token=user.access_token, top_k=req.top_k)
    return {"query": req.query, "count": len(hits), "hits": hits}


@app.post("/api/v1/company/catalog")
async def add_company_catalog_item(
    req: SellerCatalogItemCreate,
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    item = seller_ctx.add_catalog_item(user.user_id, req, user.access_token)
    rc, src = seller_ctx.list_effective_rate_card(user.user_id, user.access_token)
    return {"item": item, "rate_card_source": src, "rate_card_count": len(rc), "rate_card": rc}


@app.post("/api/v1/company/catalog/bulk")
async def add_company_catalog_bulk(
    req: CatalogBulkSaveRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    saved = [seller_ctx.add_catalog_item(user.user_id, item, user.access_token) for item in req.items]
    rc, src = seller_ctx.list_effective_rate_card(user.user_id, user.access_token)
    return {"saved_count": len(saved), "rate_card_source": src, "rate_card_count": len(rc), "rate_card": rc}


@app.delete("/api/v1/company/catalog/{service_id}")
async def delete_company_catalog_item(
    service_id: str,
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    ok = seller_ctx.delete_catalog_item(user.user_id, service_id, user.access_token)
    if not ok:
        raise HTTPException(status_code=404, detail="SKU not found.")
    return {"deleted": True, "service_id": service_id}


@app.post("/api/v1/company/catalog/extract-file")
async def extract_catalog_from_file(
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    raw = await file.read()
    creds = vault.get_decrypted_credentials(user.user_id, access_token=user.access_token)
    try:
        return await asyncio.to_thread(
            seller_ctx.extract_catalog_items_universal,
            filename=file.filename or "pricelist.pdf",
            raw_bytes=raw,
            user_creds=creds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/company/catalog/extract-text")
async def extract_catalog_from_text(
    req: CatalogExtractTextRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    creds = vault.get_decrypted_credentials(user.user_id, access_token=user.access_token)
    try:
        return await asyncio.to_thread(
            seller_ctx.extract_catalog_items_universal,
            pasted_text=req.text,
            filename=req.source_name,
            user_creds=creds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/memory")
async def list_ai_memory(
    user: AuthenticatedUser = Depends(resolve_user),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    items, status = mem_store.list_memories(user.user_id, user.access_token, limit=30)
    return {"memories": items, "count": len(items), "sync_status": status}


@app.delete("/api/v1/memory/{memory_id}")
async def delete_ai_memory(
    memory_id: str,
    user: AuthenticatedUser = Depends(resolve_user),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    mem_store.delete_memory(user.user_id, memory_id, user.access_token)
    return {"deleted": True, "memory_id": memory_id}


# ==============================================================================
# SHARED ENCRYPTED BYOK VAULT (VERTEX AI + GEMINI + OPENAI + LIVE MODEL SCAN)
# ==============================================================================
@app.get("/api/v1/vault")
async def get_vault_summary(
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
) -> dict[str, Any]:
    return vault.get_masked_summary(user.user_id, access_token=user.access_token)


@app.post("/api/v1/vault")
async def save_vault(
    req: ByokVaultSaveRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
) -> dict[str, Any]:
    if not user.is_authenticated:
        raise HTTPException(status_code=401, detail="Sign in with Supabase Auth to store personal encrypted BYOK credentials.")
    try:
        return vault.save_credentials(
            user_id=user.user_id,
            access_token=user.access_token,
            default_provider=req.default_provider,
            embedding_mode=req.embedding_mode,
            routing_mode=req.routing_mode,
            fast_model=req.fast_model,
            gemini_api_key=req.gemini_api_key,
            openai_api_key=req.openai_api_key,
            openai_base_url=req.openai_base_url,
            gemini_model=req.gemini_model,
            openai_model=req.openai_model,
            vertex_service_account_json=req.vertex_service_account_json,
            vertex_project_id=req.vertex_project_id,
            vertex_location=req.vertex_location,
            vertex_model=req.vertex_model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/vault/models")
async def scan_vault_models(
    req: VaultModelScanRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
) -> dict[str, Any]:
    if not user.is_authenticated:
        raise HTTPException(status_code=401, detail="Sign in with Supabase Auth to scan models.")
    creds = vault.get_decrypted_credentials(user.user_id, access_token=user.access_token)
    if req.provider == "vertex":
        eff_sa = (req.vertex_service_account_json or "").strip() or creds.get("vertex_service_account_json", "")
        eff_proj = (req.vertex_project_id or "").strip() or creds.get("vertex_project_id", "")
        eff_loc = (req.vertex_location or "").strip() or creds.get("vertex_location", "global")
        if not eff_sa:
            raise HTTPException(status_code=400, detail="Upload atau paste Service Account JSON Google Cloud terlebih dahulu.")
        try:
            models = discover_available_models("vertex", "", vertex_service_account_json=eff_sa, vertex_project_id=eff_proj, vertex_location=eff_loc)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"provider": "vertex", "count": len(models), "models": models}

    if req.provider == "gemini":
        effective_key = (req.api_key or "").strip() or creds.get("gemini_api_key", "")
        effective_base = ""
    else:
        effective_key = (req.api_key or "").strip() or creds.get("openai_api_key", "")
        effective_base = (req.openai_base_url or "").strip() or creds.get("openai_base_url") or "https://api.openai.com/v1"

    if not effective_key:
        raise HTTPException(status_code=400, detail="Paste an API key first before scanning models.")
    try:
        models = discover_available_models(req.provider, effective_key, effective_base)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"provider": req.provider, "count": len(models), "models": models}


@app.delete("/api/v1/vault")
async def clear_vault(
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
) -> dict[str, Any]:
    if not user.is_authenticated:
        raise HTTPException(status_code=401, detail="Sign in first.")
    vault.delete_credentials(user.user_id, access_token=user.access_token)
    return {"cleared": True}


# ==============================================================================
# STAGE 1-5: DECK STUDIO ROUTES (UNIVERSAL INTAKE, DISCUSSION, OUTLINE, SQL, SSE, REFINE)
# ==============================================================================
@app.get("/api/v1/decks")
async def list_deck_projects(user: AuthenticatedUser = Depends(resolve_user)) -> dict[str, Any]:
    decks = list_decks(user.user_id, user.access_token)
    metrics = compute_portfolio_metrics(decks)
    return {
        "metrics": metrics.model_dump(),
        "decks": [d.model_dump(mode="json") for d in decks],
    }


@app.post("/api/v1/decks/intake")
async def intake_new_deck(
    title: str = Form(default=""),
    prompt: str = Form(default=""),
    url: str = Form(default=""),
    audience: str = Form(default="Executive / BoD"),
    slide_count: int = Form(default=0),
    output_language: str = Form(default="id"),
    currency: str = Form(default="IDR"),
    density: str = Form(default="balanced"),
    theme_id: str = Form(default=""),
    brand_color: str = Form(default=""),
    execution_mode: str = Form(default="free_python"),
    story_strategy: str = Form(default="auto"),
    customer_name: str = Form(default=""),
    recipe_id: str = Form(default=""),
    auto_skip_discussion: bool = Form(default=False),
    defer_briefing: bool = Form(default=False),
    files: list[UploadFile] = File(default=[]),
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    """Stage 1 Universal Intake (<0.5s when defer_briefing=True) + optional immediate Stage 2 AI Briefing."""

    file_tuples: list[tuple[str, bytes]] = []
    for f in files or []:
        if f.filename:
            raw = await f.read()
            if len(raw) > 30 * 1024 * 1024:
                raise HTTPException(status_code=413, detail=f"File {f.filename} terlalu besar (Maks 30MB).")
            if raw:
                file_tuples.append((f.filename, raw))


    if not (prompt.strip() or url.strip() or file_tuples):
        raise HTTPException(
            status_code=400,
            detail="Berikan minimal 1 input: tulis topik/catatan, tempel URL, atau unggah file (Excel, CSV, PDF, Word, PPTX).",
        )

    eff_mode, strict_live, user_creds = _resolve_execution_policy(
        "live_byok" if execution_mode == "live_byok" else "free_python",
        user,
        vault,
    )

    deck_id = f"deck-{uuid.uuid4().hex[:10]}"
    sources, corpus, tables, pii_cnt = await asyncio.to_thread(
        ingest_universal_inputs,
        deck_id,
        prompt,
        url,
        file_tuples,
        user_creds=user_creds if eff_mode == "live_byok" else None,
    )

    inferred_title = title.strip()
    if not inferred_title:
        if file_tuples:
            inferred_title = Path(file_tuples[0][0]).stem.replace("_", " ").replace("-", " ").title()
        elif prompt.strip():
            inferred_title = " ".join(prompt.strip().split()[:9])[:90]
        else:
            inferred_title = "Executive Presentation"


    seller_profile, _ = seller_ctx.get_profile_with_status(user.user_id, user.access_token)
    db_memory_ctx, mem_sources = mem_store.build_unified_db_context(
        user_id=user.user_id,
        project_id=deck_id,
        client_label=inferred_title,
        access_token=user.access_token,
    )

    eff_brand_color = brand_color if re.match(r"^#[0-9a-fA-F]{6}$", brand_color or "") else (seller_profile.brand_color or "#059669")
    eff_brand_logo = seller_profile.brand_logo_data_url or ""
    clean_recipe_id = recipe_id.strip()
    active_recipe = get_recipe(user.user_id, clean_recipe_id) if clean_recipe_id else None

    eff_slide_count = (
        max(4, min(16, int(slide_count)))
        if int(slide_count or 0) > 0
        else (max(4, min(16, int(active_recipe.slide_count))) if active_recipe else 8)
    )
    raw_theme = (theme_id or "").strip()
    if raw_theme in _VALID_THEMES:
        eff_theme_id = raw_theme
    elif active_recipe and active_recipe.recommended_theme in _VALID_THEMES:
        eff_theme_id = active_recipe.recommended_theme
    else:
        eff_theme_id = "navy-emerald"

    raw_strategy = (story_strategy or "auto").strip()
    if raw_strategy != "auto" and raw_strategy in _VALID_STRATEGIES:
        eff_story_strategy = raw_strategy
    elif active_recipe and active_recipe.story_strategy in _VALID_STRATEGIES:
        eff_story_strategy = active_recipe.story_strategy
    else:
        eff_story_strategy = "auto"

    brief = LockedDeckBrief(
        audience=audience.strip() or "Executive / BoD",
        slide_count=eff_slide_count,
        output_language="en" if output_language == "en" else "id",
        currency="USD" if currency == "USD" else "IDR",
        density=density if density in ("visual_crisp", "balanced", "executive_detail") else "balanced",
        theme_id=eff_theme_id,
        brand_color=eff_brand_color,
        brand_logo_data_url=eff_brand_logo,
        brand_name=seller_profile.company_name or "",
        story_strategy=eff_story_strategy,
        customer_name=customer_name.strip(),
        recipe_id=active_recipe.recipe_id if active_recipe else clean_recipe_id,
        confirmed=bool(auto_skip_discussion),
    )


    record = DeckProjectRecord(
        deck_id=deck_id,
        user_id=user.user_id,
        title=inferred_title[:160],
        status="DISCUSSING",
        sources=sources,
        raw_corpus=corpus,
        tables=tables,
        brief=brief,
        memory_sources_used=mem_sources,
        pii_redacted_count=pii_cnt,
        created_at=_now_iso(),
        updated_at=_now_iso(),
    )

    # Index full documents into per-deck Hybrid FTS5 store & persist DuckDB snapshot
    _rag_store_singleton.index_deck_documents(
        deck_id,
        user.user_id,
        [s.model_dump() for s in sources],
        corpus,
    )
    if tables:
        save_duckdb_snapshot(deck_id, export_tables_snapshot(deck_id, max_rows_per_table=2000))

    # Instant Wizard mode (`defer_briefing=True`): return parsed DuckDB tables & sources immediately (<0.5s)
    # so the UI advances straight to Wizard Step 2 and runs `/briefing` with a live elapsed timer!
    if defer_briefing and not auto_skip_discussion:
        save_deck(record, user.access_token)
        return record.model_dump(mode="json")

    deck_rag_ctx, product_catalog_ctx, analytics_ctx = _build_rich_contexts(record, user, seller_ctx, prompt or inferred_title)

    # Always run Stage 2 Initial Briefing so AI analyzes the data immediately
    first_msg, updated_brief, provider_used, warning = await asyncio.to_thread(
        start_initial_briefing,
        record,
        seller_profile=seller_profile,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        recipe=active_recipe,
    )
    record.discussion = [first_msg]
    record.brief = updated_brief
    record.llm_provider_used = provider_used
    record.llm_warning = warning

    if auto_skip_discussion:
        record.brief.confirmed = True
        seller_docs_ctx = seller_ctx.get_company_docs_prompt_context(user.user_id, record.title, access_token=user.access_token, top_k=5)
        outline, prov2, warn2 = await asyncio.to_thread(
            generate_slide_outline,
            record,
            seller_profile=seller_profile,
            seller_docs_ctx=seller_docs_ctx,
            db_memory_ctx=db_memory_ctx,
            execution_mode=eff_mode,
            user_creds=user_creds,
            strict_live=strict_live,
            deck_rag_ctx=deck_rag_ctx,
            product_catalog_ctx=product_catalog_ctx,
            analytics_ctx=analytics_ctx,
            recipe=active_recipe,
        )
        record.outline = outline
        record.status = "OUTLINED"
        record.llm_provider_used = prov2
        if warn2:
            record.llm_warning = warn2

    save_deck(record, user.access_token)
    if record.tables:
        save_duckdb_snapshot(deck_id, export_tables_snapshot(deck_id, max_rows_per_table=2000))
    return record.model_dump(mode="json")


@app.post("/api/v1/decks/{deck_id}/briefing")
async def run_deck_initial_briefing(
    deck_id: str,
    req: GenerateStageRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    """Run Stage 2 Initial AI Briefing asynchronously after instant Stage 1 Intake."""
    record = _require_deck(deck_id, user)
    eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)

    seller_profile, _ = seller_ctx.get_profile_with_status(user.user_id, user.access_token)
    db_memory_ctx, mem_sources = mem_store.build_unified_db_context(
        user_id=user.user_id,
        project_id=deck_id,
        client_label=record.title,
        access_token=user.access_token,
    )
    deck_rag_ctx, product_catalog_ctx, analytics_ctx = _build_rich_contexts(record, user, seller_ctx, record.title)
    active_recipe = get_recipe(user.user_id, record.brief.recipe_id) if record.brief.recipe_id else None

    first_msg, updated_brief, provider_used, warning = await asyncio.to_thread(
        start_initial_briefing,
        record,
        seller_profile=seller_profile,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        recipe=active_recipe,
    )
    record.discussion = [first_msg]
    record.brief = updated_brief
    record.memory_sources_used = mem_sources
    record.llm_provider_used = provider_used
    record.llm_warning = warning
    save_deck(record, user.access_token)
    if record.tables:
        save_duckdb_snapshot(deck_id, export_tables_snapshot(deck_id, max_rows_per_table=2000))
    return record.model_dump(mode="json")


@app.get("/api/v1/decks/{deck_id}")
async def get_deck_detail(
    deck_id: str,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    return _require_deck(deck_id, user).model_dump(mode="json")


@app.delete("/api/v1/decks/{deck_id}")
async def delete_deck_project(
    deck_id: str,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    ok = delete_deck(deck_id, user.user_id, user.access_token)
    if not ok:
        raise HTTPException(status_code=404, detail="Deck project tidak ditemukan.")
    return {"deleted": True, "deck_id": deck_id}


@app.post("/api/v1/decks/{deck_id}/sources")
async def add_deck_sources(
    deck_id: str,
    note: str = Form(default=""),
    url: str = Form(default=""),
    files: list[UploadFile] = File(default=[]),
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    file_tuples: list[tuple[str, bytes]] = []
    for f in files or []:
        if f.filename:
            raw = await f.read()
            if len(raw) > 30 * 1024 * 1024:
                raise HTTPException(status_code=413, detail=f"File {f.filename} terlalu besar (Maks 30MB).")
            if raw:
                file_tuples.append((f.filename, raw))

    if not (note.strip() or url.strip() or file_tuples):
        raise HTTPException(status_code=400, detail="Tambahkan minimal satu file, catatan, atau URL.")

    new_sources, new_corpus, live_tables, pii_cnt = await asyncio.to_thread(
        ingest_universal_inputs,
        deck_id,
        note,
        url,
        file_tuples,
    )
    record.sources.extend(new_sources)
    record.raw_corpus = (record.raw_corpus + "\n\n" + new_corpus).strip()[:120000]
    record.tables = live_tables
    record.pii_redacted_count += pii_cnt
    _rag_store_singleton.index_deck_documents(
        deck_id,
        user.user_id,
        [s.model_dump() for s in record.sources],
        record.raw_corpus,
    )
    if live_tables:
        save_duckdb_snapshot(deck_id, export_tables_snapshot(deck_id, max_rows_per_table=2000))

    added_names = ", ".join(s.filename for s in new_sources)
    record.discussion.append(
        DiscussionMessage(
            msg_id=f"msg-{uuid.uuid4().hex[:8]}",
            role="assistant",
            content=f"Sumber tambahan berhasil diindeks: **{added_names}**. Data baru siap digunakan di Outline, SQL Explorer, dan pembuatan slide.",
            quick_replies=["Perbarui Outline dengan data baru", "Lanjutkan susun slide"],
            timestamp=_now_iso(),
        )
    )
    save_deck(record, user.access_token)
    return record.model_dump(mode="json")


@app.post("/api/v1/decks/{deck_id}/discuss")
async def discuss_deck_brief(
    deck_id: str,
    req: DiscussionReplyRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    """Stage 2 Interactive AI Discussion turn — updates LockedDeckBrief + saves `deck_preference` memory!"""
    record = _require_deck(deck_id, user)
    eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)

    record.discussion.append(
        DiscussionMessage(
            msg_id=f"msg-{uuid.uuid4().hex[:8]}",
            role="user",
            content=req.message.strip(),
            timestamp=_now_iso(),
        )
    )

    seller_profile, _ = seller_ctx.get_profile_with_status(user.user_id, user.access_token)
    db_memory_ctx, _ = mem_store.build_unified_db_context(
        user_id=user.user_id,
        project_id=deck_id,
        client_label=record.title,
        access_token=user.access_token,
    )
    deck_rag_ctx, product_catalog_ctx, analytics_ctx = _build_rich_contexts(record, user, seller_ctx, req.message)

    reply_msg, updated_brief, learned_prefs, provider_used, warning = await asyncio.to_thread(
        process_discussion_turn,
        record,
        req.message,
        brief_overrides=req.brief_overrides,
        seller_profile=seller_profile,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
            deck_rag_ctx=deck_rag_ctx,
            product_catalog_ctx=product_catalog_ctx,
            analytics_ctx=analytics_ctx,
    )

    record.discussion.append(reply_msg)
    record.brief = updated_brief
    record.llm_provider_used = provider_used
    if warning:
        record.llm_warning = warning

    # Persist extracted preferences into Continuous AI Self-Learning Memory (`agent_memory`)
    for pref in learned_prefs:
        mem_store.record_memory(
            user.user_id,
            "deck_preference",
            pref,
            account_id=deck_id,
            company_name=record.title[:80],
            access_token=user.access_token,
        )

    save_deck(record, user.access_token)
    return record.model_dump(mode="json")


@app.put("/api/v1/decks/{deck_id}/brief")
async def update_deck_brief(
    deck_id: str,
    req: BriefUpdateRequest,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    updates = req.model_dump(exclude_none=True)
    for k, v in updates.items():
        if hasattr(record.brief, k):
            setattr(record.brief, k, v)
    save_deck(record, user.access_token)
    return record.model_dump(mode="json")


@app.post("/api/v1/decks/{deck_id}/template")
async def upload_corporate_pptx_template(
    deck_id: str,
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    if not (file.filename or "").lower().endswith(".pptx"):
        raise HTTPException(status_code=400, detail="File template korporat harus berformat .pptx")
    raw = await file.read()
    if len(raw) > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ukuran template .pptx maksimal 30MB.")
    if len(raw) < 100:
        raise HTTPException(status_code=400, detail="File .pptx template tidak valid atau kosong.")

    settings.template_dir.mkdir(parents=True, exist_ok=True)
    safe_tpl = f"{re.sub(r'[^a-zA-Z0-9_-]', '_', deck_id)}_template.pptx"
    (settings.template_dir / safe_tpl).write_bytes(raw)
    record.custom_template_filename = safe_tpl
    save_deck(record, user.access_token)

    master_profile = None
    try:
        master_profile = await asyncio.to_thread(analyze_pptx_master, raw, file.filename or safe_tpl)
    except Exception:
        master_profile = None

    return {
        "uploaded": True,
        "template_filename": safe_tpl,
        "original_name": file.filename,
        "master_profile": master_profile.model_dump() if master_profile else None,
    }


@app.post("/api/v1/decks/{deck_id}/outline/generate")
async def generate_deck_outline_endpoint(
    deck_id: str,
    req: GenerateStageRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    """Stage 3: Lock brief and generate Editable Consulting Outline."""
    record = _require_deck(deck_id, user)
    eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)

    seller_profile, _ = seller_ctx.get_profile_with_status(user.user_id, user.access_token)
    seller_docs_ctx = seller_ctx.get_company_docs_prompt_context(user.user_id, record.title, access_token=user.access_token, top_k=5)
    db_memory_ctx, mem_sources = mem_store.build_unified_db_context(
        user_id=user.user_id,
        project_id=deck_id,
        client_label=record.title,
        access_token=user.access_token,
    )
    deck_rag_ctx, product_catalog_ctx, analytics_ctx = _build_rich_contexts(record, user, seller_ctx, record.brief.goal or record.title)
    active_recipe = get_recipe(user.user_id, record.brief.recipe_id) if record.brief.recipe_id else None

    outline, provider_used, warning = await asyncio.to_thread(
        generate_slide_outline,
        record,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        recipe=active_recipe,
    )
    record.brief.confirmed = True
    record.outline = outline
    record.status = "OUTLINED" if record.status != "READY" else "READY"
    record.memory_sources_used = mem_sources
    record.llm_provider_used = provider_used
    record.llm_warning = warning
    save_deck(record, user.access_token)
    return record.model_dump(mode="json")


@app.put("/api/v1/decks/{deck_id}/outline")
async def save_deck_outline_endpoint(
    deck_id: str,
    req: OutlineSaveRequest,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    normalized = []
    for idx, sl in enumerate(req.outline, start=1):
        sl.slide_number = idx
        normalized.append(sl)
    record.outline = normalized
    record.brief.slide_count = max(4, min(16, len(normalized)))
    save_deck(record, user.access_token)
    return record.model_dump(mode="json")


@app.post("/api/v1/decks/{deck_id}/data/explore")
async def explore_deck_duckdb(
    deck_id: str,
    req: SqlExploreRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    """Stage 3 Interactive NL-to-SQL DuckDB Data Explorer (strict read-only SQL!)."""
    record = _require_deck(deck_id, user)
    eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)
    deck_rag_ctx, product_catalog_ctx, analytics_ctx = _build_rich_contexts(record, user, seller_ctx, req.question or record.title)
    try:
        res, provider_used, warning = await asyncio.to_thread(
            run_nl_to_sql_explore,
            record,
            question=req.question,
            raw_sql=req.raw_sql,
            execution_mode=eff_mode,
            user_creds=user_creds,
            strict_live=strict_live,
            deck_rag_ctx=deck_rag_ctx,
            product_catalog_ctx=product_catalog_ctx,
            analytics_ctx=analytics_ctx,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"DuckDB SQL Error: {str(exc)[:200]}") from exc

    return {
        **res.model_dump(mode="json"),
        "provider_used": provider_used,
        "warning": warning,
    }


@app.post("/api/v1/decks/{deck_id}/outline/pin-sql")
async def pin_sql_result_to_outline(
    deck_id: str,
    req: PinSqlSlideRequest,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    """Pin an interactive DuckDB SQL Explorer visualization directly as a slide in the Outline."""
    record = _require_deck(deck_id, user)
    insert_pos = max(1, len(record.outline) - 1) if len(record.outline) >= 2 else len(record.outline)
    new_item = OutlineSlideItem(
        slide_number=insert_pos + 1,
        layout="chart_insight" if req.chart_series else "data_table",
        action_title=req.action_title.strip(),
        objective="Pinned DuckDB SQL Visual",
        key_points=[req.insight_summary] if req.insight_summary else ["Analisis data terverifikasi dari DuckDB SQL Explorer"],
        chart_type=req.chart_type,
        sql_query=req.sql_query,
        pinned_chart_data={
            "sql_query": req.sql_query,
            "chart_type": req.chart_type,
            "chart_series": req.chart_series[:12],
            "columns": req.table_headers[:6],
            "rows": [
                {req.table_headers[i]: row[i] for i in range(min(len(req.table_headers), len(row)))}
                for row in req.table_rows[:10]
            ]
            if req.table_headers
            else [],
        },
    )
    record.outline.insert(insert_pos, new_item)
    for idx, sl in enumerate(record.outline, start=1):
        sl.slide_number = idx
    record.brief.slide_count = max(4, min(16, len(record.outline)))
    if record.status == "DISCUSSING":
        record.status = "OUTLINED"
    save_deck(record, user.access_token)
    return record.model_dump(mode="json")


@app.post("/api/v1/decks/{deck_id}/generate-stream")
async def generate_deck_stream(
    deck_id: str,
    req: GenerateStageRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> StreamingResponse:
    """Stage 4: Real-Time SSE Streaming Multi-Agent Deck Builder + Fact-Check Critic."""
    record = _require_deck(deck_id, user)
    eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)

    seller_profile, _ = seller_ctx.get_profile_with_status(user.user_id, user.access_token)
    seller_docs_ctx = seller_ctx.get_company_docs_prompt_context(user.user_id, record.title, access_token=user.access_token, top_k=5)
    db_memory_ctx, mem_sources = mem_store.build_unified_db_context(
        user_id=user.user_id,
        project_id=deck_id,
        client_label=record.title,
        access_token=user.access_token,
    )
    deck_rag_ctx, product_catalog_ctx, analytics_ctx = _build_rich_contexts(record, user, seller_ctx, record.brief.goal or record.title)
    active_recipe = get_recipe(user.user_id, record.brief.recipe_id) if record.brief.recipe_id else None

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    def _emit(step: str, status: str, message: str) -> None:
        loop.call_soon_threadsafe(
            queue.put_nowait,
            {"event": "progress", "step": step, "status": status, "message": message},
        )

    def _worker() -> None:
        try:
            # Ensure outline exists even if user skipped straight from Discussion to Build
            if not record.outline:
                _emit("outline", "running", "Menyusun outline eksekutif otomatis sebelum render slide...")
                outline, _, _ = generate_slide_outline(
                    record,
                    seller_profile=seller_profile,
                    seller_docs_ctx=seller_docs_ctx,
                    db_memory_ctx=db_memory_ctx,
                    execution_mode=eff_mode,
                    user_creds=user_creds,
                    strict_live=strict_live,
                    deck_rag_ctx=deck_rag_ctx,
                    product_catalog_ctx=product_catalog_ctx,
                    analytics_ctx=analytics_ctx,
                    recipe=active_recipe,
                )
                record.outline = outline
                record.brief.confirmed = True
                _emit("outline", "done", f"Outline {len(outline)} slide terkunci.")

            slides, score, notes, revisions, provider_used, warning = build_full_deck_pipeline(
                record,
                seller_profile=seller_profile,
                seller_docs_ctx=seller_docs_ctx,
                db_memory_ctx=db_memory_ctx,
                execution_mode=eff_mode,
                user_creds=user_creds,
                strict_live=strict_live,
                deck_rag_ctx=deck_rag_ctx,
                product_catalog_ctx=product_catalog_ctx,
                analytics_ctx=analytics_ctx,
                recipe=active_recipe,
                progress_cb=_emit,
            )
            record.slides = slides
            record.quality_score = score
            record.critique_notes = notes
            record.revision_count += revisions
            record.status = "READY"
            record.memory_sources_used = mem_sources
            record.llm_provider_used = provider_used
            record.llm_warning = warning
            record.tables = profile_deck_tables(deck_id) or record.tables

            save_deck(record, user.access_token)

            # Save winning deck pattern into shared AI Learning Memory (`agent_memory`)
            mem_store.record_memory(
                user.user_id,
                "deck_pattern",
                (
                    f"Deck selesai '{record.title}' ({len(slides)} slide, tema {record.brief.theme_id}, "
                    f"audiens {record.brief.audience}, skor kualitas {score}/100)."
                ),
                account_id=deck_id,
                company_name=record.title[:80],
                access_token=user.access_token,
            )

            loop.call_soon_threadsafe(
                queue.put_nowait,
                {"event": "complete", "deck": record.model_dump(mode="json")},
            )
        except Exception as exc:
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {"event": "error", "detail": str(exc)[:300]},
            )
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    asyncio.create_task(asyncio.to_thread(_worker))

    async def _sse_generator():
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=12.0)
                if item is None:
                    break
                ev_name = item.get("event", "progress")
                yield f"event: {ev_name}\ndata: {json.dumps(item, ensure_ascii=False)}\n\n"
            except asyncio.TimeoutError:
                yield ": ping\n\n"


    return StreamingResponse(
        _sse_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.put("/api/v1/decks/{deck_id}/slides")
async def save_deck_slides(
    deck_id: str,
    req: SlidesSaveRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    old_slides = record.slides
    for idx, sl in enumerate(req.slides, start=1):
        sl.slide_number = idx
    record.slides = req.slides
    save_deck(record, user.access_token)
    
    mem_store.record_edit_diff_learning(user.user_id, record.title, old_slides, record.slides, access_token=user.access_token)

    if req.record_learning and req.learning_note.strip():
        mem_store.record_memory(
            user.user_id,
            "deck_correction",
            req.learning_note.strip()[:280],
            account_id=deck_id,
            company_name=record.title[:80],
            access_token=user.access_token,
        )

    return record.model_dump(mode="json")


@app.post("/api/v1/decks/{deck_id}/slides/{slide_number}/refine")
async def refine_slide_endpoint(
    deck_id: str,
    slide_number: int,
    req: SlideRefineRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    """Stage 5: Fast ~5s Per-Slide AI Refine + Continuous Self-Learning into `agent_memory`."""
    record = _require_deck(deck_id, user)
    eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)
    deck_rag_ctx, product_catalog_ctx, analytics_ctx = _build_rich_contexts(record, user, seller_ctx, req.instruction or record.title)

    try:
        refined_slide, learning_summary, provider_used, warning = await asyncio.to_thread(
            refine_single_slide,
            record,
            slide_number,
            req.instruction,
            execution_mode=eff_mode,
            user_creds=user_creds,
            strict_live=strict_live,
            deck_rag_ctx=deck_rag_ctx,
            product_catalog_ctx=product_catalog_ctx,
            analytics_ctx=analytics_ctx,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    record.slides = [refined_slide if s.slide_number == slide_number else s for s in record.slides]
    record.revision_count += 1
    record.llm_provider_used = provider_used
    if warning:
        record.llm_warning = warning
    save_deck(record, user.access_token)

    learned_mem = None
    if req.learn_preference and learning_summary:
        learned_mem = mem_store.record_memory(
            user.user_id,
            "deck_correction",
            learning_summary,
            account_id=deck_id,
            company_name=record.title[:80],
            access_token=user.access_token,
        )

    return {
        "deck": record.model_dump(mode="json"),
        "refined_slide": refined_slide.model_dump(mode="json"),
        "learned_memory": learned_mem,
    }


# ==============================================================================
# NATIVE EXPORTERS (.PPTX WITH REAL CHARTS, STANDALONE .HTML, EXECUTIVE .PDF)
# ==============================================================================
@app.get("/api/v1/decks/{deck_id}/export/{fmt}")
async def export_deck_endpoint(
    deck_id: str,
    fmt: str,
    mode: ExportMode = Query(default="client"),
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> Response:
    record = _require_deck(deck_id, user)
    if not record.slides:
        raise HTTPException(status_code=400, detail="Slide belum digenerate. Selesaikan tahap Generate Full Deck terlebih dahulu.")

    clean_fmt = fmt.lower().strip()
    if clean_fmt == "pptx":
        template_path: Path | None = None
        if record.custom_template_filename:
            cand = settings.template_dir / record.custom_template_filename
            if cand.exists():
                template_path = cand
        if template_path is None:
            company_tpl = seller_ctx.get_company_template_path(user.user_id)
            if company_tpl and Path(company_tpl).exists():
                template_path = Path(company_tpl)

        raw = await asyncio.to_thread(export_deck_to_pptx, record, template_path=template_path, mode=mode)
        return Response(
            content=raw,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(record.title, "pptx")}"'},
        )
    if clean_fmt == "html":
        html_str = await asyncio.to_thread(export_deck_to_html, record, mode=mode)
        return Response(
            content=html_str.encode("utf-8"),
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(record.title, "html")}"'},
        )
    if clean_fmt == "pdf":
        raw = await asyncio.to_thread(export_deck_to_pdf, record, mode=mode)
        return Response(
            content=raw,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(record.title, "pdf")}"'},
        )
    raise HTTPException(status_code=400, detail="Format export harus salah satu dari: pptx, html, pdf.")

@app.put("/api/v1/memory/{memory_id}/pin")
async def pin_memory_endpoint(
    memory_id: str,
    req: MemoryPinRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    mem_store.pin_memory(user.user_id, memory_id, req.pinned, access_token=user.access_token)
    return {"pinned": req.pinned, "memory_id": memory_id}

@app.post("/api/v1/memory")
async def add_manual_sop(
    req: ManualSopCreateRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    mem = mem_store.add_manual_sop(user.user_id, req.summary, category=req.category, pinned=req.pinned, access_token=user.access_token)
    return {"memory": mem}

@app.post("/api/v1/company/kb/qa")
async def kb_qa_endpoint(
    req: KbQaRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    creds = vault.get_decrypted_credentials(user.user_id, access_token=user.access_token)
    res = await asyncio.to_thread(seller_ctx.answer_kb_question, user.user_id, req.question, category=req.category, user_creds=creds, access_token=user.access_token, execution_mode=req.execution_mode)
    return res

@app.post("/api/v1/company/template")
async def upload_company_template(
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    if not (file.filename or "").lower().endswith(".pptx"):
        raise HTTPException(status_code=400, detail="File template perusahaan harus berformat .pptx")
    raw = await file.read()
    if len(raw) > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ukuran template .pptx maksimal 30MB.")
    if len(raw) < 100:
        raise HTTPException(status_code=400, detail="File .pptx template tidak valid atau kosong.")
    seller_ctx.save_company_template(user.user_id, file.filename or "template.pptx", raw)
    master_profile = seller_ctx.inspect_company_template(user.user_id)
    return {
        "uploaded": True,
        "master_profile": master_profile.model_dump() if master_profile else None,
    }


@app.get("/api/v1/company/template/inspect")
async def inspect_company_template_endpoint(
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
) -> dict[str, Any]:
    prof = seller_ctx.inspect_company_template(user.user_id)
    return {"profile": prof.model_dump() if prof else None}


# ==============================================================================
# v3.0: DECK RECIPES & CLONE MY .PPTX
# ==============================================================================
@app.get("/api/v1/recipes")
async def list_deck_recipes(
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    recipes = list_recipes(user.user_id)
    return {"recipes": [r.model_dump() for r in recipes]}


@app.post("/api/v1/recipes")
async def create_custom_deck_recipe(
    req: DeckRecipe,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    saved = save_custom_recipe(user.user_id, req)
    return {"recipe": saved.model_dump()}


@app.post("/api/v1/recipes/clone-pptx")
async def clone_deck_recipe_from_pptx(
    file: UploadFile = File(...),
    custom_name: str = Form(default=""),
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    if not (file.filename or "").lower().endswith(".pptx"):
        raise HTTPException(status_code=400, detail="File referensi harus berformat .pptx")
    raw = await file.read()
    if len(raw) > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ukuran file .pptx maksimal 30MB.")
    if len(raw) < 100:
        raise HTTPException(status_code=400, detail="File .pptx tidak valid atau kosong.")
    try:
        recipe = await asyncio.to_thread(
            clone_recipe_from_pptx,
            user.user_id,
            file.filename or "template.pptx",
            raw,
            custom_name.strip(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"recipe": recipe.model_dump()}


@app.delete("/api/v1/recipes/{recipe_id}")
async def delete_deck_recipe_endpoint(
    recipe_id: str,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    ok = delete_recipe(user.user_id, recipe_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Recipe tidak ditemukan atau merupakan recipe bawaan.")
    return {"deleted": True, "recipe_id": recipe_id}


# ==============================================================================
# v3.0: VISUAL ASSET LIBRARY & AI IMAGE GENERATOR
# ==============================================================================
@app.get("/api/v1/assets")
async def list_visual_assets_endpoint(
    category: str = Query(default=""),
    include_builtin: bool = Query(default=True),
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    items = list_assets(user.user_id, category=category, include_builtin=include_builtin)
    serialized = [it.model_dump() if hasattr(it, "model_dump") else it for it in items]
    return {"assets": serialized, "count": len(serialized)}


@app.post("/api/v1/assets/upload")
async def upload_visual_asset_endpoint(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    category: str = Form(default="Executive Strategy & Boardroom"),
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    raw = await file.read()
    if len(raw) > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ukuran file gambar maksimal 30MB.")
    if not raw:
        raise HTTPException(status_code=400, detail="File gambar kosong.")
    filename = file.filename or "asset.png"
    eff_title = title.strip() or Path(filename).stem.replace("_", " ").replace("-", " ").title()
    eff_category = category.strip() or "Executive Strategy & Boardroom"
    try:
        item = save_user_asset(user.user_id, eff_title, eff_category, raw, filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    serialized = item.model_dump() if hasattr(item, "model_dump") else item
    return {"asset": serialized}


@app.delete("/api/v1/assets/{asset_id}")
async def delete_visual_asset_endpoint(
    asset_id: str,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    ok = delete_user_asset(user.user_id, asset_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Visual asset tidak ditemukan atau merupakan asset bawaan.")
    return {"deleted": True, "asset_id": asset_id}


@app.post("/api/v1/decks/{deck_id}/slides/{slide_number}/generate-visual")
async def generate_slide_visual_endpoint(
    deck_id: str,
    slide_number: int,
    req: GenerateVisualRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    target_slide = next((s for s in record.slides if s.slide_number == slide_number), None)
    if not target_slide:
        raise HTTPException(status_code=404, detail=f"Slide {slide_number} tidak ditemukan.")

    user_creds: dict[str, str] = {}
    if user.is_authenticated or req.execution_mode == "live_byok":
        try:
            user_creds = vault.get_decrypted_credentials(user.user_id, access_token=user.access_token)
        except Exception:
            user_creds = {}

    eff_mode = (
        "live_byok"
        if (req.execution_mode == "live_byok" and LiveLLMClient().is_live_ready(user_creds))
        else "free_python"
    )
    prompt_text = (req.prompt or target_slide.hero_image_prompt or target_slide.action_title or record.title).strip()
    dark_mode = (
        record.brief.theme_id in ("corporate-dark", "obsidian-gold", "midnight-cobalt")
        or target_slide.layout == "cover"
    )

    data_url, source_label = await asyncio.to_thread(
        generate_or_render_slide_visual,
        prompt_text,
        style=req.style,
        brand_hex=record.brief.brand_color or "#059669",
        dark_mode=dark_mode,
        user_creds=user_creds or None,
        execution_mode=eff_mode,
        use_ai_if_available=req.use_ai_if_available,
        customer_industry=record.brief.customer_industry or "",
    )
    target_slide.hero_image_data_url = data_url
    target_slide.hero_image_prompt = prompt_text
    target_slide.hero_image_style = req.style
    save_deck(record, user.access_token)
    return {
        "deck": record.model_dump(mode="json"),
        "slide": target_slide.model_dump(mode="json"),
        "source": source_label,
    }


# ==============================================================================
# v3.0: 1-CLICK QBR DATA REFRESH
# ==============================================================================
@app.post("/api/v1/decks/{deck_id}/refresh-data")
async def refresh_deck_data_endpoint(
    deck_id: str,
    files: list[UploadFile] = File(...),
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    file_tuples: list[tuple[str, bytes]] = []
    for f in files or []:
        if f.filename:
            raw = await f.read()
            if len(raw) > 30 * 1024 * 1024:
                raise HTTPException(status_code=413, detail=f"File {f.filename} terlalu besar (Maks 30MB).")
            if raw:
                file_tuples.append((f.filename, raw))

    if not file_tuples:
        raise HTTPException(status_code=400, detail="Unggah minimal satu file Excel/CSV untuk refresh data.")

    new_sources, new_corpus, live_tables, pii_cnt = await asyncio.to_thread(
        ingest_universal_inputs,
        deck_id,
        "",
        "",
        file_tuples,
    )
    record.sources.extend(new_sources)
    if new_corpus:
        record.raw_corpus = (record.raw_corpus + "\n\n" + new_corpus).strip()[:120000]
    record.tables = live_tables or record.tables
    record.pii_redacted_count += pii_cnt

    if live_tables:
        save_duckdb_snapshot(deck_id, export_tables_snapshot(deck_id, max_rows_per_table=2000))

    updated_slides, refreshed_count, changes_log = await asyncio.to_thread(
        refresh_deck_slides_from_duckdb,
        record,
    )
    record.slides = updated_slides
    record.revision_count += 1
    save_deck(record, user.access_token)
    return {
        "deck": record.model_dump(mode="json"),
        "refreshed_slides": refreshed_count,
        "changes": changes_log,
    }


# ==============================================================================
# v3.0: CROSS-APP HANDOFF (APP #1 `RFP ARCHITECT` & APP #2 `ACCOUNTPILOT`)
# ==============================================================================
@app.get("/api/v1/handoff/sources")
async def list_handoff_sources_endpoint(
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    items = list_handoff_sources(user.user_id, user.access_token)
    return {"sources": [s.model_dump() for s in items]}


@app.post("/api/v1/handoff/import")
async def import_handoff_to_deck_endpoint(
    req: HandoffImportRequest,
    user: AuthenticatedUser = Depends(resolve_user),
    vault: CredentialVault = Depends(get_vault),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    try:
        payload = await asyncio.to_thread(
            load_handoff_payload,
            req.source_app,
            req.record_id,
            user.user_id,
            user.access_token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if req.execution_mode == "free_python" or not _is_supabase_live_session(user):
        eff_mode: ExecutionMode = "free_python"
        strict_live = False
        user_creds: dict[str, str] = {}
    else:
        eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)

    deck_id = f"deck-{uuid.uuid4().hex[:10]}"
    title = str(payload.get("title") or f"Executive Deck — {req.source_app.replace('_', ' ').title()}").strip()[:160]
    raw_corpus = str(payload.get("raw_corpus") or payload.get("corpus") or payload.get("summary") or title).strip()
    client_name = str(payload.get("client_name") or payload.get("customer_name") or "").strip()
    industry = str(payload.get("industry") or payload.get("customer_industry") or "").strip()
    audience = str(payload.get("audience") or "Executive / BoD & Procurement").strip()
    goal = str(payload.get("goal") or payload.get("summary") or f"Strategic pitch for {client_name or title}").strip()

    raw_sources = payload.get("sources")
    sources: list[DeckSourceItem] = []
    if isinstance(raw_sources, list):
        for s in raw_sources:
            if isinstance(s, DeckSourceItem):
                sources.append(s)
            elif isinstance(s, dict):
                try:
                    sources.append(DeckSourceItem.model_validate(s))
                except Exception:
                    continue
    if not sources:
        sources.append(
            DeckSourceItem(
                source_id=f"src-handoff-{uuid.uuid4().hex[:6]}",
                filename=f"{req.source_app}:{req.record_id}",
                source_type="text",
                char_count=len(raw_corpus),
                excerpt=raw_corpus[:400],
            )
        )

    active_recipe = get_recipe(user.user_id, req.recipe_id) if req.recipe_id else None
    seller_profile, _ = seller_ctx.get_profile_with_status(user.user_id, user.access_token)
    db_memory_ctx, mem_sources = mem_store.build_unified_db_context(
        user_id=user.user_id,
        project_id=deck_id,
        client_label=title,
        access_token=user.access_token,
    )

    eff_theme = (
        req.theme_id
        if req.theme_id in _VALID_THEMES
        else (active_recipe.recommended_theme if active_recipe else "navy-emerald")
    )
    brief = LockedDeckBrief(
        audience=audience,
        goal=goal,
        core_thesis=str(payload.get("core_thesis") or "")[:320],
        slide_count=active_recipe.slide_count if active_recipe else 8,
        density="balanced",
        output_language="en" if str(payload.get("output_language") or "id") == "en" else "id",
        currency="USD" if str(payload.get("currency") or "IDR") == "USD" else "IDR",
        theme_id=eff_theme,
        brand_color=seller_profile.brand_color or "#059669",
        brand_name=seller_profile.company_name or "",
        brand_logo_data_url=seller_profile.brand_logo_data_url or "",
        story_strategy=active_recipe.story_strategy if active_recipe else "customer_pitch",
        customer_name=client_name,
        customer_industry=industry,
        call_to_action=str(payload.get("call_to_action") or "")[:240],
        recipe_id=active_recipe.recipe_id if active_recipe else req.recipe_id,
        confirmed=True,
    )

    record = DeckProjectRecord(
        deck_id=deck_id,
        user_id=user.user_id,
        title=title,
        status="DISCUSSING",
        sources=sources,
        raw_corpus=raw_corpus,
        brief=brief,
        memory_sources_used=mem_sources,
        created_at=_now_iso(),
        updated_at=_now_iso(),
    )

    _rag_store_singleton.index_deck_documents(
        deck_id,
        user.user_id,
        [s.model_dump() for s in sources],
        raw_corpus,
    )
    seller_docs_ctx = seller_ctx.get_company_docs_prompt_context(
        user.user_id, title, access_token=user.access_token, top_k=5
    )
    deck_rag_ctx, product_catalog_ctx, analytics_ctx = _build_rich_contexts(
        record, user, seller_ctx, goal or title
    )

    outline, prov_out, warn_out = await asyncio.to_thread(
        generate_slide_outline,
        record,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        recipe=active_recipe,
    )
    record.outline = outline
    record.status = "OUTLINED"
    record.llm_provider_used = prov_out
    record.llm_warning = warn_out

    slides, score, notes, revisions, prov_build, warn_build = await asyncio.to_thread(
        build_full_deck_pipeline,
        record,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
        deck_rag_ctx=deck_rag_ctx,
        product_catalog_ctx=product_catalog_ctx,
        analytics_ctx=analytics_ctx,
        recipe=active_recipe,
    )
    record.slides = slides
    record.quality_score = score
    record.critique_notes = notes
    record.revision_count += revisions
    record.status = "READY"
    record.llm_provider_used = prov_build
    if warn_build:
        record.llm_warning = warn_build

    save_deck(record, user.access_token)
    return record.model_dump(mode="json")

@app.post("/api/v1/decks/{deck_id}/slides/add")
async def add_deck_slide(
    deck_id: str,
    req: SlideAddRequest,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    new_slide = req.slide or DeckSlide(
        slide_number=len(record.slides) + 1,
        layout=req.layout,
        action_title=req.action_title
    )
    if req.insert_after is not None:
        record.slides.insert(req.insert_after, new_slide)
    else:
        record.slides.append(new_slide)
        
    for idx, sl in enumerate(record.slides, start=1):
        sl.slide_number = idx
    save_deck(record, user.access_token)
    return record.model_dump(mode="json")

@app.post("/api/v1/decks/{deck_id}/slides/reorder")
async def reorder_deck_slides(
    deck_id: str,
    req: SlideReorderRequest,
    user: AuthenticatedUser = Depends(resolve_user),
) -> dict[str, Any]:
    record = _require_deck(deck_id, user)
    new_slides = []
    slide_map = {s.slide_number: s for s in record.slides}
    for sn in req.slide_numbers:
        if sn in slide_map:
            new_slides.append(slide_map[sn])
    for s in record.slides:
        if s.slide_number not in req.slide_numbers:
            new_slides.append(s)
            
    for idx, sl in enumerate(new_slides, start=1):
        sl.slide_number = idx
    record.slides = new_slides
    save_deck(record, user.access_token)
    return record.model_dump(mode="json")
