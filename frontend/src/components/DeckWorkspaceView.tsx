"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  ArrowDown,
  Download,
  FileSpreadsheet,
  FileText,
  Database,
  Send,
  Loader2,
  Plus,
  Trash2,
  Pin,
  Check,
  Upload,
  Play,
  RefreshCw,
} from "lucide-react";
import LiveDeckStudio from "./LiveDeckStudio";
import type {
  DeckProjectRecord,
  DeckSlide,
  DensityMode,
  ExecutionMode,
  LockedDeckBrief,
  OutlineSlideItem,
  OutputLanguage,
  SlideLayoutType,
  SqlExploreResponse,
  ThemeId,
} from "@/lib/types";
import type { DeckStreamEvent } from "@/lib/api";

interface DeckWorkspaceViewProps {
  deck: DeckProjectRecord;
  executionMode: ExecutionMode;
  liveModelLabel: string;
  onBack: () => void;
  onRunBriefing: () => Promise<void>;
  onAddSources: (payload: { note?: string; url?: string; files?: File[] }) => Promise<void>;
  onDiscuss: (message: string, briefOverrides?: Partial<LockedDeckBrief>) => Promise<void>;
  onUpdateBrief: (updates: Partial<LockedDeckBrief>) => Promise<void>;
  onGenerateOutline: () => Promise<void>;
  onSaveOutline: (outline: OutlineSlideItem[]) => Promise<void>;
  onExploreSql: (payload: { question?: string; raw_sql?: string }) => Promise<SqlExploreResponse>;
  onPinSqlSlide: (payload: {
    action_title: string;
    insight_summary: string;
    sql_query: string;
    chart_type: string;
    chart_series: Array<Record<string, unknown>>;
    table_headers?: string[];
    table_rows?: string[][];
  }) => Promise<void>;
  onGenerateFullDeck: (onEvent: (evt: DeckStreamEvent) => void) => Promise<void>;
  onSaveSlides: (slides: DeckSlide[], opts?: { record_learning?: boolean; learning_note?: string }) => Promise<void>;
  onRefineSlide: (slideNumber: number, instruction: string, learnPreference: boolean) => Promise<void>;
  onUploadTemplate: (file: File) => Promise<void>;
  onDownload: (fmt: "pptx" | "html" | "pdf") => Promise<void>;
}

type StageTab = "sources" | "discuss" | "outline" | "studio";

function defaultTabForDeck(deck: DeckProjectRecord): StageTab {
  if (deck.slides.length > 0) return "studio";
  if (deck.outline.length > 0) return "outline";
  return "discuss";
}

function useElapsedSeconds(active: boolean): number {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!active) {
      setElapsed(0);
      return;
    }
    const started = Date.now();
    const timer = setInterval(() => {
      setElapsed((Date.now() - started) / 1000);
    }, 200);
    return () => clearInterval(timer);
  }, [active]);
  return elapsed;
}

function LiveProgressBanner({
  title,
  modelLabel,
  elapsed,
  milestones,
  logs,
}: {
  title: string;
  modelLabel: string;
  elapsed: number;
  milestones: Array<{ afterSec: number; text: string }>;
  logs?: Array<{ step: string; status: string; message: string }>;
}) {
  const activeHint =
    [...milestones].reverse().find((m) => elapsed >= m.afterSec)?.text || milestones[0]?.text || "";

  return (
    <div
      className="surface-card p-5 space-y-3"
      style={{ borderColor: "var(--accent-border)" }}
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <Loader2 className="h-4 w-4 animate-spin shrink-0" style={{ color: "var(--accent)" }} />
          <div>
            <div className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
              {title}
            </div>
            <div className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
              {activeHint}
            </div>
          </div>
        </div>
        <div className="text-right shrink-0">
          <div className="text-sm font-semibold tabular-nums" style={{ color: "var(--accent-strong)" }}>
            {elapsed.toFixed(1)} dtk
          </div>
          <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
            {modelLabel}
          </div>
        </div>
      </div>

      {/* Smooth indeterminate progress bar */}
      <div className="h-1.5 w-full rounded-full overflow-hidden" style={{ background: "var(--bg-subtle)" }}>
        <div
          className="h-full rounded-full transition-[width] duration-300"
          style={{
            background: "var(--accent)",
            width: `${Math.min(92, 12 + elapsed * 1.4)}%`,
          }}
        />
      </div>

      {logs && logs.length > 0 && (
        <div className="pt-1 space-y-1 text-xs" style={{ color: "var(--text-secondary)" }}>
          {logs.slice(-4).map((l, idx) => (
            <div key={idx} className="flex items-center gap-2">
              <span style={{ color: l.status === "done" ? "var(--accent-strong)" : "var(--text-muted)" }}>
                {l.status === "done" ? "✓" : "·"}
              </span>
              <span className="truncate">{l.message}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function DeckWorkspaceView({
  deck,
  executionMode,
  liveModelLabel,
  onBack,
  onRunBriefing,
  onAddSources,
  onDiscuss,
  onUpdateBrief,
  onGenerateOutline,
  onSaveOutline,
  onExploreSql,
  onPinSqlSlide,
  onGenerateFullDeck,
  onSaveSlides,
  onRefineSlide,
  onUploadTemplate,
  onDownload,
}: DeckWorkspaceViewProps) {
  const [tab, setTab] = useState<StageTab>(() => defaultTabForDeck(deck));

  // Step 1 add source state
  const [extraNote, setExtraNote] = useState("");
  const [extraFiles, setExtraFiles] = useState<File[]>([]);
  const [addingSource, setAddingSource] = useState(false);
  const addFileRef = useRef<HTMLInputElement>(null);

  // Step 2 Discussion & auto-briefing state
  const [runningInitialBriefing, setRunningInitialBriefing] = useState(false);
  const [briefingError, setBriefingError] = useState<string | null>(null);
  const [chatInput, setChatInput] = useState("");
  const [optimisticUserMsg, setOptimisticUserMsg] = useState<string | null>(null);
  const [sendingChat, setSendingChat] = useState(false);
  const [briefDraft, setBriefDraft] = useState<LockedDeckBrief>(deck.brief);
  const [buildingOutline, setBuildingOutline] = useState(false);
  const autoBriefTriggeredRef = useRef<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);

  // Step 3 Outline & SQL Explorer state
  const [outlineDraft, setOutlineDraft] = useState<OutlineSlideItem[]>(deck.outline);
  const [sqlQuestion, setSqlQuestion] = useState("");
  const [sqlRaw, setSqlRaw] = useState("");
  const [rawSqlMode, setRawSqlMode] = useState(false);
  const [runningSql, setRunningSql] = useState(false);
  const [sqlResult, setSqlResult] = useState<SqlExploreResponse | null>(null);
  const [sqlError, setSqlError] = useState<string | null>(null);
  const [pinningSql, setPinningSql] = useState(false);

  // Step 4 SSE Build state
  const [generatingDeck, setGeneratingDeck] = useState(false);
  const [streamLogs, setStreamLogs] = useState<Array<{ step: string; status: string; message: string }>>([]);
  const [downloadingFmt, setDownloadingFmt] = useState<string | null>(null);

  const briefElapsed = useElapsedSeconds(runningInitialBriefing);
  const chatElapsed = useElapsedSeconds(sendingChat);
  const outlineElapsed = useElapsedSeconds(buildingOutline);
  const buildElapsed = useElapsedSeconds(generatingDeck);

  useEffect(() => {
    setBriefDraft(deck.brief);
    setOutlineDraft(deck.outline);
  }, [deck.deck_id, deck.updated_at, deck.brief, deck.outline]);

  useEffect(() => {
    setTab(defaultTabForDeck(deck));
    setSqlResult(null);
    setSqlError(null);
    setStreamLogs([]);
    setBriefingError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deck.deck_id]);

  // Auto-run Stage 2 Initial Briefing immediately after instant Stage 1 intake
  useEffect(() => {
    if (
      deck.discussion.length === 0 &&
      deck.slides.length === 0 &&
      autoBriefTriggeredRef.current !== deck.deck_id
    ) {
      autoBriefTriggeredRef.current = deck.deck_id;
      setRunningInitialBriefing(true);
      setBriefingError(null);
      onRunBriefing()
        .catch((err) => {
          setBriefingError(err instanceof Error ? err.message : "Gagal menjalankan analisis awal.");
        })
        .finally(() => {
          setRunningInitialBriefing(false);
        });
    }
  }, [deck.deck_id, deck.discussion.length, deck.slides.length, onRunBriefing]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [deck.discussion.length, optimisticUserMsg]);

  const handleSendChat = async (text?: string) => {
    const msg = (text ?? chatInput).trim();
    if (!msg || sendingChat) return;
    if (
      msg.toLowerCase().includes("confirm & build outline") ||
      msg.toLowerCase().includes("konfirmasi & susun outline")
    ) {
      await handleConfirmOutline();
      return;
    }
    setSendingChat(true);
    setOptimisticUserMsg(msg);
    setChatInput("");
    try {
      await onDiscuss(msg, briefDraft);
    } finally {
      setOptimisticUserMsg(null);
      setSendingChat(false);
    }
  };

  const handleConfirmOutline = async () => {
    setBuildingOutline(true);
    setTab("outline");
    try {
      await onUpdateBrief({ ...briefDraft, confirmed: true });
      await onGenerateOutline();
    } finally {
      setBuildingOutline(false);
    }
  };

  const handleRunSql = async (overrideQ?: string) => {
    setRunningSql(true);
    setSqlError(null);
    try {
      const res = await onExploreSql(
        rawSqlMode ? { raw_sql: sqlRaw } : { question: overrideQ ?? sqlQuestion },
      );
      setSqlResult(res);
      if (overrideQ) setSqlQuestion(overrideQ);
      setSqlRaw(res.sql_executed);
    } catch (e) {
      setSqlError(e instanceof Error ? e.message : "Query SQL gagal dijalankan.");
    } finally {
      setRunningSql(false);
    }
  };

  const handlePinSql = async () => {
    if (!sqlResult) return;
    setPinningSql(true);
    try {
      const headers = sqlResult.columns.slice(0, 6);
      const rows = sqlResult.rows.slice(0, 8).map((r) => headers.map((h) => String(r[h] ?? "")));
      await onPinSqlSlide({
        action_title: sqlResult.insight_summary.slice(0, 125) || sqlResult.question,
        insight_summary: sqlResult.insight_summary,
        sql_query: sqlResult.sql_executed,
        chart_type: sqlResult.chart_type,
        chart_series: sqlResult.chart_series as unknown as Array<Record<string, unknown>>,
        table_headers: headers,
        table_rows: rows,
      });
    } finally {
      setPinningSql(false);
    }
  };

  const handleBuildFullDeck = async () => {
    setGeneratingDeck(true);
    setTab("studio");
    setStreamLogs([
      { step: "init", status: "running", message: "Memulai penyusunan seluruh slide..." },
    ]);
    try {
      if (outlineDraft.length >= 3) {
        await onSaveOutline(outlineDraft);
      }
      await onGenerateFullDeck((evt) => {
        if (evt.event === "progress" && evt.message) {
          setStreamLogs((prev) => [
            ...prev.slice(-10),
            { step: evt.step || "step", status: evt.status || "running", message: evt.message || "" },
          ]);
        }
      });
    } finally {
      setGeneratingDeck(false);
    }
  };

  const moveOutline = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= outlineDraft.length) return;
    const copy = [...outlineDraft];
    [copy[idx], copy[target]] = [copy[target], copy[idx]];
    setOutlineDraft(copy.map((it, i) => ({ ...it, slide_number: i + 1 })));
  };

  const triggerDownload = async (fmt: "pptx" | "html" | "pdf") => {
    setDownloadingFmt(fmt);
    try {
      await onDownload(fmt);
    } finally {
      setDownloadingFmt(null);
    }
  };

  const totalRows = deck.tables.reduce((acc, t) => acc + t.row_count, 0);
  const stepOrder: StageTab[] = ["sources", "discuss", "outline", "studio"];
  const currentStepIdx = stepOrder.indexOf(tab);

  const steps: Array<{ id: StageTab; num: string; label: string; done: boolean }> = [
    { id: "sources", num: "1", label: "Bahan", done: deck.sources.length > 0 },
    { id: "discuss", num: "2", label: "Diskusi AI", done: deck.brief.confirmed || deck.outline.length > 0 },
    { id: "outline", num: "3", label: "Outline", done: deck.slides.length > 0 },
    { id: "studio", num: "4", label: "Slide Studio", done: deck.status === "READY" },
  ];

  return (
    <div className={`space-y-5 mx-auto ${tab === "studio" ? "max-w-full" : "max-w-5xl"}`}>
      {/* Calm Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onBack}
            className="rounded-lg border p-2 transition-colors hover:border-emerald-500"
            style={{
              background: "var(--bg-surface)",
              borderColor: "var(--border-hairline)",
              color: "var(--text-secondary)",
            }}
            title="Kembali ke beranda"
          >
            <ArrowLeft className="h-4 w-4" />
          </button>
          <div className="min-w-0">
            <h1 className="text-base font-semibold truncate" style={{ color: "var(--text-primary)" }}>
              {deck.title}
            </h1>
            <div className="text-xs flex items-center gap-2 mt-0.5" style={{ color: "var(--text-muted)" }}>
              <span>{deck.brief.audience}</span>
              <span>·</span>
              <span>{executionMode === "live_byok" ? liveModelLabel : "Demo Sandbox"}</span>
            </div>
          </div>
        </div>

        {deck.slides.length > 0 && (
          <div className="flex items-center gap-2">
            {(["pptx", "html", "pdf"] as const).map((fmt) => (
              <button
                key={fmt}
                type="button"
                disabled={downloadingFmt !== null}
                onClick={() => triggerDownload(fmt)}
                className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-opacity hover:opacity-90 disabled:opacity-50"
                style={{
                  background: fmt === "pptx" ? "var(--accent)" : "var(--bg-surface)",
                  borderColor: fmt === "pptx" ? "var(--accent)" : "var(--border-hairline)",
                  color: fmt === "pptx" ? "#FFFFFF" : "var(--text-primary)",
                }}
              >
                {downloadingFmt === fmt ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Download className="h-3.5 w-3.5" />
                )}
                {fmt === "pptx" ? "Download PPTX" : fmt.toUpperCase()}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Clean 4-Step Wizard Progress Rail */}
      <div
        className="surface-card px-4 py-3 flex items-center justify-between gap-2"
      >
        {steps.map((st, idx) => {
          const active = tab === st.id;
          const completed = st.done && idx < currentStepIdx;
          return (
            <React.Fragment key={st.id}>
              <button
                type="button"
                onClick={() => setTab(st.id)}
                className="flex items-center gap-2 rounded-lg px-2 py-1 text-xs font-medium transition-colors shrink-0"
                style={{
                  color: active ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                <span
                  className="h-6 w-6 rounded-full inline-flex items-center justify-center text-xs font-medium"
                  style={{
                    background: active
                      ? "var(--accent)"
                      : completed
                        ? "var(--accent-soft)"
                        : "var(--bg-subtle)",
                    color: active
                      ? "#FFFFFF"
                      : completed
                        ? "var(--accent-strong)"
                        : "var(--text-muted)",
                  }}
                >
                  {completed ? <Check className="h-3.5 w-3.5" /> : st.num}
                </span>
                <span className="hidden sm:inline">{st.label}</span>
              </button>
              {idx < steps.length - 1 && (
                <div
                  className="flex-1 h-px"
                  style={{
                    background: idx < currentStepIdx ? "var(--accent-border)" : "var(--border-hairline)",
                  }}
                />
              )}
            </React.Fragment>
          );
        })}
      </div>

      {/* ================================================================= */}
      {/* STEP 1: BAHAN & DATA TERINDEKS                                    */}
      {/* ================================================================= */}
      {tab === "sources" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-[1.2fr_1fr] gap-4">
            <div className="surface-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  Sumber terlampir ({deck.sources.length})
                </h2>
                {deck.pii_redacted_count > 0 && (
                  <span className="text-xs" style={{ color: "var(--accent-strong)" }}>
                    {deck.pii_redacted_count} PII disensor
                  </span>
                )}
              </div>

              <div className="divide-y" style={{ borderColor: "var(--border-hairline)" }}>
                {deck.sources.map((src) => {
                  const isTab = ["excel", "csv", "json"].includes(src.source_type);
                  return (
                    <div key={src.source_id} className="py-3 first:pt-1 last:pb-0 flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2.5 min-w-0">
                        {isTab ? (
                          <FileSpreadsheet className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                        ) : (
                          <FileText className="h-4 w-4 shrink-0" style={{ color: "var(--text-muted)" }} />
                        )}
                        <div className="min-w-0">
                          <div className="text-xs font-medium truncate" style={{ color: "var(--text-primary)" }}>
                            {src.filename}
                          </div>
                          <div className="text-[11px] truncate" style={{ color: "var(--text-muted)" }}>
                            {src.row_count > 0 ? `${src.row_count.toLocaleString()} baris di DuckDB` : `${src.page_count} halaman`}
                          </div>
                        </div>
                      </div>
                      <span
                        className="text-[11px] px-2 py-0.5 rounded-md"
                        style={{ background: "var(--bg-subtle)", color: "var(--text-muted)" }}
                      >
                        {src.source_type}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="surface-card p-5 space-y-3">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                Tambah bahan tambahan
              </h2>
              <textarea
                rows={3}
                value={extraNote}
                onChange={(e) => setExtraNote(e.target.value)}
                placeholder="Tambahkan catatan revisi atau data pendukung lain..."
                className="w-full rounded-lg border px-3 py-2 text-xs"
                style={{
                  background: "var(--bg-app)",
                  borderColor: "var(--border-hairline)",
                  color: "var(--text-primary)",
                }}
              />
              <input
                ref={addFileRef}
                type="file"
                multiple
                accept=".xlsx,.xlsm,.csv,.tsv,.json,.pdf,.docx,.pptx,.txt,.md"
                className="hidden"
                onChange={(e) => {
                  if (e.target.files) setExtraFiles(Array.from(e.target.files));
                  e.target.value = "";
                }}
              />
              <div className="flex items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => addFileRef.current?.click()}
                  className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium"
                  style={{
                    background: "var(--bg-app)",
                    borderColor: "var(--border-hairline)",
                    color: "var(--text-primary)",
                  }}
                >
                  <Upload className="h-3.5 w-3.5" />
                  {extraFiles.length > 0 ? `${extraFiles.length} file dipilih` : "Pilih file"}
                </button>
                <button
                  type="button"
                  disabled={addingSource || (!extraNote.trim() && extraFiles.length === 0)}
                  onClick={async () => {
                    setAddingSource(true);
                    try {
                      await onAddSources({ note: extraNote.trim() || undefined, files: extraFiles });
                      setExtraNote("");
                      setExtraFiles([]);
                    } finally {
                      setAddingSource(false);
                    }
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-medium text-white disabled:opacity-40"
                  style={{ background: "var(--accent)" }}
                >
                  {addingSource ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
                  Tambahkan
                </button>
              </div>
            </div>
          </div>

          {deck.tables.map((tbl) => (
            <div key={tbl.table_name} className="surface-card p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Database className="h-4 w-4" style={{ color: "var(--accent)" }} />
                  <span className="text-sm font-medium font-mono" style={{ color: "var(--text-primary)" }}>
                    {tbl.table_name}
                  </span>
                  <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                    {tbl.row_count.toLocaleString()} baris · {tbl.col_count} kolom
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {tbl.auto_kpis.map((k, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border p-3"
                    style={{ background: "var(--bg-app)", borderColor: "var(--border-hairline)" }}
                  >
                    <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {k.label}
                    </div>
                    <div className="text-base font-semibold tabular-nums mt-0.5" style={{ color: "var(--text-primary)" }}>
                      {k.value}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}

          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setTab("discuss")}
              className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-medium text-white"
              style={{ background: "var(--accent)" }}
            >
              Lanjut ke Diskusi AI
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* ================================================================= */}
      {/* STEP 2: DISKUSI AI & KUNCI ARAH DECK                              */}
      {/* ================================================================= */}
      {tab === "discuss" && (
        <div className="space-y-4">
          {/* Immediate Parsed-Data Confirmation Strip so user knows upload succeeded instantly! */}
          <div
            className="rounded-xl border px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
            style={{
              background: "var(--accent-soft)",
              borderColor: "var(--accent-border)",
              color: "var(--accent-strong)",
            }}
          >
            <div className="flex items-center gap-2">
              <Check className="h-4 w-4 shrink-0" />
              <span>
                <strong>Bahan siap:</strong> {deck.sources.length} sumber
                {deck.tables.length > 0 &&
                  ` · ${deck.tables.length} tabel DuckDB (${totalRows.toLocaleString()} baris terindeks)`}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setTab("sources")}
              className="underline font-medium opacity-85 hover:opacity-100"
            >
              Lihat data
            </button>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-[1.45fr_1fr] gap-5 items-start">
            {/* Left: Concise Discussion Canvas */}
            <div className="space-y-3">
              {runningInitialBriefing && (
                <LiveProgressBanner
                  title="AI sedang membaca data Anda & menyiapkan diskusi awal"
                  modelLabel={executionMode === "live_byok" ? liveModelLabel : "DuckDB + Python"}
                  elapsed={briefElapsed}
                  milestones={[
                    { afterSec: 0, text: "Membaca struktur tabel DuckDB & angka utama dari file Anda..." },
                    { afterSec: 8, text: "Mengidentifikasi tren, konsentrasi nilai, dan anomali paling relevan..." },
                    { afterSec: 22, text: "Menyusun ringkasan 3 poin & opsi pertanyaan cepat (model thinking butuh ~35–55 dtk)..." },
                    { afterSec: 45, text: "Menyelesaikan format jawaban dan mengunci rekomendasi awal..." },
                  ]}
                />
              )}

              {briefingError && (
                <div
                  className="surface-card p-4 flex items-center justify-between gap-3"
                  style={{ borderColor: "var(--status-danger)" }}
                >
                  <div className="text-xs" style={{ color: "var(--status-danger)" }}>
                    {briefingError}
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setRunningInitialBriefing(true);
                      setBriefingError(null);
                      onRunBriefing()
                        .catch((e) => setBriefingError(e instanceof Error ? e.message : "Error"))
                        .finally(() => setRunningInitialBriefing(false));
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium shrink-0"
                    style={{ borderColor: "var(--border-hairline)", color: "var(--text-primary)" }}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Coba lagi
                  </button>
                </div>
              )}

              <div className="surface-card flex flex-col min-h-[440px] max-h-[560px] overflow-hidden">
                <div className="flex-1 overflow-y-auto p-5 space-y-4">
                  {deck.discussion.map((m) => {
                    const isUser = m.role === "user";
                    return (
                      <div key={m.msg_id} className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}>
                        <div
                          className="max-w-[90%] rounded-xl px-4 py-3 text-[13px] leading-relaxed whitespace-pre-wrap"
                          style={{
                            background: isUser ? "var(--accent)" : "var(--bg-app)",
                            color: isUser ? "#FFFFFF" : "var(--text-primary)",
                          }}
                        >
                          {m.content}
                        </div>
                        {!isUser && m.quick_replies && m.quick_replies.length > 0 && (
                          <div className="mt-2.5 flex flex-wrap gap-1.5 max-w-[92%]">
                            {m.quick_replies.map((chip, idx) => (
                              <button
                                key={idx}
                                type="button"
                                disabled={sendingChat || buildingOutline}
                                onClick={() => handleSendChat(chip)}
                                className="rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors hover:border-emerald-500 disabled:opacity-40"
                                style={{
                                  background: "var(--bg-surface)",
                                  borderColor: "var(--border-hairline)",
                                  color: "var(--text-primary)",
                                }}
                              >
                                {chip}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}

                  {optimisticUserMsg && (
                    <div className="flex flex-col items-end">
                      <div
                        className="max-w-[90%] rounded-xl px-4 py-3 text-[13px] leading-relaxed"
                        style={{ background: "var(--accent)", color: "#FFFFFF" }}
                      >
                        {optimisticUserMsg}
                      </div>
                    </div>
                  )}

                  {sendingChat && (
                    <div
                      className="rounded-xl px-4 py-3 flex items-center justify-between gap-3 text-xs"
                      style={{ background: "var(--bg-app)", color: "var(--text-secondary)" }}
                    >
                      <span className="inline-flex items-center gap-2">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" style={{ color: "var(--accent)" }} />
                        AI sedang menyesuaikan arah deck sesuai masukan Anda...
                      </span>
                      <span className="font-semibold tabular-nums" style={{ color: "var(--accent-strong)" }}>
                        {chatElapsed.toFixed(1)} dtk
                      </span>
                    </div>
                  )}
                  <div ref={chatEndRef} />
                </div>

                <div
                  className="p-3 border-t flex items-center gap-2"
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <input
                    type="text"
                    disabled={runningInitialBriefing || sendingChat}
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        handleSendChat();
                      }
                    }}
                    placeholder="Tulis arahan Anda, atau klik salah satu tombol pilihan cepat di atas..."
                    className="flex-1 rounded-lg border px-3.5 py-2 text-xs disabled:opacity-50"
                    style={{
                      background: "var(--bg-app)",
                      borderColor: "var(--border-hairline)",
                      color: "var(--text-primary)",
                    }}
                  />
                  <button
                    type="button"
                    disabled={!chatInput.trim() || sendingChat || runningInitialBriefing}
                    onClick={() => handleSendChat()}
                    className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-medium text-white disabled:opacity-40"
                    style={{ background: "var(--accent)" }}
                  >
                    <Send className="h-3.5 w-3.5" />
                    Kirim
                  </button>
                </div>
              </div>
            </div>

            {/* Right: Clean Compact Arah Deck Card */}
            <div className="surface-card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  Arah deck
                </h2>
                <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                  Otomatis diperbarui AI
                </span>
              </div>

              <div className="space-y-3 text-xs">
                <div>
                  <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                    Audiens
                  </label>
                  <input
                    type="text"
                    value={briefDraft.audience}
                    onChange={(e) => setBriefDraft({ ...briefDraft, audience: e.target.value })}
                    className="w-full rounded-lg border px-3 py-2 text-xs"
                    style={{
                      background: "var(--bg-app)",
                      borderColor: "var(--border-hairline)",
                      color: "var(--text-primary)",
                    }}
                  />
                </div>

                <div>
                  <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                    Tujuan utama presentasi
                  </label>
                  <input
                    type="text"
                    value={briefDraft.goal}
                    onChange={(e) => setBriefDraft({ ...briefDraft, goal: e.target.value })}
                    className="w-full rounded-lg border px-3 py-2 text-xs"
                    style={{
                      background: "var(--bg-app)",
                      borderColor: "var(--border-hairline)",
                      color: "var(--text-primary)",
                    }}
                  />
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                      Jumlah slide
                    </label>
                    <select
                      value={briefDraft.slide_count}
                      onChange={(e) => setBriefDraft({ ...briefDraft, slide_count: Number(e.target.value) })}
                      className="w-full rounded-lg border px-2.5 py-2 text-xs"
                      style={{
                        background: "var(--bg-app)",
                        borderColor: "var(--border-hairline)",
                        color: "var(--text-primary)",
                      }}
                    >
                      {[6, 8, 10, 12, 14].map((n) => (
                        <option key={n} value={n}>
                          {n} slide
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                      Gaya teks
                    </label>
                    <select
                      value={briefDraft.density}
                      onChange={(e) => setBriefDraft({ ...briefDraft, density: e.target.value as DensityMode })}
                      className="w-full rounded-lg border px-2.5 py-2 text-xs"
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
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                      Bahasa
                    </label>
                    <select
                      value={briefDraft.output_language}
                      onChange={(e) =>
                        setBriefDraft({ ...briefDraft, output_language: e.target.value as OutputLanguage })
                      }
                      className="w-full rounded-lg border px-2.5 py-2 text-xs"
                      style={{
                        background: "var(--bg-app)",
                        borderColor: "var(--border-hairline)",
                        color: "var(--text-primary)",
                      }}
                    >
                      <option value="id">Indonesia</option>
                      <option value="en">English</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                      Tema
                    </label>
                    <select
                      value={briefDraft.theme_id}
                      onChange={(e) => setBriefDraft({ ...briefDraft, theme_id: e.target.value as ThemeId })}
                      className="w-full rounded-lg border px-2.5 py-2 text-xs"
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
              </div>

              <div className="pt-3 border-t space-y-2" style={{ borderColor: "var(--border-hairline)" }}>
                <button
                  type="button"
                  disabled={runningInitialBriefing || buildingOutline}
                  onClick={handleConfirmOutline}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg py-2.5 text-xs font-medium text-white transition-opacity hover:opacity-95 disabled:opacity-40"
                  style={{ background: "var(--accent)" }}
                >
                  Buat Outline Slide
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  disabled={runningInitialBriefing || generatingDeck}
                  onClick={handleBuildFullDeck}
                  className="w-full py-1.5 text-xs font-medium transition-opacity hover:opacity-80 disabled:opacity-40"
                  style={{ color: "var(--text-muted)" }}
                >
                  Lewati outline &amp; langsung bangun semua slide
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ================================================================= */}
      {/* STEP 3: OUTLINE BERSIH & EKSPLORER DATA DUCKDB                    */}
      {/* ================================================================= */}
      {tab === "outline" && (
        <div className="space-y-4">
          {buildingOutline && (
            <LiveProgressBanner
              title={`Menyusun outline ${briefDraft.slide_count} slide berbasis data`}
              modelLabel={executionMode === "live_byok" ? liveModelLabel : "DuckDB + Python"}
              elapsed={outlineElapsed}
              milestones={[
                { afterSec: 0, text: "Menyelaraskan pesan inti dengan audiens dan hasil diskusi..." },
                { afterSec: 10, text: "Menentukan judul Action Title dan jenis grafik terbaik per slide..." },
                { afterSec: 25, text: "Memvalidasi query DuckDB SQL agar seluruh angka terjamin akurat..." },
              ]}
            />
          )}

          <div className={`grid grid-cols-1 ${deck.tables.length > 0 ? "xl:grid-cols-[1.3fr_1fr]" : ""} gap-5 items-start`}>
            {/* Clean 1-line Scannable Outline List */}
            <div className="surface-card p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                    Struktur outline ({outlineDraft.length} slide)
                  </h2>
                  <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                    Klik judul mana saja untuk mengubah, atau geser urutan slide.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={buildingOutline}
                  onClick={handleConfirmOutline}
                  className="text-xs font-medium inline-flex items-center gap-1"
                  style={{ color: "var(--text-muted)" }}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Susun ulang
                </button>
              </div>

              {outlineDraft.length === 0 && !buildingOutline ? (
                <div className="py-10 text-center space-y-3">
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    Outline belum dibuat.
                  </p>
                  <button
                    type="button"
                    onClick={handleConfirmOutline}
                    className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-medium text-white"
                    style={{ background: "var(--accent)" }}
                  >
                    Buat Outline Sekarang
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              ) : (
                <div className="divide-y" style={{ borderColor: "var(--border-hairline)" }}>
                  {outlineDraft.map((item, idx) => (
                    <div
                      key={`${item.slide_number}-${idx}`}
                      className="py-2.5 flex items-center gap-2.5 group"
                      style={{ borderColor: "var(--border-hairline)" }}
                    >
                      <span
                        className="w-6 text-xs font-medium tabular-nums text-center shrink-0"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {String(idx + 1).padStart(2, "0")}
                      </span>

                      <input
                        type="text"
                        value={item.action_title}
                        onChange={(e) => {
                          const next = [...outlineDraft];
                          next[idx] = { ...next[idx], action_title: e.target.value };
                          setOutlineDraft(next);
                        }}
                        className="flex-1 bg-transparent text-xs font-medium py-1 border-b border-transparent focus:border-emerald-500 min-w-0"
                        style={{ color: "var(--text-primary)" }}
                      />

                      <select
                        value={item.layout}
                        onChange={(e) => {
                          const next = [...outlineDraft];
                          next[idx] = { ...next[idx], layout: e.target.value as SlideLayoutType };
                          setOutlineDraft(next);
                        }}
                        className="rounded-md border px-2 py-1 text-[11px] shrink-0"
                        style={{
                          background: "var(--bg-app)",
                          borderColor: "var(--border-hairline)",
                          color: "var(--text-secondary)",
                        }}
                      >
                        <option value="cover">Cover</option>
                        <option value="kpi_grid">KPI</option>
                        <option value="chart_insight">Grafik</option>
                        <option value="comparison_split">Banding</option>
                        <option value="data_table">Tabel</option>
                        <option value="timeline_roadmap">Roadmap</option>
                        <option value="process_architecture">Arsitektur</option>
                        <option value="executive_takeaways">Keputusan</option>
                      </select>

                      <div className="flex items-center gap-0.5 shrink-0">
                        <button
                          type="button"
                          disabled={idx === 0}
                          onClick={() => moveOutline(idx, -1)}
                          className="p-1 rounded disabled:opacity-25"
                          style={{ color: "var(--text-muted)" }}
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={idx === outlineDraft.length - 1}
                          onClick={() => moveOutline(idx, 1)}
                          className="p-1 rounded disabled:opacity-25"
                          style={{ color: "var(--text-muted)" }}
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={outlineDraft.length <= 3}
                          onClick={() =>
                            setOutlineDraft(
                              outlineDraft
                                .filter((_, i) => i !== idx)
                                .map((it, i) => ({ ...it, slide_number: i + 1 })),
                            )
                          }
                          className="p-1 rounded hover:text-red-500 disabled:opacity-25"
                          style={{ color: "var(--text-muted)" }}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {outlineDraft.length > 0 && (
                <div
                  className="pt-3 border-t flex items-center justify-between gap-3"
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <button
                    type="button"
                    onClick={() =>
                      setOutlineDraft([
                        ...outlineDraft,
                        {
                          slide_number: outlineDraft.length + 1,
                          layout: "chart_insight",
                          action_title: "Slide tambahan",
                          objective: "Tambahan pengguna",
                          key_points: [],
                          chart_type: "none",
                          sql_query: "",
                        },
                      ])
                    }
                    className="inline-flex items-center gap-1.5 text-xs font-medium"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Tambah slide
                  </button>

                  <button
                    type="button"
                    disabled={generatingDeck || buildingOutline}
                    onClick={handleBuildFullDeck}
                    className="inline-flex items-center gap-2 rounded-lg px-5 py-2 text-xs font-medium text-white disabled:opacity-40"
                    style={{ background: "var(--accent)" }}
                  >
                    Bangun Semua Slide
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </div>

            {/* Clean DuckDB NL-to-SQL Panel (only when Excel/CSV tables exist) */}
            {deck.tables.length > 0 && (
              <div className="surface-card p-5 space-y-3.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Database className="h-4 w-4" style={{ color: "var(--accent)" }} />
                    <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                      Tanya Data (DuckDB)
                    </h2>
                  </div>
                  <button
                    type="button"
                    onClick={() => setRawSqlMode((v) => !v)}
                    className="text-[11px] font-medium"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {rawSqlMode ? "Mode pertanyaan" : "Mode SQL"}
                  </button>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {deck.tables
                    .flatMap((t) => t.suggested_questions)
                    .slice(0, 3)
                    .map((q, idx) => (
                      <button
                        key={idx}
                        type="button"
                        disabled={runningSql}
                        onClick={() => {
                          setRawSqlMode(false);
                          handleRunSql(q);
                        }}
                        className="rounded-lg border px-2.5 py-1 text-[11px] text-left transition-colors hover:border-emerald-500"
                        style={{
                          background: "var(--bg-app)",
                          borderColor: "var(--border-hairline)",
                          color: "var(--text-secondary)",
                        }}
                      >
                        {q}
                      </button>
                    ))}
                </div>

                {rawSqlMode ? (
                  <textarea
                    rows={3}
                    value={sqlRaw}
                    onChange={(e) => setSqlRaw(e.target.value)}
                    placeholder={`SELECT * FROM "${deck.tables[0].table_name}" LIMIT 10`}
                    className="w-full rounded-lg border px-3 py-2 text-xs font-mono"
                    style={{
                      background: "var(--bg-app)",
                      borderColor: "var(--border-hairline)",
                      color: "var(--text-primary)",
                    }}
                  />
                ) : (
                  <input
                    type="text"
                    value={sqlQuestion}
                    onChange={(e) => setSqlQuestion(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") handleRunSql();
                    }}
                    placeholder="Contoh: Top 5 vendor dengan total pembayaran terbesar"
                    className="w-full rounded-lg border px-3 py-2 text-xs"
                    style={{
                      background: "var(--bg-app)",
                      borderColor: "var(--border-hairline)",
                      color: "var(--text-primary)",
                    }}
                  />
                )}

                <button
                  type="button"
                  disabled={runningSql || (rawSqlMode ? !sqlRaw.trim() : !sqlQuestion.trim())}
                  onClick={() => handleRunSql()}
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-medium disabled:opacity-40"
                  style={{
                    background: "var(--bg-app)",
                    borderColor: "var(--border-hairline)",
                    color: "var(--text-primary)",
                  }}
                >
                  {runningSql ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                  {runningSql ? "Menjalankan query DuckDB..." : "Hitung dengan SQL"}
                </button>

                {sqlError && (
                  <p className="text-xs" style={{ color: "var(--status-danger)" }}>
                    {sqlError}
                  </p>
                )}

                {sqlResult && (
                  <div
                    className="rounded-xl border p-3.5 space-y-3"
                    style={{ background: "var(--bg-app)", borderColor: "var(--border-hairline)" }}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-xs font-medium leading-snug" style={{ color: "var(--text-primary)" }}>
                        {sqlResult.insight_summary}
                      </p>
                      <button
                        type="button"
                        disabled={pinningSql}
                        onClick={handlePinSql}
                        className="shrink-0 inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-medium text-white"
                        style={{ background: "var(--accent)" }}
                      >
                        {pinningSql ? <Loader2 className="h-3 w-3 animate-spin" /> : <Pin className="h-3 w-3" />}
                        Jadikan slide
                      </button>
                    </div>

                    {sqlResult.chart_series.length > 0 && (
                      <div className="h-40 w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={sqlResult.chart_series}>
                            <CartesianGrid strokeDasharray="3 3" stroke="var(--border-hairline)" vertical={false} />
                            <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                            <YAxis tick={{ fontSize: 10 }} width={46} />
                            <Tooltip />
                            <Bar dataKey="value" fill={deck.brief.brand_color || "#10B981"} radius={[4, 4, 0, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ================================================================= */}
      {/* STEP 4: LIVE SSE PROGRESS & 16:9 CONSULTING SLIDE STUDIO          */}
      {/* ================================================================= */}
      {tab === "studio" && (
        <div className="space-y-4">
          {generatingDeck && (
            <LiveProgressBanner
              title="Membangun seluruh slide presentasi Anda"
              modelLabel={executionMode === "live_byok" ? liveModelLabel : "DuckDB + Python"}
              elapsed={buildElapsed}
              milestones={[
                { afterSec: 0, text: "Tahap 1/3 — Mengunci angka & grafik melalui DuckDB SQL..." },
                { afterSec: 8, text: "Tahap 2/3 — Slide Architect menyusun layout, grafik & catatan presenter..." },
                { afterSec: 35, text: "Tahap 3/3 — Fact-Check Critic mengaudit akurasi angka & kerapihan teks..." },
              ]}
              logs={streamLogs}
            />
          )}

          {deck.llm_warning && (
            <div
              className="rounded-xl border px-4 py-2.5 text-xs"
              style={{
                background: "var(--status-warn-bg)",
                borderColor: "var(--border-hairline)",
                color: "var(--status-warn)",
              }}
            >
              {deck.llm_warning}
            </div>
          )}

          {!generatingDeck && (
            <LiveDeckStudio
              deck={deck}
              executionMode={executionMode}
              onSaveSlides={onSaveSlides}
              onRefineSlide={onRefineSlide}
              onUpdateBrief={onUpdateBrief}
              onUploadTemplate={onUploadTemplate}
            />
          )}
        </div>
      )}
    </div>
  );
}
