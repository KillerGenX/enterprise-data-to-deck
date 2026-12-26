"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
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
  Globe,
  Table2,
  AlertTriangle,
  TrendingUp,
  BarChart3,
  Link2,
  Save,
  Eye,
  MessageSquare,
  Layers,
  Presentation,
  ShieldCheck,
  Image as ImageIcon,
  Mail,
  Building2,
} from "lucide-react";
import {
  ConfirmButton,
  FocusStage,
  LivePipelineRail,
  SegmentedControl,
  SlideOverDrawer,
  StyledSelect,
} from "@/components/ui/MotionPrimitives";
import LiveDeckStudio from "./LiveDeckStudio";
import { getSupabaseClient } from "@/lib/supabase";
import type {
  ChartType,
  CurrencyCode,
  DeckProjectRecord,
  DeckSlide,
  DensityMode,
  DuckDbTableSummary,
  ExecutionMode,
  LockedDeckBrief,
  OutlineSlideItem,
  OutputLanguage,
  SlideLayoutType,
  SqlExploreResponse,
  StoryStrategy,
  ThemeId,
} from "@/lib/types";
import type { DeckStreamEvent } from "@/lib/api";

interface DeckWorkspaceViewProps {
  deck: DeckProjectRecord;
  executionMode: ExecutionMode;
  liveModelLabel: string;
  token?: string | null;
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

const ALL_LAYOUT_OPTIONS: Array<{ value: SlideLayoutType; label: string }> = [
  { value: "cover", label: "Cover" },
  { value: "agenda_navigator", label: "Agenda Navigator" },
  { value: "section_divider", label: "Section Divider" },
  { value: "hero_visual_split", label: "Hero Visual Split" },
  { value: "kpi_grid", label: "KPI Grid" },
  { value: "chart_insight", label: "Chart + Insight" },
  { value: "comparison_split", label: "Comparison Split" },
  { value: "data_table", label: "Data Table" },
  { value: "timeline_roadmap", label: "Timeline Roadmap" },
  { value: "process_architecture", label: "Process Flow" },
  { value: "process_chevron", label: "Process Chevron" },
  { value: "architecture_diagram", label: "Architecture Diagram" },
  { value: "matrix_2x2", label: "Matrix 2x2" },
  { value: "case_study_spotlight", label: "Case Study Spotlight" },
  { value: "pricing_tiers", label: "Pricing Tiers (3-Tier)" },
  { value: "commercial_pricing", label: "Commercial Pricing" },
  { value: "executive_takeaways", label: "Executive Takeaways" },
];

const ALL_CHART_OPTIONS: Array<{ value: ChartType; label: string }> = [
  { value: "bar", label: "Bar" },
  { value: "horizontal_bar", label: "Horizontal Bar" },
  { value: "stacked_bar", label: "Stacked Bar" },
  { value: "combo", label: "Combo" },
  { value: "waterfall", label: "Waterfall" },
  { value: "line", label: "Line" },
  { value: "area", label: "Area" },
  { value: "donut", label: "Donut" },
  { value: "none", label: "No Chart" },
];

const THEME_SWATCHES: Array<{
  id: ThemeId;
  label: string;
  primary: string;
  accent: string;
}> = [
  { id: "navy-emerald", label: "Navy Emerald", primary: "#0B192C", accent: "#059669" },
  { id: "clean-slate", label: "Clean Slate", primary: "#18181B", accent: "#475569" },
  { id: "editorial-ivory", label: "Editorial Ivory", primary: "#1C1917", accent: "#0F766E" },
  { id: "corporate-dark", label: "Corporate Dark", primary: "#0F172A", accent: "#38BDF8" },
  { id: "obsidian-gold", label: "Obsidian Gold", primary: "#111110", accent: "#C6A15B" },
  { id: "midnight-cobalt", label: "Midnight Cobalt", primary: "#0F1D3A", accent: "#2F6FED" },
  { id: "forest-editorial", label: "Forest Editorial", primary: "#162922", accent: "#2F855A" },
  { id: "terracotta-warm", label: "Terracotta Warm", primary: "#2B1E1A", accent: "#C2613A" },
  { id: "nordic-mono", label: "Nordic Mono", primary: "#1F2428", accent: "#64748B" },
  { id: "custom", label: "Custom", primary: "#18181B", accent: "#059669" },
];

const DONUT_COLORS = ["#059669", "#18181B", "#0F766E", "#D97706", "#52525B", "#71717A"];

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

/* -------------------------------------------------------------------------- */
/* Lightweight Safe Inline Markdown Renderer (zero raw **asterisks**)         */
/* -------------------------------------------------------------------------- */
function renderInlineTokens(text: string): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  const regex = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(
        <strong key={key++} className="font-semibold text-[var(--text-primary)]">
          {token.slice(2, -2)}
        </strong>,
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(
        <code
          key={key++}
          className="font-mono text-[11.5px] rounded px-1.5 py-0.5 bg-[var(--bg-subtle)] text-[var(--text-primary)]"
        >
          {token.slice(1, -1)}
        </code>,
      );
    }
    lastIndex = match.index + token.length;
  }
  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

function renderChatMarkdown(content: string): React.ReactNode {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let key = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const trimmed = raw.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Headings
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      blocks.push(
        <div
          key={key++}
          className="font-semibold text-[13px] tracking-tight text-[var(--text-primary)] pt-1"
        >
          {renderInlineTokens(headingMatch[2])}
        </div>,
      );
      i++;
      continue;
    }

    // Unordered bullet lists
    if (/^([-*•])\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^([-*•])\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^([-*•])\s+/, ""));
        i++;
      }
      blocks.push(
        <ul key={key++} className="space-y-1 pl-4 list-disc marker:text-[var(--text-muted)]">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInlineTokens(item)}
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    // Ordered numbered lists
    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+[.)]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+[.)]\s+/, ""));
        i++;
      }
      blocks.push(
        <ol key={key++} className="space-y-1 pl-4 list-decimal marker:text-[var(--text-muted)] marker:tabular-nums">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInlineTokens(item)}
            </li>
          ))}
        </ol>,
      );
      continue;
    }

    // Paragraph (collapse adjacent non-list, non-heading lines)
    const paraLines: string[] = [trimmed];
    i++;
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,4})\s+/.test(lines[i].trim()) &&
      !/^([-*•])\s+/.test(lines[i].trim()) &&
      !/^\d+[.)]\s+/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i].trim());
      i++;
    }
    blocks.push(
      <p key={key++} className="leading-relaxed">
        {renderInlineTokens(paraLines.join(" "))}
      </p>,
    );
  }

  return <div className="space-y-2">{blocks}</div>;
}

/* -------------------------------------------------------------------------- */
/* Compact Numeric & Currency Formatters                                      */
/* -------------------------------------------------------------------------- */
function formatAxisTick(value: unknown, currency: CurrencyCode): string {
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value ?? "");
  const abs = Math.abs(num);
  if (currency === "IDR") {
    if (abs >= 1_000_000_000_000) return `${(num / 1_000_000_000_000).toFixed(1)}T`;
    if (abs >= 1_000_000_000) return `${(num / 1_000_000_000).toFixed(1)}B`;
    if (abs >= 1_000_000) return `${(num / 1_000_000).toFixed(1)}M`;
    if (abs >= 1_000) return `${(num / 1_000).toFixed(0)}K`;
    return num.toFixed(abs < 10 && abs % 1 !== 0 ? 1 : 0);
  }
  if (abs >= 1_000_000_000) return `${(num / 1_000_000_000).toFixed(1)}B`;
  if (abs >= 1_000_000) return `${(num / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${(num / 1_000).toFixed(1)}K`;
  return num.toFixed(abs < 10 && abs % 1 !== 0 ? 1 : 0);
}

function formatCellValue(val: unknown): string {
  if (val === null || val === undefined || val === "") return "—";
  if (typeof val === "number") {
    if (!Number.isFinite(val)) return String(val);
    return Number.isInteger(val)
      ? val.toLocaleString("en-US")
      : val.toLocaleString("en-US", { maximumFractionDigits: 2 });
  }
  return String(val);
}

function dtypeTone(dtype: string): string {
  const upper = dtype.toUpperCase();
  if (upper.includes("DATE") || upper.includes("TIME")) return "var(--status-info)";
  if (
    upper.includes("INT") ||
    upper.includes("DOUBLE") ||
    upper.includes("FLOAT") ||
    upper.includes("DECIMAL") ||
    upper.includes("NUM")
  ) {
    return "var(--accent-strong)";
  }
  return "var(--text-muted)";
}

function sourceTypeIcon(type: string) {
  if (["excel", "csv", "json"].includes(type)) {
    return <FileSpreadsheet className="h-4 w-4 shrink-0 text-[var(--accent)]" />;
  }
  if (type === "url") return <Globe className="h-4 w-4 shrink-0 text-[var(--text-secondary)]" />;
  if (type === "image") return <ImageIcon className="h-4 w-4 shrink-0 text-[var(--text-secondary)]" />;
  if (type === "eml") return <Mail className="h-4 w-4 shrink-0 text-[var(--text-secondary)]" />;
  if (type === "pptx") return <Presentation className="h-4 w-4 shrink-0 text-[var(--text-secondary)]" />;
  return <FileText className="h-4 w-4 shrink-0 text-[var(--text-secondary)]" />;
}

/* -------------------------------------------------------------------------- */
/* Reusable DuckDB Table Preview + Auto-Analytics Block                       */
/* -------------------------------------------------------------------------- */
function TableInsightsPreview({
  table,
  compact = false,
}: {
  table: DuckDbTableSummary;
  compact?: boolean;
}) {
  const previewCols = useMemo(() => {
    if (table.preview_rows.length > 0) {
      return Object.keys(table.preview_rows[0]);
    }
    return table.columns.map((c) => c.name);
  }, [table]);

  const insights = table.analytics_insights;
  const hasInsights = Boolean(
    insights &&
      ((insights.pareto && insights.pareto.length > 0) ||
        (insights.trends && insights.trends.length > 0) ||
        (insights.anomalies && insights.anomalies.length > 0) ||
        (insights.join_candidates && insights.join_candidates.length > 0)),
  );
  const warnings = table.data_warnings || [];

  return (
    <div className={compact ? "space-y-4" : "surface-card overflow-hidden"}>
      {/* Table Header */}
      <div
        className={`flex flex-wrap items-center justify-between gap-2 ${
          compact ? "pb-2 border-b border-[var(--border-hairline)]" : "px-5 py-3.5 border-b border-[var(--border-hairline)] bg-[var(--bg-app)]/50"
        }`}
      >
        <div className="flex items-center gap-2 min-w-0">
          <Database className="h-4 w-4 text-[var(--accent)] shrink-0" />
          <span className="font-mono text-[13px] font-semibold text-[var(--text-primary)] truncate">
            {table.table_name}
          </span>
          <span className="text-[11.5px] text-[var(--text-muted)] tabular-nums shrink-0">
            {table.row_count.toLocaleString("en-US")} rows · {table.col_count} cols
          </span>
        </div>
        <span className="text-[11.5px] text-[var(--text-muted)] truncate max-w-[260px]">
          {table.source_filename}
        </span>
      </div>

      {/* Auto KPI Strip (hairline divided, no nested boxes) */}
      {table.auto_kpis.length > 0 && (
        <div
          className={`grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-[var(--border-hairline)] ${
            compact ? "bg-[var(--bg-subtle)]/60 rounded-lg overflow-hidden" : "border-b border-[var(--border-hairline)]"
          }`}
        >
          {table.auto_kpis.slice(0, 4).map((k, idx) => (
            <div key={idx} className={compact ? "px-3 py-2.5" : "px-5 py-3"}>
              <div className="text-[11px] text-[var(--text-muted)] truncate">{k.label}</div>
              <div className="mt-0.5 text-[15px] font-semibold tabular-nums text-[var(--text-primary)] truncate">
                {k.value}
              </div>
              {k.detail && (
                <div className="text-[10.5px] text-[var(--text-muted)] truncate">{k.detail}</div>
              )}
            </div>
          ))}
        </div>
      )}

      <div className={compact ? "space-y-4" : "p-5 space-y-4"}>
        {/* Data Warnings (e.g. stripped TOTAL rows) */}
        {warnings.length > 0 && (
          <div className="rounded-lg bg-[var(--status-warn-bg)] px-3.5 py-2.5 space-y-1">
            {warnings.map((w, i) => (
              <div key={i} className="flex items-start gap-2 text-[12px] text-[var(--status-warn)]">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                <span>{w}</span>
              </div>
            ))}
          </div>
        )}

        {/* Auto-Analytics Insights Strip */}
        {hasInsights && (
          <div className="rounded-lg bg-[var(--bg-subtle)]/70 p-3.5 space-y-2">
            <div className="flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text-primary)]">
              <TrendingUp className="h-3.5 w-3.5 text-[var(--accent)]" />
              Auto-analytics insights
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[12px] text-[var(--text-secondary)]">
              {(insights?.pareto || []).map((p, i) => (
                <div key={`pareto-${i}`} className="flex items-start gap-2">
                  <BarChart3 className="h-3.5 w-3.5 shrink-0 mt-0.5 text-[var(--accent-strong)]" />
                  <span>
                    <strong className="font-medium text-[var(--text-primary)]">Pareto:</strong>{" "}
                    {p.summary}
                  </span>
                </div>
              ))}
              {(insights?.trends || []).map((t, i) => (
                <div key={`trend-${i}`} className="flex items-start gap-2">
                  <TrendingUp className="h-3.5 w-3.5 shrink-0 mt-0.5 text-[var(--accent-strong)]" />
                  <span>
                    <strong className="font-medium text-[var(--text-primary)]">Trend:</strong>{" "}
                    {t.summary}
                  </span>
                </div>
              ))}
              {(insights?.anomalies || []).map((a, i) => (
                <div key={`anom-${i}`} className="flex items-start gap-2">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-[var(--status-warn)]" />
                  <span>
                    <strong className="font-medium text-[var(--text-primary)]">Anomaly:</strong>{" "}
                    {a.summary}
                  </span>
                </div>
              ))}
              {(insights?.join_candidates || []).map((jc, i) => (
                <div key={`join-${i}`} className="flex items-start gap-2">
                  <Link2 className="h-3.5 w-3.5 shrink-0 mt-0.5 text-[var(--status-info)]" />
                  <span>
                    <strong className="font-medium text-[var(--text-primary)]">Join key:</strong>{" "}
                    {jc}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Column Schema Pills with Dtype Badges */}
        <div className="space-y-1.5">
          <div className="text-[11.5px] font-medium text-[var(--text-muted)]">Column schema</div>
          <div className="flex flex-wrap gap-1.5">
            {table.columns.map((col) => (
              <span
                key={col.name}
                className="inline-flex items-center gap-1.5 rounded-md bg-[var(--bg-subtle)] px-2 py-1 text-[11.5px]"
              >
                <span className="font-mono font-medium text-[var(--text-primary)]">{col.name}</span>
                <span
                  className="font-mono text-[10px] font-medium uppercase"
                  style={{ color: dtypeTone(col.dtype) }}
                >
                  {col.dtype}
                </span>
              </span>
            ))}
          </div>
        </div>

        {/* Actual Scrollable Preview Rows Table */}
        {table.preview_rows.length > 0 && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-[11.5px] text-[var(--text-muted)]">
              <span className="inline-flex items-center gap-1.5 font-medium">
                <Table2 className="h-3.5 w-3.5" />
                Sample rows ({table.preview_rows.length} shown)
              </span>
            </div>
            <div className="overflow-x-auto rounded-lg border border-[var(--border-hairline)]">
              <table className="w-full text-left border-collapse text-[12px]">
                <thead>
                  <tr className="bg-[var(--bg-subtle)]/80 border-b border-[var(--border-hairline)]">
                    {previewCols.map((col) => (
                      <th
                        key={col}
                        className="px-3 py-2 font-mono text-[11px] font-semibold text-[var(--text-secondary)] whitespace-nowrap"
                      >
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-hairline)]">
                  {table.preview_rows.map((row, rIdx) => (
                    <tr
                      key={rIdx}
                      className="hover:bg-[var(--bg-subtle)]/40 transition-colors"
                    >
                      {previewCols.map((col) => {
                        const val = row[col];
                        const isNum = typeof val === "number";
                        return (
                          <td
                            key={col}
                            className={`px-3 py-2 whitespace-nowrap text-[var(--text-primary)] max-w-[220px] truncate ${
                              isNum ? "font-mono tabular-nums text-right" : ""
                            }`}
                          >
                            {formatCellValue(val)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Dynamic SQL Chart Renderer (bar / horizontal_bar / line / area / donut)    */
/* -------------------------------------------------------------------------- */
function DynamicSqlChart({
  chartType,
  data,
  brandColor,
  currency,
}: {
  chartType: ChartType;
  data: Array<{ label: string; value: number; secondary_value?: number | null }>;
  brandColor: string;
  currency: CurrencyCode;
}) {
  const accent = brandColor || "#059669";
  const tooltipStyle = {
    backgroundColor: "var(--bg-surface)",
    borderColor: "var(--border-strong)",
    borderRadius: "10px",
    fontSize: "12px",
    color: "var(--text-primary)",
    boxShadow: "0 8px 24px -8px rgba(0,0,0,0.18)",
  };

  const fmtTooltip = (val: unknown) => {
    const n = Number(val);
    return Number.isFinite(n) ? n.toLocaleString("en-US", { maximumFractionDigits: 2 }) : String(val ?? "");
  };

  if (chartType === "none" || data.length === 0) return null;

  if (chartType === "donut") {
    return (
      <div className="h-52 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="label"
              cx="50%"
              cy="50%"
              innerRadius={48}
              outerRadius={78}
              paddingAngle={2}
            >
              {data.map((_, idx) => (
                <Cell key={idx} fill={DONUT_COLORS[idx % DONUT_COLORS.length]} />
              ))}
            </Pie>
            <Tooltip contentStyle={tooltipStyle} formatter={(val: unknown) => fmtTooltip(val)} />
          </PieChart>
        </ResponsiveContainer>
      </div>
    );
  }

  if (chartType === "line") {
    return (
      <div className="h-48 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border-hairline)" vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 10.5, fill: "var(--text-muted)" }} />
            <YAxis
              width={52}
              tick={{ fontSize: 10.5, fill: "var(--text-muted)" }}
              tickFormatter={(v: unknown) => formatAxisTick(v, currency)}
            />
            <Tooltip contentStyle={tooltipStyle} formatter={(val: unknown) => fmtTooltip(val)} />
            <Line
              type="monotone"
              dataKey="value"
              stroke={accent}
              strokeWidth={2.25}
              dot={{ r: 3, fill: accent }}
              activeDot={{ r: 5 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    );
  }

  if (chartType === "area") {
    return (
      <div className="h-48 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border-hairline)" vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 10.5, fill: "var(--text-muted)" }} />
            <YAxis
              width={52}
              tick={{ fontSize: 10.5, fill: "var(--text-muted)" }}
              tickFormatter={(v: unknown) => formatAxisTick(v, currency)}
            />
            <Tooltip contentStyle={tooltipStyle} formatter={(val: unknown) => fmtTooltip(val)} />
            <Area
              type="monotone"
              dataKey="value"
              stroke={accent}
              fill={accent}
              fillOpacity={0.14}
              strokeWidth={2}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    );
  }

  if (chartType === "horizontal_bar") {
    return (
      <div className="h-52 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ left: 16, right: 12 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border-hairline)" horizontal={false} />
            <XAxis
              type="number"
              tick={{ fontSize: 10.5, fill: "var(--text-muted)" }}
              tickFormatter={(v: unknown) => formatAxisTick(v, currency)}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={104}
              tick={{ fontSize: 10.5, fill: "var(--text-secondary)" }}
            />
            <Tooltip contentStyle={tooltipStyle} formatter={(val: unknown) => fmtTooltip(val)} />
            <Bar dataKey="value" fill={accent} radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    );
  }

  // Default: bar (also covers stacked_bar / combo / waterfall cleanly)
  return (
    <div className="h-48 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border-hairline)" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 10.5, fill: "var(--text-muted)" }} />
          <YAxis
            width={52}
            tick={{ fontSize: 10.5, fill: "var(--text-muted)" }}
            tickFormatter={(v: unknown) => formatAxisTick(v, currency)}
          />
          <Tooltip contentStyle={tooltipStyle} formatter={(val: unknown) => fmtTooltip(val)} />
          <Bar dataKey="value" fill={accent} radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Main DeckWorkspaceView Component                                           */
/* -------------------------------------------------------------------------- */
export default function DeckWorkspaceView({
  deck,
  executionMode,
  liveModelLabel,
  token,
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
  const [sessionToken, setSessionToken] = useState<string | null>(null);

  useEffect(() => {
    if (token !== undefined) return;
    const supabase = getSupabaseClient();
    if (!supabase) return;
    let active = true;
    supabase.auth.getSession().then(({ data }) => {
      if (active) setSessionToken(data.session?.access_token ?? null);
    });
    const { data: sub } = supabase.auth.onAuthStateChange((_evt, session) => {
      if (active) setSessionToken(session?.access_token ?? null);
    });
    return () => {
      active = false;
      sub.subscription.unsubscribe();
    };
  }, [token]);

  const authToken = token !== undefined ? token : sessionToken;

  // Step 1: Add more sources (files + note + URL)
  const [extraNote, setExtraNote] = useState("");
  const [extraUrl, setExtraUrl] = useState("");
  const [extraFiles, setExtraFiles] = useState<File[]>([]);
  const [addingSource, setAddingSource] = useState(false);
  const addFileRef = useRef<HTMLInputElement>(null);

  // Step 2: Discussion + Auto-Briefing + Data Drawer
  const [runningInitialBriefing, setRunningInitialBriefing] = useState(false);
  const [briefingError, setBriefingError] = useState<string | null>(null);
  const [chatInput, setChatInput] = useState("");
  const [optimisticUserMsg, setOptimisticUserMsg] = useState<string | null>(null);
  const [sendingChat, setSendingChat] = useState(false);
  const [briefDraft, setBriefDraft] = useState<LockedDeckBrief>(deck.brief);
  const [savingBrief, setSavingBrief] = useState(false);
  const [briefSavedFlash, setBriefSavedFlash] = useState(false);
  const [buildingOutline, setBuildingOutline] = useState(false);
  const [dataDrawerOpen, setDataDrawerOpen] = useState(false);
  const autoBriefTriggeredRef = useRef<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);

  // Step 3: Outline & DuckDB SQL Explorer
  const [outlineDraft, setOutlineDraft] = useState<OutlineSlideItem[]>(deck.outline);
  const [savingOutline, setSavingOutline] = useState(false);
  const [outlineSavedFlash, setOutlineSavedFlash] = useState(false);
  const [sqlMode, setSqlMode] = useState<"nl" | "sql">("nl");
  const [sqlQuestion, setSqlQuestion] = useState("");
  const [sqlRaw, setSqlRaw] = useState("");
  const [runningSql, setRunningSql] = useState(false);
  const [sqlResult, setSqlResult] = useState<SqlExploreResponse | null>(null);
  const [sqlError, setSqlError] = useState<string | null>(null);
  const [pinningSql, setPinningSql] = useState(false);
  const [pinnedFlash, setPinnedFlash] = useState(false);

  // Step 4: Live SSE Build state
  const [generatingDeck, setGeneratingDeck] = useState(false);
  const [streamEvents, setStreamEvents] = useState<DeckStreamEvent[]>([]);
  const [activeStreamStep, setActiveStreamStep] = useState<string | null>(null);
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
    setStreamEvents([]);
    setActiveStreamStep(null);
    setBriefingError(null);
    setPinnedFlash(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deck.deck_id]);

  // Auto-run initial AI briefing after instant intake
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
          setBriefingError(err instanceof Error ? err.message : "Failed to run initial briefing.");
        })
        .finally(() => {
          setRunningInitialBriefing(false);
        });
    }
  }, [deck.deck_id, deck.discussion.length, deck.slides.length, onRunBriefing]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [deck.discussion.length, optimisticUserMsg]);

  const handleSaveBriefExplicit = async () => {
    setSavingBrief(true);
    try {
      await onUpdateBrief(briefDraft);
      setBriefSavedFlash(true);
      setTimeout(() => setBriefSavedFlash(false), 2200);
    } finally {
      setSavingBrief(false);
    }
  };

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

  // Auto-save brief before generating outline (zero silent data loss)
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

  const handleSaveOutlineExplicit = async () => {
    setSavingOutline(true);
    try {
      await onSaveOutline(outlineDraft);
      setOutlineSavedFlash(true);
      setTimeout(() => setOutlineSavedFlash(false), 2200);
    } finally {
      setSavingOutline(false);
    }
  };

  const handleRunSql = async (overrideQ?: string) => {
    setRunningSql(true);
    setSqlError(null);
    setPinnedFlash(false);
    try {
      const res = await onExploreSql(
        sqlMode === "sql" && !overrideQ
          ? { raw_sql: sqlRaw }
          : { question: overrideQ ?? sqlQuestion },
      );
      setSqlResult(res);
      if (overrideQ) setSqlQuestion(overrideQ);
      setSqlRaw(res.sql_executed);
    } catch (e) {
      setSqlError(e instanceof Error ? e.message : "DuckDB query failed.");
    } finally {
      setRunningSql(false);
    }
  };

  const handleInsertChip = (token: string) => {
    if (sqlMode === "sql") {
      setSqlRaw((prev) => (prev ? `${prev} ${token}` : `SELECT * FROM "${token}" LIMIT 10`));
    } else {
      setSqlQuestion((prev) => (prev ? `${prev} ${token}` : token));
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
      setPinnedFlash(true);
      setTimeout(() => setPinnedFlash(false), 3000);
    } finally {
      setPinningSql(false);
    }
  };

  // Auto-save brief + outline before building all slides!
  const handleBuildFullDeck = async () => {
    setGeneratingDeck(true);
    setTab("studio");
    setActiveStreamStep("extractor");
    setStreamEvents([
      {
        event: "progress",
        step: "intake",
        status: "done",
        message: "Sources, tables, and executive brief locked.",
      },
      {
        event: "progress",
        step: "extractor",
        status: "running",
        message: "Running DuckDB SQL verification and preparing slide data...",
      },
    ]);
    try {
      await onUpdateBrief(briefDraft);
      if (outlineDraft.length >= 3) {
        await onSaveOutline(outlineDraft);
      }
      await onGenerateFullDeck((evt) => {
        if (evt.event === "progress") {
          setStreamEvents((prev) => [...prev.slice(-20), evt]);
          if (evt.step) setActiveStreamStep(evt.step);
        }
      });
    } finally {
      setGeneratingDeck(false);
      setActiveStreamStep(null);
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

  const briefStreamEvents: DeckStreamEvent[] = useMemo(() => {
    if (!runningInitialBriefing) return [];
    const evts: DeckStreamEvent[] = [
      {
        event: "progress",
        step: "intake",
        status: "done",
        message: `${deck.sources.length} source(s) indexed into workspace.`,
      },
      {
        event: "progress",
        step: "extractor",
        status: briefElapsed >= 6 ? "done" : "running",
        message: "Profiling DuckDB schemas, trends, and anomalies...",
      },
    ];
    if (briefElapsed >= 6) {
      evts.push({
        event: "progress",
        step: "architect",
        status: "running",
        message: "Synthesizing executive opening brief and quick replies...",
      });
    }
    return evts;
  }, [runningInitialBriefing, briefElapsed, deck.sources.length]);

  const outlineStreamEvents: DeckStreamEvent[] = useMemo(() => {
    if (!buildingOutline) return [];
    return [
      {
        event: "progress",
        step: "intake",
        status: "done",
        message: "Brief saved and confirmed.",
      },
      {
        event: "progress",
        step: "architect",
        status: "running",
        message: `Architecting ${briefDraft.slide_count} consulting slides & DuckDB SQL bindings...`,
      },
    ];
  }, [buildingOutline, briefDraft.slide_count]);

  const currency: CurrencyCode = briefDraft.currency || "IDR";

  return (
    <div className={`space-y-5 mx-auto ${tab === "studio" ? "max-w-full" : "max-w-6xl"}`}>
      {/* Top Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onBack}
            className="btn-secondary rounded-lg p-2 shrink-0"
            title="Back to Decks Hub"
            aria-label="Back to Decks Hub"
          >
            <ArrowLeft className="h-4 w-4 text-[var(--text-secondary)]" />
          </button>
          <div className="min-w-0">
            <div className="flex items-center gap-2 min-w-0">
              <h1 className="text-[17px] font-semibold tracking-tight text-[var(--text-primary)] truncate">
                {deck.title}
              </h1>
              {deck.brief.customer_name && (
                <span className="inline-flex items-center gap-1 rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[11.5px] text-[var(--text-secondary)] shrink-0">
                  <Building2 className="h-3 w-3" />
                  {deck.brief.customer_name}
                </span>
              )}
            </div>
            <div className="text-[12px] flex flex-wrap items-center gap-2 mt-0.5 text-[var(--text-muted)]">
              <span>{deck.brief.audience}</span>
              <span>·</span>
              <span className="tabular-nums">
                {deck.sources.length} {deck.sources.length === 1 ? "source" : "sources"}
              </span>
              {deck.tables.length > 0 && (
                <>
                  <span>·</span>
                  <span className="tabular-nums text-[var(--accent-strong)] font-medium">
                    {totalRows.toLocaleString("en-US")} rows
                  </span>
                </>
              )}
              <span>·</span>
              <span>{executionMode === "live_byok" ? liveModelLabel : "Demo Sandbox"}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {deck.slides.length > 0 && (
            <>
              {(["pptx", "pdf", "html"] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  disabled={downloadingFmt !== null}
                  onClick={() => triggerDownload(fmt)}
                  className={`${
                    fmt === "pptx" ? "btn-primary" : "btn-secondary"
                  } inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium`}
                >
                  {downloadingFmt === fmt ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Download className="h-3.5 w-3.5" />
                  )}
                  {fmt === "pptx" ? "Export PPTX" : fmt.toUpperCase()}
                </button>
              ))}
            </>
          )}
        </div>
      </div>

      {/* 4-Step Wizard Rail (SegmentedControl) */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SegmentedControl<StageTab>
          layoutGroup="workspace-wizard-steps"
          value={tab}
          onChange={setTab}
          options={[
            {
              id: "sources",
              label: "1. Sources & Data",
              icon: <Database className="h-3.5 w-3.5" />,
              badge: deck.sources.length,
            },
            {
              id: "discuss",
              label: "2. AI Discussion",
              icon: <MessageSquare className="h-3.5 w-3.5" />,
              badge: deck.discussion.length > 0 ? deck.discussion.length : undefined,
            },
            {
              id: "outline",
              label: "3. Outline & SQL",
              icon: <Layers className="h-3.5 w-3.5" />,
              badge: outlineDraft.length > 0 ? outlineDraft.length : undefined,
            },
            {
              id: "studio",
              label: "4. Slide Studio",
              icon: <Presentation className="h-3.5 w-3.5" />,
              badge: deck.slides.length > 0 ? deck.slides.length : undefined,
            },
          ]}
        />

        {deck.quality_score !== null && (
          <span
            className="font-mono text-[11.5px] font-medium tabular-nums rounded-full px-3 py-1"
            style={{
              backgroundColor:
                deck.quality_score >= 85
                  ? "var(--status-ok-bg)"
                  : deck.quality_score >= 70
                  ? "var(--status-warn-bg)"
                  : "var(--bg-subtle)",
              color:
                deck.quality_score >= 85
                  ? "var(--status-ok)"
                  : deck.quality_score >= 70
                  ? "var(--status-warn)"
                  : "var(--text-secondary)",
            }}
          >
            Quality audit {deck.quality_score}/100
          </span>
        )}
      </div>

      {/* Stage Transitions via FocusStage */}
      <FocusStage stageKey={tab}>
        {/* ================================================================= */}
        {/* STEP 1: SOURCES & DATA                                            */}
        {/* ================================================================= */}
        {tab === "sources" && (
          <div className="space-y-5">
            <div className="grid grid-cols-1 lg:grid-cols-[1.25fr_1fr] gap-5 items-start">
              {/* Attached Sources */}
              <div className="surface-card overflow-hidden">
                <div className="px-5 py-3.5 border-b border-[var(--border-hairline)] flex items-center justify-between gap-2">
                  <h2 className="text-[13.5px] font-semibold text-[var(--text-primary)]">
                    Indexed sources ({deck.sources.length})
                  </h2>
                  {deck.pii_redacted_count > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--accent-strong)] tabular-nums">
                      <ShieldCheck className="h-3 w-3" />
                      {deck.pii_redacted_count} PII redacted
                    </span>
                  )}
                </div>

                <div className="divide-y divide-[var(--border-hairline)]">
                  {deck.sources.map((src) => (
                    <div
                      key={src.source_id}
                      className="px-5 py-3 flex items-center justify-between gap-3"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        {sourceTypeIcon(src.source_type)}
                        <div className="min-w-0">
                          <div className="text-[12.5px] font-medium text-[var(--text-primary)] truncate">
                            {src.filename}
                          </div>
                          <div className="text-[11.5px] text-[var(--text-muted)] tabular-nums">
                            {src.row_count > 0
                              ? `${src.row_count.toLocaleString("en-US")} rows`
                              : src.page_count > 0
                              ? `${src.page_count} pages`
                              : `${src.char_count.toLocaleString("en-US")} chars`}
                            {src.char_count > 0 && src.row_count > 0
                              ? ` · ${src.char_count.toLocaleString("en-US")} chars`
                              : ""}
                            {src.table_names.length > 0
                              ? ` · ${src.table_names.length} table(s)`
                              : ""}
                          </div>
                        </div>
                      </div>

                      <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--text-secondary)] shrink-0">
                        {src.source_type}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Add More Sources (Files + Notes + URL!) */}
              <div className="surface-card p-5 space-y-3">
                <h2 className="text-[13.5px] font-semibold text-[var(--text-primary)]">
                  Add more sources
                </h2>

                <div className="relative flex items-center">
                  <Globe className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-[var(--text-muted)]" />
                  <input
                    type="url"
                    value={extraUrl}
                    onChange={(e) => setExtraUrl(e.target.value)}
                    placeholder="https://... reference URL (optional)"
                    aria-label="Additional reference URL"
                    className="input-field w-full py-2 pl-9 pr-3 text-[12.5px]"
                  />
                </div>

                <textarea
                  rows={3}
                  value={extraNote}
                  onChange={(e) => setExtraNote(e.target.value)}
                  placeholder="Add extra context, meeting notes, or revision guidance..."
                  className="input-field w-full px-3 py-2 text-[12.5px] resize-y"
                />

                <input
                  ref={addFileRef}
                  type="file"
                  multiple
                  accept=".xlsx,.xlsm,.csv,.tsv,.json,.pdf,.docx,.pptx,.eml,.txt,.md,.png,.jpg,.jpeg,.webp"
                  className="hidden"
                  onChange={(e) => {
                    if (e.target.files) setExtraFiles(Array.from(e.target.files));
                    e.target.value = "";
                  }}
                />

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => addFileRef.current?.click()}
                    className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    {extraFiles.length > 0 ? `${extraFiles.length} file(s) selected` : "Attach files"}
                  </button>

                  <button
                    type="button"
                    disabled={
                      addingSource ||
                      (!extraNote.trim() && !extraUrl.trim() && extraFiles.length === 0)
                    }
                    onClick={async () => {
                      setAddingSource(true);
                      try {
                        await onAddSources({
                          note: extraNote.trim() || undefined,
                          url: extraUrl.trim() || undefined,
                          files: extraFiles,
                        });
                        setExtraNote("");
                        setExtraUrl("");
                        setExtraFiles([]);
                      } finally {
                        setAddingSource(false);
                      }
                    }}
                    className="btn-primary inline-flex items-center gap-1.5 rounded-lg px-4 py-1.5 text-[12px] font-medium"
                  >
                    {addingSource ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Plus className="h-3.5 w-3.5" />
                    )}
                    Index sources
                  </button>
                </div>
              </div>
            </div>

            {/* Real DuckDB Tables with Schema Badges, Auto-Analytics, Warnings & Preview Rows */}
            {deck.tables.length > 0 ? (
              <div className="space-y-4">
                {deck.tables.map((tbl) => (
                  <TableInsightsPreview key={tbl.table_name} table={tbl} />
                ))}
              </div>
            ) : (
              <div className="surface-card p-5 text-[12.5px] text-[var(--text-muted)]">
                No tabular datasets detected yet. Attach an Excel, CSV, or JSON file above to unlock live DuckDB SQL profiling and auto-analytics insights.
              </div>
            )}

            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setTab("discuss")}
                className="btn-primary inline-flex items-center gap-2 rounded-[10px] px-5 py-2 text-[12.5px] font-medium"
              >
                Continue to AI Discussion
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}

        {/* ================================================================= */}
        {/* STEP 2: AI DISCUSSION                                             */}
        {/* ================================================================= */}
        {tab === "discuss" && (
          <div className="space-y-4">
            {/* Grounded Sources Strip + Drawer Trigger */}
            <div className="surface-card px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 text-[12.5px] text-[var(--text-secondary)]">
                <span className="h-2 w-2 rounded-full bg-[var(--accent)] shrink-0" />
                <span>
                  <strong className="font-semibold text-[var(--text-primary)]">Sources ready:</strong>{" "}
                  <span className="tabular-nums">{deck.sources.length}</span> indexed
                  {deck.tables.length > 0 && (
                    <>
                      {" · "}
                      <span className="tabular-nums text-[var(--accent-strong)] font-medium">
                        {deck.tables.length} DuckDB {deck.tables.length === 1 ? "table" : "tables"} (
                        {totalRows.toLocaleString("en-US")} rows)
                      </span>
                    </>
                  )}
                </span>
              </div>

              <button
                type="button"
                onClick={() => setDataDrawerOpen(true)}
                className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium"
              >
                <Eye className="h-3.5 w-3.5 text-[var(--accent)]" />
                Preview Data &amp; Insights
              </button>
            </div>

            {/* Live Pipeline Rail during Initial Briefing */}
            {runningInitialBriefing && (
              <LivePipelineRail
                isStreaming={true}
                streamEvents={briefStreamEvents}
                activeStep={briefElapsed >= 6 ? "architect" : "extractor"}
                elapsedSeconds={briefElapsed}
                memorySourcesUsed={deck.memory_sources_used}
                llmProviderUsed={liveModelLabel}
              />
            )}

            {briefingError && (
              <div className="surface-card px-4 py-3 flex items-center justify-between gap-3 border-[var(--status-danger)]/40">
                <span className="text-[12.5px] text-[var(--status-danger)]">{briefingError}</span>
                <button
                  type="button"
                  onClick={() => {
                    setRunningInitialBriefing(true);
                    setBriefingError(null);
                    onRunBriefing()
                      .catch((e) => setBriefingError(e instanceof Error ? e.message : "Error"))
                      .finally(() => setRunningInitialBriefing(false));
                  }}
                  className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium shrink-0"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retry
                </button>
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-[1.45fr_1fr] gap-5 items-start">
              {/* Left: Formatted Markdown Discussion Canvas */}
              <div className="surface-card flex flex-col min-h-[500px] max-h-[680px] overflow-hidden">
                <div className="flex-1 overflow-y-auto p-5 space-y-4">
                  {deck.discussion.length === 0 && !runningInitialBriefing && !briefingError && (
                    <div className="py-16 text-center text-[12.5px] text-[var(--text-muted)]">
                      No discussion messages yet. Send a message below to shape your narrative.
                    </div>
                  )}

                  {deck.discussion.map((m) => {
                    const isUser = m.role === "user";
                    return (
                      <div key={m.msg_id} className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}>
                        <div
                          className={`max-w-[92%] rounded-[12px] px-4 py-3 text-[13px] ${
                            isUser
                              ? "bg-[var(--cta-bg)] text-[var(--cta-fg)]"
                              : "bg-[var(--bg-app)] text-[var(--text-secondary)]"
                          }`}
                        >
                          {isUser ? m.content : renderChatMarkdown(m.content)}
                        </div>
                        {!isUser && m.quick_replies && m.quick_replies.length > 0 && (
                          <div className="mt-2.5 flex flex-wrap gap-1.5 max-w-[94%]">
                            {m.quick_replies.map((chip, idx) => (
                              <button
                                key={idx}
                                type="button"
                                disabled={sendingChat || buildingOutline}
                                onClick={() => handleSendChat(chip)}
                                className="btn-secondary rounded-lg px-3 py-1.5 text-[12px] font-medium"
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
                      <div className="max-w-[92%] rounded-[12px] px-4 py-3 text-[13px] bg-[var(--cta-bg)] text-[var(--cta-fg)]">
                        {optimisticUserMsg}
                      </div>
                    </div>
                  )}

                  {sendingChat && (
                    <div className="rounded-[12px] bg-[var(--bg-app)] px-4 py-3 flex items-center justify-between gap-3 text-[12px] text-[var(--text-secondary)]">
                      <span className="inline-flex items-center gap-2">
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent)]" />
                        Updating narrative brief and recommendations...
                      </span>
                      <span className="font-mono font-medium tabular-nums text-[var(--accent-strong)]">
                        {chatElapsed.toFixed(1)}s
                      </span>
                    </div>
                  )}
                  <div ref={chatEndRef} />
                </div>

                <div className="p-3 border-t border-[var(--border-hairline)] flex items-center gap-2 bg-[var(--bg-surface)]">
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
                    placeholder="Steer the story, adjust metrics, or pick a quick reply above..."
                    className="input-field flex-1 px-3.5 py-2 text-[12.5px]"
                  />
                  <button
                    type="button"
                    disabled={!chatInput.trim() || sendingChat || runningInitialBriefing}
                    onClick={() => handleSendChat()}
                    className="btn-primary inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-[12.5px] font-medium shrink-0"
                  >
                    <Send className="h-3.5 w-3.5" />
                    Send
                  </button>
                </div>
              </div>

              {/* Right: Complete Brief Panel with Auto-Save + Explicit Save Brief */}
              <div className="surface-card p-5 space-y-4">
                <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-[var(--border-hairline)]">
                  <div>
                    <h2 className="text-[13.5px] font-semibold text-[var(--text-primary)]">
                      Locked executive brief
                    </h2>
                    <p className="text-[11.5px] text-[var(--text-muted)]">
                      Auto-saved before building outline or slides
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={savingBrief}
                    onClick={handleSaveBriefExplicit}
                    className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11.5px] font-medium shrink-0"
                  >
                    {savingBrief ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : briefSavedFlash ? (
                      <Check className="h-3 w-3 text-[var(--accent)]" />
                    ) : (
                      <Save className="h-3 w-3" />
                    )}
                    {briefSavedFlash ? "Saved" : "Save Brief"}
                  </button>
                </div>

                <div className="space-y-3 text-[12px]">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                        Customer name
                      </label>
                      <input
                        type="text"
                        value={briefDraft.customer_name || ""}
                        onChange={(e) =>
                          setBriefDraft({ ...briefDraft, customer_name: e.target.value })
                        }
                        placeholder="e.g., Bank Mandiri"
                        className="input-field w-full px-3 py-1.5 text-[12.5px]"
                      />
                    </div>

                    <div>
                      <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                        Story strategy
                      </label>
                      <StyledSelect
                        value={briefDraft.story_strategy || "auto"}
                        onChange={(v) =>
                          setBriefDraft({ ...briefDraft, story_strategy: v as StoryStrategy })
                        }
                        ariaLabel="Story strategy"
                        options={[
                          { value: "auto", label: "Auto" },
                          { value: "customer_pitch", label: "Customer Pitch" },
                          { value: "board_review", label: "Board Review" },
                          { value: "qbr_success", label: "QBR" },
                          { value: "technical_proposal", label: "Tech Proposal" },
                        ]}
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                      Target audience
                    </label>
                    <input
                      type="text"
                      value={briefDraft.audience}
                      onChange={(e) => setBriefDraft({ ...briefDraft, audience: e.target.value })}
                      className="input-field w-full px-3 py-1.5 text-[12.5px]"
                    />
                  </div>

                  <div>
                    <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                      Primary presentation goal
                    </label>
                    <input
                      type="text"
                      value={briefDraft.goal}
                      onChange={(e) => setBriefDraft({ ...briefDraft, goal: e.target.value })}
                      className="input-field w-full px-3 py-1.5 text-[12.5px]"
                    />
                  </div>

                  <div>
                    <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                      Core thesis
                    </label>
                    <textarea
                      rows={2}
                      value={briefDraft.core_thesis || ""}
                      onChange={(e) =>
                        setBriefDraft({ ...briefDraft, core_thesis: e.target.value })
                      }
                      placeholder="Single decisive message the audience should remember..."
                      className="input-field w-full px-3 py-1.5 text-[12.5px] resize-y"
                    />
                  </div>

                  <div>
                    <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                      Call to action
                    </label>
                    <input
                      type="text"
                      value={briefDraft.call_to_action || ""}
                      onChange={(e) =>
                        setBriefDraft({ ...briefDraft, call_to_action: e.target.value })
                      }
                      placeholder="e.g., Approve 90-day pilot budget"
                      className="input-field w-full px-3 py-1.5 text-[12.5px]"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                        Slide count
                      </label>
                      <StyledSelect
                        value={String(briefDraft.slide_count)}
                        onChange={(v) =>
                          setBriefDraft({ ...briefDraft, slide_count: Number(v) })
                        }
                        ariaLabel="Slide count"
                        options={[6, 8, 10, 12, 14, 16].map((n) => ({
                          value: String(n),
                          label: `${n} slides`,
                        }))}
                      />
                    </div>
                    <div>
                      <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                        Copy density
                      </label>
                      <StyledSelect
                        value={briefDraft.density}
                        onChange={(v) =>
                          setBriefDraft({ ...briefDraft, density: v as DensityMode })
                        }
                        ariaLabel="Copy density"
                        options={[
                          { value: "visual_crisp", label: "Visual & Crisp" },
                          { value: "balanced", label: "Balanced" },
                          { value: "executive_detail", label: "Executive Detail" },
                        ]}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                        Output language
                      </label>
                      <StyledSelect
                        value={briefDraft.output_language}
                        onChange={(v) =>
                          setBriefDraft({
                            ...briefDraft,
                            output_language: v as OutputLanguage,
                          })
                        }
                        ariaLabel="Output language"
                        options={[
                          { value: "id", label: "Bahasa Indonesia" },
                          { value: "en", label: "English" },
                        ]}
                      />
                    </div>
                    <div>
                      <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                        Currency
                      </label>
                      <StyledSelect
                        value={briefDraft.currency || "IDR"}
                        onChange={(v) =>
                          setBriefDraft({ ...briefDraft, currency: v as CurrencyCode })
                        }
                        ariaLabel="Currency"
                        options={[
                          { value: "IDR", label: "IDR (Rupiah)" },
                          { value: "USD", label: "USD (Dollar)" },
                        ]}
                      />
                    </div>
                  </div>

                  {/* Visual Theme Swatches */}
                  <div className="space-y-1.5">
                    <label className="block text-[11.5px] font-medium text-[var(--text-muted)]">
                      Visual theme
                    </label>
                    <div className="flex flex-wrap gap-1.5">
                      {THEME_SWATCHES.map((sw) => {
                        const active = briefDraft.theme_id === sw.id;
                        const accentDot =
                          sw.id === "custom" ? briefDraft.brand_color || sw.accent : sw.accent;
                        return (
                          <button
                            key={sw.id}
                            type="button"
                            onClick={() => setBriefDraft({ ...briefDraft, theme_id: sw.id })}
                            className={`inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[11px] font-medium cursor-pointer transition-colors ${
                              active
                                ? "bg-[var(--bg-subtle)] text-[var(--text-primary)] ring-1 ring-[var(--border-strong)]"
                                : "text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]/60"
                            }`}
                          >
                            <span className="inline-flex -space-x-1">
                              <span
                                className="h-3 w-3 rounded-full border border-black/15"
                                style={{ backgroundColor: sw.primary }}
                              />
                              <span
                                className="h-3 w-3 rounded-full border border-black/10"
                                style={{ backgroundColor: accentDot }}
                              />
                            </span>
                            {sw.label}
                          </button>
                        );
                      })}
                    </div>
                    {briefDraft.theme_id === "custom" && (
                      <label className="inline-flex items-center gap-2 mt-1 rounded-lg bg-[var(--bg-subtle)] px-2.5 py-1 text-[11px] font-mono text-[var(--text-secondary)] cursor-pointer">
                        <input
                          type="color"
                          value={briefDraft.brand_color || "#059669"}
                          onChange={(e) =>
                            setBriefDraft({ ...briefDraft, brand_color: e.target.value })
                          }
                          className="h-4 w-4 rounded cursor-pointer border-0 bg-transparent p-0"
                        />
                        {(briefDraft.brand_color || "#059669").toUpperCase()}
                      </label>
                    )}
                  </div>
                </div>

                <div className="pt-3 border-t border-[var(--border-hairline)] space-y-2">
                  <button
                    type="button"
                    disabled={runningInitialBriefing || buildingOutline}
                    onClick={handleConfirmOutline}
                    className="btn-primary w-full inline-flex items-center justify-center gap-2 rounded-[10px] py-2.5 text-[12.5px] font-medium"
                  >
                    Build Outline
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={runningInitialBriefing || generatingDeck}
                    onClick={handleBuildFullDeck}
                    className="btn-ghost w-full rounded-[10px] py-1.5 text-[12px] font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  >
                    Skip Outline &amp; Build All Slides
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ================================================================= */}
        {/* STEP 3: OUTLINE & DUCKDB SQL EXPLORER                             */}
        {/* ================================================================= */}
        {tab === "outline" && (
          <div className="space-y-4">
            {buildingOutline && (
              <LivePipelineRail
                isStreaming={true}
                streamEvents={outlineStreamEvents}
                activeStep="architect"
                elapsedSeconds={outlineElapsed}
                memorySourcesUsed={deck.memory_sources_used}
                llmProviderUsed={liveModelLabel}
              />
            )}

            <div
              className={`grid grid-cols-1 ${
                deck.tables.length > 0 ? "xl:grid-cols-[1.35fr_1fr]" : ""
              } gap-5 items-start`}
            >
              {/* Left: Editable Outline Cards (ALL 17 layouts + ALL 9 charts) */}
              <div className="surface-card overflow-hidden">
                <div className="px-5 py-3.5 border-b border-[var(--border-hairline)] flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-[13.5px] font-semibold text-[var(--text-primary)]">
                      Slide outline ({outlineDraft.length})
                    </h2>
                    <p className="text-[11.5px] text-[var(--text-muted)]">
                      Edit action titles, layouts, charts, and objectives before building.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={savingOutline || outlineDraft.length === 0}
                      onClick={handleSaveOutlineExplicit}
                      className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium"
                    >
                      {savingOutline ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : outlineSavedFlash ? (
                        <Check className="h-3.5 w-3.5 text-[var(--accent)]" />
                      ) : (
                        <Save className="h-3.5 w-3.5" />
                      )}
                      {outlineSavedFlash ? "Saved" : "Save Outline"}
                    </button>

                    <ConfirmButton
                      disabled={buildingOutline}
                      onConfirm={handleConfirmOutline}
                      confirmLabel="Overwrite?"
                      title="Regenerate outline from brief"
                      className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Regenerate Outline
                    </ConfirmButton>
                  </div>
                </div>

                {outlineDraft.length === 0 && !buildingOutline ? (
                  <div className="py-12 px-6 text-center space-y-3">
                    <p className="text-[12.5px] text-[var(--text-muted)]">
                      No outline generated yet.
                    </p>
                    <button
                      type="button"
                      onClick={handleConfirmOutline}
                      className="btn-primary inline-flex items-center gap-2 rounded-lg px-4 py-2 text-[12.5px] font-medium"
                    >
                      Build Outline Now
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ) : (
                  <div className="divide-y divide-[var(--border-hairline)]">
                    {outlineDraft.map((item, idx) => {
                      const isPinned = Boolean(item.pinned_chart_data);
                      const isSqlGrounded = Boolean(item.sql_query && item.sql_query.trim());
                      return (
                        <div key={`${item.slide_number}-${idx}`} className="p-4 space-y-2.5">
                          <div className="flex items-start gap-2.5">
                            <span className="mt-1.5 w-6 text-center font-mono text-[11.5px] font-semibold tabular-nums text-[var(--text-muted)] shrink-0">
                              {String(idx + 1).padStart(2, "0")}
                            </span>

                            <div className="flex-1 min-w-0 space-y-2">
                              <input
                                type="text"
                                value={item.action_title}
                                onChange={(e) => {
                                  const next = [...outlineDraft];
                                  next[idx] = { ...next[idx], action_title: e.target.value };
                                  setOutlineDraft(next);
                                }}
                                aria-label={`Slide ${idx + 1} action title`}
                                className="input-field w-full px-3 py-1.5 text-[12.5px] font-medium"
                              />

                              <input
                                type="text"
                                value={item.objective || ""}
                                onChange={(e) => {
                                  const next = [...outlineDraft];
                                  next[idx] = { ...next[idx], objective: e.target.value };
                                  setOutlineDraft(next);
                                }}
                                placeholder="Slide objective..."
                                aria-label={`Slide ${idx + 1} objective`}
                                className="w-full bg-transparent border-b border-transparent focus:border-[var(--accent-border)] px-1 py-0.5 text-[12px] text-[var(--text-secondary)] placeholder:text-[var(--text-muted)]"
                              />

                              <div className="flex flex-wrap items-center gap-2">
                                <div className="w-[188px]">
                                  <StyledSelect
                                    value={item.layout}
                                    onChange={(v) => {
                                      const next = [...outlineDraft];
                                      next[idx] = {
                                        ...next[idx],
                                        layout: v as SlideLayoutType,
                                      };
                                      setOutlineDraft(next);
                                    }}
                                    ariaLabel={`Slide ${idx + 1} layout`}
                                    options={ALL_LAYOUT_OPTIONS}
                                  />
                                </div>

                                <div className="w-[140px]">
                                  <StyledSelect
                                    value={item.chart_type || "none"}
                                    onChange={(v) => {
                                      const next = [...outlineDraft];
                                      next[idx] = {
                                        ...next[idx],
                                        chart_type: v as ChartType,
                                      };
                                      setOutlineDraft(next);
                                    }}
                                    ariaLabel={`Slide ${idx + 1} chart type`}
                                    options={ALL_CHART_OPTIONS}
                                  />
                                </div>

                                {isPinned ? (
                                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--status-ok-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--status-ok)]">
                                    <Pin className="h-3 w-3" />
                                    SQL Pinned
                                  </span>
                                ) : isSqlGrounded ? (
                                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--bg-subtle)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                                    <Database className="h-3 w-3 text-[var(--accent)]" />
                                    SQL Grounded
                                  </span>
                                ) : null}
                              </div>
                            </div>

                            <div className="flex flex-col items-center gap-0.5 shrink-0">
                              <button
                                type="button"
                                disabled={idx === 0}
                                onClick={() => moveOutline(idx, -1)}
                                className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] disabled:opacity-25 cursor-pointer"
                                title="Move up"
                                aria-label="Move slide up"
                              >
                                <ArrowUp className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                disabled={idx === outlineDraft.length - 1}
                                onClick={() => moveOutline(idx, 1)}
                                className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] disabled:opacity-25 cursor-pointer"
                                title="Move down"
                                aria-label="Move slide down"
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
                                className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--status-danger)] hover:bg-[var(--status-danger-bg)] disabled:opacity-25 cursor-pointer"
                                title="Delete slide"
                                aria-label="Delete slide"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {outlineDraft.length > 0 && (
                  <div className="px-5 py-3.5 border-t border-[var(--border-hairline)] flex flex-wrap items-center justify-between gap-3 bg-[var(--bg-app)]/40">
                    <button
                      type="button"
                      onClick={() =>
                        setOutlineDraft([
                          ...outlineDraft,
                          {
                            slide_number: outlineDraft.length + 1,
                            layout: "chart_insight",
                            action_title: "Additional insight slide",
                            objective: "User-added slide",
                            key_points: [],
                            chart_type: "bar",
                            sql_query: "",
                          },
                        ])
                      }
                      className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Add slide
                    </button>

                    <button
                      type="button"
                      disabled={generatingDeck || buildingOutline}
                      onClick={handleBuildFullDeck}
                      className="btn-primary inline-flex items-center gap-2 rounded-[10px] px-5 py-2 text-[12.5px] font-medium"
                    >
                      Build All Slides
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>

              {/* Right: Upgraded DuckDB SQL Explorer */}
              {deck.tables.length > 0 && (
                <div className="surface-card p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Database className="h-4 w-4 text-[var(--accent)]" />
                      <h2 className="text-[13.5px] font-semibold text-[var(--text-primary)]">
                        DuckDB SQL Explorer
                      </h2>
                    </div>

                    <SegmentedControl<"nl" | "sql">
                      layoutGroup="sql-mode-toggle"
                      size="sm"
                      value={sqlMode}
                      onChange={setSqlMode}
                      options={[
                        { id: "nl", label: "Question" },
                        { id: "sql", label: "Raw SQL" },
                      ]}
                    />
                  </div>

                  {/* Clickable Table & Column Schema Chips */}
                  <div className="space-y-2 rounded-lg bg-[var(--bg-subtle)]/70 p-3">
                    <div className="text-[11px] font-medium text-[var(--text-muted)]">
                      Click table or column to insert
                    </div>
                    <div className="space-y-2">
                      {deck.tables.map((t) => (
                        <div key={t.table_name} className="space-y-1">
                          <button
                            type="button"
                            onClick={() => handleInsertChip(t.table_name)}
                            className="inline-flex items-center gap-1 rounded-md bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--text-primary)] hover:text-[var(--accent-strong)] cursor-pointer transition-colors"
                          >
                            <Table2 className="h-3 w-3 text-[var(--accent)]" />
                            {t.table_name}
                          </button>
                          <div className="flex flex-wrap gap-1 pl-1">
                            {t.columns.slice(0, 12).map((col) => (
                              <button
                                key={`${t.table_name}.${col.name}`}
                                type="button"
                                onClick={() => handleInsertChip(col.name)}
                                className="rounded bg-[var(--bg-surface)]/80 px-1.5 py-0.5 font-mono text-[10.5px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer transition-colors"
                                title={col.dtype}
                              >
                                {col.name}
                              </button>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Suggested Questions */}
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
                            setSqlMode("nl");
                            handleRunSql(q);
                          }}
                          className="rounded-lg bg-[var(--bg-app)] border border-[var(--border-hairline)] px-2.5 py-1 text-[11.5px] text-left text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--border-strong)] cursor-pointer transition-colors"
                        >
                          {q}
                        </button>
                      ))}
                  </div>

                  {sqlMode === "sql" ? (
                    <textarea
                      rows={3}
                      value={sqlRaw}
                      onChange={(e) => setSqlRaw(e.target.value)}
                      placeholder={`SELECT * FROM "${deck.tables[0].table_name}" LIMIT 10`}
                      className="input-field w-full px-3 py-2 text-[12px] font-mono"
                    />
                  ) : (
                    <input
                      type="text"
                      value={sqlQuestion}
                      onChange={(e) => setSqlQuestion(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") handleRunSql();
                      }}
                      placeholder="e.g., Top 5 segments by total revenue"
                      className="input-field w-full px-3 py-2 text-[12.5px]"
                    />
                  )}

                  <button
                    type="button"
                    disabled={
                      runningSql || (sqlMode === "sql" ? !sqlRaw.trim() : !sqlQuestion.trim())
                    }
                    onClick={() => handleRunSql()}
                    className="btn-secondary w-full inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-[12.5px] font-medium"
                  >
                    {runningSql ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Play className="h-3.5 w-3.5 text-[var(--accent)]" />
                    )}
                    {runningSql ? "Executing DuckDB query..." : "Run DuckDB query"}
                  </button>

                  {sqlError && (
                    <div className="rounded-lg bg-[var(--status-danger-bg)] px-3 py-2 text-[12px] text-[var(--status-danger)]">
                      {sqlError}
                    </div>
                  )}

                  {sqlResult && (
                    <div className="space-y-3.5 pt-3 border-t border-[var(--border-hairline)]">
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-[12.5px] font-medium leading-snug text-[var(--text-primary)]">
                          {sqlResult.insight_summary}
                        </p>
                        <button
                          type="button"
                          disabled={pinningSql}
                          onClick={handlePinSql}
                          className="btn-primary shrink-0 inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[11.5px] font-medium"
                        >
                          {pinningSql ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : pinnedFlash ? (
                            <Check className="h-3 w-3" />
                          ) : (
                            <Pin className="h-3 w-3" />
                          )}
                          {pinnedFlash ? "Pinned!" : "Pin as Slide"}
                        </button>
                      </div>

                      {pinnedFlash && (
                        <div className="rounded-lg bg-[var(--status-ok-bg)] px-3 py-1.5 text-[11.5px] font-medium text-[var(--status-ok)]">
                          Added to Slide Outline with locked SQL chart data.
                        </div>
                      )}

                      {/* Executed SQL Snippet */}
                      <div className="rounded-lg bg-[var(--bg-subtle)] p-2.5 overflow-x-auto">
                        <pre className="font-mono text-[11px] leading-relaxed text-[var(--text-secondary)] whitespace-pre-wrap">
                          {sqlResult.sql_executed}
                        </pre>
                      </div>

                      {/* Dynamic Recharts Chart Matching sqlResult.chart_type */}
                      {sqlResult.chart_series.length > 0 && sqlResult.chart_type !== "none" && (
                        <DynamicSqlChart
                          chartType={sqlResult.chart_type}
                          data={sqlResult.chart_series}
                          brandColor={briefDraft.brand_color || "#059669"}
                          currency={currency}
                        />
                      )}

                      {/* Real SQL Result Table */}
                      {sqlResult.columns.length > 0 && sqlResult.rows.length > 0 && (
                        <div className="space-y-1">
                          <div className="text-[11px] text-[var(--text-muted)] tabular-nums">
                            Result table ({sqlResult.row_count.toLocaleString("en-US")} rows returned)
                          </div>
                          <div className="overflow-x-auto max-h-56 rounded-lg border border-[var(--border-hairline)]">
                            <table className="w-full text-left border-collapse text-[11.5px]">
                              <thead className="sticky top-0 bg-[var(--bg-subtle)] border-b border-[var(--border-hairline)]">
                                <tr>
                                  {sqlResult.columns.map((col) => (
                                    <th
                                      key={col}
                                      className="px-2.5 py-1.5 font-mono text-[10.5px] font-semibold text-[var(--text-secondary)] whitespace-nowrap"
                                    >
                                      {col}
                                    </th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-[var(--border-hairline)]">
                                {sqlResult.rows.slice(0, 20).map((r, rIdx) => (
                                  <tr key={rIdx} className="hover:bg-[var(--bg-subtle)]/40">
                                    {sqlResult.columns.map((col) => {
                                      const val = r[col];
                                      const isNum = typeof val === "number";
                                      return (
                                        <td
                                          key={col}
                                          className={`px-2.5 py-1.5 whitespace-nowrap text-[var(--text-primary)] ${
                                            isNum ? "font-mono tabular-nums text-right" : ""
                                          }`}
                                        >
                                          {formatCellValue(val)}
                                        </td>
                                      );
                                    })}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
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
        {/* STEP 4: SLIDE STUDIO                                              */}
        {/* ================================================================= */}
        {tab === "studio" && (
          <div className="space-y-4">
            {(generatingDeck || deck.llm_provider_used || deck.memory_sources_used.length > 0) && (
              <LivePipelineRail
                isStreaming={generatingDeck}
                streamEvents={streamEvents}
                activeStep={activeStreamStep}
                elapsedSeconds={buildElapsed}
                revisionCount={deck.revision_count}
                piiRedactedCount={deck.pii_redacted_count}
                memorySourcesUsed={deck.memory_sources_used}
                llmProviderUsed={deck.llm_provider_used || liveModelLabel}
                compactPostRun={!generatingDeck}
              />
            )}

            {deck.llm_warning && (
              <div className="rounded-xl bg-[var(--status-warn-bg)] px-4 py-2.5 text-[12px] text-[var(--status-warn)] flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>{deck.llm_warning}</span>
              </div>
            )}

            {!generatingDeck && (
              <LiveDeckStudio
                deck={deck}
                executionMode={executionMode}
                token={authToken}
                onSaveSlides={onSaveSlides}
                onRefineSlide={onRefineSlide}
                onUpdateBrief={onUpdateBrief}
                onUploadTemplate={onUploadTemplate}
              />
            )}
          </div>
        )}
      </FocusStage>

      {/* Portalized SlideOverDrawer for Previewing Data & Insights inside Step 2 */}
      <SlideOverDrawer
        open={dataDrawerOpen}
        onClose={() => setDataDrawerOpen(false)}
        title="Data & auto-analytics preview"
        subtitle={`${deck.sources.length} source(s) · ${deck.tables.length} DuckDB table(s) · ${totalRows.toLocaleString("en-US")} rows`}
        widthClass="max-w-[780px]"
      >
        <div className="space-y-6">
          {deck.tables.length === 0 ? (
            <div className="py-12 text-center text-[12.5px] text-[var(--text-muted)]">
              No DuckDB tables attached to this deck yet. Switch to Sources &amp; Data to attach Excel, CSV, or JSON files.
            </div>
          ) : (
            deck.tables.map((tbl) => (
              <TableInsightsPreview key={tbl.table_name} table={tbl} compact />
            ))
          )}
        </div>
      </SlideOverDrawer>
    </div>
  );
}
