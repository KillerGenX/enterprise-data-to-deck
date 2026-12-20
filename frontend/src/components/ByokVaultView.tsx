"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Trash2, Save, Lock, Loader2, Search, RefreshCw, Check, Upload, Cloud } from "lucide-react";
import type { VaultSummary } from "@/lib/types";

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

const OPENAI_PRESETS = [
  { label: "OpenAI", url: "https://api.openai.com/v1" },
  { label: "OpenRouter", url: "https://openrouter.ai/api/v1" },
  { label: "Groq", url: "https://api.groq.com/openai/v1" },
  { label: "DeepSeek", url: "https://api.deepseek.com/v1" },
];

const VERTEX_LOCATIONS = [
  { id: "global", label: "global (Recommended · newest models)" },
  { id: "asia-southeast1", label: "asia-southeast1 (Singapore)" },
  { id: "us-central1", label: "us-central1 (Iowa, USA)" },
  { id: "europe-west4", label: "europe-west4 (Netherlands)" },
];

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
  const [openaiBaseUrl, setOpenaiBaseUrl] = useState(vault?.openai_base_url || "https://api.openai.com/v1");

  // Google Cloud Vertex AI (Service Account JSON)
  const [vertexSaJson, setVertexSaJson] = useState("");
  const [vertexSaEmailPreview, setVertexSaEmailPreview] = useState("");
  const [vertexProjectId, setVertexProjectId] = useState(vault?.vertex_project_id || "");
  const [vertexLocation, setVertexLocation] = useState(vault?.vertex_location || "global");
  const [vertexModel, setVertexModel] = useState(vault?.vertex_model || "gemini-2.5-flash");
  const saFileRef = useRef<HTMLInputElement>(null);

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
        api_key: provider === "gemini" ? geminiKey.trim() || undefined : provider === "openai" ? openaiKey.trim() || undefined : undefined,
        openai_base_url: provider === "openai" ? openaiBaseUrl.trim() : undefined,
        vertex_service_account_json: provider === "vertex" ? vertexSaJson.trim() || undefined : undefined,
        vertex_project_id: provider === "vertex" ? vertexProjectId.trim() || undefined : undefined,
        vertex_location: provider === "vertex" ? vertexLocation.trim() || "global" : undefined,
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

  const hasAnyKey = Boolean(vault?.has_gemini_key || vault?.has_vertex_key || vault?.has_openai_key);

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-[24px] font-semibold tracking-[-0.025em]">API Keys</h1>

      {!isAuthenticated ? (
        <div className="surface-card flex items-start gap-3.5 p-6">
          <Lock className="mt-0.5 h-5 w-5 shrink-0 text-[var(--text-muted)]" />
          <div>
            <div className="text-[14px] font-semibold">Sign in to connect your LLM credentials</div>
            <p className="mt-1 text-[13px] text-[var(--text-secondary)]">
              Demo mode runs offline. Sign in with Supabase to connect Google Cloud Vertex AI (Service Account JSON),
              Google Gemini API, or OpenAI / OpenRouter keys.
            </p>
            <button
              type="button"
              onClick={onOpenAuth}
              className="mt-4 inline-flex h-9 items-center rounded-lg bg-[#10B981] px-4 text-[13px] font-medium text-white hover:bg-[#059669]"
            >
              Sign in
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="surface-card space-y-5 p-6">
          {/* Status Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-4">
            <span className="inline-flex items-center gap-2 text-[12.5px] font-medium text-[var(--accent-strong)]">
              <span className="h-2 w-2 rounded-full bg-[#10B981]" />
              AES-256 encrypted · PII masking active · synced to Supabase
            </span>
            {hasAnyKey && (
              <button
                type="button"
                onClick={onClear}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] px-3 text-[12px] text-[var(--status-danger)] hover:bg-[var(--status-danger-bg)]"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear keys
              </button>
            )}
          </div>

          {/* Step 1: Provider Switcher (3 Enterprise Providers) */}
          <div>
            <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-muted)]">1. Choose provider</label>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {(
                [
                  { id: "vertex", label: "Google Cloud Vertex AI", ready: Boolean(vault?.has_vertex_key) },
                  { id: "gemini", label: "Gemini API Key", ready: Boolean(vault?.has_gemini_key) },
                  { id: "openai", label: "OpenAI / OpenRouter", ready: Boolean(vault?.has_openai_key) },
                ] as const
              ).map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setProvider(p.id);
                    setScanError(null);
                    setModelSearch("");
                  }}
                  className={`flex h-10 items-center justify-center gap-2 rounded-lg border px-3 text-[12.5px] font-medium transition-all ${
                    provider === p.id
                      ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent-strong)]"
                      : "border-[var(--border-hairline)] text-[var(--text-secondary)] hover:border-[var(--border-strong)]"
                  }`}
                >
                  <span className="truncate">{p.label}</span>
                  {p.ready && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#10B981]" />}
                </button>
              ))}
            </div>
          </div>

          {/* Step 2: Credentials + Live Scan */}
          {provider === "vertex" ? (
            <div className="space-y-3 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-app)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-[13px] font-medium">
                  <Cloud className="h-4 w-4 text-[var(--accent-strong)]" />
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
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[12px] font-medium text-[var(--text-primary)] hover:border-[var(--accent)]"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Upload .json key file
                  </button>
                </div>
              </div>

              {(vertexSaEmailPreview || vault?.vertex_service_account_email) && (
                <div className="rounded-lg bg-[var(--status-ok-bg)] px-3 py-2 font-mono text-[11.5px] text-[var(--status-ok)]">
                  Service Account: {vertexSaEmailPreview || vault?.vertex_service_account_email}
                  {vault?.has_vertex_key && !vertexSaJson && " (stored encrypted)"}
                </div>
              )}

              <textarea
                rows={4}
                value={vertexSaJson}
                onChange={(e) => parseSaPreview(e.target.value)}
                placeholder={
                  vault?.has_vertex_key
                    ? "Encrypted Service Account JSON is active (upload or paste a new JSON only if replacing)..."
                    : 'Paste GCP Service Account JSON here (or click "Upload .json key file" above)...'
                }
                className="w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 font-mono text-[11.5px]"
              />

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-[11.5px] font-medium text-[var(--text-muted)]">
                    GCP Project ID (auto-detected)
                  </label>
                  <input
                    value={vertexProjectId}
                    onChange={(e) => setVertexProjectId(e.target.value)}
                    placeholder="e.g. my-gcp-project-id"
                    className="h-9 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 font-mono text-[12.5px]"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11.5px] font-medium text-[var(--text-muted)]">
                    Vertex AI Region
                  </label>
                  <select
                    value={vertexLocation}
                    onChange={(e) => setVertexLocation(e.target.value)}
                    className="h-9 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-[12.5px]"
                  >
                    {VERTEX_LOCATIONS.map((loc) => (
                      <option key={loc.id} value={loc.id}>
                        {loc.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <p className="text-[11.5px] text-[var(--text-muted)]">
                  Ensure <strong>Vertex AI API</strong> is enabled and the SA has role <strong>Vertex AI User</strong>.
                </p>
                <button
                  type="button"
                  onClick={handleScan}
                  disabled={!canScan || scanning}
                  className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg border border-[var(--accent)] bg-[var(--accent-soft)] px-4 text-[12.5px] font-medium text-[var(--accent-strong)] transition-colors hover:bg-[#10B981] hover:text-white disabled:opacity-45"
                >
                  {scanning ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  Verify &amp; scan models
                </button>
              </div>
              {scanError && <p className="text-[12px] text-[var(--status-danger)]">{scanError}</p>}
            </div>
          ) : (
            <div className="space-y-3">
              {provider === "openai" && (
                <div>
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                    <label className="text-[12px] font-medium text-[var(--text-muted)]">Endpoint URL</label>
                    <div className="flex flex-wrap gap-1">
                      {OPENAI_PRESETS.map((p) => (
                        <button
                          key={p.label}
                          type="button"
                          onClick={() => setOpenaiBaseUrl(p.url)}
                          className={`rounded-full border px-2 py-0.5 text-[11px] font-medium transition-colors ${
                            openaiBaseUrl === p.url
                              ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent-strong)]"
                              : "border-[var(--border-hairline)] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          {p.label}
                        </button>
                      ))}
                    </div>
                  </div>
                  <input
                    value={openaiBaseUrl}
                    onChange={(e) => setOpenaiBaseUrl(e.target.value)}
                    placeholder="https://api.openai.com/v1"
                    className="h-9 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] px-3 font-mono text-[12.5px]"
                  />
                </div>
              )}

              <div>
                <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-muted)]">
                  2. Paste API key &amp; scan live models{" "}
                  {provider === "gemini" && vault?.has_gemini_key && (
                    <span className="font-mono text-[var(--accent-strong)]">({vault.gemini_key_masked})</span>
                  )}
                  {provider === "openai" && vault?.has_openai_key && (
                    <span className="font-mono text-[var(--accent-strong)]">({vault.openai_key_masked})</span>
                  )}
                </label>
                <div className="flex gap-2">
                  <input
                    type="password"
                    value={provider === "gemini" ? geminiKey : openaiKey}
                    onChange={(e) =>
                      provider === "gemini" ? setGeminiKey(e.target.value) : setOpenaiKey(e.target.value)
                    }
                    placeholder={
                      provider === "gemini"
                        ? vault?.has_gemini_key
                          ? "Stored key active (or paste a new AIza... key)"
                          : "AIza..."
                        : vault?.has_openai_key
                          ? "Stored key active (or paste a new sk-... key)"
                          : "sk-..."
                    }
                    className="h-10 flex-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] px-3 font-mono text-[12.5px] focus:border-[var(--accent)]"
                  />
                  <button
                    type="button"
                    onClick={handleScan}
                    disabled={!canScan || scanning}
                    className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg border border-[var(--accent)] bg-[var(--accent-soft)] px-4 text-[13px] font-medium text-[var(--accent-strong)] transition-colors hover:bg-[#10B981] hover:text-white disabled:opacity-45"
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

          {/* Step 3: Dynamic Model Picker (Populated from Live Scan!) */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <label className="text-[12px] font-medium text-[var(--text-muted)]">3. Active model</label>
              {activeModels.length > 0 && (
                <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[var(--accent-strong)]">
                  {activeModels.length} live models found
                </span>
              )}
            </div>

            {activeModels.length > 0 ? (
              <div className="overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-app)]">
                {activeModels.length > 6 && (
                  <div className="relative border-b border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-2">
                    <Search className="pointer-events-none absolute left-5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                    <input
                      value={modelSearch}
                      onChange={(e) => setModelSearch(e.target.value)}
                      placeholder="Filter scanned models..."
                      className="h-7 w-full bg-transparent pl-7 text-[12.5px] placeholder:text-[var(--text-muted)]"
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
                        className={`flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left transition-colors ${
                          picked
                            ? "bg-[var(--accent-soft)]"
                            : "bg-[var(--bg-surface)] hover:bg-[var(--bg-subtle)]/70"
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="truncate text-[13px] font-medium text-[var(--text-primary)]">{m.label}</div>
                          <div className="truncate font-mono text-[11px] text-[var(--text-muted)]">{m.id}</div>
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          {m.meta && (
                            <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--text-secondary)]">
                              {m.meta}
                            </span>
                          )}
                          {picked && <Check className="h-4 w-4 text-[var(--accent-strong)]" strokeWidth={2.2} />}
                        </div>
                      </button>
                    );
                  })}
                  {filteredModels.length === 0 && (
                    <div className="px-4 py-6 text-center text-[12.5px] text-[var(--text-muted)]">
                      No models match “{modelSearch}”.
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="space-y-1.5">
                <input
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  placeholder="Click 'Scan models' above to load available models (or enter model ID)"
                  className="h-9 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] px-3 font-mono text-[12.5px]"
                />
                <p className="text-[11.5px] text-[var(--text-muted)]">
                  Upload your key / JSON and click <strong>Scan models</strong> to verify access and pick a live model.
                </p>
              </div>
            )}
          </div>

          <button
            type="submit"
            disabled={saving || !selectedModel.trim()}
            className="inline-flex h-10 items-center gap-2 rounded-lg bg-[#10B981] px-5 text-[13.5px] font-medium text-white shadow-xs transition-colors hover:bg-[#059669] disabled:opacity-45"
          >
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
            Save &amp; encrypt
          </button>
        </form>
      )}
    </div>
  );
}
