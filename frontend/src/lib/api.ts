import type {
  CurrencyCode,
  DeckPortfolioMetrics,
  DeckProjectRecord,
  DeckRecipe,
  DeckSlide,
  DensityMode,
  ExecutionMode,
  HandoffSourceItem,
  LockedDeckBrief,
  MasterTemplateProfile,
  OutlineSlideItem,
  OutputLanguage,
  SellerCompanyProfile,
  SqlExploreResponse,
  SuiteSyncData,
  ThemeId,
  VaultSummary,
  VisualAssetItem,
  VisualStyleType,
} from "./types";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

function buildHeaders(token?: string | null, isJson = true): HeadersInit {
  const h: Record<string, string> = {};
  if (isJson) h["Content-Type"] = "application/json";
  if (token) h["Authorization"] = `Bearer ${token}`;
  return h;
}

async function req<T>(path: string, init: RequestInit = {}, token?: string | null): Promise<T> {
  const isForm = init.body instanceof FormData;
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...buildHeaders(token, !isForm),
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export interface DeckStreamEvent {
  event: "progress" | "complete" | "error";
  step?: string;
  status?: "running" | "done" | "error";
  message?: string;
  detail?: string;
  deck?: DeckProjectRecord;
}

async function consumeDeckSse(
  path: string,
  body: Record<string, unknown>,
  token: string | null | undefined,
  onEvent: (evt: DeckStreamEvent) => void,
): Promise<DeckProjectRecord> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: buildHeaders(token, true),
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `Request failed (${res.status})`);
  }
  const reader = res.body?.getReader();
  if (!reader) throw new Error("Streaming response unavailable.");

  const decoder = new TextDecoder();
  let buffer = "";
  let completedDeck: DeckProjectRecord | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      const dataLine = block.split("\n").find((l) => l.startsWith("data: "));
      if (!dataLine) continue;
      const evt = JSON.parse(dataLine.slice(6)) as DeckStreamEvent;
      onEvent(evt);
      if (evt.event === "error") {
        throw new Error(evt.detail || "Deck generation stream error");
      }
      if (evt.event === "complete" && evt.deck) {
        completedDeck = evt.deck;
      }
    }
  }
  if (!completedDeck) throw new Error("Stream ended before deck finished generating.");
  return completedDeck;
}

export async function downloadDeckFile(path: string, filename: string, token?: string | null): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "GET",
    headers: buildHeaders(token, false),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `Download failed (${res.status})` }));
    throw new Error(err.detail || "Export failed");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function formatMoney(idr: number, currency: CurrencyCode = "IDR"): string {
  if (!Number.isFinite(idr) || idr <= 0) return currency === "USD" ? "USD 0" : "Rp 0";
  if (currency === "USD") {
    const usd = idr / 16000;
    if (usd >= 1_000_000) return `USD ${(usd / 1_000_000).toFixed(2)}M`;
    if (usd >= 1_000) return `USD ${(usd / 1_000).toFixed(1)}K`;
    return `USD ${Math.round(usd).toLocaleString("en-US")}`;
  }
  if (idr >= 1_000_000_000) return `Rp ${(idr / 1_000_000_000).toFixed(2)} M`;
  if (idr >= 1_000_000) return `Rp ${Math.round(idr / 1_000_000)} Jt`;
  return `Rp ${Math.round(idr).toLocaleString("id-ID")}`;
}

export const api = {
  health: (token?: string | null) => req<Record<string, unknown>>("/api/v1/health", {}, token),

  // =========================================================================
  // DECK STUDIO (STAGE 1 - STAGE 5)
  // =========================================================================
  listDecks: (token?: string | null) =>
    req<{ metrics: DeckPortfolioMetrics; decks: DeckProjectRecord[] }>("/api/v1/decks", {}, token),

  getDeck: (deckId: string, token?: string | null) =>
    req<DeckProjectRecord>(`/api/v1/decks/${deckId}`, {}, token),

  deleteDeck: (deckId: string, token?: string | null) =>
    req<{ deleted: boolean }>(`/api/v1/decks/${deckId}`, { method: "DELETE" }, token),

  intakeDeck: (
    payload: {
      title?: string;
      prompt?: string;
      url?: string;
      audience: string;
      slide_count: number;
      output_language: OutputLanguage;
      currency: CurrencyCode;
      density: DensityMode;
      theme_id: ThemeId;
      brand_color?: string;
      execution_mode: ExecutionMode;
      auto_skip_discussion?: boolean;
      defer_briefing?: boolean;
      files?: File[];
      story_strategy?: string;
      customer_name?: string;
      recipe_id?: string;
    },
    token?: string | null,
  ) => {
    const fd = new FormData();
    fd.append("title", payload.title || "");
    fd.append("prompt", payload.prompt || "");
    fd.append("url", payload.url || "");
    fd.append("audience", payload.audience);
    fd.append("slide_count", String(payload.slide_count));
    fd.append("output_language", payload.output_language);
    fd.append("currency", payload.currency);
    fd.append("density", payload.density);
    fd.append("theme_id", payload.theme_id);
    fd.append("brand_color", payload.brand_color || "#059669");
    fd.append("execution_mode", payload.execution_mode);
    fd.append("auto_skip_discussion", String(Boolean(payload.auto_skip_discussion)));
    fd.append("defer_briefing", String(Boolean(payload.defer_briefing)));
    (payload.files || []).forEach((f) => fd.append("files", f));
    if (payload.story_strategy) fd.append("story_strategy", payload.story_strategy);
    if (payload.customer_name) fd.append("customer_name", payload.customer_name);
    if (payload.recipe_id) fd.append("recipe_id", payload.recipe_id);
    return req<DeckProjectRecord>("/api/v1/decks/intake", { method: "POST", body: fd }, token);
  },

  runBriefing: (deckId: string, execution_mode: ExecutionMode, token?: string | null) =>
    req<DeckProjectRecord>(
      `/api/v1/decks/${deckId}/briefing`,
      { method: "POST", body: JSON.stringify({ execution_mode }) },
      token,
    ),

  addDeckSources: (deckId: string, files: File[], note?: string, url?: string, token?: string | null) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    if (note) fd.append("note", note);
    if (url) fd.append("url", url);
    return req<DeckProjectRecord>(`/api/v1/decks/${deckId}/sources`, { method: "POST", body: fd }, token);
  },

  discussDeck: (
    deckId: string,
    payload: { message: string; execution_mode: ExecutionMode; brief_overrides?: Partial<LockedDeckBrief> },
    token?: string | null,
  ) =>
    req<DeckProjectRecord>(
      `/api/v1/decks/${deckId}/discuss`,
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  updateDeckBrief: (deckId: string, updates: Partial<LockedDeckBrief>, token?: string | null) =>
    req<DeckProjectRecord>(
      `/api/v1/decks/${deckId}/brief`,
      { method: "PUT", body: JSON.stringify(updates) },
      token,
    ),

  uploadCorporateTemplate: (deckId: string, file: File, token?: string | null) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ uploaded: boolean; template_filename: string; original_name: string }>(
      `/api/v1/decks/${deckId}/template`,
      { method: "POST", body: fd },
      token,
    );
  },

  generateOutline: (deckId: string, execution_mode: ExecutionMode, token?: string | null) =>
    req<DeckProjectRecord>(
      `/api/v1/decks/${deckId}/outline/generate`,
      { method: "POST", body: JSON.stringify({ execution_mode }) },
      token,
    ),

  saveOutline: (deckId: string, outline: OutlineSlideItem[], token?: string | null) =>
    req<DeckProjectRecord>(
      `/api/v1/decks/${deckId}/outline`,
      { method: "PUT", body: JSON.stringify({ outline }) },
      token,
    ),

  exploreDuckDb: (
    deckId: string,
    payload: { question?: string; raw_sql?: string; execution_mode: ExecutionMode },
    token?: string | null,
  ) =>
    req<SqlExploreResponse>(
      `/api/v1/decks/${deckId}/data/explore`,
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  pinSqlSlide: (
    deckId: string,
    payload: {
      action_title: string;
      insight_summary: string;
      sql_query: string;
      chart_type: string;
      chart_series: Array<Record<string, unknown>>;
      table_headers?: string[];
      table_rows?: string[][];
    },
    token?: string | null,
  ) =>
    req<DeckProjectRecord>(
      `/api/v1/decks/${deckId}/outline/pin-sql`,
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  generateFullDeckStream: (
    deckId: string,
    execution_mode: ExecutionMode,
    onEvent: (evt: DeckStreamEvent) => void,
    token?: string | null,
  ) => consumeDeckSse(`/api/v1/decks/${deckId}/generate-stream`, { execution_mode }, token, onEvent),

  saveSlides: (
    deckId: string,
    slides: DeckSlide[],
    opts?: { record_learning?: boolean; learning_note?: string },
    token?: string | null,
  ) =>
    req<DeckProjectRecord>(
      `/api/v1/decks/${deckId}/slides`,
      {
        method: "PUT",
        body: JSON.stringify({
          slides,
          record_learning: Boolean(opts?.record_learning),
          learning_note: opts?.learning_note || "",
        }),
      },
      token,
    ),

  refineSlide: (
    deckId: string,
    slideNumber: number,
    payload: { instruction: string; execution_mode: ExecutionMode; learn_preference: boolean },
    token?: string | null,
  ) =>
    req<{ deck: DeckProjectRecord; refined_slide: DeckSlide; learned_memory?: unknown }>(
      `/api/v1/decks/${deckId}/slides/${slideNumber}/refine`,
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  // =========================================================================
  // UNIFIED `MY COMPANY` HUB & SHARED SUITE (100% PARITY WITH APP #1 & #2)
  // =========================================================================
  suiteSync: (token?: string | null) => req<SuiteSyncData>("/api/v1/suite/sync", {}, token),

  autoResearchCompany: (
    payload: { company_name: string; website_url?: string },
    token?: string | null,
  ) =>
    req<{
      seller_profile: SellerCompanyProfile;
      profile_sync_status: string;
      model_used: string;
      suggested_catalog?: Array<{
        service_id: string;
        name: string;
        treatment: string;
        billing_model: string;
        uom: string;
        otc_idr: number;
        mrc_idr: number;
        margin_pct: number;
        notes: string;
      }>;
    }>(
      "/api/v1/company/auto-research",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  saveCompanyProfile: (profile: SellerCompanyProfile, token?: string | null) =>
    req<{ seller_profile: SellerCompanyProfile; profile_sync_status: string }>(
      "/api/v1/company/profile",
      { method: "PUT", body: JSON.stringify(profile) },
      token,
    ),

  uploadCompanyDocs: (files: File[], token?: string | null) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return req<{ added: unknown[]; kb_count: number }>("/api/v1/company/documents", { method: "POST", body: fd }, token);
  },

  deleteCompanyDoc: (docId: string, token?: string | null) =>
    req<{ deleted: boolean }>(`/api/v1/company/documents/${docId}`, { method: "DELETE" }, token),

  searchCompanyKb: (query: string, topK = 6, token?: string | null) =>
    req<{
      query: string;
      count: number;
      hits: Array<{ chunk_id: string; doc_id: string; filename: string; page_number: number; content: string; score: number; source: string }>;
    }>("/api/v1/company/kb/search", { method: "POST", body: JSON.stringify({ query, top_k: topK }) }, token),

  addCompanyCatalogItem: (payload: Record<string, unknown>, token?: string | null) =>
    req<{ item: unknown; rate_card_count: number }>(
      "/api/v1/company/catalog",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  deleteCompanyCatalogItem: (serviceId: string, token?: string | null) =>
    req<{ deleted: boolean }>(`/api/v1/company/catalog/${encodeURIComponent(serviceId)}`, { method: "DELETE" }, token),

  saveCatalogBulk: (
    items: Array<{
      service_id: string;
      name: string;
      treatment: string;
      billing_model: string;
      uom: string;
      otc_idr: number;
      mrc_idr: number;
      margin_pct: number;
      notes?: string;
    }>,
    token?: string | null,
  ) =>
    req<{ saved_count: number; rate_card_count: number }>(
      "/api/v1/company/catalog/bulk",
      { method: "POST", body: JSON.stringify({ items }) },
      token,
    ),

  extractCatalogFromFile: (file: File, token?: string | null) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{
      summary: string;
      source_name: string;
      model_used: string;
      items: Array<{
        service_id: string;
        name: string;
        treatment: string;
        billing_model: string;
        uom: string;
        otc_idr: number;
        mrc_idr: number;
        margin_pct: number;
        notes: string;
      }>;
    }>("/api/v1/company/catalog/extract-file", { method: "POST", body: fd }, token);
  },

  extractCatalogFromText: (text: string, sourceName = "Pasted Quotation", token?: string | null) =>
    req<{
      summary: string;
      source_name: string;
      model_used: string;
      items: Array<{
        service_id: string;
        name: string;
        treatment: string;
        billing_model: string;
        uom: string;
        otc_idr: number;
        mrc_idr: number;
        margin_pct: number;
        notes: string;
      }>;
    }>("/api/v1/company/catalog/extract-text", { method: "POST", body: JSON.stringify({ text, source_name: sourceName }) }, token),

  deleteCatalogSku: (serviceId: string, token?: string | null) =>
    req<{ deleted: boolean }>(`/api/v1/company/catalog/${encodeURIComponent(serviceId)}`, { method: "DELETE" }, token),

  deleteMemory: (memoryId: string, token?: string | null) =>
    req<{ deleted: boolean }>(`/api/v1/memory/${memoryId}`, { method: "DELETE" }, token),

  // =========================================================================
  // SHARED ENCRYPTED BYOK VAULT (VERTEX AI + GEMINI + OPENAI)
  // =========================================================================
  getVault: (token?: string | null) => req<VaultSummary>("/api/v1/vault", {}, token),

  saveVault: (
    payload: {
      default_provider: "gemini" | "vertex" | "openai";
      embedding_mode?: "local_free" | "byok_api";
      gemini_api_key?: string;
      openai_api_key?: string;
      openai_base_url?: string;
      gemini_model?: string;
      openai_model?: string;
      vertex_service_account_json?: string;
      vertex_project_id?: string;
      vertex_location?: string;
      vertex_model?: string;
      routing_mode?: string;
      fast_model?: string;
    },
    token?: string | null,
  ) => req<VaultSummary>("/api/v1/vault", { method: "POST", body: JSON.stringify(payload) }, token),

  scanVaultModels: (
    payload: {
      provider: "gemini" | "vertex" | "openai";
      api_key?: string;
      openai_base_url?: string;
      vertex_service_account_json?: string;
      vertex_project_id?: string;
      vertex_location?: string;
    },
    token?: string | null,
  ) =>
    req<{ provider: string; count: number; models: Array<{ id: string; label: string; meta: string }> }>(
      "/api/v1/vault/models",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  clearVault: (token?: string | null) => req<{ cleared: boolean }>("/api/v1/vault", { method: "DELETE" }, token),

  exportDeckUrl: (deckId: string, format: "pptx" | "html" | "pdf", mode: "client" | "internal" = "client") =>
    `/api/v1/decks/${deckId}/export/${format}?mode=${mode}`,
  pinMemory: (memoryId: string, pinned: boolean, token?: string | null) =>
    req<{ pinned: boolean; memory_id: string }>(`/api/v1/memory/${memoryId}/pin`, { method: "PUT", body: JSON.stringify({ pinned }) }, token),
  createManualSop: (payload: { summary: string; category?: string; pinned?: boolean }, token?: string | null) =>
    req<{ memory: unknown }>(`/api/v1/memory`, { method: "POST", body: JSON.stringify(payload) }, token),
  askCompanyKb: (payload: { question: string; category?: string; execution_mode?: ExecutionMode }, token?: string | null) =>
    req<{ question?: string; answer: string; citations?: Array<{ filename: string; page_number?: number; content?: string; category?: string; score?: number }>; sources?: string[] }>(`/api/v1/company/kb/qa`, { method: "POST", body: JSON.stringify(payload) }, token),
  uploadCompanyTemplate: (file: File, token?: string | null) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ uploaded: boolean; template_filename?: string; filename?: string }>(`/api/v1/company/template`, { method: "POST", body: fd }, token);
  },
  uploadKbDocument: (file: File, category?: string, token?: string | null) => {
    const fd = new FormData();
    fd.append("files", file);
    if (category) fd.append("category", category);
    return req<{ added: unknown[]; kb_count: number }>(`/api/v1/company/documents`, { method: "POST", body: fd }, token);
  },
  addSlide: (deckId: string, payload: { layout: string; action_title: string; insert_after?: number; slide?: DeckSlide }, token?: string | null) =>
    req<DeckProjectRecord>(`/api/v1/decks/${deckId}/slides/add`, { method: "POST", body: JSON.stringify(payload) }, token),
  reorderSlides: (deckId: string, slideNumbers: number[], token?: string | null) =>
    req<DeckProjectRecord>(`/api/v1/decks/${deckId}/slides/reorder`, { method: "POST", body: JSON.stringify({ slide_numbers: slideNumbers }) }, token),
  uploadCompanyDocsWithCategory: (files: File[], category = "general", token?: string | null) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("category", category);
    return req<{ added: unknown[]; kb_count: number }>("/api/v1/company/documents", { method: "POST", body: fd }, token);
  },

  // =========================================================================
  // DECKARCHITECT V3.0 — RECIPES, VISUAL ASSETS, DATA REFRESH & SUITE HANDOFF
  // =========================================================================
  listRecipes: (token?: string | null) =>
    req<{ recipes: DeckRecipe[] }>("/api/v1/recipes", {}, token),

  cloneRecipeFromPptx: (file: File, customName = "", token?: string | null) => {
    const fd = new FormData();
    fd.append("file", file);
    if (customName.trim()) fd.append("custom_name", customName.trim());
    return req<{ recipe: DeckRecipe; profile?: MasterTemplateProfile }>(
      "/api/v1/recipes/clone-pptx",
      { method: "POST", body: fd },
      token,
    );
  },

  deleteRecipe: (recipeId: string, token?: string | null) =>
    req<{ deleted: boolean }>(
      `/api/v1/recipes/${encodeURIComponent(recipeId)}`,
      { method: "DELETE" },
      token,
    ),

  listAssets: (opts?: { category?: string; include_builtin?: boolean }, token?: string | null) => {
    const params = new URLSearchParams();
    if (opts?.category) params.set("category", opts.category);
    if (opts?.include_builtin !== undefined) params.set("include_builtin", String(opts.include_builtin));
    const qs = params.toString();
    return req<{ assets: VisualAssetItem[] }>(`/api/v1/assets${qs ? `?${qs}` : ""}`, {}, token);
  },

  uploadVisualAsset: (
    file: File,
    title = "",
    category = "Executive Strategy & Boardroom",
    token?: string | null,
  ) => {
    const fd = new FormData();
    fd.append("file", file);
    if (title.trim()) fd.append("title", title.trim());
    if (category.trim()) fd.append("category", category.trim());
    return req<{ asset: VisualAssetItem }>("/api/v1/assets/upload", { method: "POST", body: fd }, token);
  },

  deleteVisualAsset: (assetId: string, token?: string | null) =>
    req<{ deleted: boolean }>(
      `/api/v1/assets/${encodeURIComponent(assetId)}`,
      { method: "DELETE" },
      token,
    ),

  generateSlideVisual: (
    deckId: string,
    slideNumber: number,
    payload: {
      prompt?: string;
      style?: VisualStyleType;
      execution_mode?: ExecutionMode;
      use_ai_if_available?: boolean;
    },
    token?: string | null,
  ) =>
    req<{ deck: DeckProjectRecord; slide?: DeckSlide; image_data_url?: string; provider_used?: string }>(
      `/api/v1/decks/${deckId}/slides/${slideNumber}/generate-visual`,
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  refreshDeckData: (deckId: string, files: File[], token?: string | null) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return req<DeckProjectRecord>(`/api/v1/decks/${deckId}/refresh-data`, { method: "POST", body: fd }, token);
  },

  listHandoffSources: (token?: string | null) =>
    req<{ sources: HandoffSourceItem[] }>("/api/v1/handoff/sources", {}, token),

  importHandoffDeck: (
    payload: {
      source_app: "rfp_architect" | "account_pilot";
      record_id: string;
      recipe_id?: string;
      theme_id?: ThemeId;
      execution_mode?: ExecutionMode;
    },
    token?: string | null,
  ) =>
    req<DeckProjectRecord>(
      "/api/v1/handoff/import",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  inspectCompanyTemplate: (token?: string | null) =>
    req<{ profile: MasterTemplateProfile | null }>("/api/v1/company/template/inspect", {}, token),
};
