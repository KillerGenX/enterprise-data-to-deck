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

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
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
    DiscussionMessage,
    DiscussionReplyRequest,
    ExecutionMode,
    GenerateStageRequest,
    KbSearchRequest,
    LockedDeckBrief,
    OutlineSaveRequest,
    OutlineSlideItem,
    PinSqlSlideRequest,
    SellerCatalogItemCreate,
    SellerCompanyProfile,
    SlideRefineRequest,
    SlidesSaveRequest,
    SqlExploreRequest,
    VaultModelScanRequest,
)
from app.services.deck_pipeline import (
    build_full_deck_pipeline,
    generate_slide_outline,
    process_discussion_turn,
    refine_single_slide,
    run_nl_to_sql_explore,
    start_initial_briefing,
)
from app.services.deck_store import (
    compute_portfolio_metrics,
    delete_deck,
    get_deck,
    list_decks,
    save_deck,
)
from app.services.duckdb_engine import profile_deck_tables
from app.services.html_exporter import export_deck_to_html_bytes
from app.services.memory_store import CumulativeMemoryStore
from app.services.pdf_exporter import export_deck_to_pdf_bytes
from app.services.pptx_exporter import export_deck_to_pptx_bytes
from app.services.seller_context_store import SellerContextStore
from app.services.universal_ingestor import ingest_universal_inputs

settings = get_settings()
_vault_singleton = CredentialVault()
_seller_ctx_singleton = SellerContextStore()
_memory_store_singleton = CumulativeMemoryStore()


def get_vault() -> CredentialVault:
    return _vault_singleton


def get_seller_ctx() -> SellerContextStore:
    return _seller_ctx_singleton


def get_memory_store() -> CumulativeMemoryStore:
    return _memory_store_singleton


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
        "version": settings.app_version,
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
    user: AuthenticatedUser = Depends(resolve_user),
    seller_ctx: SellerContextStore = Depends(get_seller_ctx),
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    added = []
    for f in files:
        raw = await f.read()
        doc = seller_ctx.add_company_document(user.user_id, f.filename or "company_doc.pdf", raw, user.access_token)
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
    slide_count: int = Form(default=8),
    output_language: str = Form(default="id"),
    currency: str = Form(default="IDR"),
    density: str = Form(default="balanced"),
    theme_id: str = Form(default="navy-emerald"),
    brand_color: str = Form(default="#10B981"),
    execution_mode: str = Form(default="free_python"),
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

    brief = LockedDeckBrief(
        audience=audience.strip() or "Executive / BoD",
        slide_count=max(4, min(16, int(slide_count or 8))),
        output_language="en" if output_language == "en" else "id",
        currency="USD" if currency == "USD" else "IDR",
        density=density if density in ("visual_crisp", "balanced", "executive_detail") else "balanced",  # type: ignore[arg-type]
        theme_id=theme_id if theme_id in ("navy-emerald", "clean-slate", "editorial-ivory", "corporate-dark", "custom") else "navy-emerald",  # type: ignore[arg-type]
        brand_color=brand_color if re.match(r"^#[0-9a-fA-F]{6}$", brand_color or "") else "#10B981",
        brand_name=seller_profile.company_name or "",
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

    # Instant Wizard mode (`defer_briefing=True`): return parsed DuckDB tables & sources immediately (<0.5s)
    # so the UI advances straight to Wizard Step 2 and runs `/briefing` with a live elapsed timer!
    if defer_briefing and not auto_skip_discussion:
        save_deck(record, user.access_token)
        return record.model_dump(mode="json")

    # Always run Stage 2 Initial Briefing so AI analyzes the data immediately
    first_msg, updated_brief, provider_used, warning = await asyncio.to_thread(
        start_initial_briefing,
        record,
        seller_profile=seller_profile,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
    )
    record.discussion = [first_msg]
    record.brief = updated_brief
    record.llm_provider_used = provider_used
    record.llm_warning = warning

    if auto_skip_discussion:
        record.brief.confirmed = True
        kb_hits = seller_ctx.search_kb_chunks(user.user_id, record.title, access_token=user.access_token, top_k=5)
        seller_docs_ctx = "\n".join(f"- [{h['filename']}] {h['text']}" for h in kb_hits)
        outline, prov2, warn2 = await asyncio.to_thread(
            generate_slide_outline,
            record,
            seller_profile=seller_profile,
            seller_docs_ctx=seller_docs_ctx,
            db_memory_ctx=db_memory_ctx,
            execution_mode=eff_mode,
            user_creds=user_creds,
            strict_live=strict_live,
        )
        record.outline = outline
        record.status = "OUTLINED"
        record.llm_provider_used = prov2
        if warn2:
            record.llm_warning = warn2

    save_deck(record, user.access_token)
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

    first_msg, updated_brief, provider_used, warning = await asyncio.to_thread(
        start_initial_briefing,
        record,
        seller_profile=seller_profile,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
    )
    record.discussion = [first_msg]
    record.brief = updated_brief
    record.memory_sources_used = mem_sources
    record.llm_provider_used = provider_used
    record.llm_warning = warning
    save_deck(record, user.access_token)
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
    record.raw_corpus = (record.raw_corpus + "\n\n" + new_corpus).strip()[:60000]
    record.tables = live_tables
    record.pii_redacted_count += pii_cnt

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
    if len(raw) < 100:
        raise HTTPException(status_code=400, detail="File .pptx template tidak valid atau kosong.")

    settings.template_dir.mkdir(parents=True, exist_ok=True)
    safe_tpl = f"{re.sub(r'[^a-zA-Z0-9_-]', '_', deck_id)}_template.pptx"
    (settings.template_dir / safe_tpl).write_bytes(raw)
    record.custom_template_filename = safe_tpl
    save_deck(record, user.access_token)
    return {"uploaded": True, "template_filename": safe_tpl, "original_name": file.filename}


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
    kb_hits = seller_ctx.search_kb_chunks(user.user_id, record.title, access_token=user.access_token, top_k=5)
    seller_docs_ctx = "\n".join(f"- [{h['filename']}] {h['text']}" for h in kb_hits)
    db_memory_ctx, mem_sources = mem_store.build_unified_db_context(
        user_id=user.user_id,
        project_id=deck_id,
        client_label=record.title,
        access_token=user.access_token,
    )

    outline, provider_used, warning = await asyncio.to_thread(
        generate_slide_outline,
        record,
        seller_profile=seller_profile,
        seller_docs_ctx=seller_docs_ctx,
        db_memory_ctx=db_memory_ctx,
        execution_mode=eff_mode,
        user_creds=user_creds,
        strict_live=strict_live,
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
) -> dict[str, Any]:
    """Stage 3 Interactive NL-to-SQL DuckDB Data Explorer (strict read-only SQL!)."""
    record = _require_deck(deck_id, user)
    eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)
    try:
        res, provider_used, warning = await asyncio.to_thread(
            run_nl_to_sql_explore,
            record,
            question=req.question,
            raw_sql=req.raw_sql,
            execution_mode=eff_mode,
            user_creds=user_creds,
            strict_live=strict_live,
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
    kb_hits = seller_ctx.search_kb_chunks(user.user_id, record.title, access_token=user.access_token, top_k=5)
    seller_docs_ctx = "\n".join(f"- [{h['filename']}] {h['text']}" for h in kb_hits)
    db_memory_ctx, mem_sources = mem_store.build_unified_db_context(
        user_id=user.user_id,
        project_id=deck_id,
        client_label=record.title,
        access_token=user.access_token,
    )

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
            item = await queue.get()
            if item is None:
                break
            ev_name = item.get("event", "progress")
            yield f"event: {ev_name}\ndata: {json.dumps(item, ensure_ascii=False)}\n\n"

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
    for idx, sl in enumerate(req.slides, start=1):
        sl.slide_number = idx
    record.slides = req.slides
    save_deck(record, user.access_token)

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
    mem_store: CumulativeMemoryStore = Depends(get_memory_store),
) -> dict[str, Any]:
    """Stage 5: Fast ~5s Per-Slide AI Refine + Continuous Self-Learning into `agent_memory`."""
    record = _require_deck(deck_id, user)
    eff_mode, strict_live, user_creds = _resolve_execution_policy(req.execution_mode, user, vault)

    try:
        refined_slide, learning_summary, provider_used, warning = await asyncio.to_thread(
            refine_single_slide,
            record,
            slide_number,
            req.instruction,
            execution_mode=eff_mode,
            user_creds=user_creds,
            strict_live=strict_live,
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
    user: AuthenticatedUser = Depends(resolve_user),
) -> Response:
    record = _require_deck(deck_id, user)
    if not record.slides:
        raise HTTPException(status_code=400, detail="Slide belum digenerate. Selesaikan tahap Generate Full Deck terlebih dahulu.")

    clean_fmt = fmt.lower().strip()
    if clean_fmt == "pptx":
        raw = await asyncio.to_thread(export_deck_to_pptx_bytes, record)
        return Response(
            content=raw,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(record.title, "pptx")}"'},
        )
    if clean_fmt == "html":
        raw = await asyncio.to_thread(export_deck_to_html_bytes, record)
        return Response(
            content=raw,
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(record.title, "html")}"'},
        )
    if clean_fmt == "pdf":
        raw = await asyncio.to_thread(export_deck_to_pdf_bytes, record)
        return Response(
            content=raw,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(record.title, "pdf")}"'},
        )
    raise HTTPException(status_code=400, detail="Format export harus salah satu dari: pptx, html, pdf.")
