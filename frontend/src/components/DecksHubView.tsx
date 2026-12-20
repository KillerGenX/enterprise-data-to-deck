"use client";

import React, { useRef, useState } from "react";
import {
  Upload,
  FileSpreadsheet,
  FileText,
  Globe,
  ArrowRight,
  Trash2,
  Loader2,
  X,
  SlidersHorizontal,
  Database,
  Clock,
  ChevronRight,
} from "lucide-react";
import type {
  CurrencyCode,
  DeckPortfolioMetrics,
  DeckProjectRecord,
  DensityMode,
  ExecutionMode,
  OutputLanguage,
  ThemeId,
} from "@/lib/types";

interface DecksHubViewProps {
  decks: DeckProjectRecord[];
  metrics: DeckPortfolioMetrics | null;
  loading: boolean;
  isLiveReady: boolean;
  liveModelLabel: string;
  onIntake: (payload: {
    title?: string;
    prompt?: string;
    url?: string;
    audience: string;
    slide_count: number;
    output_language: OutputLanguage;
    currency: CurrencyCode;
    density: DensityMode;
    theme_id: ThemeId;
    execution_mode: ExecutionMode;
    auto_skip_discussion: boolean;
    defer_briefing: boolean;
    files: File[];
  }) => Promise<void>;
  onSelectDeck: (deckId: string) => void;
  onDeleteDeck: (deckId: string) => Promise<void>;
}

const QUICK_EXAMPLES = [
  {
    label: "Review Keuangan Q4",
    prompt:
      "Buat deck Board Review Q4 untuk Direksi & CFO. Soroti tren pertumbuhan pendapatan, margin per lini, dan 3 keputusan utama.",
    audience: "Board of Directors (BoD) & CFO",
  },
  {
    label: "Proposal Solusi B2B",
    prompt:
      "Susun pitch solusi enterprise untuk CIO & CFO klien. Fokus efisiensi biaya, TCO 36 bulan skema OpEx, dan roadmap PoC 90 hari.",
    audience: "Enterprise Client Executive Committee",
  },
  {
    label: "Arsitektur Data & AI",
    prompt:
      "Susun blueprint modernisasi data & AI untuk CTO. Cakup arsitektur target, keamanan PII, tahapan migrasi, dan estimasi ROI.",
    audience: "CIO / CTO & Enterprise Architecture",
  },
];

function stageLabel(status: string): { label: string; ok: boolean } {
  if (status === "READY") return { label: "Siap Export", ok: true };
  if (status === "OUTLINED") return { label: "Tahap Outline", ok: false };
  return { label: "Tahap Diskusi", ok: false };
}

export default function DecksHubView({
  decks,
  loading,
  isLiveReady,
  liveModelLabel,
  onIntake,
  onSelectDeck,
  onDeleteDeck,
}: DecksHubViewProps) {
  const [prompt, setPrompt] = useState("");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [audience, setAudience] = useState("Board of Directors (BoD) & CFO");
  const [slideCount, setSlideCount] = useState(8);
  const [language, setLanguage] = useState<OutputLanguage>("id");
  const [density, setDensity] = useState<DensityMode>("balanced");
  const [themeId, setThemeId] = useState<ThemeId>("navy-emerald");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const addPickedFiles = (list: FileList | null) => {
    if (!list) return;
    const incoming = Array.from(list);
    setFiles((prev) => {
      const seen = new Set(prev.map((f) => `${f.name}-${f.size}`));
      return [...prev, ...incoming.filter((f) => !seen.has(`${f.name}-${f.size}`))].slice(0, 8);
    });
  };

  const canContinue = Boolean(prompt.trim() || url.trim() || files.length > 0) && !submitting;

  const handleContinue = async (skipDiscussion = false) => {
    if (!canContinue) return;
    setSubmitting(true);
    try {
      await onIntake({
        title: title.trim() || undefined,
        prompt: prompt.trim() || undefined,
        url: url.trim() || undefined,
        audience,
        slide_count: slideCount,
        output_language: language,
        currency: language === "en" ? "USD" : "IDR",
        density,
        theme_id: themeId,
        execution_mode: isLiveReady ? "live_byok" : "free_python",
        auto_skip_discussion: skipDiscussion,
        // Always instant (<0.5s) intake into Step 2 so user immediately sees DuckDB parsing + live AI timer!
        defer_briefing: !skipDiscussion,
        files,
      });
      setPrompt("");
      setTitle("");
      setUrl("");
      setFiles([]);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto py-4 space-y-8">
      {/* Quiet 4-Step Wizard Progress Rail */}
      <div className="flex items-center justify-between gap-2 px-1">
        {[
          { n: "1", label: "Bahan", active: true },
          { n: "2", label: "Diskusi AI", active: false },
          { n: "3", label: "Outline", active: false },
          { n: "4", label: "Slide Studio", active: false },
        ].map((step, idx) => (
          <React.Fragment key={step.n}>
            <div className="flex items-center gap-2 shrink-0">
              <span
                className="h-6 w-6 rounded-full text-xs font-medium inline-flex items-center justify-center"
                style={{
                  background: step.active ? "var(--accent)" : "var(--bg-subtle)",
                  color: step.active ? "#FFFFFF" : "var(--text-muted)",
                }}
              >
                {step.n}
              </span>
              <span
                className="text-xs font-medium hidden sm:inline"
                style={{ color: step.active ? "var(--text-primary)" : "var(--text-muted)" }}
              >
                {step.label}
              </span>
            </div>
            {idx < 3 && (
              <div className="flex-1 h-px" style={{ background: "var(--border-hairline)" }} />
            )}
          </React.Fragment>
        ))}
      </div>

      {/* Centered Calm Step 1 Card */}
      <div className="space-y-2 text-center">
        <h1 className="text-2xl font-semibold tracking-tight" style={{ color: "var(--text-primary)" }}>
          Apa yang ingin dijadikan presentasi?
        </h1>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          Unggah Excel, CSV, PDF, Word, atau tulis catatan singkat. AI akan berdiskusi sebentar sebelum membuat slide.
        </p>
      </div>

      <div
        className="surface-card p-6 space-y-5 transition-colors"
        style={{
          borderColor: dragOver ? "var(--accent)" : "var(--border-hairline)",
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          addPickedFiles(e.dataTransfer.files);
        }}
      >
        {/* Clean Drag & Drop File Strip */}
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".xlsx,.xlsm,.csv,.tsv,.json,.pdf,.docx,.pptx,.txt,.md,.eml"
          className="hidden"
          onChange={(e) => {
            addPickedFiles(e.target.files);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          className="w-full rounded-xl border border-dashed py-5 px-4 flex flex-col items-center justify-center gap-1.5 transition-colors hover:border-emerald-500"
          style={{
            background: dragOver ? "var(--accent-soft)" : "var(--bg-app)",
            borderColor: dragOver ? "var(--accent)" : "var(--border-strong)",
          }}
        >
          <Upload className="h-5 w-5" style={{ color: "var(--text-muted)" }} />
          <span className="text-xs font-medium" style={{ color: "var(--text-primary)" }}>
            Klik atau tarik file ke sini
          </span>
          <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
            Excel, CSV, JSON (dianalisis DuckDB) · PDF, Word, PowerPoint
          </span>
        </button>

        {/* Attached Files Chips */}
        {files.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {files.map((f, idx) => {
              const isTabular = /\.(xlsx|xlsm|csv|tsv|json)$/i.test(f.name);
              return (
                <span
                  key={`${f.name}-${idx}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium"
                  style={{
                    background: isTabular ? "var(--accent-soft)" : "var(--bg-subtle)",
                    borderColor: isTabular ? "var(--accent-border)" : "var(--border-hairline)",
                    color: isTabular ? "var(--accent-strong)" : "var(--text-primary)",
                  }}
                >
                  {isTabular ? <FileSpreadsheet className="h-3.5 w-3.5" /> : <FileText className="h-3.5 w-3.5" />}
                  <span className="max-w-[240px] truncate">{f.name}</span>
                  <button
                    type="button"
                    onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                    className="ml-1 opacity-70 hover:opacity-100"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </span>
              );
            })}
          </div>
        )}

        {/* Calm Brief Input */}
        <textarea
          rows={3}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Ceritakan konteks atau pesan utama yang ingin disorot (opsional jika sudah melampirkan file)..."
          className="w-full rounded-xl border px-4 py-3 text-sm resize-y transition-colors"
          style={{
            background: "var(--bg-surface)",
            borderColor: "var(--border-hairline)",
            color: "var(--text-primary)",
          }}
        />

        {/* Quiet Quick Examples ONLY when empty */}
        {!prompt && files.length === 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              Contoh cepat:
            </span>
            {QUICK_EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                type="button"
                onClick={() => {
                  setPrompt(ex.prompt);
                  setAudience(ex.audience);
                }}
                className="rounded-lg border px-2.5 py-1 text-xs transition-colors hover:border-emerald-500"
                style={{
                  background: "var(--bg-app)",
                  borderColor: "var(--border-hairline)",
                  color: "var(--text-secondary)",
                }}
              >
                {ex.label}
              </button>
            ))}
          </div>
        )}

        {/* Minimal 3-Pill Preference Bar + Quiet Advanced Toggle */}
        <div
          className="pt-4 border-t flex flex-wrap items-center justify-between gap-3"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={audience}
              onChange={(e) => setAudience(e.target.value)}
              className="rounded-lg border px-3 py-1.5 text-xs font-medium"
              style={{
                background: "var(--bg-app)",
                borderColor: "var(--border-hairline)",
                color: "var(--text-primary)",
              }}
            >
              <option value="Board of Directors (BoD) & CFO">Direksi / CFO</option>
              <option value="Enterprise Client Executive Committee">Pitch Klien</option>
              <option value="CIO / CTO & Enterprise Architecture">CIO / Teknis</option>
              <option value="Sales & Account Leadership">Sales / QBR</option>
              <option value="Cross-Functional Operations Team">Tim Operasional</option>
            </select>

            <select
              value={slideCount}
              onChange={(e) => setSlideCount(Number(e.target.value))}
              className="rounded-lg border px-3 py-1.5 text-xs font-medium"
              style={{
                background: "var(--bg-app)",
                borderColor: "var(--border-hairline)",
                color: "var(--text-primary)",
              }}
            >
              {[6, 8, 10, 12].map((n) => (
                <option key={n} value={n}>
                  {n} slide
                </option>
              ))}
            </select>

            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as OutputLanguage)}
              className="rounded-lg border px-3 py-1.5 text-xs font-medium"
              style={{
                background: "var(--bg-app)",
                borderColor: "var(--border-hairline)",
                color: "var(--text-primary)",
              }}
            >
              <option value="id">Indonesia</option>
              <option value="en">English</option>
            </select>

            <button
              type="button"
              onClick={() => setShowAdvanced((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors"
              style={{
                color: showAdvanced ? "var(--accent-strong)" : "var(--text-muted)",
                background: showAdvanced ? "var(--accent-soft)" : "transparent",
              }}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Opsi lain
            </button>
          </div>

          <button
            type="button"
            disabled={!canContinue}
            onClick={() => handleContinue(false)}
            className="inline-flex items-center gap-2 rounded-lg px-5 py-2 text-xs font-medium text-white transition-opacity hover:opacity-95 disabled:opacity-40"
            style={{ background: "var(--accent)" }}
          >
            {submitting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Membaca bahan...
              </>
            ) : (
              <>
                Lanjut ke Diskusi AI
                <ArrowRight className="h-3.5 w-3.5" />
              </>
            )}
          </button>
        </div>

        {/* Quiet Collapsible Advanced Options */}
        {showAdvanced && (
          <div
            className="pt-4 border-t grid grid-cols-1 sm:grid-cols-2 gap-3"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <div>
              <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                Judul deck (opsional)
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Otomatis dari file atau topik"
                className="w-full rounded-lg border px-3 py-1.5 text-xs"
                style={{
                  background: "var(--bg-app)",
                  borderColor: "var(--border-hairline)",
                  color: "var(--text-primary)",
                }}
              />
            </div>

            <div>
              <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                URL referensi publik (opsional)
              </label>
              <div
                className="flex items-center gap-2 rounded-lg border px-3 py-1.5"
                style={{ background: "var(--bg-app)", borderColor: "var(--border-hairline)" }}
              >
                <Globe className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--text-muted)" }} />
                <input
                  type="url"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://..."
                  className="w-full bg-transparent text-xs"
                  style={{ color: "var(--text-primary)" }}
                />
              </div>
            </div>

            <div>
              <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                Kepadatan teks
              </label>
              <select
                value={density}
                onChange={(e) => setDensity(e.target.value as DensityMode)}
                className="w-full rounded-lg border px-3 py-1.5 text-xs"
                style={{
                  background: "var(--bg-app)",
                  borderColor: "var(--border-hairline)",
                  color: "var(--text-primary)",
                }}
              >
                <option value="visual_crisp">Ringkas &amp; Visual</option>
                <option value="balanced">Seimbang</option>
                <option value="executive_detail">Detail Eksekutif</option>
              </select>
            </div>

            <div>
              <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                Tema presentasi
              </label>
              <select
                value={themeId}
                onChange={(e) => setThemeId(e.target.value as ThemeId)}
                className="w-full rounded-lg border px-3 py-1.5 text-xs"
                style={{
                  background: "var(--bg-app)",
                  borderColor: "var(--border-hairline)",
                  color: "var(--text-primary)",
                }}
              >
                <option value="navy-emerald">Navy Emerald</option>
                <option value="clean-slate">Clean Slate</option>
                <option value="editorial-ivory">Editorial Ivory</option>
                <option value="corporate-dark">Corporate Dark</option>
              </select>
            </div>
          </div>
        )}
      </div>

      {/* Subtle Active Model Meta Line */}
      <div className="flex items-center justify-center gap-2 text-xs" style={{ color: "var(--text-muted)" }}>
        <span
          className="h-2 w-2 rounded-full"
          style={{ background: isLiveReady ? "var(--accent)" : "var(--text-muted)" }}
        />
        <span>
          {isLiveReady ? `Engine aktif: ${liveModelLabel}` : "Mode Demo Sandbox (DuckDB + Python)"}
        </span>
      </div>

      {/* Quiet Saved Decks History — ONLY rendered when user actually has decks! */}
      {!loading && decks.length > 0 && (
        <div className="pt-2 space-y-3">
          <div className="flex items-center justify-between px-1">
            <h2 className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
              Deck terakhir ({decks.length})
            </h2>
          </div>

          <div className="surface-card divide-y overflow-hidden" style={{ borderColor: "var(--border-hairline)" }}>
            {decks.map((d) => {
              const st = stageLabel(d.status);
              return (
                <div
                  key={d.deck_id}
                  onClick={() => onSelectDeck(d.deck_id)}
                  className="px-4 py-3.5 flex items-center justify-between gap-4 cursor-pointer transition-colors hover:bg-black/[0.02] dark:hover:bg-white/[0.02]"
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <div className="min-w-0">
                    <div className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
                      {d.title}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs" style={{ color: "var(--text-muted)" }}>
                      <span>{d.brief.audience}</span>
                      <span>·</span>
                      <span>{d.slides.length > 0 ? `${d.slides.length} slide` : `${d.brief.slide_count} slide`}</span>
                      {d.tables.length > 0 && (
                        <>
                          <span>·</span>
                          <span className="inline-flex items-center gap-1" style={{ color: "var(--accent-strong)" }}>
                            <Database className="h-3 w-3" />
                            {d.tables.length} tabel DuckDB
                          </span>
                        </>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-3 shrink-0" onClick={(e) => e.stopPropagation()}>
                    <span
                      className="text-xs font-medium px-2.5 py-0.5 rounded-full"
                      style={{
                        background: st.ok ? "var(--status-ok-bg)" : "var(--bg-subtle)",
                        color: st.ok ? "var(--status-ok)" : "var(--text-secondary)",
                      }}
                    >
                      {st.label}
                    </span>
                    <button
                      type="button"
                      onClick={() => onDeleteDeck(d.deck_id)}
                      className="p-1.5 rounded-md transition-colors hover:text-red-500"
                      style={{ color: "var(--text-muted)" }}
                      title="Hapus deck"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onSelectDeck(d.deck_id)}
                      className="p-1 rounded-md"
                      style={{ color: "var(--text-muted)" }}
                      title="Lanjutkan"
                    >
                      <ChevronRight className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {loading && decks.length === 0 && (
        <div className="flex items-center justify-center gap-2 text-xs py-4" style={{ color: "var(--text-muted)" }}>
          <Clock className="h-3.5 w-3.5" />
          Memuat riwayat deck...
        </div>
      )}
    </div>
  );
}
