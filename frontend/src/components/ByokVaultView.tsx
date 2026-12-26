"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Trash2,
  Save,
  Lock,
  Loader2,
  Search,
  RefreshCw,
  Check,
  Upload,
  Cloud,
  Zap,
  Layers,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import type { ModelRoutingMode, VaultSummary } from "@/lib/types";
import {
  ConfirmButton,
  FocusStage,
  SegmentedControl,
  StyledSelect,
} from "@/components/ui/MotionPrimitives";

type ProviderId = "gemini" | "vertex" | "openai";

interface DiscoveredModel {
  id: string;
  label: string;
  meta: string;
}

interface ByokVaultViewProps {
  vault: VaultSummary | null;
  isAuthenticated: boolean;
  onOpenAuth: () => void;
  onScanModels: (payload: {
    provider: ProviderId;
    api_key?: string;
    openai_base_url?: string;
    vertex_service_account_json?: string;
    vertex_project_id?: string;
    vertex_location?: string;
  }) => Promise<{ count: number; models: DiscoveredModel[] }>;
  onSave: (payload: Record<string, unknown>) => Promise<void>;
  onClear: () => Promise<void>;
}

const OPENAI_PRESETS: Array<{ label: string; url: string; defaultModel?: string }> = [
  { label: "Enterprise AI Gateway (Local :8004)", url: "http://127.0.0.1:8004/v1", defaultModel: "gateway-auto" },
  { label: "OpenAI", url: "https://api.openai.com/v1" },
  { label: "OpenRouter", url: "https://openrouter.ai/api/v1" },
  { label: "Groq", url: "https://api.groq.com/openai/v1" },
  { label: "DeepSeek", url: "https://api.deepseek.com/v1" },
];

const VERTEX_LOCATIONS = [
  { value: "global", label: "global (Recommended · newest models)" },
  { value: "asia-southeast1", label: "asia-southeast1 (Singapore)" },
  { value: "us-central1", label: "us-central1 (Iowa, USA)" },
  { value: "europe-west4", label: "europe-west4 (Netherlands)" },
];

const DEFAULT_FAST_MODELS: Record<ProviderId, string[]> = {
  gemini: ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite"],
  vertex: ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite"],
  openai: ["gpt-4o-mini", "gpt-4.1-mini", "deepseek-chat"],
};

export default function ByokVaultView({
  vault,
  isAuthenticated,
  onOpenAuth,
  onScanModels,
  onSave,
  onClear,
}: ByokVaultViewProps) {
  const [provider, setProvider] = useState<ProviderId>(vault?.default_provider || "gemini");
  const [geminiKey, setGeminiKey] = useState("");
  const [geminiModel, setGeminiModel] = useState(vault?.gemini_model || "");
  const [openaiKey, setOpenaiKey] = useState("");
  const [openaiModel, setOpenaiModel] = useState(vault?.openai_model || "");
  const [openaiBaseUrl, setOpenaiBaseUrl] = useState(
    vault?.openai_base_url || "https://api.openai.com/v1",
  );

  // Google Cloud Vertex AI (Service Account JSON)
  const [vertexSaJson, setVertexSaJson] = useState("");
  const [vertexSaEmailPreview, setVertexSaEmailPreview] = useState("");
  const [vertexProjectId, setVertexProjectId] = useState(vault?.vertex_project_id || "");
  const [vertexLocation, setVertexLocation] = useState(vault?.vertex_location || "global");
  const [vertexModel, setVertexModel] = useState(vault?.vertex_model || "gemini-2.5-flash");
  const saFileRef = useRef<HTMLInputElement>(null);

  // Smart Multi-Model Routing state
  const [routingMode, setRoutingMode] = useState<ModelRoutingMode>(
    vault?.routing_mode === "single" ? "single" : "smart_multi",
  );
  const [fastModel, setFastModel] = useState(vault?.fast_model || "");
  const [customFastMode, setCustomFastMode] = useState(false);

  const [scanning, setScanning] = useState(false);
  const [scanError, setScanError] = useState<string | null>(null);
  const [scannedModels, setScannedModels] = useState<Record<ProviderId, DiscoveredModel[]>>({
    gemini: [],
    vertex: [],
    openai: [],
  });
  const [modelSearch, setModelSearch] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!vault) return;
    setProvider(vault.default_provider || "gemini");
    if (vault.gemini_model) setGeminiModel(vault.gemini_model);
    if (vault.openai_model) setOpenaiModel(vault.openai_model);
    if (vault.openai_base_url) setOpenaiBaseUrl(vault.openai_base_url);
    if (vault.vertex_project_id) setVertexProjectId(vault.vertex_project_id);
    if (vault.vertex_location) setVertexLocation(vault.vertex_location);
    if (vault.vertex_model) setVertexModel(vault.vertex_model);
    if (vault.routing_mode) {
      setRoutingMode(vault.routing_mode === "single" ? "single" : "smart_multi");
    }
    if (typeof vault.fast_model === "string") setFastModel(vault.fast_model);
  }, [vault]);

  const activeModels = scannedModels[provider];
  const selectedModel =
    provider === "gemini" ? geminiModel : provider === "vertex" ? vertexModel : openaiModel;
  const setSelectedModel = (val: string) => {
    if (provider === "gemini") setGeminiModel(val);
    else if (provider === "vertex") setVertexModel(val);
    else setOpenaiModel(val);
  };

  const filteredModels = useMemo(() => {
    const q = modelSearch.trim().toLowerCase();
    if (!q) return activeModels;
    return activeModels.filter(
      (m) => m.id.toLowerCase().includes(q) || m.label.toLowerCase().includes(q),
    );
  }, [activeModels, modelSearch]);

  const fastModelOptions = useMemo(() => {
    const seen = new Set<string>();
    const opts: Array<{ value: string; label: string }> = [];
    const push = (id: string, label?: string) => {
      if (!id || seen.has(id)) return;
      seen.add(id);
      opts.push({ value: id, label: label || id });
    };
    activeModels.forEach((m) => push(m.id, m.meta ? `${m.label} (${m.meta})` : m.label));
    DEFAULT_FAST_MODELS[provider].forEach((id) => push(id, id));
    if (fastModel && !seen.has(fastModel)) push(fastModel, `${fastModel} (current)`);
    return opts;
  }, [activeModels, provider, fastModel]);

  const effectiveFastModel = fastModel.trim() || DEFAULT_FAST_MODELS[provider][0];

  const parseSaPreview = (raw: string) => {
    setVertexSaJson(raw);
    setScanError(null);
    try {
      const obj = JSON.parse(raw);
      if (obj && typeof obj === "object") {
        if (obj.project_id) setVertexProjectId(String(obj.project_id));
        if (obj.client_email) setVertexSaEmailPreview(String(obj.client_email));
      }
    } catch {
      setVertexSaEmailPreview("");
    }
  };

  const handleUploadSaFile = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const text = await files[0].text();
    parseSaPreview(text);
    if (saFileRef.current) saFileRef.current.value = "";
  };

  const canScan =
    provider === "gemini"
      ? Boolean(geminiKey.trim() || vault?.has_gemini_key)
      : provider === "vertex"
        ? Boolean(vertexSaJson.trim() || vault?.has_vertex_key)
        : Boolean(openaiKey.trim() || vault?.has_openai_key);

  const handleScan = async () => {
    setScanning(true);
    setScanError(null);
    try {
      const res = await onScanModels({
        provider,
        api_key:
          provider === "gemini"
            ? geminiKey.trim() || undefined
            : provider === "openai"
              ? openaiKey.trim() || undefined
              : undefined,
        openai_base_url: provider === "openai" ? openaiBaseUrl.trim() : undefined,
        vertex_service_account_json:
          provider === "vertex" ? vertexSaJson.trim() || undefined : undefined,
        vertex_project_id: provider === "vertex" ? vertexProjectId.trim() || undefined : undefined,
        vertex_location:
          provider === "vertex" ? vertexLocation.trim() || "global" : undefined,
      });
      setScannedModels((prev) => ({ ...prev, [provider]: res.models }));
      setModelSearch("");
      if (res.models.length > 0 && !res.models.some((m) => m.id === selectedModel)) {
        setSelectedModel(res.models[0].id);
      }
    } catch (err) {
      setScanError(err instanceof Error ? err.message : "Could not scan models");
    } finally {
      setScanning(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        default_provider: provider,
        openai_base_url: openaiBaseUrl.trim(),
        vertex_project_id: vertexProjectId.trim(),
        vertex_location: vertexLocation.trim() || "global",
        routing_mode: routingMode,
        fast_model: routingMode === "smart_multi" ? effectiveFastModel : "",
      };
      if (geminiModel.trim()) payload.gemini_model = geminiModel.trim();
      if (openaiModel.trim()) payload.openai_model = openaiModel.trim();
      if (vertexModel.trim()) payload.vertex_model = vertexModel.trim();
      if (geminiKey.trim()) payload.gemini_api_key = geminiKey.trim();
      if (openaiKey.trim()) payload.openai_api_key = openaiKey.trim();
      if (vertexSaJson.trim()) payload.vertex_service_account_json = vertexSaJson.trim();
      await onSave(payload);
      setGeminiKey("");
      setOpenaiKey("");
      setVertexSaJson("");
      setVertexSaEmailPreview("");
    } finally {
      setSaving(false);
    }
  };

  const hasAnyKey = Boolean(
    vault?.has_gemini_key || vault?.has_vertex_key || vault?.has_openai_key,
  );

  return (
    <FocusStage stageKey="byok-vault-view" className="max-w-3xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[24px] font-semibold tracking-[-0.025em] text-[var(--text-primary)]">
            API Keys &amp; Model Routing
          </h1>
          <p className="mt-1 text-[13px] text-[var(--text-muted)]">
            Connect encrypted enterprise credentials and pair a strategy model with a fast execution model.
          </p>
        </div>
        {isAuthenticated && hasAnyKey && (
          <ConfirmButton
            onConfirm={onClear}
            confirmLabel="Clear all keys?"
            className="btn-secondary inline-flex h-8.5 items-center gap-1.5 rounded-lg px-3 text-[12px] font-medium text-[var(--status-danger)]"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear vault
          </ConfirmButton>
        )}
      </div>

      {!isAuthenticated ? (
        <div className="surface-card flex flex-col items-start gap-4 p-6 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3.5">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--bg-subtle)] text-[var(--text-secondary)]">
              <Lock className="h-4.5 w-4.5" />
            </div>
            <div>
              <div className="text-[14.5px] font-semibold text-[var(--text-primary)]">
                Sign in to connect your LLM credentials
              </div>
              <p className="mt-1 max-w-lg text-[13px] text-[var(--text-secondary)]">
                Demo mode runs offline using deterministic Python analytics. Sign in to connect Google Cloud Vertex AI (Service Account JSON), Gemini API, or OpenAI-compatible providers.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onOpenAuth}
            className="btn-primary inline-flex h-9 shrink-0 items-center rounded-lg px-4 text-[13px] font-medium"
          >
            Sign in
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-5">
          {/* Primary Credentials Card */}
          <div className="surface-card overflow-hidden">
            {/* Security status strip */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-6 py-3.5">
              <span className="inline-flex items-center gap-2 text-[12.5px] font-medium text-[var(--text-primary)]">
                <span className="h-2 w-2 rounded-full bg-[var(--accent)]" />
                Encrypted vault active
              </span>
              <span className="inline-flex items-center gap-1.5 text-[12px] text-[var(--text-muted)]">
                <ShieldCheck className="h-3.5 w-3.5 text-[var(--accent)]" />
                AES-256 · PII masking · Synced across suite
              </span>
            </div>

            {/* Step 1: Provider SegmentedControl */}
            <div className="space-y-2.5 border-b border-[var(--border-hairline)] px-6 py-5">
              <label className="block text-[12.5px] font-medium text-[var(--text-secondary)]">
                1. Choose provider
              </label>
              <SegmentedControl<ProviderId>
                layoutGroup="vault-provider"
                value={provider}
                onChange={(next) => {
                  setProvider(next);
                  setScanError(null);
                  setModelSearch("");
                  setCustomFastMode(false);
                }}
                className="w-full sm:w-auto"
                options={[
                  {
                    id: "vertex",
                    label: "Google Vertex AI",
                    icon: vault?.has_vertex_key ? (
                      <span className="block h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
                    ) : undefined,
                  },
                  {
                    id: "gemini",
                    label: "Gemini API Key",
                    icon: vault?.has_gemini_key ? (
                      <span className="block h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
                    ) : undefined,
                  },
                  {
                    id: "openai",
                    label: "OpenAI / Compatible",
                    icon: vault?.has_openai_key ? (
                      <span className="block h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
                    ) : undefined,
                  },
                ]}
              />
            </div>

            {/* Step 2: Credentials + Live Discovery */}
            <div className="space-y-4 border-b border-[var(--border-hairline)] px-6 py-5">
              {provider === "vertex" ? (
                <div className="space-y-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-[13px] font-medium text-[var(--text-primary)]">
                      <Cloud className="h-4 w-4 text-[var(--accent)]" />
                      <span>2. Google Cloud Service Account JSON</span>
                    </div>
                    <div>
                      <input
                        ref={saFileRef}
                        type="file"
                        accept=".json,application/json"
                        onChange={(e) => handleUploadSaFile(e.target.files)}
                        className="hidden"
                      />
                      <button
                        type="button"
                        onClick={() => saFileRef.current?.click()}
                        className="btn-secondary inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-[12px] font-medium"
                      >
                        <Upload className="h-3.5 w-3.5" />
                        Upload .json file
                      </button>
                    </div>
                  </div>

                  {(vertexSaEmailPreview || vault?.vertex_service_account_email) && (
                    <div className="surface-recessed flex items-center gap-2 px-3 py-2 font-mono text-[11.5px] text-[var(--status-ok)]">
                      <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--status-ok)]" />
                      <span className="truncate">
                        {vertexSaEmailPreview || vault?.vertex_service_account_email}
                        {vault?.has_vertex_key && !vertexSaJson && " (stored encrypted)"}
                      </span>
                    </div>
                  )}

                  <textarea
                    rows={4}
                    value={vertexSaJson}
                    onChange={(e) => parseSaPreview(e.target.value)}
                    placeholder={
                      vault?.has_vertex_key
                        ? "Encrypted Service Account JSON is active — paste or upload only to replace..."
                        : 'Paste GCP Service Account JSON here, or click "Upload .json file"...'
                    }
                    className="input-field w-full p-3 font-mono text-[11.5px]"
                  />

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                        GCP Project ID (auto-detected)
                      </label>
                      <input
                        value={vertexProjectId}
                        onChange={(e) => setVertexProjectId(e.target.value)}
                        placeholder="e.g. my-gcp-project-id"
                        className="input-field h-9 w-full px-3 font-mono text-[12.5px]"
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                        Vertex AI region
                      </label>
                      <StyledSelect
                        value={vertexLocation}
                        onChange={setVertexLocation}
                        options={VERTEX_LOCATIONS}
                        ariaLabel="Vertex AI region"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <p className="text-[12px] text-[var(--text-muted)]">
                      Enable <span className="font-medium text-[var(--text-secondary)]">Vertex AI API</span> and assign role{" "}
                      <span className="font-medium text-[var(--text-secondary)]">Vertex AI User</span>.
                    </p>
                    <button
                      type="button"
                      onClick={handleScan}
                      disabled={!canScan || scanning}
                      className="btn-secondary inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg px-3.5 text-[12.5px] font-medium"
                    >
                      {scanning ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <RefreshCw className="h-3.5 w-3.5" />
                      )}
                      Verify &amp; scan models
                    </button>
                  </div>
                  {scanError && (
                    <p className="text-[12px] text-[var(--status-danger)]">{scanError}</p>
                  )}
                </div>
              ) : (
                <div className="space-y-3.5">
                  {provider === "openai" && (
                    <div>
                      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                        <label className="text-[12px] font-medium text-[var(--text-secondary)]">
                          Base endpoint URL
                        </label>
                        <div className="flex flex-wrap gap-1">
                          {OPENAI_PRESETS.map((p) => {
                            const active = openaiBaseUrl === p.url;
                            return (
                              <button
                                key={p.label}
                                type="button"
                                onClick={() => {
                                  setOpenaiBaseUrl(p.url);
                                  if (p.defaultModel) setOpenaiModel(p.defaultModel);
                                }}
                                className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium transition-colors cursor-pointer ${
                                  active
                                    ? "bg-[var(--accent-soft)] text-[var(--accent-strong)]"
                                    : "bg-[var(--bg-subtle)] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                                }`}
                              >
                                {p.label}
                              </button>
                            );
                          })}
                        </div>
                      </div>
                      <input
                        value={openaiBaseUrl}
                        onChange={(e) => setOpenaiBaseUrl(e.target.value)}
                        placeholder="https://api.openai.com/v1"
                        className="input-field h-9 w-full px-3 font-mono text-[12.5px]"
                      />
                    </div>
                  )}

                  <div>
                    <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                      2. Paste API key &amp; scan live models{" "}
                      {provider === "gemini" && vault?.has_gemini_key && (
                        <span className="font-mono text-[var(--accent-strong)]">
                          ({vault.gemini_key_masked})
                        </span>
                      )}
                      {provider === "openai" && vault?.has_openai_key && (
                        <span className="font-mono text-[var(--accent-strong)]">
                          ({vault.openai_key_masked})
                        </span>
                      )}
                    </label>
                    <div className="flex flex-col gap-2 sm:flex-row">
                      <input
                        type="password"
                        value={provider === "gemini" ? geminiKey : openaiKey}
                        onChange={(e) =>
                          provider === "gemini"
                            ? setGeminiKey(e.target.value)
                            : setOpenaiKey(e.target.value)
                        }
                        placeholder={
                          provider === "gemini"
                            ? vault?.has_gemini_key
                              ? "Stored key active (paste a new AIza... key to replace)"
                              : "AIza..."
                            : vault?.has_openai_key
                              ? "Stored key active (paste a new sk-... key to replace)"
                              : "sk-..."
                        }
                        className="input-field h-10 flex-1 px-3 font-mono text-[12.5px]"
                      />
                      <button
                        type="button"
                        onClick={handleScan}
                        disabled={!canScan || scanning}
                        className="btn-secondary inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-lg px-4 text-[13px] font-medium"
                      >
                        {scanning ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <RefreshCw className="h-3.5 w-3.5" />
                        )}
                        Scan models
                      </button>
                    </div>
                    {scanError && (
                      <p className="mt-1.5 text-[12px] text-[var(--status-danger)]">{scanError}</p>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Step 3: Primary Deep / Strategy Model Picker */}
            <div className="space-y-3 px-6 py-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="text-[12.5px] font-medium text-[var(--text-secondary)]">
                  3. Deep / strategy model{" "}
                  <span className="font-normal text-[var(--text-muted)]">
                    (outline, slide composer, fact-check critic)
                  </span>
                </label>
                {activeModels.length > 0 && (
                  <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 font-mono text-[11px] font-medium tabular-nums text-[var(--accent-strong)]">
                    {activeModels.length} live models
                  </span>
                )}
              </div>

              {activeModels.length > 0 ? (
                <div className="surface-recessed overflow-hidden">
                  {activeModels.length > 6 && (
                    <div className="relative border-b border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-2">
                      <Search className="pointer-events-none absolute left-5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                      <input
                        value={modelSearch}
                        onChange={(e) => setModelSearch(e.target.value)}
                        placeholder="Filter scanned models..."
                        className="h-7 w-full bg-transparent pl-7 text-[12.5px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
                      />
                    </div>
                  )}
                  <div className="max-h-56 divide-y divide-[var(--border-hairline)] overflow-y-auto">
                    {filteredModels.map((m) => {
                      const picked = selectedModel === m.id;
                      return (
                        <button
                          key={m.id}
                          type="button"
                          onClick={() => setSelectedModel(m.id)}
                          className={`flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left transition-colors cursor-pointer ${
                            picked
                              ? "bg-[var(--accent-soft)]"
                              : "bg-[var(--bg-surface)] hover:bg-[var(--bg-subtle)]/70"
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="truncate text-[13px] font-medium text-[var(--text-primary)]">
                              {m.label}
                            </div>
                            <div className="truncate font-mono text-[11px] text-[var(--text-muted)]">
                              {m.id}
                            </div>
                          </div>
                          <div className="flex shrink-0 items-center gap-2">
                            {m.meta && (
                              <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--text-secondary)]">
                                {m.meta}
                              </span>
                            )}
                            {picked && (
                              <Check className="h-4 w-4 text-[var(--accent-strong)]" strokeWidth={2.2} />
                            )}
                          </div>
                        </button>
                      );
                    })}
                    {filteredModels.length === 0 && (
                      <div className="px-4 py-6 text-center text-[12.5px] text-[var(--text-muted)]">
                        No models match &ldquo;{modelSearch}&rdquo;.
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="space-y-1.5">
                  <input
                    value={selectedModel}
                    onChange={(e) => setSelectedModel(e.target.value)}
                    placeholder="Scan models above or type model ID (e.g. gemini-2.5-pro, gpt-4o)"
                    className="input-field h-9 w-full px-3 font-mono text-[12.5px]"
                  />
                  <p className="text-[12px] text-[var(--text-muted)]">
                    Add your credentials and click <span className="font-medium text-[var(--text-secondary)]">Scan models</span> to verify live access.
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* Step 4: Smart Multi-Model Routing Panel */}
          <div className="surface-card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-6 py-4">
              <div className="flex items-center gap-2.5">
                <SlidersHorizontal className="h-4 w-4 text-[var(--accent)]" />
                <div>
                  <h2 className="text-[14px] font-semibold text-[var(--text-primary)]">
                    Smart model routing
                  </h2>
                  <p className="text-[12px] text-[var(--text-muted)]">
                    Balance boardroom reasoning depth with responsive discussion and SQL speed.
                  </p>
                </div>
              </div>
              <SegmentedControl<ModelRoutingMode>
                layoutGroup="vault-routing-mode"
                size="sm"
                value={routingMode}
                onChange={setRoutingMode}
                options={[
                  { id: "smart_multi", label: "Smart Multi-Model" },
                  { id: "single", label: "Single Model" },
                ]}
              />
            </div>

            <div className="px-6 py-5 space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {/* Deep / Strategy lane */}
                <div className="surface-recessed p-4 space-y-2">
                  <div className="flex items-center gap-2 text-[12.5px] font-semibold text-[var(--text-primary)]">
                    <Layers className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
                    Deep / Strategy Model
                  </div>
                  <p className="text-[12px] leading-relaxed text-[var(--text-secondary)]">
                    Handles storyline outlining, executive slide composition, and final fact-check verification.
                  </p>
                  <div className="pt-1 font-mono text-[11.5px] font-medium text-[var(--text-primary)] truncate">
                    {selectedModel || "Select primary model above"}
                  </div>
                </div>

                {/* Fast / Discussion & SQL lane */}
                <div className="surface-recessed p-4 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-2 text-[12.5px] font-semibold text-[var(--text-primary)]">
                      <Zap className="h-3.5 w-3.5 text-[var(--accent)]" />
                      Fast / Discussion &amp; SQL Model
                    </span>
                    {routingMode === "smart_multi" && (
                      <span className="rounded-full bg-[var(--accent-soft)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--accent-strong)]">
                        Active
                      </span>
                    )}
                  </div>
                  <p className="text-[12px] leading-relaxed text-[var(--text-secondary)]">
                    Runs intake briefings, AI discussion, DuckDB NL-to-SQL queries, and single-slide edits faster at lower cost.
                  </p>
                  {routingMode === "smart_multi" ? (
                    <div className="pt-1 font-mono text-[11.5px] font-medium text-[var(--accent-strong)] truncate">
                      {effectiveFastModel}
                    </div>
                  ) : (
                    <div className="pt-1 font-mono text-[11.5px] text-[var(--text-muted)] truncate">
                      Same as Deep model ({selectedModel || "default"})
                    </div>
                  )}
                </div>
              </div>

              {routingMode === "smart_multi" && (
                <div className="flex flex-col gap-2 pt-1 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <label className="text-[12px] font-medium text-[var(--text-secondary)]">
                        Fast model selection
                      </label>
                      <button
                        type="button"
                        onClick={() => setCustomFastMode((v) => !v)}
                        className="text-[11.5px] font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer transition-colors"
                      >
                        {customFastMode ? "Pick from list" : "Enter custom ID"}
                      </button>
                    </div>
                    {customFastMode ? (
                      <input
                        value={fastModel}
                        onChange={(e) => setFastModel(e.target.value)}
                        placeholder={DEFAULT_FAST_MODELS[provider][0]}
                        className="input-field h-9 w-full px-3 font-mono text-[12.5px]"
                      />
                    ) : (
                      <StyledSelect
                        value={effectiveFastModel}
                        onChange={setFastModel}
                        options={fastModelOptions}
                        ariaLabel="Fast model for discussion and SQL"
                      />
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40 px-6 py-4">
              <p className="text-[12px] text-[var(--text-muted)]">
                Keys are encrypted at rest and never exposed in browser logs or exported decks.
              </p>
              <button
                type="submit"
                disabled={saving || !selectedModel.trim()}
                className="btn-primary inline-flex h-9.5 items-center gap-2 rounded-lg px-5 text-[13px] font-medium"
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
                Save &amp; encrypt
              </button>
            </div>
          </div>
        </form>
      )}
    </FocusStage>
  );
}
