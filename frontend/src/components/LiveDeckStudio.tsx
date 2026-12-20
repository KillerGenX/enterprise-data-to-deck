"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  AreaChart,
  Area,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import {
  Sparkles,
  ChevronLeft,
  ChevronRight,
  Edit3,
  Save,
  Upload,
  CheckCircle2,
  Loader2,
  Palette,
  Sliders,
  Brain,
  FileUp,
} from "lucide-react";
import type {
  ChartType,
  DeckProjectRecord,
  DeckSlide,
  ExecutionMode,
  LockedDeckBrief,
  SlideLayoutType,
  ThemeId,
} from "@/lib/types";

interface LiveDeckStudioProps {
  deck: DeckProjectRecord;
  executionMode: ExecutionMode;
  onSaveSlides: (slides: DeckSlide[], opts?: { record_learning?: boolean; learning_note?: string }) => Promise<void>;
  onRefineSlide: (slideNumber: number, instruction: string, learnPreference: boolean) => Promise<void>;
  onUpdateBrief: (updates: Partial<LockedDeckBrief>) => Promise<void>;
  onUploadTemplate: (file: File) => Promise<void>;
}

const THEME_STYLES: Record<
  ThemeId,
  { coverBg: string; bg: string; cardBg: string; border: string; ink: string; muted: string; secondary: string }
> = {
  "navy-emerald": {
    coverBg: "#0B192C",
    bg: "#FFFFFF",
    cardBg: "#F8FAFC",
    border: "#E2E8F0",
    ink: "#0F172A",
    muted: "#64748B",
    secondary: "#2563EB",
  },
  "clean-slate": {
    coverBg: "#0F172A",
    bg: "#FFFFFF",
    cardBg: "#F8FAFC",
    border: "#E2E8F0",
    ink: "#0F172A",
    muted: "#64748B",
    secondary: "#10B981",
  },
  "editorial-ivory": {
    coverBg: "#1C1917",
    bg: "#FAF8F5",
    cardBg: "#FFFFFF",
    border: "#E7E5E4",
    ink: "#1C1917",
    muted: "#78716C",
    secondary: "#0F766E",
  },
  "corporate-dark": {
    coverBg: "#090D16",
    bg: "#0F172A",
    cardBg: "#1E293B",
    border: "#334155",
    ink: "#F8FAFC",
    muted: "#94A3B8",
    secondary: "#38BDF8",
  },
  custom: {
    coverBg: "#0B192C",
    bg: "#FFFFFF",
    cardBg: "#F8FAFC",
    border: "#E2E8F0",
    ink: "#0F172A",
    muted: "#64748B",
    secondary: "#2563EB",
  },
};

const DONUT_COLORS = ["#10B981", "#2563EB", "#0F766E", "#F59E0B", "#6366F1", "#EC4899"];

const LAYOUT_LABELS: Record<SlideLayoutType, string> = {
  cover: "Cover",
  kpi_grid: "KPI Grid",
  chart_insight: "Chart + Insight",
  comparison_split: "Comparison Split",
  data_table: "Data Table",
  timeline_roadmap: "90-Day Roadmap",
  process_architecture: "Architecture Flow",
  executive_takeaways: "Executive Decisions",
};

export default function LiveDeckStudio({
  deck,
  onSaveSlides,
  onRefineSlide,
  onUpdateBrief,
  onUploadTemplate,
}: LiveDeckStudioProps) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [editing, setEditing] = useState(false);
  const [draftSlide, setDraftSlide] = useState<DeckSlide | null>(null);
  const [savingEdit, setSavingEdit] = useState(false);
  const [learnEdit, setLearnEdit] = useState(false);
  const [learnNote, setLearnNote] = useState("");

  const [refineText, setRefineText] = useState("");
  const [learnRefine, setLearnRefine] = useState(true);
  const [refining, setRefining] = useState(false);
  const [refineElapsed, setRefineElapsed] = useState(0);
  const [inspectorTab, setInspectorTab] = useState<"refine" | "brand" | "audit">("refine");

  useEffect(() => {
    if (!refining) {
      setRefineElapsed(0);
      return;
    }
    const t0 = Date.now();
    const id = setInterval(() => setRefineElapsed((Date.now() - t0) / 1000), 200);
    return () => clearInterval(id);
  }, [refining]);

  const logoInputRef = useRef<HTMLInputElement>(null);
  const tplInputRef = useRef<HTMLInputElement>(null);

  const slides = deck.slides || [];
  const safeIdx = Math.min(selectedIdx, Math.max(0, slides.length - 1));
  const activeSlide = editing && draftSlide ? draftSlide : slides[safeIdx];

  useEffect(() => {
    setEditing(false);
    setDraftSlide(null);
  }, [safeIdx, deck.deck_id]);

  if (!slides.length || !activeSlide) {
    return (
      <div
        className="rounded-xl border p-12 text-center"
        style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}
      >
        <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
          Slide belum digenerate
        </p>
        <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
          Klik <strong>Generate Full Deck</strong> di tab Outline untuk membangun seluruh slide dengan DuckDB SQL &amp; Multi-Agent AI.
        </p>
      </div>
    );
  }

  const theme = THEME_STYLES[deck.brief.theme_id] || THEME_STYLES["navy-emerald"];
  const accent = deck.brief.brand_color || "#10B981";
  const hasSecondary = activeSlide.chart_series.some((p) => p.secondary_value != null);

  const startEditing = () => {
    setDraftSlide(JSON.parse(JSON.stringify(slides[safeIdx])));
    setEditing(true);
  };

  const commitSlideEdit = async () => {
    if (!draftSlide) return;
    setSavingEdit(true);
    try {
      const updated = slides.map((s, idx) => (idx === safeIdx ? draftSlide : s));
      await onSaveSlides(updated, {
        record_learning: learnEdit && Boolean(learnNote.trim()),
        learning_note: learnNote.trim(),
      });
      setEditing(false);
      setLearnEdit(false);
      setLearnNote("");
    } finally {
      setSavingEdit(false);
    }
  };

  const quickUpdateActive = async (patch: Partial<DeckSlide>) => {
    const updated = slides.map((s, idx) => (idx === safeIdx ? { ...s, ...patch } : s));
    await onSaveSlides(updated);
  };

  const handleRefine = async () => {
    if (!refineText.trim()) return;
    setRefining(true);
    try {
      await onRefineSlide(activeSlide.slide_number, refineText.trim(), learnRefine);
      setRefineText("");
    } finally {
      setRefining(false);
    }
  };

  const handleLogoPick = (file?: File) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      if (typeof reader.result === "string") {
        await onUpdateBrief({ brand_logo_data_url: reader.result });
      }
    };
    reader.readAsDataURL(file);
  };

  const renderChart = (s: DeckSlide) => {
    if (!s.chart_series.length || s.chart_type === "none") return null;

    if (s.chart_type === "donut") {
      return (
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={s.chart_series}
              dataKey="value"
              nameKey="label"
              innerRadius="52%"
              outerRadius="82%"
              paddingAngle={2}
            >
              {s.chart_series.map((_, i) => (
                <Cell key={i} fill={i === 0 ? accent : DONUT_COLORS[i % DONUT_COLORS.length]} />
              ))}
            </Pie>
            <Tooltip />
          </PieChart>
        </ResponsiveContainer>
      );
    }

    if (s.chart_type === "line") {
      return (
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={s.chart_series} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={theme.border} />
            <XAxis dataKey="label" tick={{ fontSize: 10, fill: theme.muted }} />
            <YAxis tick={{ fontSize: 10, fill: theme.muted }} width={42} />
            <Tooltip />
            <Line type="monotone" dataKey="value" name={s.chart_unit || "Actual"} stroke={accent} strokeWidth={2.5} dot={{ r: 4 }} />
            {hasSecondary && (
              <Line
                type="monotone"
                dataKey="secondary_value"
                name="Target"
                stroke={theme.secondary}
                strokeWidth={2}
                strokeDasharray="4 4"
                dot={{ r: 3 }}
              />
            )}
          </LineChart>
        </ResponsiveContainer>
      );
    }

    if (s.chart_type === "area") {
      return (
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={s.chart_series} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={theme.border} />
            <XAxis dataKey="label" tick={{ fontSize: 10, fill: theme.muted }} />
            <YAxis tick={{ fontSize: 10, fill: theme.muted }} width={42} />
            <Tooltip />
            <Area type="monotone" dataKey="value" stroke={accent} fill={accent} fillOpacity={0.18} strokeWidth={2.2} />
          </AreaChart>
        </ResponsiveContainer>
      );
    }

    if (s.chart_type === "horizontal_bar") {
      return (
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={s.chart_series} layout="vertical" margin={{ top: 6, right: 20, left: 8, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={theme.border} horizontal={false} />
            <XAxis type="number" tick={{ fontSize: 10, fill: theme.muted }} />
            <YAxis dataKey="label" type="category" width={108} tick={{ fontSize: 10, fill: theme.ink }} />
            <Tooltip />
            <Bar dataKey="value" fill={accent} radius={[0, 4, 4, 0]} barSize={18} />
          </BarChart>
        </ResponsiveContainer>
      );
    }

    return (
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={s.chart_series} margin={{ top: 10, right: 14, left: 0, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={theme.border} vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 10, fill: theme.muted }} />
          <YAxis tick={{ fontSize: 10, fill: theme.muted }} width={42} />
          <Tooltip />
          <Bar dataKey="value" name={s.chart_unit || "Actual"} fill={accent} radius={[4, 4, 0, 0]} />
          {hasSecondary && <Bar dataKey="secondary_value" name="Target" fill={theme.secondary} radius={[4, 4, 0, 0]} />}
        </BarChart>
      </ResponsiveContainer>
    );
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[175px_minmax(0,1fr)_285px] gap-4 items-start">
      {/* Left Slide Filmstrip */}
      <div
        className="rounded-xl border p-2.5 space-y-1.5 max-h-[640px] overflow-y-auto"
        style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}
      >
        <div className="px-1.5 py-1 flex items-center justify-between text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
          <span>SLIDES</span>
          <span>{slides.length}</span>
        </div>
        {slides.map((sl, idx) => {
          const isActive = idx === safeIdx;
          return (
            <button
              key={sl.slide_number}
              type="button"
              onClick={() => setSelectedIdx(idx)}
              className="w-full text-left rounded-lg border p-2.5 transition-all"
              style={{
                background: isActive ? "var(--accent-soft)" : "var(--bg-canvas)",
                borderColor: isActive ? accent : "var(--border)",
              }}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[10px] font-bold tabular-nums" style={{ color: isActive ? accent : "var(--text-muted)" }}>
                  {String(sl.slide_number).padStart(2, "0")}
                </span>
                <span className="text-[10px] truncate" style={{ color: "var(--text-muted)" }}>
                  {LAYOUT_LABELS[sl.layout] || sl.layout}
                </span>
              </div>
              <div
                className="mt-1 text-[11px] font-medium leading-snug line-clamp-2"
                style={{ color: "var(--text-primary)" }}
              >
                {sl.action_title}
              </div>
            </button>
          );
        })}
      </div>

      {/* Center 16:9 Consulting Slide Canvas */}
      <div className="space-y-3 min-w-0">
        {/* Canvas Toolbar */}
        <div
          className="rounded-xl border px-3.5 py-2 flex flex-wrap items-center justify-between gap-2"
          style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}
        >
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={safeIdx === 0}
              onClick={() => setSelectedIdx((i) => Math.max(0, i - 1))}
              className="rounded-md border p-1.5 disabled:opacity-35"
              style={{ borderColor: "var(--border)", color: "var(--text-primary)" }}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <span className="text-xs font-semibold tabular-nums px-1.5" style={{ color: "var(--text-primary)" }}>
              Slide {activeSlide.slide_number} / {slides.length}
            </span>
            <button
              type="button"
              disabled={safeIdx >= slides.length - 1}
              onClick={() => setSelectedIdx((i) => Math.min(slides.length - 1, i + 1))}
              className="rounded-md border p-1.5 disabled:opacity-35"
              style={{ borderColor: "var(--border)", color: "var(--text-primary)" }}
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
            <span className="text-[11px] ml-2 px-2 py-0.5 rounded-md" style={{ background: "var(--bg-subtle)", color: "var(--text-muted)" }}>
              {LAYOUT_LABELS[activeSlide.layout]}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {!editing ? (
              <button
                type="button"
                onClick={startEditing}
                className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium"
                style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
              >
                <Edit3 className="h-3.5 w-3.5" />
                Inline Edit
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => setEditing(false)}
                  className="rounded-lg border px-2.5 py-1.5 text-xs"
                  style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={savingEdit}
                  onClick={commitSlideEdit}
                  className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-white"
                  style={{ background: accent }}
                >
                  {savingEdit ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                  Save Slide
                </button>
              </>
            )}
          </div>
        </div>

        {/* True 16:9 Live Preview Stage */}
        <div
          className="w-full aspect-[16/9] rounded-xl border overflow-hidden shadow-sm flex flex-col relative select-none"
          style={{
            background: activeSlide.layout === "cover" ? theme.coverBg : theme.bg,
            borderColor: "var(--border)",
            color: activeSlide.layout === "cover" ? "#FFFFFF" : theme.ink,
          }}
        >
          {activeSlide.layout === "cover" ? (
            <div className="flex-1 flex flex-col justify-center px-10 py-8 relative">
              <div className="absolute left-0 top-0 bottom-0 w-3" style={{ background: accent }} />
              {deck.brief.brand_logo_data_url && (
                <img src={deck.brief.brand_logo_data_url} alt="Brand Logo" className="h-9 w-auto object-contain self-start mb-5" />
              )}
              <div className="text-[11px] font-bold uppercase tracking-widest" style={{ color: accent }}>
                {activeSlide.kicker || "EXECUTIVE PRESENTATION"}
              </div>
              <h2 className="mt-2.5 text-2xl md:text-3xl font-bold leading-tight max-w-2xl">
                {activeSlide.action_title}
              </h2>
              {activeSlide.subtitle && (
                <p className="mt-3 text-sm text-slate-300 max-w-xl leading-relaxed">{activeSlide.subtitle}</p>
              )}
              <div className="mt-6 h-1 w-20 rounded-full" style={{ background: accent }} />
              <div className="mt-4 text-xs text-slate-400">
                {activeSlide.bullets.slice(0, 2).join("  ·  ") || deck.brief.audience}
              </div>
            </div>
          ) : (
            <div className="flex-1 flex flex-col px-7 pt-5 pb-3.5 min-h-0">
              <div className="absolute top-0 left-0 right-0 h-1" style={{ background: accent }} />

              {/* Header */}
              <div className="flex items-start justify-between gap-4 pb-2.5 border-b" style={{ borderColor: theme.border }}>
                <div className="min-w-0">
                  <div className="text-[10px] font-bold uppercase tracking-wider" style={{ color: accent }}>
                    {activeSlide.kicker}
                  </div>
                  <h2 className="text-base md:text-lg font-bold leading-snug mt-0.5 line-clamp-2">
                    {activeSlide.action_title}
                  </h2>
                </div>
                {deck.brief.brand_logo_data_url && (
                  <img src={deck.brief.brand_logo_data_url} alt="Logo" className="h-7 w-auto object-contain shrink-0" />
                )}
              </div>

              {/* Dynamic Layout Body */}
              <div className="flex-1 py-3.5 flex flex-col justify-center min-h-0 overflow-hidden">
                {activeSlide.layout === "kpi_grid" && (
                  <div className="space-y-3.5">
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
                      {(activeSlide.kpi_cards || []).slice(0, 4).map((kc, i) => (
                        <div
                          key={i}
                          className="rounded-lg border p-3 relative overflow-hidden"
                          style={{ background: theme.cardBg, borderColor: theme.border }}
                        >
                          <div className="absolute top-0 left-0 right-0 h-1" style={{ background: accent }} />
                          <div className="text-[9px] font-bold uppercase tracking-wide truncate" style={{ color: theme.muted }}>
                            {kc.label}
                          </div>
                          <div className="mt-1.5 text-lg md:text-xl font-bold tabular-nums">{kc.value}</div>
                          <div className="mt-1 text-[10px] font-medium truncate" style={{ color: accent }}>
                            {kc.delta}
                          </div>
                        </div>
                      ))}
                    </div>
                    <ul className="space-y-1.5 text-xs">
                      {activeSlide.bullets.slice(0, 3).map((b, i) => (
                        <li key={i} className="flex items-start gap-2 leading-relaxed">
                          <span className="font-bold" style={{ color: accent }}>▪</span>
                          <span>{b}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {activeSlide.layout === "chart_insight" && (
                  <div className="grid grid-cols-1 md:grid-cols-[1.55fr_1fr] gap-4 h-full min-h-0 items-stretch">
                    <div
                      className="rounded-lg border p-3 flex flex-col min-h-[190px]"
                      style={{ background: theme.cardBg, borderColor: theme.border }}
                    >
                      {activeSlide.chart_title && (
                        <div className="text-[11px] font-semibold mb-1.5 truncate">{activeSlide.chart_title}</div>
                      )}
                      <div className="flex-1 min-h-0">
                        {activeSlide.chart_series.length > 0 && activeSlide.chart_type !== "none" ? (
                          renderChart(activeSlide)
                        ) : (
                          <div className="h-full flex items-center justify-center text-xs" style={{ color: theme.muted }}>
                            No chart series attached — switch layout or add SQL data
                          </div>
                        )}
                      </div>
                    </div>
                    <div className="flex flex-col justify-center gap-2.5 min-w-0">
                      {activeSlide.key_metric_value && (
                        <div
                          className="rounded-lg border p-3"
                          style={{ background: theme.cardBg, borderColor: accent }}
                        >
                          <div className="text-[9px] font-bold uppercase tracking-wider" style={{ color: theme.muted }}>
                            {activeSlide.key_metric_label || "KEY METRIC"}
                          </div>
                          <div className="text-xl md:text-2xl font-bold tabular-nums mt-0.5" style={{ color: accent }}>
                            {activeSlide.key_metric_value}
                          </div>
                        </div>
                      )}
                      <ul className="space-y-1.5 text-[11px] md:text-xs">
                        {activeSlide.bullets.slice(0, 4).map((b, i) => (
                          <li key={i} className="flex items-start gap-1.5 leading-snug">
                            <span className="font-bold" style={{ color: accent }}>▪</span>
                            <span>{b}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}

                {activeSlide.layout === "comparison_split" && (
                  <div className="grid grid-cols-2 gap-3.5 h-full">
                    <div
                      className="rounded-lg border p-4 flex flex-col"
                      style={{ background: theme.cardBg, borderColor: theme.border }}
                    >
                      <div className="text-xs font-bold mb-2.5">{activeSlide.left_column?.title || "Current State"}</div>
                      <ul className="space-y-2 text-xs">
                        {(activeSlide.left_column?.items || activeSlide.bullets.slice(0, 3)).map((it, i) => (
                          <li key={i} className="flex items-start gap-2 leading-snug">
                            <span style={{ color: theme.muted }}>▪</span>
                            <span>{it}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div
                      className="rounded-lg border p-4 flex flex-col"
                      style={{ background: theme.cardBg, borderColor: accent }}
                    >
                      <div className="text-xs font-bold mb-2.5" style={{ color: accent }}>
                        {activeSlide.right_column?.title || "Target Recommendation"}
                      </div>
                      <ul className="space-y-2 text-xs">
                        {(activeSlide.right_column?.items || activeSlide.bullets.slice(0, 3)).map((it, i) => (
                          <li key={i} className="flex items-start gap-2 leading-snug">
                            <span style={{ color: accent }}>▪</span>
                            <span>{it}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}

                {activeSlide.layout === "data_table" && (
                  <div className="space-y-2.5 overflow-hidden">
                    <table className="w-full text-left border-collapse text-[11px]">
                      <thead>
                        <tr style={{ background: theme.coverBg, color: "#FFFFFF" }}>
                          {(activeSlide.table_headers || []).slice(0, 6).map((h, i) => (
                            <th key={i} className="py-1.5 px-2.5 font-semibold">{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {(activeSlide.table_rows || []).slice(0, 6).map((row, ri) => (
                          <tr
                            key={ri}
                            style={{
                              background: ri % 2 === 1 ? theme.cardBg : "transparent",
                              borderBottom: `1px solid ${theme.border}`,
                            }}
                          >
                            {row.slice(0, 6).map((cell, ci) => (
                              <td key={ci} className="py-1.5 px-2.5 truncate max-w-[140px]">{cell}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <ul className="space-y-1 text-[11px]">
                      {activeSlide.bullets.slice(0, 2).map((b, i) => (
                        <li key={i} className="flex items-start gap-1.5">
                          <span style={{ color: accent }}>▪</span>
                          <span>{b}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {(activeSlide.layout === "timeline_roadmap" || activeSlide.layout === "process_architecture") && (
                  <div className="grid grid-cols-3 gap-3 h-full">
                    {(activeSlide.timeline_items || []).slice(0, 3).map((it, i) => (
                      <div
                        key={i}
                        className="rounded-lg border overflow-hidden flex flex-col"
                        style={{ background: theme.cardBg, borderColor: theme.border }}
                      >
                        <div className="px-3 py-2 text-[11px] font-bold text-white" style={{ background: accent }}>
                          {it.phase}
                        </div>
                        <div className="px-3 pt-2 text-[10px] font-semibold" style={{ color: theme.muted }}>
                          PIC: {it.owner}
                        </div>
                        <p className="px-3 py-2 text-xs leading-relaxed">{it.milestone}</p>
                      </div>
                    ))}
                  </div>
                )}

                {activeSlide.layout === "executive_takeaways" && (
                  <div className="grid grid-cols-1 md:grid-cols-[0.9fr_1.6fr] gap-4 h-full items-stretch">
                    <div
                      className="rounded-lg p-4 flex flex-col justify-center text-white"
                      style={{ background: theme.coverBg }}
                    >
                      <div className="text-[10px] font-bold uppercase tracking-wider" style={{ color: accent }}>
                        {activeSlide.key_metric_label || "KEY OUTCOME"}
                      </div>
                      <div className="text-2xl md:text-3xl font-bold mt-1.5">
                        {activeSlide.key_metric_value || "Approve"}
                      </div>
                      <p className="text-[11px] text-slate-300 mt-2.5 leading-relaxed">
                        {activeSlide.subtitle || deck.brief.goal}
                      </p>
                    </div>
                    <div className="flex flex-col justify-center space-y-2.5">
                      {activeSlide.bullets.slice(0, 4).map((b, i) => (
                        <div
                          key={i}
                          className="rounded-lg border px-3.5 py-2.5 flex items-start gap-2.5 text-xs"
                          style={{ background: theme.cardBg, borderColor: theme.border }}
                        >
                          <span
                            className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-bold text-white"
                            style={{ background: accent }}
                          >
                            {i + 1}
                          </span>
                          <span className="leading-snug">{b}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Footer */}
              <div
                className="pt-1.5 border-t flex items-center justify-between text-[10px]"
                style={{ borderColor: theme.border, color: theme.muted }}
              >
                <span className="truncate">
                  {deck.brief.brand_name || "DeckArchitect Studio"} · {activeSlide.source_note || "Verified Synthesis"}
                </span>
                <span className="font-semibold tabular-nums">
                  {activeSlide.slide_number} / {slides.length}
                </span>
              </div>
            </div>
          )}
        </div>

        {/* Inline Slide Editor Form OR Speaker Notes */}
        {editing && draftSlide ? (
          <div
            className="rounded-xl border p-4 space-y-3"
            style={{ background: "var(--bg-surface)", borderColor: accent }}
          >
            <div className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
              Inline Slide Editor — Slide #{draftSlide.slide_number}
            </div>
            <div>
              <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                Action Title
              </label>
              <input
                type="text"
                value={draftSlide.action_title}
                onChange={(e) => setDraftSlide({ ...draftSlide, action_title: e.target.value })}
                className="w-full rounded-lg border px-3 py-1.5 text-xs"
                style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
              />
            </div>
            <div>
              <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                Bullets (1 line per bullet)
              </label>
              <textarea
                rows={3}
                value={draftSlide.bullets.join("\n")}
                onChange={(e) =>
                  setDraftSlide({
                    ...draftSlide,
                    bullets: e.target.value.split("\n").map((s) => s.trim()).filter(Boolean),
                  })
                }
                className="w-full rounded-lg border px-3 py-1.5 text-xs"
                style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
              />
            </div>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <label className="inline-flex items-center gap-2 text-xs cursor-pointer" style={{ color: "var(--text-secondary)" }}>
                <input
                  type="checkbox"
                  checked={learnEdit}
                  onChange={(e) => setLearnEdit(e.target.checked)}
                />
                Record correction in AI Learning Memory
              </label>
              {learnEdit && (
                <input
                  type="text"
                  value={learnNote}
                  onChange={(e) => setLearnNote(e.target.value)}
                  placeholder="e.g. Always keep bullets <= 12 words for BoD"
                  className="flex-1 min-w-[200px] rounded-md border px-2.5 py-1 text-xs"
                  style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
                />
              )}
            </div>
          </div>
        ) : (
          <div
            className="rounded-xl border px-4 py-3"
            style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}
          >
            <div className="text-[10px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
              Speaker Notes
            </div>
            <p className="text-xs mt-1 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              {activeSlide.speaker_notes || "No speaker notes for this slide."}
            </p>
          </div>
        )}
      </div>

      {/* Right Inspector Panel */}
      <div
        className="rounded-xl border overflow-hidden"
        style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}
      >
        {/* Inspector Tabs */}
        <div className="grid grid-cols-3 border-b text-xs font-medium" style={{ borderColor: "var(--border)" }}>
          {[
            { id: "refine" as const, label: "AI Refine", icon: Sparkles },
            { id: "brand" as const, label: "Theme", icon: Palette },
            { id: "audit" as const, label: "Audit", icon: CheckCircle2 },
          ].map((t) => {
            const Icon = t.icon;
            const active = inspectorTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setInspectorTab(t.id)}
                className="py-2.5 px-2 inline-flex items-center justify-center gap-1.5 border-b-2 transition-colors"
                style={{
                  borderColor: active ? accent : "transparent",
                  color: active ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                <Icon className="h-3.5 w-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>

        <div className="p-4 space-y-4">
          {inspectorTab === "refine" && (
            <>
              <div>
                <div className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "var(--text-primary)" }}>
                  <Sparkles className="h-3.5 w-3.5" style={{ color: accent }} />
                  Per-Slide AI Refine (~5s)
                </div>
                <p className="text-[11px] mt-1" style={{ color: "var(--text-muted)" }}>
                  Rewrites only Slide #{activeSlide.slide_number} while keeping all DuckDB facts locked.
                </p>
                <textarea
                  rows={3}
                  value={refineText}
                  onChange={(e) => setRefineText(e.target.value)}
                  placeholder='e.g. "Ubah grafik jadi donut, persingkat bullet maksimal 12 kata, dan tekankan risiko Sumatera"'
                  className="mt-2.5 w-full rounded-lg border px-3 py-2 text-xs outline-none focus:border-emerald-500"
                  style={{
                    background: "var(--bg-canvas)",
                    borderColor: "var(--border)",
                    color: "var(--text-primary)",
                  }}
                />
                <label className="mt-2 flex items-start gap-2 text-[11px] cursor-pointer" style={{ color: "var(--text-secondary)" }}>
                  <input
                    type="checkbox"
                    className="mt-0.5"
                    checked={learnRefine}
                    onChange={(e) => setLearnRefine(e.target.checked)}
                  />
                  <span>Simpan koreksi ini ke AI Learning Memory agar deck berikutnya makin pintar</span>
                </label>
                <button
                  type="button"
                  disabled={!refineText.trim() || refining}
                  onClick={handleRefine}
                  className="mt-3 w-full inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold text-white disabled:opacity-45"
                  style={{ background: accent }}
                >
                  {refining ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Memperbaiki Slide #{activeSlide.slide_number}... ({refineElapsed.toFixed(1)} dtk)
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-3.5 w-3.5" />
                      Refine Slide #{activeSlide.slide_number}
                    </>
                  )}
                </button>
              </div>

              <div className="pt-3 border-t space-y-2.5" style={{ borderColor: "var(--border)" }}>
                <div className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "var(--text-primary)" }}>
                  <Sliders className="h-3.5 w-3.5" />
                  Instant Layout &amp; Chart
                </div>
                <div>
                  <label className="text-[11px] block mb-1" style={{ color: "var(--text-muted)" }}>
                    Slide Layout
                  </label>
                  <select
                    value={activeSlide.layout}
                    onChange={(e) => quickUpdateActive({ layout: e.target.value as SlideLayoutType })}
                    className="w-full rounded-lg border px-2.5 py-1.5 text-xs"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
                  >
                    {Object.entries(LAYOUT_LABELS).map(([k, lbl]) => (
                      <option key={k} value={k}>
                        {lbl}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-[11px] block mb-1" style={{ color: "var(--text-muted)" }}>
                    Chart Visualization
                  </label>
                  <select
                    value={activeSlide.chart_type}
                    onChange={(e) => quickUpdateActive({ chart_type: e.target.value as ChartType })}
                    className="w-full rounded-lg border px-2.5 py-1.5 text-xs"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
                  >
                    <option value="bar">Vertical Bar</option>
                    <option value="horizontal_bar">Horizontal Bar</option>
                    <option value="line">Line Trend</option>
                    <option value="area">Area Chart</option>
                    <option value="donut">Donut Share</option>
                    <option value="none">None</option>
                  </select>
                </div>
              </div>
            </>
          )}

          {inspectorTab === "brand" && (
            <div className="space-y-3.5">
              <div>
                <label className="text-[11px] font-medium block mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Consulting Theme
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {(["navy-emerald", "clean-slate", "editorial-ivory", "corporate-dark"] as ThemeId[]).map((tid) => (
                    <button
                      key={tid}
                      type="button"
                      onClick={() => onUpdateBrief({ theme_id: tid })}
                      className="rounded-lg border px-2.5 py-2 text-left text-[11px] font-medium transition-colors"
                      style={{
                        background: deck.brief.theme_id === tid ? "var(--accent-soft)" : "var(--bg-canvas)",
                        borderColor: deck.brief.theme_id === tid ? accent : "var(--border)",
                        color: "var(--text-primary)",
                      }}
                    >
                      {tid.replace("-", " ").replace(/\b\w/g, (c) => c.toUpperCase())}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                  Brand Accent Color
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    value={accent}
                    onChange={(e) => onUpdateBrief({ brand_color: e.target.value })}
                    className="h-8 w-10 rounded cursor-pointer border-0 bg-transparent"
                  />
                  <span className="text-xs font-mono" style={{ color: "var(--text-secondary)" }}>
                    {accent}
                  </span>
                </div>
              </div>

              <div>
                <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                  Company Logo (PNG/JPG)
                </label>
                <input
                  ref={logoInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                  onChange={(e) => handleLogoPick(e.target.files?.[0])}
                />
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => logoInputRef.current?.click()}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border py-1.5 text-xs font-medium"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
                  >
                    <Upload className="h-3.5 w-3.5" />
                    {deck.brief.brand_logo_data_url ? "Replace Logo" : "Upload Logo"}
                  </button>
                  {deck.brief.brand_logo_data_url && (
                    <button
                      type="button"
                      onClick={() => onUpdateBrief({ brand_logo_data_url: "" })}
                      className="rounded-lg border px-2.5 py-1.5 text-xs"
                      style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
                    >
                      Clear
                    </button>
                  )}
                </div>
              </div>

              <div className="pt-3 border-t" style={{ borderColor: "var(--border)" }}>
                <label className="text-[11px] font-medium block mb-1" style={{ color: "var(--text-muted)" }}>
                  Corporate Master Template (.pptx)
                </label>
                <p className="text-[11px] mb-2" style={{ color: "var(--text-muted)" }}>
                  Optional: upload your company&apos;s blank `.pptx` template to inherit slide master styling on export.
                </p>
                <input
                  ref={tplInputRef}
                  type="file"
                  accept=".pptx"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) onUploadTemplate(f);
                    e.target.value = "";
                  }}
                />
                <button
                  type="button"
                  onClick={() => tplInputRef.current?.click()}
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-medium"
                  style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
                >
                  <FileUp className="h-3.5 w-3.5" />
                  {deck.custom_template_filename ? "Template Active ✓ (Replace)" : "Upload Corporate .pptx"}
                </button>
              </div>
            </div>
          )}

          {inspectorTab === "audit" && (
            <div className="space-y-3.5">
              <div
                className="rounded-lg border p-3.5 flex items-center justify-between"
                style={{ background: "var(--bg-canvas)", borderColor: "var(--border)" }}
              >
                <div>
                  <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Fact-Check &amp; Critic Score
                  </div>
                  <div className="text-xl font-bold tabular-nums mt-0.5" style={{ color: accent }}>
                    {deck.quality_score ?? "—"} / 100
                  </div>
                </div>
                <CheckCircle2 className="h-6 w-6" style={{ color: accent }} />
              </div>

              {deck.critique_notes.length > 0 && (
                <div>
                  <div className="text-[11px] font-semibold mb-1.5" style={{ color: "var(--text-primary)" }}>
                    Audit Notes
                  </div>
                  <ul className="space-y-1.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                    {deck.critique_notes.map((n, i) => (
                      <li key={i} className="leading-snug">• {n}</li>
                    ))}
                  </ul>
                </div>
              )}

              {deck.memory_sources_used.length > 0 && (
                <div className="pt-2.5 border-t" style={{ borderColor: "var(--border)" }}>
                  <div className="text-[11px] font-semibold flex items-center gap-1.5 mb-1.5" style={{ color: "var(--text-primary)" }}>
                    <Brain className="h-3.5 w-3.5" style={{ color: accent }} />
                    AI Memory &amp; Grounding Used
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {deck.memory_sources_used.map((m, i) => (
                      <span
                        key={i}
                        className="rounded-md px-2 py-0.5 text-[10px] font-medium"
                        style={{ background: "var(--bg-subtle)", color: "var(--text-secondary)" }}
                      >
                        {m}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
