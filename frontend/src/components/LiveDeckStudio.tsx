"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  ComposedChart,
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
  Legend,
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
  Plus,
  Copy,
  ArrowUp,
  ArrowDown,
  Trash2,
  Maximize2,
  Minimize2,
  Eye,
  EyeOff,
  Download,
  ChevronDown,
  Undo2,
  ShieldCheck,
  FileText,
  Presentation,
  Globe,
  X,
  ArrowRight,
  Check,
  Database,
  BookOpen,
  Layers,
  Info,
  Image as ImageIcon,
  RefreshCw,
  Wand2,
  Camera,
  Box,
  Compass,
  Waves,
  PenTool,
  Quote,
  Clock,
  AlertCircle,
} from "lucide-react";
import {
  FocusStage,
  SegmentedControl,
  SlideOverDrawer,
  StyledSelect,
  ConfirmButton,
} from "@/components/ui/MotionPrimitives";
import { api, downloadDeckFile } from "@/lib/api";
import type {
  ChartPoint,
  ChartType,
  DeckProjectRecord,
  DeckSlide,
  ExecutionMode,
  ExportMode,
  LockedDeckBrief,
  SlideLayoutType,
  ThemeId,
  VerificationBadge,
  VisualAssetItem,
  VisualStyleType,
} from "@/lib/types";

export interface LiveDeckStudioProps {
  deck: DeckProjectRecord;
  executionMode?: ExecutionMode;
  token?: string | null;
  onSaveSlides: (
    slides: DeckSlide[],
    opts?: { record_learning?: boolean; learning_note?: string }
  ) => Promise<void>;
  onRefineSlide: (
    slideNumber: number,
    instruction: string,
    learnPreference: boolean
  ) => Promise<void>;
  onUpdateBrief: (updates: Partial<LockedDeckBrief>) => Promise<void>;
  onUploadTemplate: (file: File) => Promise<void>;
  onAddSlide?: (payload: {
    layout: string;
    action_title: string;
    insert_after?: number;
    slide?: DeckSlide;
  }) => Promise<void>;
  onReorderSlides?: (slideNumbers: number[]) => Promise<void>;
  onDeckUpdated?: (deck: DeckProjectRecord) => void;
}

/* -------------------------------------------------------------------------- */
/* Theme Configuration                                                        */
/* -------------------------------------------------------------------------- */
interface ThemePalette {
  id: ThemeId;
  label: string;
  isDark: boolean;
  coverBg: string;
  coverInk: string;
  coverMuted: string;
  bg: string;
  cardBg: string;
  subtleBg: string;
  border: string;
  borderStrong: string;
  ink: string;
  secondaryInk: string;
  muted: string;
  chartSecondary: string;
  chartTertiary: string;
  chartMutedBar: string;
  dotPrimary: string;
  dotSecondary: string;
  tooltipBg: string;
  tooltipBorder: string;
  tooltipInk: string;
  defaultAccent: string;
}

const THEME_PALETTES: Record<ThemeId, ThemePalette> = {
  "navy-emerald": {
    id: "navy-emerald",
    label: "Navy Emerald",
    isDark: false,
    coverBg: "#0B192C",
    coverInk: "#FFFFFF",
    coverMuted: "#CBD5E1",
    bg: "#FFFFFF",
    cardBg: "#F8FAFC",
    subtleBg: "#F1F5F9",
    border: "rgba(15, 23, 42, 0.10)",
    borderStrong: "rgba(15, 23, 42, 0.18)",
    ink: "#0F172A",
    secondaryInk: "#334155",
    muted: "#64748B",
    chartSecondary: "#1E3A8A",
    chartTertiary: "#0F766E",
    chartMutedBar: "#CBD5E1",
    dotPrimary: "#0B192C",
    dotSecondary: "#059669",
    tooltipBg: "#FFFFFF",
    tooltipBorder: "#CBD5E1",
    tooltipInk: "#0F172A",
    defaultAccent: "#059669",
  },
  "obsidian-gold": {
    id: "obsidian-gold",
    label: "Obsidian Gold",
    isDark: true,
    coverBg: "#111110",
    coverInk: "#F7F5F0",
    coverMuted: "#B5AEA0",
    bg: "#111110",
    cardBg: "#1C1B19",
    subtleBg: "#262420",
    border: "rgba(247, 245, 240, 0.10)",
    borderStrong: "rgba(200, 162, 82, 0.34)",
    ink: "#F7F5F0",
    secondaryInk: "#D6D1C7",
    muted: "#9A9386",
    chartSecondary: "#A18B5B",
    chartTertiary: "#78716C",
    chartMutedBar: "#36332D",
    dotPrimary: "#111110",
    dotSecondary: "#C8A252",
    tooltipBg: "#1C1B19",
    tooltipBorder: "rgba(200, 162, 82, 0.32)",
    tooltipInk: "#F7F5F0",
    defaultAccent: "#C8A252",
  },
  "midnight-cobalt": {
    id: "midnight-cobalt",
    label: "Midnight Cobalt",
    isDark: false,
    coverBg: "#0B1220",
    coverInk: "#F8FAFC",
    coverMuted: "#94A3B8",
    bg: "#F8FAFC",
    cardBg: "#FFFFFF",
    subtleBg: "#EEF2F7",
    border: "rgba(11, 18, 32, 0.09)",
    borderStrong: "rgba(37, 99, 235, 0.24)",
    ink: "#0B1220",
    secondaryInk: "#334155",
    muted: "#64748B",
    chartSecondary: "#2563EB",
    chartTertiary: "#0EA5E9",
    chartMutedBar: "#CBD5E1",
    dotPrimary: "#0B1220",
    dotSecondary: "#2563EB",
    tooltipBg: "#FFFFFF",
    tooltipBorder: "#CBD5E1",
    tooltipInk: "#0B1220",
    defaultAccent: "#2563EB",
  },
  "forest-editorial": {
    id: "forest-editorial",
    label: "Forest Editorial",
    isDark: false,
    coverBg: "#10241D",
    coverInk: "#F8F7F2",
    coverMuted: "#B7C9C1",
    bg: "#F8F7F2",
    cardBg: "#FFFFFF",
    subtleBg: "#EEF0E8",
    border: "rgba(16, 36, 29, 0.10)",
    borderStrong: "rgba(27, 67, 50, 0.26)",
    ink: "#10241D",
    secondaryInk: "#2F453B",
    muted: "#5E7369",
    chartSecondary: "#1B4332",
    chartTertiary: "#2D6A4F",
    chartMutedBar: "#CBD5CE",
    dotPrimary: "#10241D",
    dotSecondary: "#2D6A4F",
    tooltipBg: "#FFFFFF",
    tooltipBorder: "#CBD5CE",
    tooltipInk: "#10241D",
    defaultAccent: "#2D6A4F",
  },
  "terracotta-warm": {
    id: "terracotta-warm",
    label: "Terracotta Warm",
    isDark: false,
    coverBg: "#231917",
    coverInk: "#FAF6F2",
    coverMuted: "#D1C1B9",
    bg: "#FAF6F2",
    cardBg: "#FFFFFF",
    subtleBg: "#F1E9E1",
    border: "rgba(35, 25, 23, 0.10)",
    borderStrong: "rgba(194, 89, 63, 0.28)",
    ink: "#1F1D1C",
    secondaryInk: "#4E433E",
    muted: "#7D6E67",
    chartSecondary: "#8C4A3A",
    chartTertiary: "#C2593F",
    chartMutedBar: "#DDD2C9",
    dotPrimary: "#231917",
    dotSecondary: "#C2593F",
    tooltipBg: "#FFFFFF",
    tooltipBorder: "#DDD2C9",
    tooltipInk: "#1F1D1C",
    defaultAccent: "#C2593F",
  },
  "nordic-mono": {
    id: "nordic-mono",
    label: "Nordic Mono",
    isDark: false,
    coverBg: "#18181B",
    coverInk: "#FFFFFF",
    coverMuted: "#A1A1AA",
    bg: "#FFFFFF",
    cardBg: "#FAFAFA",
    subtleBg: "#F4F4F5",
    border: "rgba(24, 24, 27, 0.09)",
    borderStrong: "rgba(24, 24, 27, 0.22)",
    ink: "#18181B",
    secondaryInk: "#52525B",
    muted: "#71717A",
    chartSecondary: "#52525B",
    chartTertiary: "#A1A1AA",
    chartMutedBar: "#E4E4E7",
    dotPrimary: "#18181B",
    dotSecondary: "#52525B",
    tooltipBg: "#FFFFFF",
    tooltipBorder: "#D4D4D8",
    tooltipInk: "#18181B",
    defaultAccent: "#18181B",
  },
  "clean-slate": {
    id: "clean-slate",
    label: "Clean Slate",
    isDark: false,
    coverBg: "#18181B",
    coverInk: "#FAF9F6",
    coverMuted: "#A8A29E",
    bg: "#FFFFFF",
    cardBg: "#FAFAFA",
    subtleBg: "#F4F4F5",
    border: "rgba(24, 24, 27, 0.09)",
    borderStrong: "rgba(24, 24, 27, 0.18)",
    ink: "#18181B",
    secondaryInk: "#3F3F46",
    muted: "#71717A",
    chartSecondary: "#334155",
    chartTertiary: "#78716C",
    chartMutedBar: "#D4D4D8",
    dotPrimary: "#18181B",
    dotSecondary: "#10B981",
    tooltipBg: "#FFFFFF",
    tooltipBorder: "#D4D4D8",
    tooltipInk: "#18181B",
    defaultAccent: "#10B981",
  },
  "editorial-ivory": {
    id: "editorial-ivory",
    label: "Editorial Ivory",
    isDark: false,
    coverBg: "#1C1917",
    coverInk: "#FAF8F5",
    coverMuted: "#D6D3D1",
    bg: "#FAF8F5",
    cardBg: "#FFFFFF",
    subtleBg: "#F2EFE9",
    border: "rgba(28, 25, 23, 0.10)",
    borderStrong: "rgba(28, 25, 23, 0.18)",
    ink: "#1C1917",
    secondaryInk: "#44403C",
    muted: "#78716C",
    chartSecondary: "#0F766E",
    chartTertiary: "#B45309",
    chartMutedBar: "#D6D3D1",
    dotPrimary: "#1C1917",
    dotSecondary: "#0F766E",
    tooltipBg: "#FFFFFF",
    tooltipBorder: "#D6D3D1",
    tooltipInk: "#1C1917",
    defaultAccent: "#0F766E",
  },
  "corporate-dark": {
    id: "corporate-dark",
    label: "Corporate Dark",
    isDark: true,
    coverBg: "#090B0E",
    coverInk: "#FAF9F6",
    coverMuted: "#A1A1AA",
    bg: "#121417",
    cardBg: "#191C21",
    subtleBg: "#20242B",
    border: "rgba(250, 249, 246, 0.11)",
    borderStrong: "rgba(250, 249, 246, 0.22)",
    ink: "#F4F4F5",
    secondaryInk: "#CBD5E1",
    muted: "#94A3B8",
    chartSecondary: "#64748B",
    chartTertiary: "#D97706",
    chartMutedBar: "#334155",
    dotPrimary: "#090B0E",
    dotSecondary: "#34D399",
    tooltipBg: "#1E2229",
    tooltipBorder: "rgba(250,249,246,0.18)",
    tooltipInk: "#F4F4F5",
    defaultAccent: "#34D399",
  },
  custom: {
    id: "custom",
    label: "Custom Brand",
    isDark: false,
    coverBg: "#141416",
    coverInk: "#FFFFFF",
    coverMuted: "#D4D4D8",
    bg: "#FFFFFF",
    cardBg: "#F8F8F7",
    subtleBg: "#F1F0EC",
    border: "rgba(24, 24, 27, 0.09)",
    borderStrong: "rgba(24, 24, 27, 0.18)",
    ink: "#18181B",
    secondaryInk: "#3F3F46",
    muted: "#71717A",
    chartSecondary: "#475569",
    chartTertiary: "#0F766E",
    chartMutedBar: "#D4D4D8",
    dotPrimary: "#141416",
    dotSecondary: "#059669",
    tooltipBg: "#FFFFFF",
    tooltipBorder: "#D4D4D8",
    tooltipInk: "#18181B",
    defaultAccent: "#059669",
  },
};

const THEME_LIST: ThemeId[] = [
  "navy-emerald",
  "obsidian-gold",
  "midnight-cobalt",
  "forest-editorial",
  "terracotta-warm",
  "nordic-mono",
  "clean-slate",
  "editorial-ivory",
  "corporate-dark",
  "custom",
];

const LAYOUT_LABELS: Record<SlideLayoutType, string> = {
  cover: "Cover",
  section_divider: "Section Divider",
  hero_visual_split: "Hero Visual Split",
  agenda_navigator: "Agenda Navigator",
  kpi_grid: "KPI Grid",
  chart_insight: "Chart & Insight",
  comparison_split: "Comparison Split",
  data_table: "Data Table",
  commercial_pricing: "Commercial Pricing",
  pricing_tiers: "Pricing Tiers",
  case_study_spotlight: "Case Study Spotlight",
  process_chevron: "Process Chevron",
  architecture_diagram: "Architecture Diagram",
  process_architecture: "Process & Architecture",
  timeline_roadmap: "Timeline Roadmap",
  matrix_2x2: "Matrix 2×2",
  executive_takeaways: "Executive Takeaways",
};

const LAYOUT_OPTIONS = (Object.keys(LAYOUT_LABELS) as SlideLayoutType[]).map((k) => ({
  value: k,
  label: LAYOUT_LABELS[k],
}));

const ADD_SLIDE_TEMPLATES: Array<{ layout: SlideLayoutType; label: string; defaultTitle: string }> = [
  { layout: "hero_visual_split", label: "Hero Visual Split", defaultTitle: "A modern platform built for enterprise speed" },
  { layout: "agenda_navigator", label: "Agenda Navigator", defaultTitle: "Executive briefing agenda and milestones" },
  { layout: "kpi_grid", label: "KPI Grid", defaultTitle: "Headline performance metrics confirm strong momentum" },
  { layout: "chart_insight", label: "Chart & Insight", defaultTitle: "Segment breakdown highlights primary value driver" },
  { layout: "comparison_split", label: "Comparison Split", defaultTitle: "Recommended approach outperforms baseline state" },
  { layout: "data_table", label: "Data Table", defaultTitle: "Detailed operational breakdown by category" },
  { layout: "commercial_pricing", label: "Commercial Pricing", defaultTitle: "Investment structure delivers rapid payback" },
  { layout: "pricing_tiers", label: "Pricing Tiers", defaultTitle: "Flexible commercial packages aligned to scale" },
  { layout: "case_study_spotlight", label: "Case Study Spotlight", defaultTitle: "Verified client transformation delivered measurable ROI" },
  { layout: "process_chevron", label: "Process Chevron", defaultTitle: "End-to-end execution workflow in four stages" },
  { layout: "architecture_diagram", label: "Architecture Diagram", defaultTitle: "Target system topology and integration flow" },
  { layout: "timeline_roadmap", label: "Timeline Roadmap", defaultTitle: "Phased 90-day implementation plan" },
  { layout: "matrix_2x2", label: "Matrix 2×2", defaultTitle: "Strategic prioritization by impact and effort" },
  { layout: "executive_takeaways", label: "Executive Takeaways", defaultTitle: "Key decisions required to proceed" },
  { layout: "section_divider", label: "Section Divider", defaultTitle: "Strategic execution plan" },
];

const VISUAL_STYLE_CARDS: Array<{
  id: VisualStyleType;
  label: string;
  hint: string;
  icon: React.ComponentType<{ className?: string }>;
  swatch: string;
}> = [
  { id: "cinematic_photo", label: "Cinematic Photo", hint: "Editorial lighting", icon: Camera, swatch: "linear-gradient(135deg, #1E293B 0%, #334155 55%, #0F172A 100%)" },
  { id: "editorial_3d", label: "3D Isometric", hint: "Sculpted forms", icon: Box, swatch: "linear-gradient(135deg, #27272A 0%, #52525B 55%, #18181B 100%)" },
  { id: "architectural_blueprint", label: "Tech Blueprint", hint: "Line precision", icon: Compass, swatch: "linear-gradient(135deg, #0F2942 0%, #1E3A5F 55%, #0B192C 100%)" },
  { id: "abstract_silk", label: "Abstract Silk", hint: "Tactile fabric", icon: Waves, swatch: "linear-gradient(135deg, #2C241E 0%, #6B5344 55%, #181412 100%)" },
  { id: "flat_vector", label: "Editorial Vector", hint: "Minimal geometry", icon: PenTool, swatch: "linear-gradient(135deg, #1A2E26 0%, #2D6A4F 55%, #10241D 100%)" },
];

const ASSET_CATEGORIES = [
  { id: "all", label: "All" },
  { id: "Cloud & AI Infrastructure", label: "Cloud & AI" },
  { id: "Executive Strategy & Boardroom", label: "Strategy" },
  { id: "Cybersecurity & Zero Trust", label: "Cybersecurity" },
  { id: "Telecom & Connectivity Grid", label: "Telecom" },
  { id: "Financial Growth & Analytics", label: "Finance" },
  { id: "Industrial & Smart Operations", label: "Industrial" },
  { id: "__uploads__", label: "My Uploads" },
];

const CHART_OPTIONS: Array<{ value: ChartType; label: string }> = [
  { value: "bar", label: "Vertical Bar" },
  { value: "horizontal_bar", label: "Horizontal Bar" },
  { value: "stacked_bar", label: "Stacked Bar" },
  { value: "combo", label: "Combo (Bar + Line)" },
  { value: "waterfall", label: "Waterfall Bridge" },
  { value: "line", label: "Line Trend" },
  { value: "area", label: "Area Trend" },
  { value: "donut", label: "Donut Share" },
  { value: "none", label: "None" },
];

const QUICK_REFINE_CHIPS = [
  "Ringkas jadi 3 bullet",
  "Ubah ke Combo Chart",
  "Pertajam untuk CFO",
  "Tambahkan So-What",
];

/* -------------------------------------------------------------------------- */
/* Helpers: Formatting, Bold-Lead Parser, Verification Badges, Mermaid Parser */
/* -------------------------------------------------------------------------- */
function detectUnitMode(unit?: string, fmt?: string): "idr" | "usd" | "pct" | "num" {
  const s = `${unit || ""} ${fmt || ""}`.toLowerCase();
  if (s.includes("%") || s.includes("pct") || s.includes("percent") || s.includes("persen") || s.includes("margin")) {
    return "pct";
  }
  if (s.includes("rp") || s.includes("idr") || s.includes("rupiah") || s.includes("miliar") || s.includes("juta")) {
    return "idr";
  }
  if (s.includes("usd") || s.includes("$") || s.includes("dollar")) {
    return "usd";
  }
  return "num";
}

function formatAxisTick(val: unknown, unit?: string, fmt?: string): string {
  const n = typeof val === "number" ? val : Number(val);
  if (!Number.isFinite(n)) return String(val ?? "");
  const mode = detectUnitMode(unit, fmt);
  const abs = Math.abs(n);
  const sign = n < 0 ? "-" : "";

  if (mode === "pct") {
    return `${sign}${abs >= 10 ? abs.toFixed(0) : abs.toFixed(1)}%`;
  }
  if (mode === "idr") {
    if (abs >= 1_000_000_000_000) return `${sign}Rp${(abs / 1_000_000_000_000).toFixed(1)}T`;
    if (abs >= 1_000_000_000) return `${sign}Rp${(abs / 1_000_000_000).toFixed(abs >= 10_000_000_000 ? 0 : 1)}M`;
    if (abs >= 1_000_000) return `${sign}Rp${(abs / 1_000_000).toFixed(0)}Jt`;
    if (abs >= 1_000) return `${sign}Rp${(abs / 1_000).toFixed(0)}Rb`;
    return `${sign}Rp${Math.round(abs)}`;
  }
  if (mode === "usd") {
    if (abs >= 1_000_000_000) return `${sign}$${(abs / 1_000_000_000).toFixed(1)}B`;
    if (abs >= 1_000_000) return `${sign}$${(abs / 1_000_000).toFixed(1)}M`;
    if (abs >= 1_000) return `${sign}$${(abs / 1_000).toFixed(0)}K`;
    return `${sign}$${Math.round(abs)}`;
  }
  if (abs >= 1_000_000_000) return `${sign}${(abs / 1_000_000_000).toFixed(1)}B`;
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(abs >= 100_000 ? 0 : 1)}K`;
  return `${sign}${Number.isInteger(abs) ? abs : abs.toFixed(1)}`;
}

function formatExactValue(val: unknown, unit?: string, fmt?: string): string {
  const n = typeof val === "number" ? val : Number(val);
  if (!Number.isFinite(n)) return String(val ?? "");
  const mode = detectUnitMode(unit, fmt);
  const abs = Math.abs(n);
  const sign = n < 0 ? "-" : "";

  if (mode === "pct") return `${sign}${abs.toFixed(abs % 1 === 0 ? 0 : 1)}%`;
  if (mode === "idr") {
    if (abs >= 1_000_000_000) return `${sign}Rp ${(abs / 1_000_000_000).toFixed(2)} M`;
    if (abs >= 1_000_000) return `${sign}Rp ${(abs / 1_000_000).toFixed(1)} Jt`;
    return `${sign}Rp ${Math.round(abs).toLocaleString("id-ID")}`;
  }
  if (mode === "usd") {
    if (abs >= 1_000_000) return `${sign}$${(abs / 1_000_000).toFixed(2)}M`;
    if (abs >= 1_000) return `${sign}$${(abs / 1_000).toFixed(1)}K`;
    return `${sign}$${Math.round(abs).toLocaleString("en-US")}`;
  }
  const suffix = unit && !["idr", "usd", "rp"].includes(unit.toLowerCase()) ? ` ${unit}` : "";
  return `${sign}${abs.toLocaleString("en-US", { maximumFractionDigits: 2 })}${suffix}`;
}

function renderBoldLead(text: string, inkColor: string, mutedColor: string): React.ReactNode {
  const match = text.match(/^\s*\*\*(.+?)\*\*\s*[:—–-]?\s*(.*)$/);
  if (match) {
    const lead = match[1].trim();
    const rest = match[2].trim();
    return (
      <span>
        <strong className="font-semibold" style={{ color: inkColor }}>
          {lead}
          {rest ? ": " : ""}
        </strong>
        {rest && <span style={{ color: mutedColor }}>{rest}</span>}
      </span>
    );
  }
  const colonIdx = text.indexOf(":");
  if (colonIdx > 2 && colonIdx <= 34 && !text.startsWith("http")) {
    const lead = text.slice(0, colonIdx).trim();
    const rest = text.slice(colonIdx + 1).trim();
    if (rest.length > 0 && lead.split(/\s+/).length <= 5) {
      return (
        <span>
          <strong className="font-semibold" style={{ color: inkColor }}>
            {lead}:{" "}
          </strong>
          <span style={{ color: mutedColor }}>{rest}</span>
        </span>
      );
    }
  }
  return <span style={{ color: mutedColor }}>{text}</span>;
}

function isNumericTableCell(val: string): boolean {
  const s = (val || "").trim();
  if (!s || s === "-" || s === "—") return false;
  return /^[+-]?(?:Rp\.?|IDR|USD|\$|€)?\s*[\d.,]+\s*(?:%|Jt|M|B|K|Rb|T|x|days?|hari|bln|mo|yr)?$/i.test(s);
}

function isTotalTableRow(row: string[]): boolean {
  const first = (row[0] || "").toLowerCase();
  return /\b(total|jumlah|grand total|subtotal|net investment|total investasi)\b/.test(first);
}

function getVerificationMeta(badge?: VerificationBadge, dataVerified?: boolean): {
  label: string;
  dotColor: string;
  textColor: string;
  bgColor: string;
} {
  const effective: VerificationBadge = badge || (dataVerified ? "sql_verified" : "ai_synthesis");
  switch (effective) {
    case "sql_verified":
      return {
        label: "SQL Verified",
        dotColor: "#059669",
        textColor: "#047857",
        bgColor: "rgba(5, 150, 105, 0.10)",
      };
    case "catalog_grounded":
      return {
        label: "Catalog Grounded",
        dotColor: "#059669",
        textColor: "#047857",
        bgColor: "rgba(5, 150, 105, 0.10)",
      };
    case "doc_grounded":
      return {
        label: "Doc Grounded",
        dotColor: "#2563EB",
        textColor: "#1D4ED8",
        bgColor: "rgba(37, 99, 235, 0.10)",
      };
    case "ai_synthesis":
    default:
      return {
        label: "AI Synthesis",
        dotColor: "#71717A",
        textColor: "#52525B",
        bgColor: "rgba(113, 113, 122, 0.10)",
      };
  }
}

interface ParsedDiagram {
  direction: "LR" | "TD";
  layers: Array<Array<{ id: string; label: string; shape: "box" | "pill" | "db" | "decision" }>>;
  edges: Array<{ from: string; to: string; label?: string }>;
}

function cleanNodeToken(raw: string): { id: string; label?: string; shape?: "box" | "pill" | "db" | "decision" } {
  const s = raw.trim();
  let m = s.match(/^([A-Za-z0-9_]+)\s*\[\((.+?)\)\]$/);
  if (m) return { id: m[1], label: m[2].replace(/^"|"$/g, "").trim(), shape: "db" };
  m = s.match(/^([A-Za-z0-9_]+)\s*\(\((.+?)\)\)$/);
  if (m) return { id: m[1], label: m[2].replace(/^"|"$/g, "").trim(), shape: "pill" };
  m = s.match(/^([A-Za-z0-9_]+)\s*\{(.+?)\}$/);
  if (m) return { id: m[1], label: m[2].replace(/^"|"$/g, "").trim(), shape: "decision" };
  m = s.match(/^([A-Za-z0-9_]+)\s*\[(.+?)\]$/);
  if (m) return { id: m[1], label: m[2].replace(/^"|"$/g, "").trim(), shape: "box" };
  m = s.match(/^([A-Za-z0-9_]+)\s*\((.+?)\)$/);
  if (m) return { id: m[1], label: m[2].replace(/^"|"$/g, "").trim(), shape: "pill" };
  m = s.match(/^([A-Za-z0-9_]+)$/);
  if (m) return { id: m[1] };
  return { id: s.slice(0, 18), label: s };
}

function parseMermaidGraph(src?: string): ParsedDiagram | null {
  if (!src || !src.trim()) return null;
  const lines = src
    .split(/\r?\n|;/)
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("%%"));

  let direction: "LR" | "TD" = "LR";
  const nodesMap = new Map<string, { id: string; label: string; shape: "box" | "pill" | "db" | "decision" }>();
  const edges: Array<{ from: string; to: string; label?: string }> = [];

  const registerNode = (token: string) => {
    const parsed = cleanNodeToken(token);
    if (!parsed.id || parsed.id === "end" || parsed.id.startsWith("subgraph")) return null;
    const prev = nodesMap.get(parsed.id);
    if (prev) {
      if (parsed.label && prev.label === prev.id) prev.label = parsed.label;
      if (parsed.shape) prev.shape = parsed.shape;
    } else {
      nodesMap.set(parsed.id, {
        id: parsed.id,
        label: parsed.label || parsed.id.replace(/_/g, " "),
        shape: parsed.shape || "box",
      });
    }
    return parsed.id;
  };

  for (const line of lines) {
    const dirMatch = line.match(/^(?:graph|flowchart)\s+(LR|RL|TD|TB)/i);
    if (dirMatch) {
      direction = dirMatch[1].toUpperCase() === "TD" || dirMatch[1].toUpperCase() === "TB" ? "TD" : "LR";
      continue;
    }
    if (/^(subgraph|end|style|classDef|class|linkStyle|click)\b/i.test(line)) continue;

    // Edge pattern: A -->|label| B  or A --> B  or A -.-> B
    const edgeMatch = line.match(/^(.+?)\s*(?:--+>?|==+>|-\.+->|---|->)\s*(?:\|([^|]+)\|)?\s*(.+)$/);
    if (edgeMatch) {
      const fromId = registerNode(edgeMatch[1]);
      const toId = registerNode(edgeMatch[3]);
      if (fromId && toId) {
        edges.push({ from: fromId, to: toId, label: edgeMatch[2]?.trim() });
      }
      continue;
    }

    // Standalone node declaration
    if (/^[A-Za-z0-9_]+\s*[\[\(\{]/.test(line)) {
      registerNode(line);
    }
  }

  if (nodesMap.size === 0) return null;

  // Build topological layers using BFS from roots
  const inDeg = new Map<string, number>();
  const adj = new Map<string, string[]>();
  nodesMap.forEach((_, id) => {
    inDeg.set(id, 0);
    adj.set(id, []);
  });
  edges.forEach((e) => {
    if (adj.has(e.from) && inDeg.has(e.to)) {
      adj.get(e.from)!.push(e.to);
      inDeg.set(e.to, (inDeg.get(e.to) || 0) + 1);
    }
  });

  const depth = new Map<string, number>();
  const queue: string[] = [];
  nodesMap.forEach((_, id) => {
    if ((inDeg.get(id) || 0) === 0) {
      depth.set(id, 0);
      queue.push(id);
    }
  });
  if (queue.length === 0) {
    const first = Array.from(nodesMap.keys())[0];
    depth.set(first, 0);
    queue.push(first);
  }

  const visitedCount = new Map<string, number>();
  while (queue.length > 0) {
    const curr = queue.shift()!;
    const cd = depth.get(curr) || 0;
    for (const nxt of adj.get(curr) || []) {
      const vc = visitedCount.get(nxt) || 0;
      if (vc > 3) continue;
      visitedCount.set(nxt, vc + 1);
      const prevD = depth.get(nxt) ?? -1;
      if (cd + 1 > prevD && cd + 1 <= 5) {
        depth.set(nxt, cd + 1);
        queue.push(nxt);
      }
    }
  }
  nodesMap.forEach((_, id) => {
    if (!depth.has(id)) depth.set(id, 0);
  });

  const grouped = new Map<number, Array<{ id: string; label: string; shape: "box" | "pill" | "db" | "decision" }>>();
  nodesMap.forEach((node, id) => {
    const d = depth.get(id) || 0;
    if (!grouped.has(d)) grouped.set(d, []);
    grouped.get(d)!.push(node);
  });

  const layers = Array.from(grouped.keys())
    .sort((a, b) => a - b)
    .map((k) => grouped.get(k)!);

  return { direction, layers, edges };
}

function makeStarterSlide(layout: SlideLayoutType, actionTitle: string, nextNum: number): DeckSlide {
  return {
    slide_number: nextNum,
    layout,
    action_title: actionTitle,
    subtitle: layout === "section_divider" || layout === "cover" ? "Executive overview and supporting evidence" : "",
    kicker: LAYOUT_LABELS[layout] || "Executive Slide",
    key_metric_label: layout === "commercial_pricing" ? "Total investment" : "Primary outcome",
    key_metric_value: layout === "commercial_pricing" ? "Rp 0" : "On track",
    bullets:
      layout === "cover" || layout === "section_divider"
        ? []
        : [
            "**Key finding:** Summarize the primary verified insight clearly.",
            "**Business impact:** Quantify upside, savings, or risk mitigation.",
            "**Next step:** Specify owner and decision required.",
          ],
    kpi_cards:
      layout === "kpi_grid"
        ? [
            { label: "Metric 1", value: "0", delta: "Baseline" },
            { label: "Metric 2", value: "0%", delta: "Target" },
            { label: "Metric 3", value: "0", delta: "Est." },
          ]
        : [],
    chart_type: layout === "chart_insight" ? "bar" : "none",
    chart_title: layout === "chart_insight" ? "Performance comparison" : "",
    chart_unit: "",
    chart_series:
      layout === "chart_insight"
        ? [
            { label: "Q1", value: 42 },
            { label: "Q2", value: 58 },
            { label: "Q3", value: 74 },
          ]
        : [],
    table_headers:
      layout === "data_table" || layout === "commercial_pricing"
        ? ["Item", "Scope", "Qty", "Value (Rp)"]
        : [],
    table_rows:
      layout === "data_table" || layout === "commercial_pricing"
        ? [
            ["Core Platform", "Annual license", "1", "Rp 120.000.000"],
            ["Implementation", "Onboarding & setup", "1", "Rp 35.000.000"],
            ["Total", "Year 1 commitment", "2", "Rp 155.000.000"],
          ]
        : [],
    left_column:
      layout === "comparison_split"
        ? { title: "Current state", items: ["Fragmented manual workflow", "Delayed reporting cycle"] }
        : {},
    right_column:
      layout === "comparison_split"
        ? { title: "Recommended state", items: ["Unified automated pipeline", "Real-time verified output"] }
        : {},
    timeline_items:
      layout === "timeline_roadmap"
        ? [
            { phase: "Phase 1 (Days 1–30)", owner: "Core Team", milestone: "Discovery, baseline & setup" },
            { phase: "Phase 2 (Days 31–60)", owner: "Operations", milestone: "Pilot rollout & validation" },
            { phase: "Phase 3 (Days 61–90)", owner: "Leadership", milestone: "Scale-up & KPI review" },
          ]
        : [],
    process_steps:
      layout === "process_chevron" || layout === "process_architecture"
        ? [
            { step: "01", title: "Ingest", owner: "Data Team", detail: "Consolidate source inputs" },
            { step: "02", title: "Validate", owner: "Analytics", detail: "Reconcile figures & rules" },
            { step: "03", title: "Execute", owner: "Operations", detail: "Deliver target workflow" },
            { step: "04", title: "Measure", owner: "Leadership", detail: "Track outcomes & ROI" },
          ]
        : [],
    matrix_quadrants:
      layout === "matrix_2x2"
        ? [
            { label: "Quick wins", tone: "emerald", items: ["High impact, low effort initiative"] },
            { label: "Strategic bets", tone: "blue", items: ["High impact, phased investment"] },
            { label: "Fill-ins", tone: "slate", items: ["Incremental operational tweak"] },
            { label: "Deprioritize", tone: "rose", items: ["Low return, high complexity"] },
          ]
        : [],
    decision_items:
      layout === "executive_takeaways"
        ? [
            { decision: "Approve Phase 1 kickoff budget", owner: "Sponsor", deadline: "Week 1", impact: "Unlocks pilot" },
            { decision: "Confirm cross-functional working team", owner: "Ops Lead", deadline: "Week 2", impact: "Protects timeline" },
          ]
        : [],
    mermaid_diagram:
      layout === "architecture_diagram"
        ? "graph LR\nA[Data Sources] --> B[Core Engine]\nB --> C[Analytics Layer]\nC --> D[Executive Output]"
        : "",
    hero_image_data_url: "",
    hero_image_prompt:
      layout === "hero_visual_split" || layout === "cover" || layout === "section_divider"
        ? actionTitle
        : "",
    hero_image_style: "cinematic_photo",
    visual_caption: layout === "hero_visual_split" ? "Enterprise platform architecture" : "",
    pricing_tiers:
      layout === "pricing_tiers"
        ? [
            {
              name: "Foundation",
              price: "Rp 85 Jt",
              period: "/ year",
              badge: "",
              highlighted: false,
              ideal_for: "Department pilots & core teams",
              features: ["Core analytics workspace", "Standard integrations", "Business hours SLA"],
            },
            {
              name: "Enterprise",
              price: "Rp 195 Jt",
              period: "/ year",
              badge: "Recommended",
              highlighted: true,
              ideal_for: "Multi-unit enterprise rollouts",
              features: ["Unlimited executive workspaces", "SSO & governance controls", "Dedicated solution architect", "99.9% uptime SLA"],
            },
            {
              name: "Strategic",
              price: "Custom",
              period: "annual",
              badge: "",
              highlighted: false,
              ideal_for: "Regulated & sovereign deployments",
              features: ["Private VPC or on-premise", "Custom security review", "24/7 priority support"],
            },
          ]
        : [],
    case_study:
      layout === "case_study_spotlight"
        ? {
            client: "Regional Enterprise Client",
            industry: "Financial Services",
            challenge: "Fragmented reporting workflows caused 3-week delays in board review preparation.",
            solution: "Deployed unified data-to-deck pipeline with automated reconciliation and governance.",
            quote: "Board preparation time dropped dramatically while audit confidence reached an all-time high.",
            metrics: [
              { label: "Cycle time reduction", value: "-68%" },
              { label: "Annual cost savings", value: "Rp 4.2 M" },
              { label: "Payback period", value: "5 months" },
            ],
          }
        : undefined,
    agenda_items:
      layout === "agenda_navigator"
        ? [
            { number: "01", title: "Executive Context", subtitle: "Current performance & key priorities", duration: "10 min" },
            { number: "02", title: "Market & Data Insights", subtitle: "Verified findings from operational data", duration: "15 min" },
            { number: "03", title: "Proposed Architecture", subtitle: "Target operating model & safeguards", duration: "15 min" },
            { number: "04", title: "Commercial Investment", subtitle: "Tiered pricing & ROI outlook", duration: "10 min" },
            { number: "05", title: "Implementation Roadmap", subtitle: "90-day milestones & owners", duration: "10 min" },
            { number: "06", title: "Decisions & Next Steps", subtitle: "Approvals required to kick off", duration: "5 min" },
          ]
        : [],
    speaker_notes: "",
    data_verified: false,
    source_note: "Draft slide",
    takeaway_callout: "",
    verification_badge: "ai_synthesis",
  };
}

function renumberSlides(list: DeckSlide[]): DeckSlide[] {
  return list.map((s, idx) => ({ ...s, slide_number: idx + 1 }));
}

function cloneSlide(slide: DeckSlide): DeckSlide {
  return JSON.parse(JSON.stringify(slide)) as DeckSlide;
}

function safeSlug(text: string): string {
  return (text || "presentation")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 48) || "presentation";
}

/* -------------------------------------------------------------------------- */
/* Left Filmstrip Miniature Layout-Skeleton Thumbnail                         */
/* -------------------------------------------------------------------------- */
function SlideThumbnailSkeleton({
  slide,
  theme,
  accent,
}: {
  slide: DeckSlide;
  theme: ThemePalette;
  accent: string;
}) {
  const isCover = slide.layout === "cover";
  const isDivider = slide.layout === "section_divider";
  const bg = isCover || isDivider ? theme.coverBg : theme.bg;
  const lineMuted = isCover || isDivider ? "rgba(255,255,255,0.28)" : theme.borderStrong;
  const blockBg = isCover || isDivider ? "rgba(255,255,255,0.12)" : theme.subtleBg;

  return (
    <div
      className="w-full aspect-[16/9] rounded-[6px] overflow-hidden relative flex flex-col p-1.5"
      style={{
        background: bg,
        border: `1px solid ${theme.borderStrong}`,
      }}
    >
      {/* Top accent hairline for non-cover */}
      {!isCover && !isDivider && (
        <div className="flex items-center justify-between gap-1 mb-1">
          <div className="h-[3px] w-3/4 rounded-full" style={{ background: theme.ink, opacity: 0.72 }} />
          <div className="h-[3px] w-2 rounded-full" style={{ background: accent }} />
        </div>
      )}

      {isCover && (
        <div className="flex-1 flex flex-col justify-center gap-1 pl-1 relative z-10">
          {slide.hero_image_data_url && (
            <>
              <img
                src={slide.hero_image_data_url}
                alt=""
                className="pointer-events-none absolute -inset-1.5 w-[calc(100%+12px)] h-[calc(100%+12px)] object-cover opacity-55 -z-10"
              />
              <div
                className="pointer-events-none absolute -inset-1.5 -z-10"
                style={{ background: "linear-gradient(105deg, rgba(10,12,15,0.88) 0%, rgba(10,12,15,0.45) 100%)" }}
              />
            </>
          )}
          <div className="h-[2.5px] w-6 rounded-full" style={{ background: accent }} />
          <div className="h-[4px] w-4/5 rounded-full bg-white/85" />
          <div className="h-[3px] w-3/5 rounded-full bg-white/40" />
          <div className="mt-1 grid grid-cols-3 gap-1 w-4/5">
            <div className="h-2.5 rounded-[2px] bg-white/10" />
            <div className="h-2.5 rounded-[2px] bg-white/10" />
            <div className="h-2.5 rounded-[2px] bg-white/10" />
          </div>
        </div>
      )}

      {isDivider && (
        <div className="flex-1 flex items-center gap-1.5 pl-1 relative z-10">
          {slide.hero_image_data_url && (
            <>
              <img
                src={slide.hero_image_data_url}
                alt=""
                className="pointer-events-none absolute -inset-1.5 w-[calc(100%+12px)] h-[calc(100%+12px)] object-cover opacity-50 -z-10"
              />
              <div
                className="pointer-events-none absolute -inset-1.5 -z-10"
                style={{ background: "rgba(10,12,15,0.68)" }}
              />
            </>
          )}
          <span className="text-[11px] font-semibold tabular-nums leading-none" style={{ color: accent }}>
            {String(slide.slide_number).padStart(2, "0")}
          </span>
          <div className="flex-1 space-y-1">
            <div className="h-[3.5px] w-4/5 rounded-full bg-white/85" />
            <div className="h-[2px] w-1/2 rounded-full bg-white/35" />
          </div>
        </div>
      )}

      {slide.layout === "hero_visual_split" && (
        <div className="flex-1 grid grid-cols-[1.08fr_1fr] gap-1 items-stretch">
          <div
            className="rounded-[2px] overflow-hidden relative"
            style={{ background: theme.coverBg }}
          >
            {slide.hero_image_data_url ? (
              <img src={slide.hero_image_data_url} alt="" className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full flex items-center justify-center opacity-50">
                <div className="h-3 w-3 rounded-sm" style={{ background: accent }} />
              </div>
            )}
          </div>
          <div className="flex flex-col justify-center gap-1 px-0.5">
            <div className="h-[3px] w-3/4 rounded-full" style={{ background: theme.ink, opacity: 0.78 }} />
            <div className="h-[2px] w-full rounded-full" style={{ background: lineMuted }} />
            <div className="h-[2px] w-5/6 rounded-full" style={{ background: lineMuted }} />
            <div className="h-[4px] w-1/2 rounded-[2px] mt-0.5" style={{ background: `${accent}44` }} />
          </div>
        </div>
      )}

      {slide.layout === "pricing_tiers" && (
        <div className="flex-1 grid grid-cols-3 gap-1 items-stretch">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="rounded-[2px] p-0.5 flex flex-col justify-between"
              style={{
                background: i === 1 ? `${accent}18` : blockBg,
                border: `1px solid ${i === 1 ? accent : theme.border}`,
              }}
            >
              <div className="h-[2.5px] w-2/3 rounded-full" style={{ background: i === 1 ? accent : theme.ink, opacity: 0.72 }} />
              <div className="h-[3.5px] w-3/4 rounded-full" style={{ background: theme.ink, opacity: 0.85 }} />
              <div className="space-y-[1.5px]">
                <div className="h-[1.5px] w-full rounded-full" style={{ background: lineMuted }} />
                <div className="h-[1.5px] w-4/5 rounded-full" style={{ background: lineMuted }} />
              </div>
            </div>
          ))}
        </div>
      )}

      {slide.layout === "case_study_spotlight" && (
        <div className="flex-1 flex flex-col gap-1">
          <div className="grid grid-cols-2 gap-1 flex-1">
            <div className="rounded-[2px] p-0.5 space-y-[2px]" style={{ background: blockBg }}>
              <div className="h-[2px] w-1/2 rounded-full" style={{ background: theme.muted }} />
              <div className="h-[1.5px] w-full rounded-full" style={{ background: lineMuted }} />
            </div>
            <div className="rounded-[2px] p-0.5 space-y-[2px]" style={{ background: `${accent}18`, border: `1px solid ${accent}44` }}>
              <div className="h-[2px] w-1/2 rounded-full" style={{ background: accent }} />
              <div className="h-[1.5px] w-full rounded-full" style={{ background: lineMuted }} />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-0.5 h-2.5">
            {[0, 1, 2].map((i) => (
              <div key={i} className="rounded-[1.5px]" style={{ background: i === 0 ? accent : theme.coverBg, opacity: 0.78 }} />
            ))}
          </div>
        </div>
      )}

      {slide.layout === "agenda_navigator" && (
        <div className="flex-1 grid grid-cols-2 grid-rows-3 gap-0.5">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="rounded-[1.5px] px-0.5 flex items-center gap-0.5" style={{ background: blockBg }}>
              <span className="h-[2.5px] w-[2.5px] rounded-full shrink-0" style={{ background: i === 0 ? accent : theme.muted }} />
              <div className="h-[1.5px] flex-1 rounded-full" style={{ background: lineMuted }} />
            </div>
          ))}
        </div>
      )}

      {slide.layout === "kpi_grid" && (
        <div className="flex-1 flex flex-col gap-1">
          <div className="grid grid-cols-3 gap-1 flex-1">
            {[0, 1, 2].map((i) => (
              <div key={i} className="rounded-[2px] p-1 flex flex-col justify-center gap-0.5" style={{ background: blockBg }}>
                <div className="h-[3.5px] w-3/4 rounded-full" style={{ background: i === 0 ? accent : theme.ink, opacity: 0.75 }} />
                <div className="h-[1.5px] w-1/2 rounded-full" style={{ background: lineMuted }} />
              </div>
            ))}
          </div>
          <div className="h-[2px] w-5/6 rounded-full" style={{ background: lineMuted }} />
        </div>
      )}

      {slide.layout === "chart_insight" && (
        <div className="flex-1 grid grid-cols-[1.45fr_1fr] gap-1 items-end">
          <div className="h-full rounded-[2px] p-1 flex items-end gap-[2px]" style={{ background: blockBg }}>
            <div className="flex-1 rounded-t-[1px] h-[42%]" style={{ background: theme.chartMutedBar }} />
            <div className="flex-1 rounded-t-[1px] h-[68%]" style={{ background: theme.chartMutedBar }} />
            <div className="flex-1 rounded-t-[1px] h-[90%]" style={{ background: accent }} />
            <div className="flex-1 rounded-t-[1px] h-[54%]" style={{ background: theme.chartMutedBar }} />
          </div>
          <div className="h-full flex flex-col justify-center gap-1">
            <div className="h-[6px] w-full rounded-[2px]" style={{ background: `${accent}26` }} />
            <div className="h-[2px] w-full rounded-full" style={{ background: lineMuted }} />
            <div className="h-[2px] w-4/5 rounded-full" style={{ background: lineMuted }} />
            <div className="h-[2px] w-3/4 rounded-full" style={{ background: lineMuted }} />
          </div>
        </div>
      )}

      {slide.layout === "comparison_split" && (
        <div className="flex-1 grid grid-cols-2 gap-1.5 relative">
          <div className="rounded-[2px] p-1 space-y-1" style={{ background: blockBg }}>
            <div className="h-[2px] w-2/3 rounded-full" style={{ background: lineMuted }} />
            <div className="h-[1.5px] w-full rounded-full" style={{ background: lineMuted }} />
            <div className="h-[1.5px] w-4/5 rounded-full" style={{ background: lineMuted }} />
          </div>
          <div
            className="rounded-[2px] p-1 space-y-1"
            style={{ background: `${accent}18`, border: `1px solid ${accent}55` }}
          >
            <div className="h-[2px] w-2/3 rounded-full" style={{ background: accent }} />
            <div className="h-[1.5px] w-full rounded-full" style={{ background: lineMuted }} />
            <div className="h-[1.5px] w-4/5 rounded-full" style={{ background: lineMuted }} />
          </div>
        </div>
      )}

      {(slide.layout === "data_table" || slide.layout === "commercial_pricing") && (
        <div className="flex-1 flex flex-col gap-[2px] justify-center">
          <div className="h-[4px] w-full rounded-[1px]" style={{ background: theme.coverBg }} />
          {[0, 1, 2].map((r) => (
            <div key={r} className="grid grid-cols-4 gap-[2px]">
              {[0, 1, 2, 3].map((c) => (
                <div
                  key={c}
                  className="h-[3px] rounded-[1px]"
                  style={{
                    background: r === 2 && c === 3 ? accent : blockBg,
                    opacity: r === 2 ? 0.9 : 0.7,
                  }}
                />
              ))}
            </div>
          ))}
        </div>
      )}

      {(slide.layout === "process_chevron" ||
        (slide.layout === "process_architecture" && !slide.mermaid_diagram)) && (
        <div className="flex-1 flex flex-col gap-1 justify-center">
          <div className="grid grid-cols-3 gap-0.5">
            {[0, 1, 2].map((i) => (
              <div
                key={i}
                className="h-3"
                style={{
                  background: i === 0 ? theme.coverBg : i === 2 ? accent : theme.chartSecondary,
                  clipPath: "polygon(0 0, 82% 0, 100% 50%, 82% 100%, 0 100%, 16% 50%)",
                }}
              />
            ))}
          </div>
          <div className="grid grid-cols-3 gap-0.5">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-3 rounded-[2px]" style={{ background: blockBg }} />
            ))}
          </div>
        </div>
      )}

      {(slide.layout === "architecture_diagram" ||
        (slide.layout === "process_architecture" && Boolean(slide.mermaid_diagram))) && (
        <div className="flex-1 flex items-center justify-between gap-1 px-0.5">
          <div className="w-[26%] h-4 rounded-[2px]" style={{ background: blockBg, border: `1px solid ${theme.borderStrong}` }} />
          <div className="h-[1px] w-2" style={{ background: accent }} />
          <div className="w-[30%] flex flex-col gap-0.5">
            <div className="h-2.5 rounded-[2px]" style={{ background: `${accent}26`, border: `1px solid ${accent}80` }} />
            <div className="h-2.5 rounded-[2px]" style={{ background: blockBg, border: `1px solid ${theme.borderStrong}` }} />
          </div>
          <div className="h-[1px] w-2" style={{ background: accent }} />
          <div className="w-[26%] h-4 rounded-[2px]" style={{ background: theme.coverBg }} />
        </div>
      )}

      {slide.layout === "timeline_roadmap" && (
        <div className="flex-1 flex flex-col justify-center gap-1.5 px-0.5">
          <div className="relative flex items-center justify-between">
            <div className="absolute left-0 right-0 h-[1.5px]" style={{ background: theme.borderStrong }} />
            {[0, 1, 2].map((i) => (
              <div
                key={i}
                className="relative z-10 h-2 w-2 rounded-full"
                style={{ background: i === 2 ? accent : theme.coverBg }}
              />
            ))}
          </div>
          <div className="grid grid-cols-3 gap-1">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-3 rounded-[2px]" style={{ background: blockBg }} />
            ))}
          </div>
        </div>
      )}

      {slide.layout === "matrix_2x2" && (
        <div className="flex-1 grid grid-cols-2 grid-rows-2 gap-0.5">
          {[accent, "#2563EB", "#94A3B8", "#E11D48"].map((c, i) => (
            <div key={i} className="rounded-[2px] p-0.5 flex items-start" style={{ background: blockBg }}>
              <span className="h-1 w-1 rounded-full" style={{ background: c }} />
            </div>
          ))}
        </div>
      )}

      {slide.layout === "executive_takeaways" && (
        <div className="flex-1 flex flex-col justify-center gap-1">
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex items-center gap-1">
              <span className="text-[5px] font-semibold tabular-nums" style={{ color: accent }}>
                0{i + 1}
              </span>
              <div className="h-[3px] flex-1 rounded-full" style={{ background: blockBg }} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Structured Architecture Topology (Parsed from Mermaid)                     */
/* -------------------------------------------------------------------------- */
function ArchitectureTopology({
  slide,
  theme,
  accent,
}: {
  slide: DeckSlide;
  theme: ThemePalette;
  accent: string;
}) {
  const parsed = useMemo(() => parseMermaidGraph(slide.mermaid_diagram), [slide.mermaid_diagram]);

  if (!parsed || parsed.layers.length === 0) {
    // Graceful fallback to process_steps or timeline_items
    const steps =
      slide.process_steps && slide.process_steps.length > 0
        ? slide.process_steps
        : (slide.timeline_items || []).map((t, idx) => ({
            step: String(idx + 1).padStart(2, "0"),
            title: t.phase,
            owner: t.owner,
            detail: t.milestone,
          }));

    if (steps.length > 0) {
      return (
        <div className="flex flex-wrap items-center justify-center gap-2.5 h-full py-2">
          {steps.slice(0, 5).map((st, idx) => (
            <React.Fragment key={idx}>
              <div
                className="flex-1 min-w-[115px] max-w-[180px] rounded-xl p-3 flex flex-col gap-1"
                style={{
                  background: idx === steps.length - 1 ? theme.coverBg : theme.cardBg,
                  color: idx === steps.length - 1 ? theme.coverInk : theme.ink,
                  border: `1px solid ${idx === 1 ? accent : theme.border}`,
                }}
              >
                <span
                  className="text-[10px] font-semibold tabular-nums"
                  style={{ color: idx === steps.length - 1 ? accent : theme.muted }}
                >
                  {st.step || String(idx + 1).padStart(2, "0")}
                </span>
                <div className="text-[12px] font-semibold leading-snug">{st.title}</div>
                {st.detail && (
                  <p
                    className="text-[10.5px] leading-snug line-clamp-3"
                    style={{ color: idx === steps.length - 1 ? theme.coverMuted : theme.secondaryInk }}
                  >
                    {st.detail}
                  </p>
                )}
                {st.owner && (
                  <span
                    className="mt-1 self-start rounded px-1.5 py-0.5 text-[9.5px] font-medium"
                    style={{
                      background: idx === steps.length - 1 ? "rgba(255,255,255,0.12)" : theme.subtleBg,
                      color: idx === steps.length - 1 ? "#FFFFFF" : theme.muted,
                    }}
                  >
                    {st.owner}
                  </span>
                )}
              </div>
              {idx < steps.slice(0, 5).length - 1 && (
                <ArrowRight className="h-4 w-4 shrink-0" style={{ color: accent }} />
              )}
            </React.Fragment>
          ))}
        </div>
      );
    }

    return (
      <div className="grid grid-cols-2 md:grid-cols-3 gap-3 items-center h-full">
        {slide.bullets.slice(0, 6).map((b, i) => (
          <div
            key={i}
            className="rounded-xl p-3 text-[11px] leading-snug"
            style={{ background: theme.cardBg, border: `1px solid ${theme.border}` }}
          >
            <div className="text-[10px] font-semibold tabular-nums mb-1" style={{ color: accent }}>
              Node 0{i + 1}
            </div>
            {renderBoldLead(b, theme.ink, theme.secondaryInk)}
          </div>
        ))}
      </div>
    );
  }

  const isHorizontal = parsed.direction === "LR";

  return (
    <div className="flex-1 flex flex-col justify-center gap-2 min-h-0 overflow-hidden">
      <div
        className={`flex ${isHorizontal ? "flex-row items-center justify-center" : "flex-col items-stretch justify-center"} gap-2 overflow-hidden`}
      >
        {parsed.layers.slice(0, 5).map((layer, li) => (
          <React.Fragment key={li}>
            <div
              className={`flex ${isHorizontal ? "flex-col justify-center" : "flex-row flex-wrap justify-center"} gap-2 flex-1 min-w-0`}
            >
              {layer.slice(0, 4).map((node) => {
                const isLastLayer = li === Math.min(parsed.layers.length, 5) - 1;
                const isDecision = node.shape === "decision";
                const isDb = node.shape === "db";
                return (
                  <div
                    key={node.id}
                    className={`rounded-xl px-3 py-2.5 text-center transition-colors ${
                      node.shape === "pill" ? "rounded-full" : "rounded-xl"
                    }`}
                    style={{
                      background: isLastLayer
                        ? theme.coverBg
                        : isDecision
                        ? `${accent}14`
                        : theme.cardBg,
                      border: `1px solid ${isDecision || isDb ? accent : theme.borderStrong}`,
                      color: isLastLayer ? theme.coverInk : theme.ink,
                    }}
                  >
                    <div className="text-[9.5px] font-mono tabular-nums opacity-60">
                      {isDb ? "Data store" : isDecision ? "Decision" : node.id}
                    </div>
                    <div className="text-[11px] font-semibold leading-tight mt-0.5 line-clamp-2">
                      {node.label}
                    </div>
                  </div>
                );
              })}
            </div>

            {li < Math.min(parsed.layers.length, 5) - 1 && (
              <div className="flex items-center justify-center shrink-0">
                <svg
                  width={isHorizontal ? "22" : "18"}
                  height={isHorizontal ? "18" : "16"}
                  viewBox="0 0 22 18"
                  className={isHorizontal ? "" : "rotate-90"}
                >
                  <line x1="1" y1="9" x2="17" y2="9" stroke={accent} strokeWidth="1.75" />
                  <polyline
                    points="12,4 18,9 12,14"
                    fill="none"
                    stroke={accent}
                    strokeWidth="1.75"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </div>
            )}
          </React.Fragment>
        ))}
      </div>

      {/* Subtle connection summary strip when edges have labels */}
      {parsed.edges.some((e) => e.label) && (
        <div className="flex flex-wrap items-center justify-center gap-1.5 pt-1">
          {parsed.edges
            .filter((e) => e.label)
            .slice(0, 4)
            .map((e, i) => (
              <span
                key={i}
                className="rounded-md px-2 py-0.5 text-[9.5px] font-medium"
                style={{ background: theme.subtleBg, color: theme.muted }}
              >
                {e.from} → {e.to}: {e.label}
              </span>
            ))}
        </div>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Main Chart Renderer — ALL 9 Types                                          */
/* -------------------------------------------------------------------------- */
function SlideChartView({
  slide,
  theme,
  accent,
}: {
  slide: DeckSlide;
  theme: ThemePalette;
  accent: string;
}) {
  const data = slide.chart_series || [];
  if (!data.length || slide.chart_type === "none") return null;

  const seriesNames = slide.series_names || [];
  const name1 = seriesNames[0] || slide.chart_unit || "Actual";
  const name2 = seriesNames[1] || "Target / Comparison";
  const name3 = seriesNames[2] || "Series 3";

  const hasSecondary = data.some((p) => p.secondary_value != null && Number.isFinite(Number(p.secondary_value)));
  const hasTertiary = data.some((p) => p.tertiary_value != null && Number.isFinite(Number(p.tertiary_value)));

  // Extra dynamic series dictionary keys (for stacked_bar)
  const dynamicSeriesKeys = useMemo(() => {
    const keys = new Set<string>();
    data.forEach((pt) => {
      if (pt.series && typeof pt.series === "object") {
        Object.keys(pt.series).forEach((k) => keys.add(k));
      }
    });
    return Array.from(keys);
  }, [data]);

  const highlightTarget = (slide.highlight_label || "").trim().toLowerCase();

  const tooltipStyle: React.CSSProperties = {
    backgroundColor: theme.tooltipBg,
    border: `1px solid ${theme.tooltipBorder}`,
    borderRadius: "10px",
    fontSize: "11px",
    color: theme.tooltipInk,
    boxShadow: "0 8px 24px -8px rgba(0,0,0,0.22)",
    padding: "6px 10px",
  };

  const axisTick = { fontSize: 10, fill: theme.muted };
  const labelTick = { fontSize: 10, fill: theme.secondaryInk };

  // Waterfall computed bridge data
  const waterfallData = useMemo(() => {
    let running = 0;
    return data.map((pt, idx) => {
      const val = Number(pt.value) || 0;
      const lbl = (pt.label || "").toLowerCase();
      const autoTotal =
        Boolean(pt.is_total) ||
        /\b(total|net|grand|akhir|awal|baseline|starting|ending)\b/.test(lbl) &&
          (idx === 0 || idx === data.length - 1);

      if (autoTotal) {
        if (idx === 0) running = val;
        return {
          label: pt.label,
          base: val >= 0 ? 0 : val,
          delta: Math.abs(val),
          rawDelta: val,
          runningTotal: idx === 0 ? val : running,
          kind: "total" as const,
        };
      }
      const prev = running;
      running += val;
      return {
        label: pt.label,
        base: val >= 0 ? prev : running,
        delta: Math.abs(val),
        rawDelta: val,
        runningTotal: running,
        kind: val >= 0 ? ("positive" as const) : ("negative" as const),
      };
    });
  }, [data]);

  // Combo dual-axis detection
  const useDualAxis = useMemo(() => {
    if (slide.chart_type !== "combo" || !hasSecondary) return false;
    const max1 = Math.max(...data.map((d) => Math.abs(Number(d.value) || 0)), 1);
    const max2 = Math.max(...data.map((d) => Math.abs(Number(d.secondary_value) || 0)), 1);
    return max1 / max2 > 6 || max2 / max1 > 6;
  }, [slide.chart_type, hasSecondary, data]);

  // Stacked data normalized
  const stackedData = useMemo(() => {
    if (dynamicSeriesKeys.length === 0) return data;
    return data.map((pt) => {
      const row: Record<string, string | number> = { label: pt.label };
      dynamicSeriesKeys.forEach((k) => {
        row[k] = Number(pt.series?.[k] ?? 0);
      });
      return row;
    });
  }, [data, dynamicSeriesKeys]);

  // 1. DONUT with center hero total & side legend with % share
  if (slide.chart_type === "donut") {
    const total = data.reduce((acc, d) => acc + Math.max(0, Number(d.value) || 0), 0);
    const palette = [accent, theme.chartSecondary, theme.chartTertiary, "#D97706", "#64748B", "#BE123C"];
    return (
      <div className="grid grid-cols-[1.15fr_1fr] gap-2 h-full items-center min-h-0">
        <div className="relative h-full min-h-[140px]">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={data}
                dataKey="value"
                nameKey="label"
                innerRadius="58%"
                outerRadius="86%"
                paddingAngle={2}
                stroke={theme.cardBg}
                strokeWidth={2}
              >
                {data.map((pt, i) => {
                  const isFocus = highlightTarget && pt.label.toLowerCase().includes(highlightTarget);
                  const fill = isFocus ? accent : palette[i % palette.length];
                  return (
                    <Cell
                      key={i}
                      fill={fill}
                      fillOpacity={highlightTarget && !isFocus ? 0.38 : 1}
                    />
                  );
                })}
              </Pie>
              <Tooltip
                contentStyle={tooltipStyle}
                formatter={(val: unknown) => [
                  `${formatExactValue(val, slide.chart_unit, slide.chart_number_format)} (${
                    total > 0 ? ((Number(val) / total) * 100).toFixed(1) : "0"
                  }%)`,
                  name1,
                ]}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-[9.5px] font-medium" style={{ color: theme.muted }}>
              Total
            </span>
            <span className="text-[13px] font-semibold tabular-nums leading-tight" style={{ color: theme.ink }}>
              {formatAxisTick(total, slide.chart_unit, slide.chart_number_format)}
            </span>
          </div>
        </div>

        <div className="flex flex-col justify-center gap-1.5 pr-1 overflow-y-auto max-h-full">
          {data.slice(0, 6).map((pt, i) => {
            const pct = total > 0 ? (Math.max(0, Number(pt.value) || 0) / total) * 100 : 0;
            const color = palette[i % palette.length];
            return (
              <div key={i} className="flex items-center justify-between gap-2 text-[10.5px]">
                <div className="flex items-center gap-1.5 min-w-0">
                  <span
                    className="h-2 w-2 rounded-full shrink-0"
                    style={{ backgroundColor: color }}
                  />
                  <span className="truncate" style={{ color: theme.secondaryInk }}>
                    {pt.label}
                  </span>
                </div>
                <span className="font-mono tabular-nums font-medium shrink-0" style={{ color: theme.ink }}>
                  {pct.toFixed(0)}%
                </span>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  // 2. WATERFALL BRIDGE
  if (slide.chart_type === "waterfall") {
    return (
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={waterfallData} margin={{ top: 10, right: 12, left: 2, bottom: 2 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={theme.border} vertical={false} />
          <XAxis dataKey="label" tick={axisTick} axisLine={{ stroke: theme.border }} tickLine={false} />
          <YAxis
            tick={axisTick}
            width={52}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v: unknown) => formatAxisTick(v, slide.chart_unit, slide.chart_number_format)}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            content={({ active, payload }) => {
              if (!active || !payload || !payload.length) return null;
              const entry = (payload.find((p) => p.dataKey === "delta") || payload[0]) as {
                payload?: { label?: string; rawDelta?: number; runningTotal?: number; kind?: string };
              };
              const d = entry?.payload;
              if (!d) return null;
              const raw = d.rawDelta ?? 0;
              const prefix = d.kind === "positive" ? "+" : "";
              return (
                <div style={tooltipStyle}>
                  <div className="font-semibold mb-0.5">{d.label}</div>
                  <div className="font-mono tabular-nums">
                    {d.kind === "total" ? "Total: " : "Delta: "}
                    <span
                      style={{
                        color:
                          d.kind === "positive"
                            ? "#059669"
                            : d.kind === "negative"
                            ? "#E11D48"
                            : theme.tooltipInk,
                      }}
                    >
                      {prefix}
                      {formatExactValue(raw, slide.chart_unit, slide.chart_number_format)}
                    </span>
                  </div>
                  {d.kind !== "total" && (
                    <div className="text-[10px] font-mono tabular-nums opacity-75 mt-0.5">
                      Running: {formatAxisTick(d.runningTotal ?? raw, slide.chart_unit, slide.chart_number_format)}
                    </div>
                  )}
                </div>
              );
            }}
          />
          <Bar dataKey="base" stackId="wf" fill="transparent" isAnimationActive={false} />
          <Bar dataKey="delta" stackId="wf" radius={[3, 3, 3, 3]}>
            {waterfallData.map((entry, idx) => (
              <Cell
                key={idx}
                fill={
                  entry.kind === "total"
                    ? theme.isDark
                      ? "#E4E4E7"
                      : "#18181B"
                    : entry.kind === "positive"
                    ? "#059669"
                    : "#E11D48"
                }
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    );
  }

  // 3. COMBO (ComposedChart: Bar + Line)
  if (slide.chart_type === "combo") {
    return (
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 10, right: useDualAxis ? 8 : 12, left: 2, bottom: 2 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={theme.border} vertical={false} />
          <XAxis dataKey="label" tick={axisTick} axisLine={{ stroke: theme.border }} tickLine={false} />
          <YAxis
            yAxisId="left"
            tick={axisTick}
            width={50}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v: unknown) => formatAxisTick(v, slide.chart_unit, slide.chart_number_format)}
          />
          {useDualAxis && (
            <YAxis
              yAxisId="right"
              orientation="right"
              tick={axisTick}
              width={40}
              axisLine={false}
              tickLine={false}
              tickFormatter={(v: unknown) => formatAxisTick(v, "%")}
            />
          )}
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(val: unknown, name: unknown) => [
              formatExactValue(
                val,
                useDualAxis && String(name) === name2 ? "%" : slide.chart_unit,
                slide.chart_number_format
              ),
              String(name ?? name1),
            ]}
          />
          <Legend wrapperStyle={{ fontSize: 10, color: theme.muted, paddingTop: 2 }} iconType="circle" iconSize={7} />
          <Bar yAxisId="left" dataKey="value" name={name1} radius={[3, 3, 0, 0]} maxBarSize={38}>
            {data.map((pt, i) => {
              const isFocus = !highlightTarget || pt.label.toLowerCase().includes(highlightTarget);
              return <Cell key={i} fill={isFocus ? accent : theme.chartMutedBar} />;
            })}
          </Bar>
          {hasSecondary && (
            <Line
              yAxisId={useDualAxis ? "right" : "left"}
              type="monotone"
              dataKey="secondary_value"
              name={name2}
              stroke={theme.chartSecondary}
              strokeWidth={2.25}
              dot={{ r: 3, fill: theme.chartSecondary, strokeWidth: 0 }}
              activeDot={{ r: 5 }}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    );
  }

  // 4. STACKED BAR
  if (slide.chart_type === "stacked_bar") {
    const stackPalette = [accent, theme.chartSecondary, theme.chartTertiary, "#D97706", "#64748B"];
    return (
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={stackedData} margin={{ top: 10, right: 12, left: 2, bottom: 2 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={theme.border} vertical={false} />
          <XAxis dataKey="label" tick={axisTick} axisLine={{ stroke: theme.border }} tickLine={false} />
          <YAxis
            tick={axisTick}
            width={50}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v: unknown) => formatAxisTick(v, slide.chart_unit, slide.chart_number_format)}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(val: unknown, name: unknown) => [
              formatExactValue(val, slide.chart_unit, slide.chart_number_format),
              String(name ?? ""),
            ]}
          />
          <Legend wrapperStyle={{ fontSize: 10, color: theme.muted }} iconType="circle" iconSize={7} />
          {dynamicSeriesKeys.length > 0 ? (
            dynamicSeriesKeys.map((k, i) => (
              <Bar
                key={k}
                dataKey={k}
                name={k}
                stackId="a"
                fill={stackPalette[i % stackPalette.length]}
                radius={i === dynamicSeriesKeys.length - 1 ? [3, 3, 0, 0] : [0, 0, 0, 0]}
              />
            ))
          ) : (
            <>
              <Bar dataKey="value" name={name1} stackId="a" fill={accent} radius={!hasSecondary && !hasTertiary ? [3, 3, 0, 0] : [0, 0, 0, 0]} />
              {hasSecondary && (
                <Bar
                  dataKey="secondary_value"
                  name={name2}
                  stackId="a"
                  fill={theme.chartSecondary}
                  radius={!hasTertiary ? [3, 3, 0, 0] : [0, 0, 0, 0]}
                />
              )}
              {hasTertiary && (
                <Bar dataKey="tertiary_value" name={name3} stackId="a" fill={theme.chartTertiary} radius={[3, 3, 0, 0]} />
              )}
            </>
          )}
        </BarChart>
      </ResponsiveContainer>
    );
  }

  // 5. LINE TREND
  if (slide.chart_type === "line") {
    return (
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 10, right: 16, left: 2, bottom: 2 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={theme.border} vertical={false} />
          <XAxis dataKey="label" tick={axisTick} axisLine={{ stroke: theme.border }} tickLine={false} />
          <YAxis
            tick={axisTick}
            width={50}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v: unknown) => formatAxisTick(v, slide.chart_unit, slide.chart_number_format)}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(val: unknown, name: unknown) => [
              formatExactValue(val, slide.chart_unit, slide.chart_number_format),
              String(name ?? name1),
            ]}
          />
          {(hasSecondary || hasTertiary) && (
            <Legend wrapperStyle={{ fontSize: 10, color: theme.muted }} iconType="circle" iconSize={7} />
          )}
          <Line
            type="monotone"
            dataKey="value"
            name={name1}
            stroke={accent}
            strokeWidth={2.4}
            dot={{ r: 3.5, fill: accent, strokeWidth: 0 }}
            activeDot={{ r: 5 }}
          />
          {hasSecondary && (
            <Line
              type="monotone"
              dataKey="secondary_value"
              name={name2}
              stroke={theme.chartSecondary}
              strokeWidth={2}
              strokeDasharray="4 4"
              dot={{ r: 3, fill: theme.chartSecondary, strokeWidth: 0 }}
            />
          )}
          {hasTertiary && (
            <Line
              type="monotone"
              dataKey="tertiary_value"
              name={name3}
              stroke={theme.chartTertiary}
              strokeWidth={1.8}
              dot={{ r: 2.5, fill: theme.chartTertiary, strokeWidth: 0 }}
            />
          )}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  // 6. AREA TREND
  if (slide.chart_type === "area") {
    return (
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 16, left: 2, bottom: 2 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={theme.border} vertical={false} />
          <XAxis dataKey="label" tick={axisTick} axisLine={{ stroke: theme.border }} tickLine={false} />
          <YAxis
            tick={axisTick}
            width={50}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v: unknown) => formatAxisTick(v, slide.chart_unit, slide.chart_number_format)}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(val: unknown, name: unknown) => [
              formatExactValue(val, slide.chart_unit, slide.chart_number_format),
              String(name ?? name1),
            ]}
          />
          {hasSecondary && <Legend wrapperStyle={{ fontSize: 10, color: theme.muted }} iconType="circle" iconSize={7} />}
          <Area
            type="monotone"
            dataKey="value"
            name={name1}
            stroke={accent}
            fill={accent}
            fillOpacity={0.14}
            strokeWidth={2.2}
          />
          {hasSecondary && (
            <Area
              type="monotone"
              dataKey="secondary_value"
              name={name2}
              stroke={theme.chartSecondary}
              fill={theme.chartSecondary}
              fillOpacity={0.08}
              strokeWidth={1.8}
              strokeDasharray="4 4"
            />
          )}
        </AreaChart>
      </ResponsiveContainer>
    );
  }

  // 7. HORIZONTAL BAR (with McKinsey focus bar highlighting!)
  if (slide.chart_type === "horizontal_bar") {
    return (
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 6, right: 20, left: 4, bottom: 2 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={theme.border} horizontal={false} />
          <XAxis
            type="number"
            tick={axisTick}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v: unknown) => formatAxisTick(v, slide.chart_unit, slide.chart_number_format)}
          />
          <YAxis
            dataKey="label"
            type="category"
            width={98}
            tick={labelTick}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(val: unknown, name: unknown) => [
              formatExactValue(val, slide.chart_unit, slide.chart_number_format),
              String(name ?? name1),
            ]}
          />
          <Bar dataKey="value" name={name1} radius={[0, 3, 3, 0]} maxBarSize={22}>
            {data.map((pt, i) => {
              const isFocus = !highlightTarget || pt.label.toLowerCase().includes(highlightTarget);
              return <Cell key={i} fill={isFocus ? accent : theme.chartMutedBar} />;
            })}
          </Bar>
          {hasSecondary && (
            <Bar dataKey="secondary_value" name={name2} fill={theme.chartSecondary} radius={[0, 3, 3, 0]} maxBarSize={18} />
          )}
        </BarChart>
      </ResponsiveContainer>
    );
  }

  // 8. VERTICAL BAR (default, with McKinsey highlight_label focus coloring!)
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ top: 10, right: 12, left: 2, bottom: 2 }}>
        <CartesianGrid strokeDasharray="3 3" stroke={theme.border} vertical={false} />
        <XAxis dataKey="label" tick={axisTick} axisLine={{ stroke: theme.border }} tickLine={false} />
        <YAxis
          tick={axisTick}
          width={50}
          axisLine={false}
          tickLine={false}
          tickFormatter={(v: unknown) => formatAxisTick(v, slide.chart_unit, slide.chart_number_format)}
        />
        <Tooltip
          contentStyle={tooltipStyle}
          formatter={(val: unknown, name: unknown) => [
            formatExactValue(val, slide.chart_unit, slide.chart_number_format),
            String(name ?? name1),
          ]}
        />
        {hasSecondary && <Legend wrapperStyle={{ fontSize: 10, color: theme.muted }} iconType="circle" iconSize={7} />}
        <Bar dataKey="value" name={name1} radius={[3, 3, 0, 0]} maxBarSize={42}>
          {data.map((pt, i) => {
            const isFocus = !highlightTarget || pt.label.toLowerCase().includes(highlightTarget);
            return <Cell key={i} fill={isFocus ? accent : theme.chartMutedBar} />;
          })}
        </Bar>
        {hasSecondary && (
          <Bar dataKey="secondary_value" name={name2} fill={theme.chartSecondary} radius={[3, 3, 0, 0]} maxBarSize={36} />
        )}
      </BarChart>
    </ResponsiveContainer>
  );
}

/* -------------------------------------------------------------------------- */
/* Full 16:9 Consulting Slide Renderer (All 13 Layouts!)                      */
/* -------------------------------------------------------------------------- */
function SlideStageCanvas({
  slide,
  deck,
  theme,
  accent,
  totalSlides,
  clientPitchMode,
  theaterMode = false,
  onOpenVisualsTab,
}: {
  slide: DeckSlide;
  deck: DeckProjectRecord;
  theme: ThemePalette;
  accent: string;
  totalSlides: number;
  clientPitchMode: boolean;
  theaterMode?: boolean;
  onOpenVisualsTab?: () => void;
}) {
  const verMeta = getVerificationMeta(slide.verification_badge, slide.data_verified);
  const titleLen = (slide.action_title || "").length;
  const titleSizeCls = theaterMode
    ? titleLen > 85
      ? "text-[22px] md:text-[26px]"
      : "text-[25px] md:text-[31px]"
    : titleLen > 85
    ? "text-[14.5px] md:text-[16px]"
    : titleLen > 58
    ? "text-[15.5px] md:text-[17.5px]"
    : "text-[17px] md:text-[19px]";

  // 1. COVER
  if (slide.layout === "cover") {
    const heroKpis = (slide.kpi_cards || []).slice(0, 3);
    const customerName = deck.brief.customer_name?.trim();
    const hasHeroImg = Boolean(slide.hero_image_data_url);
    return (
      <div
        className="w-full h-full relative flex flex-col justify-between px-9 md:px-12 py-8 md:py-10 overflow-hidden"
        style={{ background: theme.coverBg, color: theme.coverInk }}
      >
        {/* Full-bleed cinematic cover visual + scrim OR architectural hairline grid */}
        {hasHeroImg ? (
          <>
            <img
              src={slide.hero_image_data_url}
              alt={slide.visual_caption || slide.action_title}
              className="pointer-events-none absolute inset-0 w-full h-full object-cover"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  "linear-gradient(105deg, rgba(10, 12, 15, 0.90) 0%, rgba(10, 12, 15, 0.72) 52%, rgba(10, 12, 15, 0.42) 100%)",
              }}
            />
          </>
        ) : (
          <svg
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 w-full h-full opacity-[0.06]"
          >
            <defs>
              <pattern id={`grid-${slide.slide_number}`} width="48" height="48" patternUnits="userSpaceOnUse">
                <path d="M 48 0 L 0 0 0 48" fill="none" stroke="white" strokeWidth="1" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill={`url(#grid-${slide.slide_number})`} />
          </svg>
        )}

        {/* Top bar: customer pill & logo */}
        <div className="relative z-10 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            {customerName ? (
              <span
                className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-medium"
                style={{
                  background: "rgba(255,255,255,0.09)",
                  border: "1px solid rgba(255,255,255,0.16)",
                  color: "#FFFFFF",
                }}
              >
                <span className="h-1.5 w-1.5 rounded-full" style={{ background: accent }} />
                Prepared for {customerName}
              </span>
            ) : (
              <span
                className="inline-flex items-center gap-1.5 text-[11.5px] font-medium"
                style={{ color: theme.coverMuted }}
              >
                <span className="h-1.5 w-1.5 rounded-full" style={{ background: accent }} />
                {slide.kicker || "Executive briefing"}
              </span>
            )}
          </div>
          {deck.brief.brand_logo_data_url && (
            <img
              src={deck.brief.brand_logo_data_url}
              alt="Brand logo"
              className="h-7 md:h-9 w-auto object-contain"
            />
          )}
        </div>

        {/* Center hero title */}
        <div className="relative z-10 my-auto max-w-[88%]">
          <h1
            className={`font-semibold tracking-tight leading-[1.12] ${
              theaterMode ? "text-[34px] md:text-[48px]" : "text-[22px] md:text-[31px]"
            }`}
          >
            {slide.action_title}
          </h1>
          {slide.subtitle && (
            <p
              className={`mt-3 leading-relaxed max-w-[78%] ${
                theaterMode ? "text-[16px] md:text-[18px]" : "text-[12px] md:text-[13.5px]"
              }`}
              style={{ color: theme.coverMuted }}
            >
              {slide.subtitle}
            </p>
          )}
          <div className="mt-5 h-[2px] w-14 rounded-full" style={{ background: accent }} />

          {heroKpis.length > 0 && (
            <div className="mt-5 grid grid-cols-3 gap-3 max-w-[520px]">
              {heroKpis.map((kc, i) => (
                <div
                  key={i}
                  className="rounded-lg px-3 py-2"
                  style={{
                    background: "rgba(255,255,255,0.06)",
                    border: "1px solid rgba(255,255,255,0.12)",
                  }}
                >
                  <div className="text-[10px] truncate" style={{ color: theme.coverMuted }}>
                    {kc.label}
                  </div>
                  <div className="text-[15px] md:text-[17px] font-semibold tabular-nums mt-0.5 text-white">
                    {kc.value}
                  </div>
                  {kc.delta && (
                    <div className="text-[9.5px] font-medium truncate mt-0.5" style={{ color: accent }}>
                      {kc.delta}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Bottom presenter metadata */}
        <div
          className="relative z-10 flex flex-wrap items-center justify-between gap-2 pt-3 text-[10.5px]"
          style={{ borderTop: "1px solid rgba(255,255,255,0.12)", color: theme.coverMuted }}
        >
          <span className="truncate">
            {deck.brief.brand_name || "DeckArchitect Studio"}
            {(slide.bullets || []).length > 0 ? `  ·  ${slide.bullets.slice(0, 2).join("  ·  ")}` : ""}
          </span>
          <span className="tabular-nums shrink-0">{deck.brief.audience}</span>
        </div>
      </div>
    );
  }

  // 2. SECTION DIVIDER
  if (slide.layout === "section_divider") {
    const hasHeroImg = Boolean(slide.hero_image_data_url);
    return (
      <div
        className="w-full h-full relative flex flex-col justify-between px-10 md:px-14 py-9 overflow-hidden"
        style={{ background: theme.coverBg, color: theme.coverInk }}
      >
        {hasHeroImg && (
          <>
            <img
              src={slide.hero_image_data_url}
              alt={slide.visual_caption || slide.action_title}
              className="pointer-events-none absolute inset-0 w-full h-full object-cover"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  "linear-gradient(100deg, rgba(10, 12, 15, 0.88) 0%, rgba(10, 12, 15, 0.72) 55%, rgba(10, 12, 15, 0.48) 100%)",
              }}
            />
          </>
        )}
        <div className="relative z-10 flex items-center justify-between">
          <span className="text-[11px] font-medium" style={{ color: theme.coverMuted }}>
            {deck.brief.brand_name || "Executive deck"}
          </span>
          {deck.brief.brand_logo_data_url && (
            <img src={deck.brief.brand_logo_data_url} alt="Logo" className="h-6 w-auto object-contain opacity-90" />
          )}
        </div>

        <div className="relative z-10 my-auto flex items-center gap-7 md:gap-10 max-w-[90%]">
          <div
            className={`font-semibold tabular-nums leading-none shrink-0 ${
              theaterMode ? "text-[76px] md:text-[104px]" : "text-[52px] md:text-[68px]"
            }`}
            style={{ color: accent }}
          >
            {String(slide.slide_number).padStart(2, "0")}
          </div>
          <div className="min-w-0">
            {slide.kicker && (
              <div className="text-[11px] font-medium mb-1.5" style={{ color: theme.coverMuted }}>
                {slide.kicker}
              </div>
            )}
            <h2
              className={`font-semibold tracking-tight leading-[1.15] ${
                theaterMode ? "text-[28px] md:text-[38px]" : "text-[20px] md:text-[26px]"
              }`}
            >
              {slide.action_title}
            </h2>
            {slide.subtitle && (
              <p
                className={`mt-2.5 leading-relaxed max-w-xl ${
                  theaterMode ? "text-[15px]" : "text-[12px]"
                }`}
                style={{ color: theme.coverMuted }}
              >
                {slide.subtitle}
              </p>
            )}
          </div>
        </div>

        <div
          className="relative z-10 flex items-center justify-between pt-3 text-[10px]"
          style={{ borderTop: "1px solid rgba(255,255,255,0.12)", color: theme.coverMuted }}
        >
          <span>
            {clientPitchMode && /^(sql:|select\s)/i.test((slide.source_note || "").trim())
              ? deck.title
              : (slide.source_note || deck.title).replace(/\bSQL:\s*[^·|]+/gi, "").trim() || deck.title}
          </span>
          <span className="tabular-nums">
            {slide.slide_number} / {totalSlides}
          </span>
        </div>
      </div>
    );
  }

  // 2B. HERO VISUAL SPLIT (52% full editorial image / 48% sharp narrative)
  if (slide.layout === "hero_visual_split") {
    const pillars = (slide.bullets || []).slice(0, 3);
    return (
      <div
        className="w-full h-full grid grid-cols-1 md:grid-cols-[1.08fr_1fr] relative overflow-hidden"
        style={{ background: theme.bg, color: theme.ink }}
      >
        {/* Top hairline progress */}
        <div
          className="absolute top-0 left-0 h-[2px] z-20 transition-all duration-300"
          style={{
            width: `${Math.max(6, (slide.slide_number / Math.max(1, totalSlides)) * 100)}%`,
            background: accent,
          }}
        />

        {/* LEFT 52%: Full editorial visual frame */}
        <div
          className="relative h-full min-h-[160px] overflow-hidden flex flex-col justify-end p-5"
          style={{ background: theme.coverBg }}
        >
          {slide.hero_image_data_url ? (
            <>
              <img
                src={slide.hero_image_data_url}
                alt={slide.visual_caption || slide.action_title}
                className="absolute inset-0 w-full h-full object-cover"
              />
              <div
                aria-hidden="true"
                className="absolute inset-0"
                style={{
                  background: "linear-gradient(180deg, rgba(10,12,15,0.08) 0%, rgba(10,12,15,0.48) 100%)",
                }}
              />
            </>
          ) : (
            <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center">
              <svg
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 w-full h-full opacity-[0.07]"
              >
                <defs>
                  <pattern id={`hvs-grid-${slide.slide_number}`} width="36" height="36" patternUnits="userSpaceOnUse">
                    <path d="M 36 0 L 0 0 0 36" fill="none" stroke="white" strokeWidth="1" />
                  </pattern>
                </defs>
                <rect width="100%" height="100%" fill={`url(#hvs-grid-${slide.slide_number})`} />
              </svg>
              <div
                className="relative z-10 h-10 w-10 rounded-xl flex items-center justify-center mb-3"
                style={{ background: "rgba(255,255,255,0.08)", border: "1px solid rgba(255,255,255,0.16)" }}
              >
                <ImageIcon className="h-5 w-5 text-white/80" />
              </div>
              <p className="relative z-10 text-[12px] font-medium text-white/90">
                Editorial visual frame
              </p>
              {!clientPitchMode && !theaterMode && onOpenVisualsTab ? (
                <button
                  type="button"
                  onClick={onOpenVisualsTab}
                  className="relative z-10 mt-2.5 inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-medium text-white transition-colors hover:bg-white/20 cursor-pointer"
                  style={{ background: "rgba(255,255,255,0.12)", border: "1px solid rgba(255,255,255,0.22)" }}
                >
                  <Wand2 className="h-3 w-3" />
                  Open Visuals tab
                </button>
              ) : (
                <span className="relative z-10 mt-1 text-[10.5px] text-white/55">
                  Add artwork from Visuals inspector
                </span>
              )}
            </div>
          )}

          {slide.visual_caption && (
            <span
              className="relative z-10 self-start inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[10.5px] font-medium text-white max-w-[92%] truncate"
              style={{
                background: "rgba(15, 17, 20, 0.72)",
                border: "1px solid rgba(255,255,255,0.18)",
                backdropFilter: "blur(8px)",
              }}
            >
              <span className="h-1.5 w-1.5 rounded-full shrink-0" style={{ background: accent }} />
              {slide.visual_caption}
            </span>
          )}
        </div>

        {/* RIGHT 48%: Narrative, 3 bold-lead value pillars, optional hero metric */}
        <div className="flex flex-col justify-between px-6 md:px-7 py-5 md:py-6 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[10.5px] font-medium truncate" style={{ color: accent }}>
              {slide.kicker || "Executive highlight"}
            </span>
            {!clientPitchMode && (
              <span
                className="hidden sm:inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[9.5px] font-medium shrink-0"
                style={{ background: verMeta.bgColor, color: verMeta.textColor }}
              >
                <span className="h-1.5 w-1.5 rounded-full" style={{ background: verMeta.dotColor }} />
                {verMeta.label}
              </span>
            )}
          </div>

          <div className="my-auto py-3 space-y-3 min-w-0">
            <h2
              className={`font-semibold tracking-tight leading-[1.18] ${
                theaterMode ? "text-[24px] md:text-[30px]" : "text-[16.5px] md:text-[19.5px]"
              }`}
            >
              {slide.action_title}
            </h2>
            {slide.subtitle && (
              <p className="text-[11px] md:text-[12px] leading-relaxed" style={{ color: theme.muted }}>
                {slide.subtitle}
              </p>
            )}

            {slide.key_metric_value && (
              <div
                className="inline-flex items-baseline gap-2.5 rounded-xl px-3.5 py-2"
                style={{ background: `${accent}10`, border: `1px solid ${accent}40` }}
              >
                <span
                  className={`font-semibold tabular-nums leading-none ${
                    theaterMode ? "text-[22px] md:text-[26px]" : "text-[17px] md:text-[20px]"
                  }`}
                  style={{ color: accent }}
                >
                  {slide.key_metric_value}
                </span>
                <span className="text-[10.5px] font-medium" style={{ color: theme.secondaryInk }}>
                  {slide.key_metric_label || "Key impact"}
                </span>
              </div>
            )}

            {pillars.length > 0 && (
              <div className="space-y-2 pt-2" style={{ borderTop: `1px solid ${theme.border}` }}>
                {pillars.map((b, i) => (
                  <div key={i} className="flex items-start gap-2.5 text-[11px] md:text-[11.5px] leading-snug">
                    <span
                      className="text-[10px] font-mono tabular-nums font-semibold shrink-0 mt-0.5"
                      style={{ color: accent }}
                    >
                      0{i + 1}
                    </span>
                    <span className="min-w-0">{renderBoldLead(b, theme.ink, theme.secondaryInk)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div
            className="pt-2 flex items-center justify-between gap-2 text-[9.5px]"
            style={{ borderTop: `1px solid ${theme.border}`, color: theme.muted }}
          >
            <span className="truncate">{deck.brief.brand_name || "DeckArchitect"}</span>
            <span className="font-medium tabular-nums shrink-0">
              {slide.slide_number} / {totalSlides}
            </span>
          </div>
        </div>
      </div>
    );
  }

  // Standard 16:9 Executive Content Frame (Layouts 3–13)
  return (
    <div
      className="w-full h-full flex flex-col px-6 md:px-8 pt-4 md:pt-5 pb-3 relative overflow-hidden"
      style={{ background: theme.bg, color: theme.ink }}
    >
      {/* Clean hairline top progress rule */}
      <div
        className="absolute top-0 left-0 h-[2px] transition-all duration-300"
        style={{
          width: `${Math.max(6, (slide.slide_number / Math.max(1, totalSlides)) * 100)}%`,
          background: accent,
        }}
      />

      {/* Slide Header */}
      <div
        className="flex items-start justify-between gap-4 pb-2.5 shrink-0"
        style={{ borderBottom: `1px solid ${theme.border}` }}
      >
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            {slide.kicker && (
              <span className="text-[10.5px] font-medium truncate" style={{ color: accent }}>
                {slide.kicker}
              </span>
            )}
          </div>
          <h2 className={`font-semibold tracking-tight leading-[1.22] mt-0.5 line-clamp-2 ${titleSizeCls}`}>
            {slide.action_title}
          </h2>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          {!clientPitchMode && (
            <span
              className="hidden sm:inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[9.5px] font-medium"
              style={{ background: verMeta.bgColor, color: verMeta.textColor }}
            >
              <span className="h-1.5 w-1.5 rounded-full" style={{ background: verMeta.dotColor }} />
              {verMeta.label}
            </span>
          )}
          {deck.brief.brand_logo_data_url && (
            <img src={deck.brief.brand_logo_data_url} alt="Logo" className="h-6 w-auto object-contain" />
          )}
        </div>
      </div>

      {/* Main Dynamic Body */}
      <div className="flex-1 py-3 flex flex-col justify-center min-h-0 overflow-hidden gap-2.5">
        {/* 3. KPI GRID */}
        {slide.layout === "kpi_grid" && (
          <div className="flex flex-col justify-center gap-3.5 h-full min-h-0">
            <div
              className={`grid gap-2.5 ${
                (slide.kpi_cards || []).length === 3 ? "grid-cols-3" : "grid-cols-2 md:grid-cols-4"
              }`}
            >
              {(slide.kpi_cards || []).slice(0, 4).map((kc, i) => (
                <div
                  key={i}
                  className="rounded-xl p-3 flex flex-col justify-between min-w-0"
                  style={{
                    background: theme.cardBg,
                    border: `1px solid ${i === 0 ? `${accent}55` : theme.border}`,
                  }}
                >
                  <div className="text-[10.5px] font-medium truncate" style={{ color: theme.muted }}>
                    {kc.label}
                  </div>
                  <div
                    className={`font-semibold tabular-nums tracking-tight mt-1.5 truncate ${
                      theaterMode ? "text-[24px] md:text-[30px]" : "text-[18px] md:text-[22px]"
                    }`}
                    style={{ color: i === 0 ? accent : theme.ink }}
                  >
                    {kc.value}
                  </div>
                  {kc.delta && (
                    <div
                      className="mt-1.5 self-start rounded-md px-1.5 py-0.5 text-[9.5px] font-medium tabular-nums truncate max-w-full"
                      style={{
                        background: `${accent}14`,
                        color: theme.isDark ? accent : theme.ink,
                      }}
                    >
                      {kc.delta}
                    </div>
                  )}
                </div>
              ))}
            </div>

            {slide.bullets.length > 0 && (
              <div
                className="grid grid-cols-1 md:grid-cols-3 gap-2.5 pt-2"
                style={{ borderTop: `1px solid ${theme.border}` }}
              >
                {slide.bullets.slice(0, 3).map((b, i) => (
                  <div key={i} className="text-[11px] leading-snug flex items-start gap-2">
                    <span
                      className="mt-1.5 h-1.5 w-1.5 rounded-full shrink-0"
                      style={{ background: accent }}
                    />
                    <span>{renderBoldLead(b, theme.ink, theme.secondaryInk)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* 4. CHART + INSIGHT */}
        {slide.layout === "chart_insight" && (
          <div
            className={`grid h-full min-h-0 gap-3.5 items-stretch ${
              slide.chart_series.length > 0 && slide.chart_type !== "none"
                ? "grid-cols-1 md:grid-cols-[1.58fr_1fr]"
                : "grid-cols-1"
            }`}
          >
            {slide.chart_series.length > 0 && slide.chart_type !== "none" && (
              <div
                className="rounded-xl p-3 flex flex-col min-h-[150px] min-w-0"
                style={{ background: theme.cardBg, border: `1px solid ${theme.border}` }}
              >
                <div className="flex items-center justify-between gap-2 mb-1.5 shrink-0">
                  <span className="text-[11px] font-semibold truncate" style={{ color: theme.ink }}>
                    {slide.chart_title || "Data visualization"}
                  </span>
                  {slide.chart_unit && (
                    <span className="text-[9.5px] font-mono shrink-0" style={{ color: theme.muted }}>
                      {slide.chart_unit}
                    </span>
                  )}
                </div>
                <div className="flex-1 min-h-0">
                  <SlideChartView slide={slide} theme={theme} accent={accent} />
                </div>
              </div>
            )}

            <div className="flex flex-col justify-center gap-2.5 min-w-0 overflow-hidden">
              {slide.key_metric_value && (
                <div
                  className="rounded-xl px-3.5 py-2.5 shrink-0"
                  style={{
                    background: `${accent}10`,
                    border: `1px solid ${accent}40`,
                  }}
                >
                  <div className="text-[10px] font-medium" style={{ color: theme.muted }}>
                    {slide.key_metric_label || "Key metric"}
                  </div>
                  <div
                    className={`font-semibold tabular-nums tracking-tight leading-tight mt-0.5 ${
                      theaterMode ? "text-[24px] md:text-[30px]" : "text-[20px] md:text-[24px]"
                    }`}
                    style={{ color: accent }}
                  >
                    {slide.key_metric_value}
                  </div>
                </div>
              )}

              <ul className="space-y-2 text-[11px] leading-snug overflow-y-auto">
                {slide.bullets.slice(0, 4).map((b, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span
                      className="mt-1.5 h-1.5 w-1.5 rounded-full shrink-0"
                      style={{ background: accent }}
                    />
                    <span className="min-w-0">{renderBoldLead(b, theme.ink, theme.secondaryInk)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {/* 5. COMPARISON SPLIT */}
        {slide.layout === "comparison_split" && (
          <div className="relative grid grid-cols-2 gap-4 h-full min-h-0 items-stretch">
            {/* Left baseline panel */}
            <div
              className="rounded-xl p-4 flex flex-col min-h-0 overflow-y-auto"
              style={{ background: theme.cardBg, border: `1px solid ${theme.border}` }}
            >
              <div className="flex items-center justify-between gap-2 pb-2 mb-2.5" style={{ borderBottom: `1px solid ${theme.border}` }}>
                <span className="text-[12px] font-semibold truncate" style={{ color: theme.ink }}>
                  {slide.left_column?.title || "Current state"}
                </span>
                <span className="text-[9.5px] font-medium px-1.5 py-0.5 rounded" style={{ background: theme.subtleBg, color: theme.muted }}>
                  Baseline
                </span>
              </div>
              <ul className="space-y-2 text-[11px] leading-snug">
                {(slide.left_column?.items?.length ? slide.left_column.items : slide.bullets.slice(0, 3)).map((it, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 rounded-full shrink-0" style={{ background: theme.muted }} />
                    <span>{renderBoldLead(it, theme.ink, theme.secondaryInk)}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Center VS / Arrow bridge */}
            <div
              className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-10 h-7 w-7 rounded-full flex items-center justify-center text-[9.5px] font-semibold"
              style={{
                background: theme.bg,
                border: `1px solid ${theme.borderStrong}`,
                color: accent,
                boxShadow: "0 2px 8px rgba(0,0,0,0.08)",
              }}
            >
              <ArrowRight className="h-3.5 w-3.5" />
            </div>

            {/* Right recommended panel */}
            <div
              className="rounded-xl p-4 flex flex-col min-h-0 overflow-y-auto"
              style={{ background: `${accent}08`, border: `1px solid ${accent}66` }}
            >
              <div className="flex items-center justify-between gap-2 pb-2 mb-2.5" style={{ borderBottom: `1px solid ${accent}30` }}>
                <span className="text-[12px] font-semibold truncate" style={{ color: accent }}>
                  {slide.right_column?.title || "Recommended state"}
                </span>
                <span
                  className="text-[9.5px] font-medium px-2 py-0.5 rounded-full text-white shrink-0"
                  style={{ background: accent }}
                >
                  Recommended
                </span>
              </div>
              <ul className="space-y-2 text-[11px] leading-snug">
                {(slide.right_column?.items?.length ? slide.right_column.items : slide.bullets.slice(0, 3)).map((it, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <Check className="h-3.5 w-3.5 shrink-0 mt-0.5" style={{ color: accent }} />
                    <span>{renderBoldLead(it, theme.ink, theme.secondaryInk)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {/* 6 & 7. DATA TABLE & COMMERCIAL PRICING */}
        {(slide.layout === "data_table" || slide.layout === "commercial_pricing") && (
          <div className="flex flex-col gap-2.5 h-full min-h-0 overflow-hidden">
            {slide.layout === "commercial_pricing" && slide.key_metric_value && (
              <div className="flex items-center justify-between gap-3 rounded-lg px-3.5 py-2 shrink-0" style={{ background: theme.cardBg, border: `1px solid ${theme.border}` }}>
                <span className="text-[11px] font-medium" style={{ color: theme.muted }}>
                  {slide.key_metric_label || "Commercial summary"}
                </span>
                <span className="text-[15px] font-semibold tabular-nums" style={{ color: accent }}>
                  {slide.key_metric_value}
                </span>
              </div>
            )}

            <div className="flex-1 min-h-0 overflow-auto rounded-lg" style={{ border: `1px solid ${theme.border}` }}>
              <table className="w-full border-collapse text-[10.5px] md:text-[11px]">
                <thead className="sticky top-0 z-10">
                  <tr style={{ background: theme.coverBg, color: theme.coverInk }}>
                    {(slide.table_headers || []).map((h, i) => {
                      const colNumeric = (slide.table_rows || []).some((r) => isNumericTableCell(r[i] || ""));
                      return (
                        <th
                          key={i}
                          className={`py-2 px-2.5 font-medium whitespace-nowrap ${
                            colNumeric ? "text-right" : "text-left"
                          }`}
                        >
                          {h}
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody>
                  {(slide.table_rows || []).map((row, ri) => {
                    const isTot = isTotalTableRow(row);
                    return (
                      <tr
                        key={ri}
                        style={{
                          background: isTot
                            ? `${accent}12`
                            : ri % 2 === 1
                            ? theme.cardBg
                            : theme.bg,
                          borderTop: isTot ? `1.5px solid ${theme.borderStrong}` : `1px solid ${theme.border}`,
                        }}
                      >
                        {row.map((cell, ci) => {
                          const numeric = isNumericTableCell(cell);
                          return (
                            <td
                              key={ci}
                              className={`py-1.5 px-2.5 ${numeric ? "text-right tabular-nums" : "text-left"} ${
                                isTot || ci === 0 ? "font-semibold" : "font-normal"
                              }`}
                              style={{ color: isTot ? theme.ink : theme.secondaryInk }}
                            >
                              {cell}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {slide.bullets.length > 0 && (
              <div className="flex flex-wrap gap-x-5 gap-y-1 text-[10.5px] shrink-0">
                {slide.bullets.slice(0, 2).map((b, i) => (
                  <div key={i} className="flex items-start gap-1.5">
                    <span className="mt-1.5 h-1.5 w-1.5 rounded-full shrink-0" style={{ background: accent }} />
                    <span>{renderBoldLead(b, theme.ink, theme.secondaryInk)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* 8. PROCESS CHEVRON (and process_architecture without mermaid) */}
        {(slide.layout === "process_chevron" ||
          (slide.layout === "process_architecture" && !slide.mermaid_diagram)) && (() => {
          const steps =
            slide.process_steps && slide.process_steps.length > 0
              ? slide.process_steps
              : slide.timeline_items && slide.timeline_items.length > 0
              ? slide.timeline_items.map((t, i) => ({
                  step: String(i + 1).padStart(2, "0"),
                  title: t.phase,
                  owner: t.owner,
                  detail: t.milestone,
                }))
              : slide.bullets.slice(0, 4).map((b, i) => ({
                  step: String(i + 1).padStart(2, "0"),
                  title: `Stage ${i + 1}`,
                  owner: "",
                  detail: b,
                }));
          const visible = steps.slice(0, 5);
          return (
            <div className="flex flex-col justify-center gap-3.5 h-full min-h-0">
              <div className="grid gap-1" style={{ gridTemplateColumns: `repeat(${Math.max(1, visible.length)}, minmax(0, 1fr))` }}>
                {visible.map((st, idx) => {
                  const isFirst = idx === 0;
                  const isLast = idx === visible.length - 1;
                  const clip = isFirst
                    ? "polygon(0 0, 91% 0, 100% 50%, 91% 100%, 0 100%)"
                    : "polygon(0 0, 91% 0, 100% 50%, 91% 100%, 0 100%, 8% 50%)";
                  const bg = isLast ? accent : isFirst ? theme.coverBg : theme.chartSecondary;
                  return (
                    <div
                      key={idx}
                      className="py-2.5 pl-4 pr-5 flex items-center gap-2 text-white min-w-0"
                      style={{ background: bg, clipPath: clip }}
                    >
                      <span className="text-[10px] font-mono tabular-nums opacity-75 shrink-0">
                        {st.step || String(idx + 1).padStart(2, "0")}
                      </span>
                      <span className="text-[11px] font-semibold truncate">{st.title}</span>
                    </div>
                  );
                })}
              </div>

              <div className="grid gap-2.5" style={{ gridTemplateColumns: `repeat(${Math.max(1, visible.length)}, minmax(0, 1fr))` }}>
                {visible.map((st, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl p-3 flex flex-col justify-between gap-2 min-w-0"
                    style={{ background: theme.cardBg, border: `1px solid ${theme.border}` }}
                  >
                    <p className="text-[10.5px] leading-snug line-clamp-4" style={{ color: theme.secondaryInk }}>
                      {st.detail}
                    </p>
                    {st.owner && (
                      <span
                        className="self-start rounded-md px-1.5 py-0.5 text-[9.5px] font-medium truncate max-w-full"
                        style={{ background: theme.subtleBg, color: theme.muted }}
                      >
                        {st.owner}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          );
        })()}

        {/* 9. ARCHITECTURE DIAGRAM (and process_architecture with mermaid) */}
        {(slide.layout === "architecture_diagram" ||
          (slide.layout === "process_architecture" && Boolean(slide.mermaid_diagram))) && (
          <div className="flex flex-col justify-center gap-2.5 h-full min-h-0">
            <ArchitectureTopology slide={slide} theme={theme} accent={accent} />
            {slide.bullets.length > 0 && (
              <div className="flex flex-wrap gap-x-5 gap-y-1 text-[10.5px] pt-2 shrink-0" style={{ borderTop: `1px solid ${theme.border}` }}>
                {slide.bullets.slice(0, 2).map((b, i) => (
                  <div key={i} className="flex items-start gap-1.5">
                    <span className="mt-1.5 h-1.5 w-1.5 rounded-full shrink-0" style={{ background: accent }} />
                    <span>{renderBoldLead(b, theme.ink, theme.secondaryInk)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* 10. TIMELINE ROADMAP */}
        {slide.layout === "timeline_roadmap" && (() => {
          const items = (slide.timeline_items || []).slice(0, 4);
          return (
            <div className="flex flex-col justify-center gap-4 h-full min-h-0">
              {/* Spine */}
              <div className="relative px-4">
                <div
                  className="absolute left-6 right-6 top-1/2 -translate-y-1/2 h-[2px]"
                  style={{ background: theme.borderStrong }}
                />
                <div
                  className="grid relative z-10"
                  style={{ gridTemplateColumns: `repeat(${Math.max(1, items.length)}, minmax(0, 1fr))` }}
                >
                  {items.map((it, idx) => (
                    <div key={idx} className="flex flex-col items-center gap-1.5">
                      <span
                        className="rounded-full px-2.5 py-0.5 text-[10px] font-semibold"
                        style={{
                          background: idx === items.length - 1 ? accent : theme.coverBg,
                          color: "#FFFFFF",
                        }}
                      >
                        {it.phase}
                      </span>
                      <span
                        className="h-3.5 w-3.5 rounded-full"
                        style={{
                          background: theme.bg,
                          border: `2.5px solid ${idx === items.length - 1 ? accent : theme.coverBg}`,
                        }}
                      />
                    </div>
                  ))}
                </div>
              </div>

              {/* Deliverables */}
              <div
                className="grid gap-3"
                style={{ gridTemplateColumns: `repeat(${Math.max(1, items.length)}, minmax(0, 1fr))` }}
              >
                {items.map((it, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl p-3 flex flex-col justify-between gap-2 min-w-0"
                    style={{ background: theme.cardBg, border: `1px solid ${theme.border}` }}
                  >
                    <p className="text-[11px] leading-snug line-clamp-4" style={{ color: theme.secondaryInk }}>
                      {it.milestone}
                    </p>
                    <div className="text-[10px] font-medium pt-1.5" style={{ borderTop: `1px solid ${theme.border}`, color: theme.muted }}>
                      Owner: <span style={{ color: theme.ink }}>{it.owner || "Team"}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          );
        })()}

        {/* 11. MATRIX 2x2 */}
        {slide.layout === "matrix_2x2" && (() => {
          const defaultQuads = [
            { label: "Quick wins", tone: "emerald", items: slide.bullets.slice(0, 1) },
            { label: "Strategic priorities", tone: "blue", items: slide.bullets.slice(1, 2) },
            { label: "Tactical fill-ins", tone: "slate", items: slide.bullets.slice(2, 3) },
            { label: "Defer / monitor", tone: "rose", items: slide.bullets.slice(3, 4) },
          ];
          const quads = (slide.matrix_quadrants && slide.matrix_quadrants.length >= 2
            ? slide.matrix_quadrants
            : defaultQuads
          ).slice(0, 4);

          const toneDot = (tone?: string) => {
            if (tone === "emerald" || tone === "green") return "#059669";
            if (tone === "amber" || tone === "yellow") return "#D97706";
            if (tone === "rose" || tone === "red") return "#E11D48";
            if (tone === "blue") return "#2563EB";
            return "#71717A";
          };

          return (
            <div className="flex flex-col h-full min-h-0 gap-1.5">
              <div className="flex-1 grid grid-cols-[18px_1fr] gap-2 min-h-0">
                <div className="flex items-center justify-center">
                  <span
                    className="-rotate-90 whitespace-nowrap text-[9.5px] font-medium"
                    style={{ color: theme.muted }}
                  >
                    Impact (Low → High)
                  </span>
                </div>
                <div className="grid grid-cols-2 grid-rows-2 gap-2 min-h-0">
                  {quads.map((q, i) => (
                    <div
                      key={i}
                      className="rounded-xl p-3 flex flex-col min-h-0 overflow-y-auto"
                      style={{
                        background: theme.cardBg,
                        border: `1px solid ${i === 0 ? `${accent}50` : theme.border}`,
                      }}
                    >
                      <div className="flex items-center gap-1.5 mb-1.5 shrink-0">
                        <span className="h-2 w-2 rounded-full shrink-0" style={{ background: toneDot(q.tone) }} />
                        <span className="text-[11px] font-semibold truncate" style={{ color: theme.ink }}>
                          {q.label}
                        </span>
                      </div>
                      <ul className="space-y-1 text-[10.5px] leading-snug">
                        {(q.items || []).slice(0, 3).map((it, ii) => (
                          <li key={ii} style={{ color: theme.secondaryInk }}>
                            • {it}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>
              <div className="text-center text-[9.5px] font-medium pl-5" style={{ color: theme.muted }}>
                Execution effort / Feasibility (Low → High)
              </div>
            </div>
          );
        })()}

        {/* 13. PRICING TIERS */}
        {slide.layout === "pricing_tiers" && (() => {
          const tiers = (
            slide.pricing_tiers && slide.pricing_tiers.length > 0
              ? slide.pricing_tiers
              : [
                  { name: "Foundation", price: "Rp 85 Jt", period: "/ year", badge: "", highlighted: false, ideal_for: "Core department pilot", features: slide.bullets.slice(0, 3) },
                  { name: "Enterprise", price: "Rp 195 Jt", period: "/ year", badge: "Recommended", highlighted: true, ideal_for: "Multi-unit enterprise rollout", features: slide.bullets.slice(0, 4) },
                  { name: "Strategic", price: "Custom", period: "annual", badge: "", highlighted: false, ideal_for: "Private cloud & regulated scale", features: slide.bullets.slice(0, 3) },
                ]
          ).slice(0, 4);
          return (
            <div
              className="grid gap-3 h-full min-h-0 items-stretch"
              style={{ gridTemplateColumns: `repeat(${Math.max(1, tiers.length)}, minmax(0, 1fr))` }}
            >
              {tiers.map((tier, idx) => {
                const isHl = Boolean(tier.highlighted);
                return (
                  <div
                    key={idx}
                    className={`rounded-xl p-3.5 md:p-4 flex flex-col justify-between min-w-0 overflow-hidden transition-transform ${
                      isHl ? "md:-translate-y-0.5" : ""
                    }`}
                    style={{
                      background: isHl ? `${accent}0A` : theme.cardBg,
                      border: `${isHl ? "1.5px" : "1px"} solid ${isHl ? accent : theme.border}`,
                      boxShadow: isHl ? "0 10px 26px -14px rgba(0,0,0,0.22)" : "none",
                    }}
                  >
                    <div className="min-h-0 flex flex-col gap-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[12px] font-semibold truncate" style={{ color: theme.ink }}>
                          {tier.name || `Tier ${idx + 1}`}
                        </span>
                        {(tier.badge || isHl) && (
                          <span
                            className="rounded-full px-2 py-0.5 text-[9px] font-semibold shrink-0 text-white"
                            style={{ background: accent }}
                          >
                            {tier.badge || "Recommended"}
                          </span>
                        )}
                      </div>

                      <div className="flex items-baseline gap-1.5 pb-2" style={{ borderBottom: `1px solid ${isHl ? `${accent}33` : theme.border}` }}>
                        <span
                          className={`font-semibold tabular-nums tracking-tight leading-none ${
                            theaterMode ? "text-[24px] md:text-[28px]" : "text-[18px] md:text-[21px]"
                          }`}
                          style={{ color: isHl ? accent : theme.ink }}
                        >
                          {tier.price || "Custom"}
                        </span>
                        {tier.period && (
                          <span className="text-[10px] truncate" style={{ color: theme.muted }}>
                            {tier.period}
                          </span>
                        )}
                      </div>

                      <ul className="space-y-1.5 text-[10.5px] leading-snug overflow-y-auto">
                        {(tier.features || []).slice(0, 5).map((feat, fi) => (
                          <li key={fi} className="flex items-start gap-1.5">
                            <Check className="h-3 w-3 shrink-0 mt-0.5" style={{ color: accent }} />
                            <span style={{ color: theme.secondaryInk }}>{feat}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    {tier.ideal_for && (
                      <div
                        className="pt-2 mt-2 text-[9.5px] font-medium truncate"
                        style={{ borderTop: `1px solid ${theme.border}`, color: theme.muted }}
                      >
                        Best for: <span style={{ color: theme.ink }}>{tier.ideal_for}</span>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })()}

        {/* 14. CASE STUDY SPOTLIGHT */}
        {slide.layout === "case_study_spotlight" && (() => {
          const cs = slide.case_study || {};
          const metrics = (cs.metrics && cs.metrics.length > 0 ? cs.metrics : (slide.kpi_cards || []).slice(0, 3)).slice(0, 3);
          return (
            <div className="flex flex-col justify-between gap-2.5 h-full min-h-0">
              {/* Top client & industry bar */}
              <div className="flex flex-wrap items-center justify-between gap-2 shrink-0">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-[12.5px] font-semibold truncate" style={{ color: theme.ink }}>
                    {cs.client || deck.brief.customer_name || "Enterprise Client"}
                  </span>
                  {cs.industry && (
                    <span
                      className="rounded-full px-2.5 py-0.5 text-[10px] font-medium shrink-0"
                      style={{ background: `${accent}14`, color: theme.isDark ? accent : theme.ink }}
                    >
                      {cs.industry}
                    </span>
                  )}
                </div>
              </div>

              {/* Middle 2-column Challenge vs Solution */}
              <div className="grid grid-cols-2 gap-3 flex-1 min-h-0 items-stretch">
                <div
                  className="rounded-xl p-3.5 flex flex-col gap-1.5 min-h-0 overflow-y-auto"
                  style={{ background: theme.cardBg, border: `1px solid ${theme.border}` }}
                >
                  <div className="text-[11px] font-semibold pb-1.5" style={{ color: theme.muted, borderBottom: `1px solid ${theme.border}` }}>
                    Challenge
                  </div>
                  <p className="text-[11px] md:text-[11.5px] leading-relaxed" style={{ color: theme.secondaryInk }}>
                    {cs.challenge || slide.bullets[0] || "Manual processes and siloed data delayed executive decision cycles."}
                  </p>
                </div>

                <div
                  className="rounded-xl p-3.5 flex flex-col gap-1.5 min-h-0 overflow-y-auto"
                  style={{ background: `${accent}0A`, border: `1px solid ${accent}4D` }}
                >
                  <div className="text-[11px] font-semibold pb-1.5" style={{ color: accent, borderBottom: `1px solid ${accent}2E` }}>
                    Solution
                  </div>
                  <p className="text-[11px] md:text-[11.5px] leading-relaxed" style={{ color: theme.ink }}>
                    {cs.solution || slide.bullets[1] || "Implemented unified automated architecture with verified executive reporting."}
                  </p>
                </div>
              </div>

              {/* Verified Impact 3-KPI Strip */}
              {metrics.length > 0 && (
                <div
                  className="grid gap-2.5 rounded-xl px-4 py-2.5 shrink-0"
                  style={{
                    gridTemplateColumns: `repeat(${Math.max(1, metrics.length)}, minmax(0, 1fr))`,
                    background: theme.coverBg,
                    color: theme.coverInk,
                  }}
                >
                  {metrics.map((m, i) => (
                    <div key={i} className="min-w-0">
                      <div className="text-[9.5px] truncate" style={{ color: theme.coverMuted }}>
                        {m.label}
                      </div>
                      <div
                        className={`font-semibold tabular-nums leading-tight mt-0.5 truncate ${
                          theaterMode ? "text-[20px] md:text-[24px]" : "text-[16px] md:text-[18px]"
                        }`}
                        style={{ color: i === 0 ? accent : "#FFFFFF" }}
                      >
                        {m.value}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Optional italic quote */}
              {cs.quote && (
                <div className="flex items-start gap-2 px-1 text-[10.5px] italic shrink-0" style={{ color: theme.secondaryInk }}>
                  <Quote className="h-3.5 w-3.5 shrink-0 mt-0.5 not-italic" style={{ color: accent }} />
                  <span className="line-clamp-2">&ldquo;{cs.quote}&rdquo;</span>
                </div>
              )}
            </div>
          );
        })()}

        {/* 15. AGENDA NAVIGATOR */}
        {slide.layout === "agenda_navigator" && (() => {
          const items = (
            slide.agenda_items && slide.agenda_items.length > 0
              ? slide.agenda_items
              : (slide.bullets || []).slice(0, 6).map((b, i) => ({
                  number: String(i + 1).padStart(2, "0"),
                  title: b.split(":")[0]?.replace(/\*\*/g, "").trim() || `Chapter ${i + 1}`,
                  subtitle: b.includes(":") ? b.split(":").slice(1).join(":").trim() : "",
                  duration: "10 min",
                }))
          ).slice(0, 6);
          const cols = items.length <= 4 ? 2 : 3;
          return (
            <div
              className="grid gap-2.5 h-full min-h-0 content-center"
              style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
            >
              {items.map((it, i) => (
                <div
                  key={i}
                  className="rounded-xl p-3.5 flex flex-col justify-between gap-2 min-w-0"
                  style={{
                    background: theme.cardBg,
                    border: `1px solid ${i === 0 ? `${accent}55` : theme.border}`,
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`font-semibold tabular-nums leading-none ${
                        theaterMode ? "text-[22px]" : "text-[17px]"
                      }`}
                      style={{ color: accent }}
                    >
                      {it.number || String(i + 1).padStart(2, "0")}
                    </span>
                    {it.duration && (
                      <span
                        className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[9.5px] font-medium tabular-nums shrink-0"
                        style={{ background: theme.subtleBg, color: theme.muted }}
                      >
                        <Clock className="h-2.5 w-2.5" />
                        {it.duration}
                      </span>
                    )}
                  </div>
                  <div className="min-w-0">
                    <div className="text-[12px] font-semibold leading-snug line-clamp-2" style={{ color: theme.ink }}>
                      {it.title}
                    </div>
                    {it.subtitle && (
                      <div className="text-[10px] mt-1 leading-snug line-clamp-2" style={{ color: theme.muted }}>
                        {it.subtitle}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          );
        })()}

        {/* 12. EXECUTIVE TAKEAWAYS */}
        {slide.layout === "executive_takeaways" && (() => {
          const decisions = slide.decision_items || [];
          if (decisions.length > 0) {
            return (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 h-full min-h-0 items-stretch">
                {decisions.slice(0, 4).map((d, i) => (
                  <div
                    key={i}
                    className="rounded-xl p-4 flex flex-col justify-between gap-2.5 min-w-0"
                    style={{
                      background: theme.cardBg,
                      border: `1px solid ${i === 0 ? `${accent}66` : theme.border}`,
                    }}
                  >
                    <div>
                      <div className="text-[18px] font-semibold tabular-nums leading-none" style={{ color: accent }}>
                        {String(i + 1).padStart(2, "0")}
                      </div>
                      <p className="mt-2.5 text-[11.5px] font-semibold leading-snug" style={{ color: theme.ink }}>
                        {d.decision}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1.5 pt-2" style={{ borderTop: `1px solid ${theme.border}` }}>
                      {d.owner && (
                        <span className="rounded-md px-2 py-0.5 text-[9.5px] font-medium" style={{ background: theme.subtleBg, color: theme.secondaryInk }}>
                          {d.owner}
                        </span>
                      )}
                      {d.deadline && (
                        <span className="rounded-md px-2 py-0.5 text-[9.5px] font-medium tabular-nums" style={{ background: theme.subtleBg, color: theme.muted }}>
                          {d.deadline}
                        </span>
                      )}
                      {d.impact && (
                        <span className="rounded-md px-2 py-0.5 text-[9.5px] font-medium" style={{ background: `${accent}16`, color: theme.isDark ? accent : theme.ink }}>
                          {d.impact}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            );
          }

          return (
            <div className="grid grid-cols-1 md:grid-cols-[0.88fr_1.62fr] gap-4 h-full min-h-0 items-stretch">
              <div
                className="rounded-xl p-4 md:p-5 flex flex-col justify-center"
                style={{ background: theme.coverBg, color: theme.coverInk }}
              >
                <div className="text-[10.5px] font-medium" style={{ color: accent }}>
                  {slide.key_metric_label || "Key outcome"}
                </div>
                <div className="text-[24px] md:text-[28px] font-semibold tabular-nums leading-tight mt-1">
                  {slide.key_metric_value || "Decision"}
                </div>
                <p className="text-[11px] mt-2.5 leading-relaxed" style={{ color: theme.coverMuted }}>
                  {slide.subtitle || deck.brief.call_to_action || deck.brief.goal}
                </p>
              </div>
              <div className="flex flex-col justify-center gap-2">
                {slide.bullets.slice(0, 4).map((b, i) => (
                  <div
                    key={i}
                    className="rounded-xl px-3.5 py-2.5 flex items-start gap-3 text-[11px] leading-snug"
                    style={{ background: theme.cardBg, border: `1px solid ${theme.border}` }}
                  >
                    <span className="text-[12px] font-semibold tabular-nums shrink-0 mt-0.5" style={{ color: accent }}>
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <span>{renderBoldLead(b, theme.ink, theme.secondaryInk)}</span>
                  </div>
                ))}
              </div>
            </div>
          );
        })()}
      </div>

      {/* Bottom Key Takeaway / So-What Editorial Bar */}
      {slide.takeaway_callout && (
        <div
          className="mb-2 rounded-lg px-3.5 py-1.5 flex items-center gap-2.5 text-[10.5px] shrink-0"
          style={{
            background: `${accent}0E`,
            border: `1px solid ${accent}33`,
            color: theme.ink,
          }}
        >
          <span className="font-semibold shrink-0" style={{ color: accent }}>
            So what:
          </span>
          <span className="truncate font-medium">{slide.takeaway_callout}</span>
        </div>
      )}

      {/* Footer */}
      <div
        className="pt-1.5 flex items-center justify-between gap-3 text-[9.5px] shrink-0"
        style={{ borderTop: `1px solid ${theme.border}`, color: theme.muted }}
      >
        <div className="flex items-center gap-2 min-w-0 truncate">
          <span className="truncate">
            {deck.brief.brand_name || "DeckArchitect"}
            {slide.source_note
              ? `  ·  ${
                  clientPitchMode
                    ? (slide.source_note || "").replace(/\bSQL:\s*[^·|]+/gi, "").trim()
                    : slide.source_note
                }`
              : ""}
          </span>
          {!clientPitchMode && slide.sql_provenance && (
            <span className="hidden md:inline font-mono text-[9px] truncate opacity-75">
              · SQL
            </span>
          )}
        </div>
        <span className="font-medium tabular-nums shrink-0">
          {slide.slide_number} / {totalSlides}
        </span>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Fullscreen Theater Mode (Portalized Dark Cinema Overlay)                   */
/* -------------------------------------------------------------------------- */
function TheaterOverlay({
  open,
  onClose,
  slides,
  currentIdx,
  onSelectIdx,
  deck,
  theme,
  accent,
  clientPitchMode,
  onToggleClientPitch,
}: {
  open: boolean;
  onClose: () => void;
  slides: DeckSlide[];
  currentIdx: number;
  onSelectIdx: (idx: number) => void;
  deck: DeckProjectRecord;
  theme: ThemePalette;
  accent: string;
  clientPitchMode: boolean;
  onToggleClientPitch: () => void;
}) {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  if (!mounted || !open) return null;
  const active = slides[currentIdx];
  if (!active) return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[90] flex flex-col items-center justify-center p-4 md:p-8"
      style={{ background: "#0A0A0A" }}
    >
      {/* Full viewport crisp 16:9 slide */}
      <div className="w-full max-w-[1440px] max-h-[calc(100vh-96px)] aspect-[16/9] rounded-xl overflow-hidden shadow-2xl">
        <SlideStageCanvas
          slide={active}
          deck={deck}
          theme={theme}
          accent={accent}
          totalSlides={slides.length}
          clientPitchMode={clientPitchMode}
          theaterMode
        />
      </div>

      {/* Minimal Floating HUD */}
      <div
        className="fixed bottom-4 left-1/2 -translate-x-1/2 flex items-center gap-2 rounded-full px-3 py-1.5"
        style={{
          background: "rgba(24,24,27,0.88)",
          border: "1px solid rgba(255,255,255,0.14)",
          backdropFilter: "blur(12px)",
          color: "#F4F4F5",
        }}
      >
        <button
          type="button"
          disabled={currentIdx === 0}
          onClick={() => onSelectIdx(Math.max(0, currentIdx - 1))}
          className="h-7 w-7 rounded-full flex items-center justify-center hover:bg-white/10 disabled:opacity-30 cursor-pointer"
          aria-label="Previous slide"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
        <span className="text-[12px] font-medium tabular-nums px-2">
          {currentIdx + 1} / {slides.length}
        </span>
        <button
          type="button"
          disabled={currentIdx >= slides.length - 1}
          onClick={() => onSelectIdx(Math.min(slides.length - 1, currentIdx + 1))}
          className="h-7 w-7 rounded-full flex items-center justify-center hover:bg-white/10 disabled:opacity-30 cursor-pointer"
          aria-label="Next slide"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
        <div className="h-4 w-px bg-white/15 mx-1" />
        <button
          type="button"
          onClick={onToggleClientPitch}
          className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium hover:bg-white/10 cursor-pointer"
          style={{ color: clientPitchMode ? "#34D399" : "#D4D4D8" }}
        >
          {clientPitchMode ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
          <span>{clientPitchMode ? "Pitch mode on" : "Client pitch"}</span>
        </button>
        <button
          type="button"
          onClick={onClose}
          className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium hover:bg-white/10 text-zinc-300 cursor-pointer"
          aria-label="Exit presentation"
        >
          <Minimize2 className="h-3.5 w-3.5" />
          <span>Esc</span>
        </button>
      </div>
    </div>,
    document.body
  );
}

/* -------------------------------------------------------------------------- */
/* Main LiveDeckStudio Component                                              */
/* -------------------------------------------------------------------------- */
export default function LiveDeckStudio({
  deck,
  executionMode = "free_python",
  token,
  onSaveSlides,
  onRefineSlide,
  onUpdateBrief,
  onUploadTemplate,
  onAddSlide,
  onReorderSlides,
  onDeckUpdated,
}: LiveDeckStudioProps) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [clientPitchMode, setClientPitchMode] = useState(false);
  const [theaterMode, setTheaterMode] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [exportingKey, setExportingKey] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [addMenuOpen, setAddMenuOpen] = useState(false);

  // Full SlideOverDrawer editor state
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [draftSlide, setDraftSlide] = useState<DeckSlide | null>(null);
  const [savingEdit, setSavingEdit] = useState(false);
  const [learnEdit, setLearnEdit] = useState(false);
  const [learnNote, setLearnNote] = useState("");
  const [editorSection, setEditorSection] = useState<"content" | "visual" | "data" | "structure" | "notes">("content");

  // Right Inspector tab (v3: Edit · Visuals · AI Refine · Design)
  const [inspectorTab, setInspectorTab] = useState<"edit" | "visuals" | "refine" | "design">("edit");

  // v3 Visuals tab state (AI Visual Generator + Asset Library)
  const [visualPrompt, setVisualPrompt] = useState("");
  const [visualStyle, setVisualStyle] = useState<VisualStyleType>("cinematic_photo");
  const [generatingVisual, setGeneratingVisual] = useState(false);
  const [visualSourceBadge, setVisualSourceBadge] = useState<string | null>(null);
  const [visualError, setVisualError] = useState<string | null>(null);
  const [assetCategory, setAssetCategory] = useState<string>("all");
  const [assets, setAssets] = useState<VisualAssetItem[]>([]);
  const [loadingAssets, setLoadingAssets] = useState(false);
  const [uploadingAsset, setUploadingAsset] = useState(false);

  // v3 1-click QBR Data Refresh state
  const [refreshingData, setRefreshingData] = useState(false);
  const [refreshSummary, setRefreshSummary] = useState<string | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);

  // AI Refine + 1-click Undo snapshot
  const [refineText, setRefineText] = useState("");
  const [learnRefine, setLearnRefine] = useState(true);
  const [refining, setRefining] = useState(false);
  const [refineElapsed, setRefineElapsed] = useState(0);
  const [undoSnapshot, setUndoSnapshot] = useState<{ slideIdx: number; slide: DeckSlide } | null>(null);
  const [undoing, setUndoing] = useState(false);
  const [mutatingSlides, setMutatingSlides] = useState(false);

  const exportRef = useRef<HTMLDivElement>(null);
  const addRef = useRef<HTMLDivElement>(null);
  const logoInputRef = useRef<HTMLInputElement>(null);
  const tplInputRef = useRef<HTMLInputElement>(null);
  const assetUploadRef = useRef<HTMLInputElement>(null);
  const refreshDataRef = useRef<HTMLInputElement>(null);

  const slides = deck.slides || [];
  const safeIdx = Math.min(selectedIdx, Math.max(0, slides.length - 1));
  const activeSlide = slides[safeIdx];

  const theme = THEME_PALETTES[deck.brief.theme_id] || THEME_PALETTES["navy-emerald"];
  const accent =
    deck.brief.theme_id === "custom"
      ? deck.brief.brand_color || theme.defaultAccent
      : deck.brief.brand_color || theme.defaultAccent;

  // Keep Visual Generator prompt synced with active slide
  useEffect(() => {
    if (!activeSlide) return;
    setVisualPrompt(activeSlide.hero_image_prompt || activeSlide.action_title || "");
    if (
      activeSlide.hero_image_style &&
      VISUAL_STYLE_CARDS.some((c) => c.id === activeSlide.hero_image_style)
    ) {
      setVisualStyle(activeSlide.hero_image_style as VisualStyleType);
    }
    setVisualSourceBadge(null);
    setVisualError(null);
  }, [activeSlide?.slide_number, deck.deck_id]);

  // Load curated asset gallery whenever Visuals tab is opened or category changes
  const loadAssetGallery = useCallback(
    async (category: string) => {
      setLoadingAssets(true);
      setVisualError(null);
      try {
        const res = await api.listAssets(
          category === "all"
            ? { include_builtin: true }
            : category === "__uploads__"
            ? { include_builtin: false }
            : { category, include_builtin: true },
          token
        );
        const list = res?.assets || [];
        setAssets(category === "__uploads__" ? list.filter((a) => !a.is_builtin) : list);
      } catch (err) {
        setVisualError(err instanceof Error ? err.message : "Could not load asset library");
      } finally {
        setLoadingAssets(false);
      }
    },
    [token]
  );

  useEffect(() => {
    if (inspectorTab === "visuals") {
      void loadAssetGallery(assetCategory);
    }
  }, [inspectorTab, assetCategory, loadAssetGallery]);

  // Elapsed timer during refine
  useEffect(() => {
    if (!refining) {
      setRefineElapsed(0);
      return;
    }
    const t0 = Date.now();
    const id = window.setInterval(() => setRefineElapsed((Date.now() - t0) / 1000), 200);
    return () => window.clearInterval(id);
  }, [refining]);

  // Reset undo snapshot when switching deck
  useEffect(() => {
    setUndoSnapshot(null);
    setSelectedIdx(0);
    setDrawerOpen(false);
    setDraftSlide(null);
    setRefreshSummary(null);
    setRefreshError(null);
  }, [deck.deck_id]);

  // Close popovers on outside click
  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (exportRef.current && !exportRef.current.contains(e.target as Node)) {
        setExportOpen(false);
      }
      if (addRef.current && !addRef.current.contains(e.target as Node)) {
        setAddMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  // Keyboard shortcuts: F (Theater), ←/→ (navigate), Esc (close Theater)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTyping =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);

      if (e.key === "Escape") {
        if (theaterMode) {
          setTheaterMode(false);
          e.preventDefault();
        }
        setExportOpen(false);
        setAddMenuOpen(false);
        return;
      }

      if (isTyping || drawerOpen) return;

      if (e.key === "f" || e.key === "F") {
        if (slides.length > 0) {
          setTheaterMode((v) => !v);
          e.preventDefault();
        }
      } else if (e.key === "ArrowRight") {
        setSelectedIdx((i) => Math.min(slides.length - 1, i + 1));
      } else if (e.key === "ArrowLeft") {
        setSelectedIdx((i) => Math.max(0, i - 1));
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [theaterMode, drawerOpen, slides.length]);

  const handleDualExport = useCallback(
    async (fmt: "pptx" | "pdf" | "html", mode: ExportMode) => {
      const key = `${fmt}-${mode}`;
      setExportingKey(key);
      setExportError(null);
      try {
        const url = api.exportDeckUrl(deck.deck_id, fmt, mode);
        const filename = `${safeSlug(deck.title)}-${mode === "client" ? "client-safe" : "internal"}.${fmt}`;
        await downloadDeckFile(url, filename, token);
        setExportOpen(false);
      } catch (err) {
        setExportError(err instanceof Error ? err.message : "Export failed");
      } finally {
        setExportingKey(null);
      }
    },
    [deck.deck_id, deck.title, token]
  );

  // Slide management handlers
  const handleAddSlide = async (layout: SlideLayoutType, defaultTitle: string) => {
    setAddMenuOpen(false);
    setMutatingSlides(true);
    try {
      const newSlide = makeStarterSlide(layout, defaultTitle, safeIdx + 2);
      if (onAddSlide) {
        await onAddSlide({
          layout,
          action_title: defaultTitle,
          insert_after: activeSlide?.slide_number ?? slides.length,
          slide: newSlide,
        });
      } else {
        const copy = [...slides];
        copy.splice(safeIdx + 1, 0, newSlide);
        await onSaveSlides(renumberSlides(copy));
      }
      setSelectedIdx(safeIdx + 1);
    } finally {
      setMutatingSlides(false);
    }
  };

  const handleDuplicateSlide = async (idx: number) => {
    setMutatingSlides(true);
    try {
      const dup = cloneSlide(slides[idx]);
      dup.action_title = `${dup.action_title} (Copy)`;
      const copy = [...slides];
      copy.splice(idx + 1, 0, dup);
      await onSaveSlides(renumberSlides(copy));
      setSelectedIdx(idx + 1);
    } finally {
      setMutatingSlides(false);
    }
  };

  const handleMoveSlide = async (idx: number, dir: -1 | 1) => {
    const targetIdx = idx + dir;
    if (targetIdx < 0 || targetIdx >= slides.length) return;
    setMutatingSlides(true);
    try {
      const copy = [...slides];
      const [item] = copy.splice(idx, 1);
      copy.splice(targetIdx, 0, item);
      if (onReorderSlides) {
        await onReorderSlides(copy.map((s) => s.slide_number));
      } else {
        await onSaveSlides(renumberSlides(copy));
      }
      setSelectedIdx(targetIdx);
    } finally {
      setMutatingSlides(false);
    }
  };

  const handleDeleteSlide = async (idx: number) => {
    if (slides.length <= 1) return;
    setMutatingSlides(true);
    try {
      const copy = slides.filter((_, i) => i !== idx);
      await onSaveSlides(renumberSlides(copy));
      setSelectedIdx(Math.max(0, Math.min(idx, copy.length - 1)));
    } finally {
      setMutatingSlides(false);
    }
  };

  // Full editor drawer handlers
  const openFullEditor = () => {
    if (!activeSlide) return;
    setDraftSlide(cloneSlide(activeSlide));
    setEditorSection("content");
    setLearnEdit(false);
    setLearnNote("");
    setDrawerOpen(true);
  };

  const commitSlideEdit = async () => {
    if (!draftSlide) return;
    setSavingEdit(true);
    try {
      const cleaned: DeckSlide = {
        ...draftSlide,
        bullets: (draftSlide.bullets || []).map((b) => b.trim()).filter(Boolean),
        left_column: draftSlide.left_column
          ? {
              ...draftSlide.left_column,
              items: (draftSlide.left_column.items || []).map((s) => s.trim()).filter(Boolean),
            }
          : {},
        right_column: draftSlide.right_column
          ? {
              ...draftSlide.right_column,
              items: (draftSlide.right_column.items || []).map((s) => s.trim()).filter(Boolean),
            }
          : {},
        matrix_quadrants: draftSlide.matrix_quadrants
          ? draftSlide.matrix_quadrants.map((q) => ({
              ...q,
              items: (q.items || []).map((s) => s.trim()).filter(Boolean),
            }))
          : draftSlide.matrix_quadrants,
        pricing_tiers: draftSlide.pricing_tiers
          ? draftSlide.pricing_tiers.map((t) => ({
              ...t,
              features: (t.features || []).map((f) => f.trim()).filter(Boolean),
            }))
          : draftSlide.pricing_tiers,
      };
      const updated = slides.map((s, idx) => (idx === safeIdx ? cleaned : s));
      await onSaveSlides(updated, {
        record_learning: learnEdit && Boolean(learnNote.trim()),
        learning_note: learnNote.trim(),
      });
      setDrawerOpen(false);
      setDraftSlide(null);
    } finally {
      setSavingEdit(false);
    }
  };

  const quickUpdateActive = async (patch: Partial<DeckSlide>) => {
    const updated = slides.map((s, idx) => (idx === safeIdx ? { ...s, ...patch } : s));
    await onSaveSlides(updated);
  };

  // v3 AI Visual Generator handler
  const handleGenerateVisual = async () => {
    if (!activeSlide) return;
    const promptToUse = (visualPrompt || activeSlide.action_title || "").trim();
    if (!promptToUse) return;
    setGeneratingVisual(true);
    setVisualError(null);
    setVisualSourceBadge(null);
    try {
      const res = await api.generateSlideVisual(
        deck.deck_id,
        activeSlide.slide_number,
        {
          prompt: promptToUse,
          style: visualStyle,
          execution_mode: executionMode,
          use_ai_if_available: true,
        },
        token
      );
      const imageUrl = res.image_data_url || res.slide?.hero_image_data_url || "";
      const providerLower = (res.provider_used || "").toLowerCase();
      const sourceText =
        providerLower.includes("gemini") || providerLower.includes("imagen") || providerLower.includes("openai") || providerLower.includes("dall") || providerLower.includes("vertex")
          ? `AI Image (${res.provider_used})`
          : "Studio Visual Engine (Procedural HD)";
      setVisualSourceBadge(sourceText);

      if (res.deck) {
        onDeckUpdated?.(res.deck);
      } else if (imageUrl) {
        await quickUpdateActive({
          hero_image_data_url: imageUrl,
          hero_image_prompt: promptToUse,
          hero_image_style: visualStyle,
        });
      }
    } catch (err) {
      setVisualError(err instanceof Error ? err.message : "Visual generation failed");
    } finally {
      setGeneratingVisual(false);
    }
  };

  const handleApplyAsset = async (asset: VisualAssetItem) => {
    if (!activeSlide || !asset.data_url) return;
    setVisualError(null);
    await quickUpdateActive({
      hero_image_data_url: asset.data_url,
      hero_image_style: asset.style || visualStyle,
      visual_caption: activeSlide.visual_caption || asset.title,
    });
    setVisualSourceBadge(asset.is_builtin ? "Curated Studio Asset" : "Uploaded Photo");
  };

  const handleUploadVisualAsset = async (file?: File) => {
    if (!file || !activeSlide) return;
    setUploadingAsset(true);
    setVisualError(null);
    try {
      const title = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim() || "Uploaded photo";
      const targetCategory =
        assetCategory !== "all" && assetCategory !== "__uploads__"
          ? assetCategory
          : "Executive Strategy & Boardroom";
      const res = await api.uploadVisualAsset(file, title, targetCategory, token);
      const created = res.asset;
      if (created) {
        setAssets((prev) => [created, ...prev.filter((a) => a.asset_id !== created.asset_id)]);
        await quickUpdateActive({
          hero_image_data_url: created.data_url,
          hero_image_style: created.style || "cinematic_photo",
          visual_caption: activeSlide.visual_caption || created.title,
        });
        setVisualSourceBadge("Uploaded Photo");
      } else {
        await loadAssetGallery(assetCategory);
      }
    } catch (err) {
      setVisualError(err instanceof Error ? err.message : "Photo upload failed");
    } finally {
      setUploadingAsset(false);
    }
  };

  const handleClearVisual = async () => {
    if (!activeSlide) return;
    setVisualSourceBadge(null);
    await quickUpdateActive({ hero_image_data_url: "" });
  };

  // v3 1-Click QBR Data Refresh handler
  const handleRefreshDataFile = async (file?: File) => {
    if (!file) return;
    setRefreshingData(true);
    setRefreshError(null);
    setRefreshSummary(null);
    try {
      const updatedDeck = await api.refreshDeckData(deck.deck_id, [file], token);
      if (updatedDeck && updatedDeck.deck_id) {
        onDeckUpdated?.(updatedDeck);
      }
      const tableCount = updatedDeck?.tables?.length ?? deck.tables.length;
      const slideCount = updatedDeck?.slides?.length ?? deck.slides.length;
      const note = updatedDeck?.critique_notes?.[0];
      setRefreshSummary(
        `Refreshed from ${file.name} · ${tableCount} tables · ${slideCount} slides synced${
          note ? ` · ${note}` : ""
        }`
      );
    } catch (err) {
      setRefreshError(err instanceof Error ? err.message : "Failed to refresh dataset");
    } finally {
      setRefreshingData(false);
    }
  };

  // AI Refine + 1-click Undo
  const handleRefine = async (customInstruction?: string) => {
    const text = (customInstruction ?? refineText).trim();
    if (!text || !activeSlide) return;
    const preSnapshot = cloneSlide(activeSlide);
    setRefining(true);
    try {
      setUndoSnapshot({ slideIdx: safeIdx, slide: preSnapshot });
      await onRefineSlide(activeSlide.slide_number, text, learnRefine);
      if (!customInstruction) setRefineText("");
    } catch (err) {
      setUndoSnapshot(null);
      throw err;
    } finally {
      setRefining(false);
    }
  };

  const handleUndoRefine = async () => {
    if (!undoSnapshot) return;
    setUndoing(true);
    try {
      const updated = slides.map((s, idx) =>
        idx === undoSnapshot.slideIdx
          ? { ...undoSnapshot.slide, slide_number: s.slide_number }
          : s
      );
      await onSaveSlides(updated);
      setSelectedIdx(undoSnapshot.slideIdx);
      setUndoSnapshot(null);
    } finally {
      setUndoing(false);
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

  // Empty state
  if (!slides.length || !activeSlide) {
    return (
      <div className="surface-card p-12 text-center">
        <Layers className="h-7 w-7 mx-auto mb-3 text-[var(--text-muted)]" />
        <p className="text-[14px] font-semibold text-[var(--text-primary)]">
          No slides generated yet
        </p>
        <p className="text-[12.5px] mt-1 max-w-md mx-auto text-[var(--text-muted)]">
          Return to Outline &amp; SQL and run Generate Full Deck to build customer-ready executive slides grounded in your verified data.
        </p>
      </div>
    );
  }

  const activeVer = getVerificationMeta(activeSlide.verification_badge, activeSlide.data_verified);

  return (
    <div className="space-y-3">
      {/* ================================================================= */}
      {/* Top Boardroom Action Bar                                          */}
      {/* ================================================================= */}
      <div className="surface-card px-3.5 py-2 flex flex-wrap items-center justify-between gap-2.5">
        {/* Left: Slide navigation */}
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={safeIdx === 0}
            onClick={() => setSelectedIdx((i) => Math.max(0, i - 1))}
            className="btn-secondary h-8 w-8 rounded-lg flex items-center justify-center"
            title="Previous slide (←)"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="text-[12.5px] font-semibold tabular-nums px-1.5 text-[var(--text-primary)]">
            {activeSlide.slide_number} / {slides.length}
          </span>
          <button
            type="button"
            disabled={safeIdx >= slides.length - 1}
            onClick={() => setSelectedIdx((i) => Math.min(slides.length - 1, i + 1))}
            className="btn-secondary h-8 w-8 rounded-lg flex items-center justify-center"
            title="Next slide (→)"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
          <span className="ml-1 hidden sm:inline-flex items-center rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[11.5px] font-medium text-[var(--text-secondary)]">
            {LAYOUT_LABELS[activeSlide.layout]}
          </span>
        </div>

        {/* Center: 10-Theme Compact Swatch Pills */}
        <div className="flex items-center gap-0.5 rounded-lg bg-[var(--bg-subtle)] p-1 border border-[var(--border-hairline)] overflow-x-auto max-w-full">
          {THEME_LIST.map((tid) => {
            const p = THEME_PALETTES[tid];
            const active = deck.brief.theme_id === tid;
            const secondDot = tid === "custom" ? accent : p.dotSecondary;
            return (
              <button
                key={tid}
                type="button"
                onClick={() =>
                  onUpdateBrief(
                    tid === "custom"
                      ? { theme_id: tid }
                      : { theme_id: tid, brand_color: p.defaultAccent }
                  )
                }
                title={p.label}
                aria-label={`Switch theme to ${p.label}`}
                className={`inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[10.5px] font-medium transition-all cursor-pointer shrink-0 ${
                  active
                    ? "bg-[var(--bg-surface)] text-[var(--text-primary)] border border-[var(--border-hairline)] shadow-xs"
                    : "text-[var(--text-muted)] hover:text-[var(--text-primary)] border border-transparent"
                }`}
              >
                <span className="inline-flex items-center -space-x-1 shrink-0">
                  <span
                    className="h-2.5 w-2.5 rounded-full border border-black/20"
                    style={{ background: p.dotPrimary }}
                  />
                  <span
                    className="h-2.5 w-2.5 rounded-full border border-black/20"
                    style={{ background: secondDot }}
                  />
                </span>
                {active && <span className="hidden 2xl:inline">{p.label.split(" ")[0]}</span>}
              </button>
            );
          })}
        </div>

        {/* Right: Refresh Data, Privacy Curtain, Present, Dual-Mode Export */}
        <div className="flex items-center gap-2">
          {deck.tables && deck.tables.length > 0 && (
            <>
              <input
                ref={refreshDataRef}
                type="file"
                accept=".xlsx,.xlsm,.csv,.tsv"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void handleRefreshDataFile(f);
                  e.target.value = "";
                }}
              />
              <button
                type="button"
                disabled={refreshingData}
                onClick={() => refreshDataRef.current?.click()}
                className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12px] font-medium disabled:opacity-60"
                title="Upload a newer Excel/CSV workbook to refresh KPIs, charts, and tables automatically"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshingData ? "animate-spin" : ""}`} />
                <span className="hidden md:inline">{refreshingData ? "Refreshing..." : "Refresh Data"}</span>
              </button>
            </>
          )}

          <button
            type="button"
            onClick={() => setClientPitchMode((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[12px] font-medium transition-colors cursor-pointer ${
              clientPitchMode
                ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent-strong)]"
                : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--border-strong)]"
            }`}
            title="Hide internal badges, quality scores, SQL provenance, and speaker notes during live client calls"
          >
            {clientPitchMode ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
            <span>Client Pitch</span>
          </button>

          <button
            type="button"
            onClick={() => setTheaterMode(true)}
            className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12px] font-medium"
            title="Fullscreen theater mode (F)"
          >
            <Maximize2 className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Present</span>
          </button>

          {/* Dual-Mode Export Dropdown */}
          <div ref={exportRef} className="relative">
            <button
              type="button"
              onClick={() => {
                setExportOpen((v) => !v);
                setExportError(null);
              }}
              className="btn-primary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium"
            >
              {exportingKey ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Download className="h-3.5 w-3.5" />
              )}
              <span>Export</span>
              <ChevronDown className="h-3.5 w-3.5 opacity-80" />
            </button>

            {exportOpen && (
              <div
                className="absolute right-0 top-[calc(100%+6px)] z-50 w-[268px] rounded-xl p-1.5 border"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  borderColor: "var(--border-strong)",
                  boxShadow: "0 18px 40px -12px rgba(24, 24, 27, 0.22)",
                }}
              >
                <div className="px-2.5 pt-1.5 pb-1">
                  <div className="text-[12px] font-semibold text-[var(--text-primary)] flex items-center gap-1.5">
                    <ShieldCheck className="h-3.5 w-3.5 text-[var(--accent)]" />
                    Client-Safe Pack
                  </div>
                  <div className="text-[10.5px] text-[var(--text-muted)]">
                    No notes · No raw SQL
                  </div>
                </div>
                {(
                  [
                    { fmt: "pptx" as const, label: "PowerPoint (.pptx)", icon: Presentation },
                    { fmt: "pdf" as const, label: "16:9 Visual PDF (.pdf)", icon: FileText },
                    { fmt: "html" as const, label: "Interactive HTML (.html)", icon: Globe },
                  ]
                ).map((item) => {
                  const Icon = item.icon;
                  const busy = exportingKey === `${item.fmt}-client`;
                  return (
                    <button
                      key={`client-${item.fmt}`}
                      type="button"
                      disabled={Boolean(exportingKey)}
                      onClick={() => handleDualExport(item.fmt, "client")}
                      className="w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-[12px] text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer disabled:opacity-50"
                    >
                      <span className="inline-flex items-center gap-2">
                        <Icon className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
                        {item.label}
                      </span>
                      {busy && <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent)]" />}
                    </button>
                  );
                })}

                <div className="my-1.5 border-t border-[var(--border-hairline)]" />

                <div className="px-2.5 pt-1 pb-1">
                  <div className="text-[12px] font-semibold text-[var(--text-primary)]">
                    Internal Presenter Pack
                  </div>
                  <div className="text-[10.5px] text-[var(--text-muted)]">
                    Includes notes, provenance &amp; scorecard
                  </div>
                </div>
                {(
                  [
                    { fmt: "pptx" as const, label: "PowerPoint + Notes", icon: Presentation },
                    { fmt: "pdf" as const, label: "PDF + Notes", icon: FileText },
                    { fmt: "html" as const, label: "HTML + Notes Drawer", icon: Globe },
                  ]
                ).map((item) => {
                  const Icon = item.icon;
                  const busy = exportingKey === `${item.fmt}-internal`;
                  return (
                    <button
                      key={`internal-${item.fmt}`}
                      type="button"
                      disabled={Boolean(exportingKey)}
                      onClick={() => handleDualExport(item.fmt, "internal")}
                      className="w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-[12px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer disabled:opacity-50"
                    >
                      <span className="inline-flex items-center gap-2">
                        <Icon className="h-3.5 w-3.5 opacity-80" />
                        {item.label}
                      </span>
                      {busy && <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent)]" />}
                    </button>
                  );
                })}

                {exportError && (
                  <div className="mt-1 rounded-lg bg-[var(--status-danger-bg)] px-2.5 py-1.5 text-[11px] text-[var(--status-danger)]">
                    {exportError}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Dismissible QBR Data Refresh Summary / Error Banner */}
      {(refreshSummary || refreshError) && (
        <div
          className={`rounded-xl border px-3.5 py-2 flex items-center justify-between gap-3 text-[12px] ${
            refreshError
              ? "bg-[var(--status-danger-bg)] border-[var(--status-danger)]/25 text-[var(--status-danger)]"
              : "bg-[var(--accent-soft)] border-[var(--accent-border)] text-[var(--text-primary)]"
          }`}
        >
          <span className="inline-flex items-center gap-2 min-w-0">
            {refreshError ? (
              <AlertCircle className="h-4 w-4 shrink-0" />
            ) : (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--accent)]" />
            )}
            <span className="truncate font-medium">
              {refreshError || refreshSummary}
            </span>
          </span>
          <button
            type="button"
            onClick={() => {
              setRefreshSummary(null);
              setRefreshError(null);
            }}
            className="rounded p-1 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer shrink-0"
            aria-label="Dismiss refresh status"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* ================================================================= */}
      {/* Main 3-Column Studio Grid                                         */}
      {/* ================================================================= */}
      <div className="grid grid-cols-1 lg:grid-cols-[192px_minmax(0,1fr)_316px] gap-3.5 items-start">
        {/* LEFT: Visual Miniature Filmstrip + Slide Management */}
        <aside className="surface-card p-2.5 space-y-2 max-h-[calc(100vh-180px)] min-h-[420px] flex flex-col">
          <div className="flex items-center justify-between gap-1.5 px-1">
            <span className="text-[12px] font-semibold text-[var(--text-primary)]">
              Slides{" "}
              <span className="font-mono text-[11px] font-normal tabular-nums text-[var(--text-muted)]">
                {slides.length}
              </span>
            </span>

            <div ref={addRef} className="relative">
              <button
                type="button"
                disabled={mutatingSlides}
                onClick={() => setAddMenuOpen((v) => !v)}
                className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                title="Add new slide after current"
              >
                <Plus className="h-3 w-3" />
                Add
              </button>

              {addMenuOpen && (
                <div className="glass-panel absolute left-0 top-[calc(100%+6px)] z-40 w-[205px] max-h-[320px] overflow-y-auto rounded-xl p-1.5">
                  <div className="px-2 py-1 text-[11px] font-medium text-[var(--text-muted)]">
                    Choose slide layout
                  </div>
                  {ADD_SLIDE_TEMPLATES.map((tpl) => (
                    <button
                      key={tpl.layout}
                      type="button"
                      onClick={() => handleAddSlide(tpl.layout, tpl.defaultTitle)}
                      className="w-full text-left rounded-lg px-2 py-1.5 text-[12px] text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer"
                    >
                      {tpl.label}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto space-y-2 pr-0.5">
            {slides.map((sl, idx) => {
              const isActive = idx === safeIdx;
              const vMeta = getVerificationMeta(sl.verification_badge, sl.data_verified);
              return (
                <div
                  key={`${sl.slide_number}-${idx}`}
                  onClick={() => setSelectedIdx(idx)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setSelectedIdx(idx);
                    }
                  }}
                  className={`group rounded-[10px] p-1.5 transition-all cursor-pointer border ${
                    isActive
                      ? "bg-[var(--accent-soft)] border-[var(--accent-border)]"
                      : "bg-transparent border-transparent hover:bg-[var(--bg-subtle)] hover:border-[var(--border-hairline)]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1 mb-1 px-0.5">
                    <div className="flex items-center gap-1.5">
                      <span
                        className="text-[10.5px] font-semibold tabular-nums"
                        style={{ color: isActive ? "var(--accent-strong)" : "var(--text-muted)" }}
                      >
                        {String(sl.slide_number).padStart(2, "0")}
                      </span>
                      {!clientPitchMode && (
                        <span
                          className="h-1.5 w-1.5 rounded-full shrink-0"
                          style={{ background: vMeta.dotColor }}
                          title={vMeta.label}
                        />
                      )}
                    </div>
                    <span className="text-[10px] truncate text-[var(--text-muted)]">
                      {LAYOUT_LABELS[sl.layout]?.split(" ")[0]}
                    </span>
                  </div>

                  <SlideThumbnailSkeleton slide={sl} theme={theme} accent={accent} />

                  <div className="mt-1 px-0.5 text-[10.5px] font-medium leading-snug line-clamp-2 text-[var(--text-primary)]">
                    {sl.action_title}
                  </div>

                  {/* Slide actions: visible on active or hover */}
                  <div
                    className={`mt-1 flex items-center justify-end gap-0.5 px-0.5 transition-opacity ${
                      isActive ? "opacity-100" : "opacity-0 group-hover:opacity-100"
                    }`}
                  >
                    <button
                      type="button"
                      disabled={idx === 0 || mutatingSlides}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleMoveSlide(idx, -1);
                      }}
                      className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-surface)] disabled:opacity-25 cursor-pointer"
                      title="Move up"
                    >
                      <ArrowUp className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      disabled={idx === slides.length - 1 || mutatingSlides}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleMoveSlide(idx, 1);
                      }}
                      className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-surface)] disabled:opacity-25 cursor-pointer"
                      title="Move down"
                    >
                      <ArrowDown className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      disabled={mutatingSlides}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleDuplicateSlide(idx);
                      }}
                      className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-surface)] cursor-pointer"
                      title="Duplicate slide"
                    >
                      <Copy className="h-3 w-3" />
                    </button>
                    {slides.length > 1 && (
                      <ConfirmButton
                        onConfirm={() => handleDeleteSlide(idx)}
                        confirmLabel="Delete?"
                        disabled={mutatingSlides}
                        title="Delete slide"
                        className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 hover:bg-rose-500/10 cursor-pointer"
                      >
                        <Trash2 className="h-3 w-3" />
                      </ConfirmButton>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </aside>

        {/* CENTER: Responsive 16:9 Boardroom Stage */}
        <main className="space-y-3 min-w-0">
          <FocusStage stageKey={`slide-${deck.deck_id}-${activeSlide.slide_number}`}>
            <div
              className="w-full aspect-[16/9] rounded-[14px] overflow-hidden border border-[var(--border-hairline)]"
              style={{ boxShadow: "var(--card-shadow)" }}
            >
              <SlideStageCanvas
                slide={activeSlide}
                deck={deck}
                theme={theme}
                accent={accent}
                totalSlides={slides.length}
                clientPitchMode={clientPitchMode}
                onOpenVisualsTab={() => setInspectorTab("visuals")}
              />
            </div>
          </FocusStage>

          {/* Speaker Notes (Hidden live when Client Pitch Curtain is ON!) */}
          {!clientPitchMode ? (
            <div className="surface-card px-4 py-3 flex items-start justify-between gap-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-[11.5px] font-medium text-[var(--text-muted)]">
                  <span>Speaker notes</span>
                  {activeSlide.sql_provenance && (
                    <span className="inline-flex items-center gap-1 rounded bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)]">
                      <Database className="h-2.5 w-2.5" />
                      SQL grounded
                    </span>
                  )}
                </div>
                <p className="text-[12.5px] mt-1 leading-relaxed text-[var(--text-secondary)]">
                  {activeSlide.speaker_notes || "No speaker notes yet. Open Edit Full Slide Content to add presenter guidance."}
                </p>
              </div>
              <button
                type="button"
                onClick={openFullEditor}
                className="btn-secondary shrink-0 inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11.5px] font-medium"
              >
                <Edit3 className="h-3.5 w-3.5" />
                Edit
              </button>
            </div>
          ) : (
            <div className="surface-recessed px-4 py-2.5 flex items-center justify-between gap-3 text-[12px] text-[var(--text-secondary)]">
              <span className="inline-flex items-center gap-2">
                <EyeOff className="h-3.5 w-3.5 text-[var(--accent)]" />
                Client Pitch curtain is active — internal badges, SQL provenance, quality score, and speaker notes are hidden.
              </span>
              <button
                type="button"
                onClick={() => setClientPitchMode(false)}
                className="text-[11.5px] font-medium text-[var(--text-primary)] underline cursor-pointer shrink-0"
              >
                Turn off
              </button>
            </div>
          )}
        </main>

        {/* RIGHT: Inspector Panel (v3: Edit · Visuals · AI Refine · Design) */}
        <aside className="surface-card p-3.5 space-y-3.5 max-h-[calc(100vh-180px)] overflow-y-auto">
          <SegmentedControl
            layoutGroup="studio-inspector-tabs"
            size="sm"
            className="w-full justify-between"
            value={inspectorTab}
            onChange={(v) => setInspectorTab(v)}
            options={[
              { id: "edit", label: "Edit" },
              { id: "visuals", label: "Visuals" },
              { id: "refine", label: "Refine" },
              { id: "design", label: "Design" },
            ]}
          />

          {/* TAB: EDIT */}
          {inspectorTab === "edit" && (
            <div className="space-y-3.5">
              <button
                type="button"
                onClick={openFullEditor}
                className="btn-primary w-full inline-flex items-center justify-center gap-2 rounded-lg py-2 text-[12.5px] font-medium"
              >
                <Edit3 className="h-3.5 w-3.5" />
                Edit Full Slide Content
              </button>

              <div className="space-y-2.5 pt-2 border-t border-[var(--border-hairline)]">
                <div className="text-[12px] font-semibold text-[var(--text-primary)] flex items-center gap-1.5">
                  <Sliders className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                  Quick layout &amp; chart
                </div>
                <div>
                  <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1">
                    Slide layout
                  </label>
                  <StyledSelect
                    value={activeSlide.layout}
                    options={LAYOUT_OPTIONS}
                    ariaLabel="Slide layout"
                    onChange={(val) => quickUpdateActive({ layout: val as SlideLayoutType })}
                  />
                </div>
                <div>
                  <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1">
                    Chart visualization
                  </label>
                  <StyledSelect
                    value={activeSlide.chart_type}
                    options={CHART_OPTIONS}
                    ariaLabel="Chart visualization"
                    onChange={(val) => quickUpdateActive({ chart_type: val as ChartType })}
                  />
                </div>
              </div>

              {/* Active Slide Summary */}
              <div className="pt-2.5 border-t border-[var(--border-hairline)] space-y-2 text-[11.5px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[var(--text-muted)]">Data points</span>
                  <span className="font-mono tabular-nums text-[var(--text-primary)]">
                    {activeSlide.chart_series.length}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[var(--text-muted)]">Bullets</span>
                  <span className="font-mono tabular-nums text-[var(--text-primary)]">
                    {activeSlide.bullets.length}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[var(--text-muted)]">Table rows</span>
                  <span className="font-mono tabular-nums text-[var(--text-primary)]">
                    {activeSlide.table_rows.length}
                  </span>
                </div>
              </div>

              {/* Internal Verification & Quality Summary (hidden in Client Pitch!) */}
              {!clientPitchMode && (
                <div className="pt-2.5 border-t border-[var(--border-hairline)] space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11.5px] text-[var(--text-muted)]">Provenance</span>
                    <span
                      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10.5px] font-medium"
                      style={{ background: activeVer.bgColor, color: activeVer.textColor }}
                    >
                      <span className="h-1.5 w-1.5 rounded-full" style={{ background: activeVer.dotColor }} />
                      {activeVer.label}
                    </span>
                  </div>

                  {deck.quality_score != null && (
                    <div className="rounded-lg bg-[var(--bg-subtle)] px-3 py-2 flex items-center justify-between">
                      <div>
                        <div className="text-[10.5px] text-[var(--text-muted)]">Quality score</div>
                        <div className="text-[15px] font-semibold tabular-nums text-[var(--text-primary)]">
                          {deck.quality_score} / 100
                        </div>
                      </div>
                      <CheckCircle2 className="h-4.5 w-4.5 text-[var(--accent)]" />
                    </div>
                  )}

                  {activeSlide.sql_provenance && (
                    <div className="rounded-lg bg-[var(--bg-subtle)] p-2.5">
                      <div className="text-[10.5px] font-medium text-[var(--text-muted)] mb-1">
                        SQL provenance
                      </div>
                      <pre className="font-mono text-[10px] text-[var(--text-secondary)] whitespace-pre-wrap break-words max-h-[84px] overflow-y-auto">
                        {activeSlide.sql_provenance}
                      </pre>
                    </div>
                  )}

                  {deck.memory_sources_used.length > 0 && (
                    <div>
                      <div className="text-[11px] font-medium text-[var(--text-muted)] flex items-center gap-1 mb-1">
                        <Brain className="h-3 w-3 text-[var(--accent)]" />
                        Memory grounding
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {deck.memory_sources_used.slice(0, 5).map((m, i) => (
                          <span
                            key={i}
                            className="rounded-md bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[10px] text-[var(--text-secondary)]"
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
          )}

          {/* TAB: VISUALS (AI Photo/Illustration Generator + Asset Library) */}
          {inspectorTab === "visuals" && (
            <div className="space-y-4">
              {/* Current visual preview strip */}
              {activeSlide.hero_image_data_url && (
                <div className="rounded-lg overflow-hidden border border-[var(--border-hairline)]">
                  <div className="relative aspect-[16/9] bg-[var(--bg-subtle)]">
                    <img
                      src={activeSlide.hero_image_data_url}
                      alt={activeSlide.visual_caption || activeSlide.action_title}
                      className="w-full h-full object-cover"
                    />
                    <button
                      type="button"
                      onClick={() => void handleClearVisual()}
                      className="absolute top-1.5 right-1.5 rounded-md px-2 py-0.5 text-[10.5px] font-medium text-white cursor-pointer hover:bg-black/80"
                      style={{ background: "rgba(15, 17, 20, 0.72)", backdropFilter: "blur(6px)" }}
                    >
                      Clear visual
                    </button>
                  </div>
                  {visualSourceBadge && (
                    <div className="px-2.5 py-1.5 bg-[var(--bg-subtle)] flex items-center justify-between gap-2 text-[10.5px]">
                      <span className="inline-flex items-center gap-1.5 font-medium text-[var(--text-secondary)] truncate">
                        <span className="h-1.5 w-1.5 rounded-full shrink-0" style={{ background: "var(--accent)" }} />
                        {visualSourceBadge}
                      </span>
                    </div>
                  )}
                </div>
              )}

              {/* AI Visual Generator */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12px] font-semibold text-[var(--text-primary)] inline-flex items-center gap-1.5">
                    <Wand2 className="h-3.5 w-3.5 text-[var(--accent)]" />
                    AI visual generator
                  </span>
                </div>

                <div>
                  <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1">
                    Visual prompt
                  </label>
                  <textarea
                    rows={3}
                    value={visualPrompt}
                    onChange={(e) => setVisualPrompt(e.target.value)}
                    placeholder="Describe the scene, mood, or architectural concept..."
                    className="input-field w-full px-2.5 py-2 text-[11.5px] resize-none"
                  />
                </div>

                <div>
                  <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1.5">
                    Art direction style
                  </label>
                  <div className="grid grid-cols-2 gap-1.5">
                    {VISUAL_STYLE_CARDS.map((card) => {
                      const Icon = card.icon;
                      const selected = visualStyle === card.id;
                      return (
                        <button
                          key={card.id}
                          type="button"
                          onClick={() => setVisualStyle(card.id)}
                          className={`rounded-lg border p-1.5 text-left transition-colors cursor-pointer ${
                            card.id === "flat_vector" ? "col-span-2" : ""
                          } ${
                            selected
                              ? "border-[var(--accent-border)] bg-[var(--accent-soft)]"
                              : "border-[var(--border-hairline)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)]"
                          }`}
                        >
                          <div className="flex items-center gap-2">
                            <span
                              className="h-6 w-6 rounded-md flex items-center justify-center text-white shrink-0"
                              style={{ background: card.swatch }}
                            >
                              <Icon className="h-3 w-3" />
                            </span>
                            <div className="min-w-0">
                              <div className="text-[10.5px] font-semibold text-[var(--text-primary)] truncate leading-tight">
                                {card.label}
                              </div>
                              <div className="text-[9.5px] text-[var(--text-muted)] truncate">
                                {card.hint}
                              </div>
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <button
                  type="button"
                  disabled={generatingVisual || !visualPrompt.trim()}
                  onClick={() => void handleGenerateVisual()}
                  className="btn-primary w-full inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-[12px] font-medium"
                >
                  {generatingVisual ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Generating visual...
                    </>
                  ) : (
                    <>
                      <Wand2 className="h-3.5 w-3.5" />
                      Generate Visual
                    </>
                  )}
                </button>

                {!activeSlide.hero_image_data_url && visualSourceBadge && (
                  <div className="text-[10.5px] text-[var(--text-secondary)] flex items-center gap-1.5">
                    <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
                    {visualSourceBadge}
                  </div>
                )}

                {visualError && (
                  <div className="rounded-lg bg-[var(--status-danger-bg)] px-2.5 py-1.5 text-[11px] text-[var(--status-danger)]">
                    {visualError}
                  </div>
                )}
              </div>

              {/* Curated Visual Asset Gallery + Upload Photo */}
              <div className="pt-3 border-t border-[var(--border-hairline)] space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12px] font-semibold text-[var(--text-primary)] inline-flex items-center gap-1.5">
                    <ImageIcon className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                    Asset library
                  </span>
                  <input
                    ref={assetUploadRef}
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void handleUploadVisualAsset(f);
                      e.target.value = "";
                    }}
                  />
                  <button
                    type="button"
                    disabled={uploadingAsset}
                    onClick={() => assetUploadRef.current?.click()}
                    className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                  >
                    {uploadingAsset ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <Upload className="h-3 w-3" />
                    )}
                    Upload Photo
                  </button>
                </div>

                {/* Category pills */}
                <div className="flex flex-wrap gap-1">
                  {ASSET_CATEGORIES.map((cat) => {
                    const activeCat = assetCategory === cat.id;
                    return (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => setAssetCategory(cat.id)}
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium transition-colors cursor-pointer border ${
                          activeCat
                            ? "bg-[var(--text-primary)] text-[var(--cta-fg)] border-transparent"
                            : "bg-[var(--bg-subtle)] text-[var(--text-secondary)] border-[var(--border-hairline)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        {cat.label}
                      </button>
                    );
                  })}
                </div>

                {loadingAssets ? (
                  <div className="py-6 flex items-center justify-center text-[11.5px] text-[var(--text-muted)] gap-1.5">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Loading studio assets...
                  </div>
                ) : assets.length === 0 ? (
                  <div className="rounded-lg bg-[var(--bg-subtle)] px-3 py-5 text-center text-[11px] text-[var(--text-muted)]">
                    No assets in this category yet. Generate a visual above or upload a PNG/JPEG/WEBP photo.
                  </div>
                ) : (
                  <div className="grid grid-cols-2 gap-1.5 max-h-[290px] overflow-y-auto pr-0.5">
                    {assets.map((asset) => {
                      const applied =
                        Boolean(activeSlide.hero_image_data_url) &&
                        activeSlide.hero_image_data_url === asset.data_url;
                      return (
                        <button
                          key={asset.asset_id}
                          type="button"
                          onClick={() => void handleApplyAsset(asset)}
                          title={asset.title}
                          className={`group relative aspect-[16/10] rounded-lg overflow-hidden border transition-all cursor-pointer ${
                            applied
                              ? "border-[var(--accent)] ring-1 ring-[var(--accent)]"
                              : "border-[var(--border-hairline)] hover:border-[var(--border-strong)]"
                          }`}
                        >
                          <img
                            src={asset.data_url}
                            alt={asset.title}
                            className="w-full h-full object-cover"
                          />
                          <div
                            className="absolute inset-x-0 bottom-0 px-1.5 py-1 text-[9.5px] font-medium text-white truncate opacity-0 group-hover:opacity-100 transition-opacity text-left"
                            style={{ background: "linear-gradient(180deg, transparent 0%, rgba(10,12,15,0.85) 100%)" }}
                          >
                            {asset.title}
                          </div>
                          {applied && (
                            <span
                              className="absolute top-1 right-1 h-4 w-4 rounded-full flex items-center justify-center text-white"
                              style={{ background: "var(--accent)" }}
                            >
                              <Check className="h-2.5 w-2.5" />
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB: AI REFINE */}
          {inspectorTab === "refine" && (
            <div className="space-y-3">
              <div>
                <div className="text-[12.5px] font-semibold text-[var(--text-primary)]">
                  Refine Slide #{activeSlide.slide_number}
                </div>
                <p className="text-[11.5px] mt-0.5 text-[var(--text-muted)]">
                  Rewrites only this slide while preserving verified figures.
                </p>
              </div>

              {/* Quick Refine Chips */}
              <div className="flex flex-wrap gap-1.5">
                {QUICK_REFINE_CHIPS.map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    disabled={refining}
                    onClick={() => handleRefine(chip)}
                    className="rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--border-strong)] transition-colors cursor-pointer disabled:opacity-45"
                  >
                    {chip}
                  </button>
                ))}
              </div>

              <textarea
                rows={4}
                value={refineText}
                onChange={(e) => setRefineText(e.target.value)}
                placeholder='e.g. "Switch to waterfall bridge, tighten bullets to 12 words, highlight Q4 risk"'
                className="input-field w-full px-3 py-2 text-[12px] resize-none"
              />

              <label className="flex items-start gap-2 text-[11px] text-[var(--text-secondary)] cursor-pointer">
                <input
                  type="checkbox"
                  className="mt-0.5 accent-[var(--accent)]"
                  checked={learnRefine}
                  onChange={(e) => setLearnRefine(e.target.checked)}
                />
                <span>Save preference to AI Learning Memory for future decks</span>
              </label>

              <button
                type="button"
                disabled={!refineText.trim() || refining}
                onClick={() => handleRefine()}
                className="btn-primary w-full inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-[12.5px] font-medium"
              >
                {refining ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Refining ({refineElapsed.toFixed(1)}s)
                  </>
                ) : (
                  <>
                    <Sparkles className="h-3.5 w-3.5" />
                    Refine Slide #{activeSlide.slide_number}
                  </>
                )}
              </button>

              {undoSnapshot && (
                <button
                  type="button"
                  disabled={undoing}
                  onClick={handleUndoRefine}
                  className="btn-secondary w-full inline-flex items-center justify-center gap-1.5 rounded-lg py-1.5 text-[12px] font-medium"
                >
                  {undoing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Undo2 className="h-3.5 w-3.5" />
                  )}
                  Undo Last Refine (Slide #{undoSnapshot.slideIdx + 1})
                </button>
              )}

              {deck.critique_notes.length > 0 && !clientPitchMode && (
                <div className="pt-2.5 border-t border-[var(--border-hairline)]">
                  <div className="text-[11px] font-semibold text-[var(--text-primary)] mb-1.5">
                    Critic notes
                  </div>
                  <ul className="space-y-1 text-[11px] text-[var(--text-secondary)]">
                    {deck.critique_notes.slice(0, 4).map((n, i) => (
                      <li key={i} className="leading-snug">
                        • {n}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* TAB: DESIGN */}
          {inspectorTab === "design" && (
            <div className="space-y-3.5">
              <div>
                <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1">
                  Active slide layout
                </label>
                <StyledSelect
                  value={activeSlide.layout}
                  options={LAYOUT_OPTIONS}
                  ariaLabel="Active slide layout"
                  onChange={(val) => quickUpdateActive({ layout: val as SlideLayoutType })}
                />
              </div>

              <div>
                <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1.5">
                  Executive theme
                </label>
                <div className="grid grid-cols-1 gap-1.5">
                  {THEME_LIST.map((tid) => {
                    const p = THEME_PALETTES[tid];
                    const active = deck.brief.theme_id === tid;
                    return (
                      <button
                        key={tid}
                        type="button"
                        onClick={() =>
                          onUpdateBrief(
                            tid === "custom"
                              ? { theme_id: tid }
                              : { theme_id: tid, brand_color: p.defaultAccent }
                          )
                        }
                        className={`flex items-center justify-between rounded-lg border px-2.5 py-2 text-[12px] font-medium transition-colors cursor-pointer ${
                          active
                            ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
                            : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        <span className="inline-flex items-center gap-2">
                          <span className="inline-flex items-center -space-x-1">
                            <span
                              className="h-3 w-3 rounded-full border border-black/15"
                              style={{ background: p.dotPrimary }}
                            />
                            <span
                              className="h-3 w-3 rounded-full border border-black/15"
                              style={{ background: tid === "custom" ? accent : p.dotSecondary }}
                            />
                          </span>
                          {p.label}
                        </span>
                        {active && <Check className="h-3.5 w-3.5 text-[var(--accent)]" />}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1">
                  Brand name
                </label>
                <input
                  type="text"
                  value={deck.brief.brand_name || ""}
                  onChange={(e) => onUpdateBrief({ brand_name: e.target.value })}
                  placeholder="Your company name"
                  className="input-field w-full px-2.5 py-1.5 text-[12px]"
                />
              </div>

              <div>
                <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1">
                  Brand accent color
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    value={accent}
                    onChange={(e) => onUpdateBrief({ brand_color: e.target.value })}
                    className="h-8 w-10 rounded-md cursor-pointer border border-[var(--border-hairline)] bg-transparent p-0.5"
                  />
                  <input
                    type="text"
                    value={accent}
                    onChange={(e) => {
                      const v = e.target.value;
                      if (/^#[0-9a-fA-F]{0,6}$/.test(v)) {
                        void onUpdateBrief({ brand_color: v });
                      }
                    }}
                    className="input-field flex-1 px-2.5 py-1.5 text-[12px] font-mono tabular-nums"
                  />
                </div>
              </div>

              <div>
                <label className="text-[11px] font-medium text-[var(--text-muted)] block mb-1">
                  Company logo (PNG / JPG / WebP)
                </label>
                <input
                  ref={logoInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                  onChange={(e) => {
                    handleLogoPick(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => logoInputRef.current?.click()}
                    className="btn-secondary flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg py-1.5 text-[12px] font-medium"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    {deck.brief.brand_logo_data_url ? "Replace logo" : "Upload logo"}
                  </button>
                  {deck.brief.brand_logo_data_url && (
                    <button
                      type="button"
                      onClick={() => onUpdateBrief({ brand_logo_data_url: "" })}
                      className="btn-ghost rounded-lg px-2.5 py-1.5 text-[12px] text-[var(--text-muted)]"
                    >
                      Clear
                    </button>
                  )}
                </div>
              </div>

              <div className="pt-3 border-t border-[var(--border-hairline)] space-y-2">
                <label className="text-[11px] font-medium text-[var(--text-muted)] block">
                  Corporate .pptx master (deck override)
                </label>
                <div className="flex items-start gap-1.5 text-[10.5px] text-[var(--text-muted)] leading-snug">
                  <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                  <span>
                    Overrides your global default template stored in My Company for this deck only.
                  </span>
                </div>
                <input
                  ref={tplInputRef}
                  type="file"
                  accept=".pptx"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void onUploadTemplate(f);
                    e.target.value = "";
                  }}
                />
                <button
                  type="button"
                  onClick={() => tplInputRef.current?.click()}
                  className="btn-secondary w-full inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-[12px] font-medium"
                >
                  <FileUp className="h-3.5 w-3.5" />
                  {deck.custom_template_filename ? "Template active (Replace)" : "Upload deck .pptx"}
                </button>
              </div>
            </div>
          )}
        </aside>
      </div>

      {/* ================================================================= */}
      {/* Portalized Fullscreen Theater Mode                                */}
      {/* ================================================================= */}
      <TheaterOverlay
        open={theaterMode}
        onClose={() => setTheaterMode(false)}
        slides={slides}
        currentIdx={safeIdx}
        onSelectIdx={setSelectedIdx}
        deck={deck}
        theme={theme}
        accent={accent}
        clientPitchMode={clientPitchMode}
        onToggleClientPitch={() => setClientPitchMode((v) => !v)}
      />

      {/* ================================================================= */}
      {/* Portalized SlideOverDrawer — Full Slide Content Editor            */}
      {/* ================================================================= */}
      <SlideOverDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={`Edit Slide #${draftSlide?.slide_number ?? activeSlide.slide_number}`}
        subtitle={draftSlide ? LAYOUT_LABELS[draftSlide.layout] : ""}
        widthClass="max-w-[600px]"
        footer={
          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              className="btn-secondary rounded-lg px-3.5 py-2 text-[12.5px] font-medium"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={savingEdit || !draftSlide}
              onClick={commitSlideEdit}
              className="btn-primary inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-[12.5px] font-medium"
            >
              {savingEdit ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
              Save slide changes
            </button>
          </div>
        }
      >
        {draftSlide && (
          <div className="space-y-4">
            <SegmentedControl
              layoutGroup="studio-editor-sections"
              size="sm"
              className="w-full justify-between"
              value={editorSection}
              onChange={(v) => setEditorSection(v)}
              options={[
                { id: "content", label: "Text" },
                { id: "visual", label: "Visual" },
                { id: "data", label: "Data" },
                { id: "structure", label: "Layouts" },
                { id: "notes", label: "Notes" },
              ]}
            />

            {/* SECTION: VISUAL METADATA */}
            {editorSection === "visual" && (
              <div className="space-y-3.5">
                {draftSlide.hero_image_data_url ? (
                  <div className="rounded-xl overflow-hidden border border-[var(--border-hairline)]">
                    <div className="relative aspect-[16/9] bg-[var(--bg-subtle)]">
                      <img
                        src={draftSlide.hero_image_data_url}
                        alt={draftSlide.visual_caption || draftSlide.action_title}
                        className="w-full h-full object-cover"
                      />
                      <button
                        type="button"
                        onClick={() => setDraftSlide({ ...draftSlide, hero_image_data_url: "" })}
                        className="absolute top-2 right-2 rounded-md px-2.5 py-1 text-[11px] font-medium text-white cursor-pointer hover:bg-black/80"
                        style={{ background: "rgba(15, 17, 20, 0.75)", backdropFilter: "blur(6px)" }}
                      >
                        Clear visual
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="rounded-xl bg-[var(--bg-subtle)] px-4 py-6 text-center text-[12px] text-[var(--text-muted)]">
                    No visual attached to this slide yet. Save your prompt below, or open the Visuals inspector tab to generate or pick from the library.
                  </div>
                )}

                <div>
                  <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                    Visual prompt (AI image / procedural artwork guidance)
                  </label>
                  <textarea
                    rows={3}
                    value={draftSlide.hero_image_prompt || ""}
                    placeholder="Describe the scene, lighting, composition, or architectural concept..."
                    onChange={(e) => setDraftSlide({ ...draftSlide, hero_image_prompt: e.target.value })}
                    className="input-field w-full px-3 py-2 text-[12px]"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Visual caption pill
                    </label>
                    <input
                      type="text"
                      value={draftSlide.visual_caption || ""}
                      placeholder="e.g. Jakarta Tier-4 Data Center"
                      onChange={(e) => setDraftSlide({ ...draftSlide, visual_caption: e.target.value })}
                      className="input-field w-full px-3 py-1.5 text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Art direction style
                    </label>
                    <StyledSelect
                      value={draftSlide.hero_image_style || "cinematic_photo"}
                      options={VISUAL_STYLE_CARDS.map((c) => ({ value: c.id, label: c.label }))}
                      onChange={(val) => setDraftSlide({ ...draftSlide, hero_image_style: val })}
                    />
                  </div>
                </div>
              </div>
            )}

            {/* SECTION: TEXT & KPIs */}
            {editorSection === "content" && (
              <div className="space-y-3.5">
                <div>
                  <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                    Layout
                  </label>
                  <StyledSelect
                    value={draftSlide.layout}
                    options={LAYOUT_OPTIONS}
                    onChange={(val) => setDraftSlide({ ...draftSlide, layout: val as SlideLayoutType })}
                  />
                </div>

                <div>
                  <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                    Action title
                  </label>
                  <input
                    type="text"
                    value={draftSlide.action_title}
                    onChange={(e) => setDraftSlide({ ...draftSlide, action_title: e.target.value })}
                    className="input-field w-full px-3 py-2 text-[12.5px]"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Kicker / section
                    </label>
                    <input
                      type="text"
                      value={draftSlide.kicker}
                      onChange={(e) => setDraftSlide({ ...draftSlide, kicker: e.target.value })}
                      className="input-field w-full px-3 py-1.5 text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Subtitle
                    </label>
                    <input
                      type="text"
                      value={draftSlide.subtitle}
                      onChange={(e) => setDraftSlide({ ...draftSlide, subtitle: e.target.value })}
                      className="input-field w-full px-3 py-1.5 text-[12px]"
                    />
                  </div>
                </div>

                <div>
                  <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                    So-What takeaway callout
                  </label>
                  <input
                    type="text"
                    value={draftSlide.takeaway_callout || ""}
                    onChange={(e) => setDraftSlide({ ...draftSlide, takeaway_callout: e.target.value })}
                    placeholder="Concise executive implication shown along the bottom bar"
                    className="input-field w-full px-3 py-1.5 text-[12px]"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Hero metric label
                    </label>
                    <input
                      type="text"
                      value={draftSlide.key_metric_label}
                      onChange={(e) => setDraftSlide({ ...draftSlide, key_metric_label: e.target.value })}
                      className="input-field w-full px-3 py-1.5 text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Hero metric value
                    </label>
                    <input
                      type="text"
                      value={draftSlide.key_metric_value}
                      onChange={(e) => setDraftSlide({ ...draftSlide, key_metric_value: e.target.value })}
                      className="input-field w-full px-3 py-1.5 text-[12px] font-mono tabular-nums"
                    />
                  </div>
                </div>

                <div>
                  <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                    Bullets (1 per line — supports **Bold lead:** explanation)
                  </label>
                  <textarea
                    rows={4}
                    value={draftSlide.bullets.join("\n")}
                    onChange={(e) =>
                      setDraftSlide({
                        ...draftSlide,
                        bullets: e.target.value.split("\n"),
                      })
                    }
                    className="input-field w-full px-3 py-2 text-[12px]"
                  />
                </div>

                {/* KPI Cards */}
                <div className="pt-2 border-t border-[var(--border-hairline)] space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">KPI cards</span>
                    <button
                      type="button"
                      onClick={() =>
                        setDraftSlide({
                          ...draftSlide,
                          kpi_cards: [
                            ...(draftSlide.kpi_cards || []),
                            { label: "Metric", value: "0", delta: "" },
                          ],
                        })
                      }
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add KPI
                    </button>
                  </div>
                  {(draftSlide.kpi_cards || []).map((kc, i) => (
                    <div key={i} className="grid grid-cols-[1fr_0.8fr_0.8fr_auto] gap-1.5 items-center">
                      <input
                        type="text"
                        value={kc.label}
                        placeholder="Label"
                        onChange={(e) => {
                          const next = [...draftSlide.kpi_cards];
                          next[i] = { ...next[i], label: e.target.value };
                          setDraftSlide({ ...draftSlide, kpi_cards: next });
                        }}
                        className="input-field px-2 py-1.5 text-[11.5px]"
                      />
                      <input
                        type="text"
                        value={kc.value}
                        placeholder="Value"
                        onChange={(e) => {
                          const next = [...draftSlide.kpi_cards];
                          next[i] = { ...next[i], value: e.target.value };
                          setDraftSlide({ ...draftSlide, kpi_cards: next });
                        }}
                        className="input-field px-2 py-1.5 text-[11.5px] font-mono tabular-nums"
                      />
                      <input
                        type="text"
                        value={kc.delta || ""}
                        placeholder="Delta"
                        onChange={(e) => {
                          const next = [...draftSlide.kpi_cards];
                          next[i] = { ...next[i], delta: e.target.value };
                          setDraftSlide({ ...draftSlide, kpi_cards: next });
                        }}
                        className="input-field px-2 py-1.5 text-[11.5px]"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          setDraftSlide({
                            ...draftSlide,
                            kpi_cards: draftSlide.kpi_cards.filter((_, idx) => idx !== i),
                          })
                        }
                        className="rounded p-1.5 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* SECTION: CHART & TABLE */}
            {editorSection === "data" && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Chart type
                    </label>
                    <StyledSelect
                      value={draftSlide.chart_type}
                      options={CHART_OPTIONS}
                      onChange={(val) => setDraftSlide({ ...draftSlide, chart_type: val as ChartType })}
                    />
                  </div>
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Unit (Rp, USD, %, etc.)
                    </label>
                    <input
                      type="text"
                      value={draftSlide.chart_unit}
                      onChange={(e) => setDraftSlide({ ...draftSlide, chart_unit: e.target.value })}
                      className="input-field w-full px-2.5 py-1.5 text-[12px]"
                    />
                  </div>
                </div>

                <div>
                  <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                    Chart title
                  </label>
                  <input
                    type="text"
                    value={draftSlide.chart_title}
                    onChange={(e) => setDraftSlide({ ...draftSlide, chart_title: e.target.value })}
                    className="input-field w-full px-2.5 py-1.5 text-[12px]"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Focus highlight label
                    </label>
                    <input
                      type="text"
                      value={draftSlide.highlight_label || ""}
                      placeholder="e.g. Q4 or Enterprise"
                      onChange={(e) => setDraftSlide({ ...draftSlide, highlight_label: e.target.value })}
                      className="input-field w-full px-2.5 py-1.5 text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                      Series names (comma-separated)
                    </label>
                    <input
                      type="text"
                      value={(draftSlide.series_names || []).join(", ")}
                      placeholder="Revenue, Margin %"
                      onChange={(e) =>
                        setDraftSlide({
                          ...draftSlide,
                          series_names: e.target.value
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean),
                        })
                      }
                      className="input-field w-full px-2.5 py-1.5 text-[12px]"
                    />
                  </div>
                </div>

                {/* Chart Series Rows */}
                <div className="space-y-2 pt-2 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Chart data series
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDraftSlide({
                          ...draftSlide,
                          chart_series: [
                            ...(draftSlide.chart_series || []),
                            { label: "New", value: 0 },
                          ],
                        })
                      }
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add row
                    </button>
                  </div>

                  <div className="grid grid-cols-[1.2fr_0.75fr_0.75fr_auto_auto] gap-1.5 text-[10px] text-[var(--text-muted)] px-0.5">
                    <span>Label</span>
                    <span>Primary</span>
                    <span>Secondary</span>
                    <span title="Mark as waterfall total">Tot</span>
                    <span />
                  </div>

                  <div className="space-y-1.5 max-h-[210px] overflow-y-auto pr-0.5">
                    {(draftSlide.chart_series || []).map((pt: ChartPoint, i: number) => (
                      <div
                        key={i}
                        className="grid grid-cols-[1.2fr_0.75fr_0.75fr_auto_auto] gap-1.5 items-center"
                      >
                        <input
                          type="text"
                          value={pt.label}
                          onChange={(e) => {
                            const next = [...draftSlide.chart_series];
                            next[i] = { ...next[i], label: e.target.value };
                            setDraftSlide({ ...draftSlide, chart_series: next });
                          }}
                          className="input-field px-2 py-1 text-[11.5px]"
                        />
                        <input
                          type="number"
                          value={pt.value}
                          onChange={(e) => {
                            const next = [...draftSlide.chart_series];
                            next[i] = { ...next[i], value: Number(e.target.value) };
                            setDraftSlide({ ...draftSlide, chart_series: next });
                          }}
                          className="input-field px-2 py-1 text-[11.5px] font-mono tabular-nums"
                        />
                        <input
                          type="number"
                          value={pt.secondary_value ?? ""}
                          placeholder="—"
                          onChange={(e) => {
                            const next = [...draftSlide.chart_series];
                            next[i] = {
                              ...next[i],
                              secondary_value: e.target.value === "" ? null : Number(e.target.value),
                            };
                            setDraftSlide({ ...draftSlide, chart_series: next });
                          }}
                          className="input-field px-2 py-1 text-[11.5px] font-mono tabular-nums"
                        />
                        <input
                          type="checkbox"
                          checked={Boolean(pt.is_total)}
                          title="Total bar (waterfall)"
                          onChange={(e) => {
                            const next = [...draftSlide.chart_series];
                            next[i] = { ...next[i], is_total: e.target.checked };
                            setDraftSlide({ ...draftSlide, chart_series: next });
                          }}
                          className="accent-[var(--accent)] mx-1"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setDraftSlide({
                              ...draftSlide,
                              chart_series: draftSlide.chart_series.filter((_, idx) => idx !== i),
                            })
                          }
                          className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Table Editor */}
                <div className="space-y-2 pt-3 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Table headers &amp; rows
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        const cols = Math.max(1, draftSlide.table_headers.length || 3);
                        const headers = draftSlide.table_headers.length
                          ? draftSlide.table_headers
                          : Array.from({ length: cols }, (_, k) => `Col ${k + 1}`);
                        setDraftSlide({
                          ...draftSlide,
                          table_headers: headers,
                          table_rows: [...draftSlide.table_rows, Array(cols).fill("")],
                        });
                      }}
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add row
                    </button>
                  </div>

                  <div>
                    <label className="text-[10.5px] text-[var(--text-muted)] block mb-1">
                      Headers (pipe-separated: Col A | Col B | Col C)
                    </label>
                    <input
                      type="text"
                      value={(draftSlide.table_headers || []).join(" | ")}
                      onChange={(e) =>
                        setDraftSlide({
                          ...draftSlide,
                          table_headers: e.target.value.split("|").map((s) => s.trim()),
                        })
                      }
                      className="input-field w-full px-2.5 py-1.5 text-[11.5px] font-mono"
                    />
                  </div>

                  <div className="space-y-1.5 max-h-[180px] overflow-y-auto pr-0.5">
                    {(draftSlide.table_rows || []).map((row, ri) => (
                      <div key={ri} className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={row.join(" | ")}
                          onChange={(e) => {
                            const next = [...draftSlide.table_rows];
                            next[ri] = e.target.value.split("|").map((s) => s.trim());
                            setDraftSlide({ ...draftSlide, table_rows: next });
                          }}
                          className="input-field flex-1 px-2 py-1 text-[11.5px] font-mono"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setDraftSlide({
                              ...draftSlide,
                              table_rows: draftSlide.table_rows.filter((_, idx) => idx !== ri),
                            })
                          }
                          className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* SECTION: STRUCTURED LAYOUT FIELDS */}
            {editorSection === "structure" && (
              <div className="space-y-4">
                {/* Comparison columns */}
                <div className="space-y-2">
                  <div className="text-[12px] font-semibold text-[var(--text-primary)]">
                    Comparison split columns
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div className="space-y-1.5">
                      <input
                        type="text"
                        value={draftSlide.left_column?.title || ""}
                        placeholder="Left title"
                        onChange={(e) =>
                          setDraftSlide({
                            ...draftSlide,
                            left_column: { ...draftSlide.left_column, title: e.target.value },
                          })
                        }
                        className="input-field w-full px-2.5 py-1.5 text-[11.5px]"
                      />
                      <textarea
                        rows={3}
                        value={(draftSlide.left_column?.items || []).join("\n")}
                        placeholder="Left items (1 per line)"
                        onChange={(e) =>
                          setDraftSlide({
                            ...draftSlide,
                            left_column: {
                              ...draftSlide.left_column,
                              items: e.target.value.split("\n"),
                            },
                          })
                        }
                        className="input-field w-full px-2.5 py-1.5 text-[11.5px]"
                      />
                    </div>
                    <div className="space-y-1.5">
                      <input
                        type="text"
                        value={draftSlide.right_column?.title || ""}
                        placeholder="Right title"
                        onChange={(e) =>
                          setDraftSlide({
                            ...draftSlide,
                            right_column: { ...draftSlide.right_column, title: e.target.value },
                          })
                        }
                        className="input-field w-full px-2.5 py-1.5 text-[11.5px]"
                      />
                      <textarea
                        rows={3}
                        value={(draftSlide.right_column?.items || []).join("\n")}
                        placeholder="Right items (1 per line)"
                        onChange={(e) =>
                          setDraftSlide({
                            ...draftSlide,
                            right_column: {
                              ...draftSlide.right_column,
                              items: e.target.value.split("\n"),
                            },
                          })
                        }
                        className="input-field w-full px-2.5 py-1.5 text-[11.5px]"
                      />
                    </div>
                  </div>
                </div>

                {/* Process steps */}
                <div className="space-y-2 pt-2 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Process steps
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDraftSlide({
                          ...draftSlide,
                          process_steps: [
                            ...(draftSlide.process_steps || []),
                            {
                              step: String((draftSlide.process_steps?.length || 0) + 1).padStart(2, "0"),
                              title: "Step",
                              owner: "",
                              detail: "",
                            },
                          ],
                        })
                      }
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add step
                    </button>
                  </div>
                  {(draftSlide.process_steps || []).map((st, i) => (
                    <div key={i} className="space-y-1 rounded-lg bg-[var(--bg-subtle)] p-2">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={st.step || ""}
                          placeholder="01"
                          onChange={(e) => {
                            const next = [...(draftSlide.process_steps || [])];
                            next[i] = { ...next[i], step: e.target.value };
                            setDraftSlide({ ...draftSlide, process_steps: next });
                          }}
                          className="input-field w-12 px-2 py-1 text-[11px] font-mono"
                        />
                        <input
                          type="text"
                          value={st.title || ""}
                          placeholder="Step title"
                          onChange={(e) => {
                            const next = [...(draftSlide.process_steps || [])];
                            next[i] = { ...next[i], title: e.target.value };
                            setDraftSlide({ ...draftSlide, process_steps: next });
                          }}
                          className="input-field flex-1 px-2 py-1 text-[11.5px]"
                        />
                        <input
                          type="text"
                          value={st.owner || ""}
                          placeholder="Owner"
                          onChange={(e) => {
                            const next = [...(draftSlide.process_steps || [])];
                            next[i] = { ...next[i], owner: e.target.value };
                            setDraftSlide({ ...draftSlide, process_steps: next });
                          }}
                          className="input-field w-24 px-2 py-1 text-[11px]"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setDraftSlide({
                              ...draftSlide,
                              process_steps: (draftSlide.process_steps || []).filter((_, idx) => idx !== i),
                            })
                          }
                          className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <input
                        type="text"
                        value={st.detail || ""}
                        placeholder="Detail description"
                        onChange={(e) => {
                          const next = [...(draftSlide.process_steps || [])];
                          next[i] = { ...next[i], detail: e.target.value };
                          setDraftSlide({ ...draftSlide, process_steps: next });
                        }}
                        className="input-field w-full px-2 py-1 text-[11.5px]"
                      />
                    </div>
                  ))}
                </div>

                {/* Timeline items */}
                <div className="space-y-2 pt-2 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Timeline milestones
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDraftSlide({
                          ...draftSlide,
                          timeline_items: [
                            ...(draftSlide.timeline_items || []),
                            { phase: "Phase", owner: "Team", milestone: "" },
                          ],
                        })
                      }
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add phase
                    </button>
                  </div>
                  {(draftSlide.timeline_items || []).map((it, i) => (
                    <div key={i} className="space-y-1 rounded-lg bg-[var(--bg-subtle)] p-2">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={it.phase}
                          placeholder="Phase"
                          onChange={(e) => {
                            const next = [...draftSlide.timeline_items];
                            next[i] = { ...next[i], phase: e.target.value };
                            setDraftSlide({ ...draftSlide, timeline_items: next });
                          }}
                          className="input-field flex-1 px-2 py-1 text-[11.5px]"
                        />
                        <input
                          type="text"
                          value={it.owner}
                          placeholder="Owner"
                          onChange={(e) => {
                            const next = [...draftSlide.timeline_items];
                            next[i] = { ...next[i], owner: e.target.value };
                            setDraftSlide({ ...draftSlide, timeline_items: next });
                          }}
                          className="input-field w-28 px-2 py-1 text-[11px]"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setDraftSlide({
                              ...draftSlide,
                              timeline_items: draftSlide.timeline_items.filter((_, idx) => idx !== i),
                            })
                          }
                          className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <input
                        type="text"
                        value={it.milestone}
                        placeholder="Milestone deliverables"
                        onChange={(e) => {
                          const next = [...draftSlide.timeline_items];
                          next[i] = { ...next[i], milestone: e.target.value };
                          setDraftSlide({ ...draftSlide, timeline_items: next });
                        }}
                        className="input-field w-full px-2 py-1 text-[11.5px]"
                      />
                    </div>
                  ))}
                </div>

                {/* Matrix 2x2 quadrants */}
                <div className="space-y-2 pt-2 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Matrix 2×2 quadrants
                    </span>
                    {(!draftSlide.matrix_quadrants || draftSlide.matrix_quadrants.length < 4) && (
                      <button
                        type="button"
                        onClick={() =>
                          setDraftSlide({
                            ...draftSlide,
                            matrix_quadrants: [
                              { label: "Quick wins", tone: "emerald", items: [] },
                              { label: "Strategic bets", tone: "blue", items: [] },
                              { label: "Fill-ins", tone: "slate", items: [] },
                              { label: "Deprioritize", tone: "rose", items: [] },
                            ],
                          })
                        }
                        className="btn-secondary rounded-md px-2 py-1 text-[11px] font-medium"
                      >
                        Initialize 4 quadrants
                      </button>
                    )}
                  </div>
                  {(draftSlide.matrix_quadrants || []).slice(0, 4).map((q, i) => (
                    <div key={i} className="space-y-1 rounded-lg bg-[var(--bg-subtle)] p-2">
                      <div className="grid grid-cols-[1fr_110px] gap-1.5">
                        <input
                          type="text"
                          value={q.label || ""}
                          placeholder="Quadrant label"
                          onChange={(e) => {
                            const next = [...(draftSlide.matrix_quadrants || [])];
                            next[i] = { ...next[i], label: e.target.value };
                            setDraftSlide({ ...draftSlide, matrix_quadrants: next });
                          }}
                          className="input-field px-2 py-1 text-[11.5px]"
                        />
                        <StyledSelect
                          value={q.tone || "slate"}
                          options={[
                            { value: "emerald", label: "Emerald" },
                            { value: "blue", label: "Blue" },
                            { value: "amber", label: "Amber" },
                            { value: "rose", label: "Rose" },
                            { value: "slate", label: "Slate" },
                          ]}
                          onChange={(val) => {
                            const next = [...(draftSlide.matrix_quadrants || [])];
                            next[i] = { ...next[i], tone: val };
                            setDraftSlide({ ...draftSlide, matrix_quadrants: next });
                          }}
                        />
                      </div>
                      <textarea
                        rows={2}
                        value={(q.items || []).join("\n")}
                        placeholder="Items (1 per line)"
                        onChange={(e) => {
                          const next = [...(draftSlide.matrix_quadrants || [])];
                          next[i] = { ...next[i], items: e.target.value.split("\n") };
                          setDraftSlide({ ...draftSlide, matrix_quadrants: next });
                        }}
                        className="input-field w-full px-2 py-1 text-[11.5px]"
                      />
                    </div>
                  ))}
                </div>

                {/* Decision items */}
                <div className="space-y-2 pt-2 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Executive decisions
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDraftSlide({
                          ...draftSlide,
                          decision_items: [
                            ...(draftSlide.decision_items || []),
                            { decision: "", owner: "", deadline: "", impact: "" },
                          ],
                        })
                      }
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add decision
                    </button>
                  </div>
                  {(draftSlide.decision_items || []).map((d, i) => (
                    <div key={i} className="space-y-1.5 rounded-lg bg-[var(--bg-subtle)] p-2">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={d.decision || ""}
                          placeholder="Decision statement"
                          onChange={(e) => {
                            const next = [...(draftSlide.decision_items || [])];
                            next[i] = { ...next[i], decision: e.target.value };
                            setDraftSlide({ ...draftSlide, decision_items: next });
                          }}
                          className="input-field flex-1 px-2 py-1 text-[11.5px]"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setDraftSlide({
                              ...draftSlide,
                              decision_items: (draftSlide.decision_items || []).filter((_, idx) => idx !== i),
                            })
                          }
                          className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <div className="grid grid-cols-3 gap-1.5">
                        <input
                          type="text"
                          value={d.owner || ""}
                          placeholder="Owner"
                          onChange={(e) => {
                            const next = [...(draftSlide.decision_items || [])];
                            next[i] = { ...next[i], owner: e.target.value };
                            setDraftSlide({ ...draftSlide, decision_items: next });
                          }}
                          className="input-field px-2 py-1 text-[11px]"
                        />
                        <input
                          type="text"
                          value={d.deadline || ""}
                          placeholder="Deadline"
                          onChange={(e) => {
                            const next = [...(draftSlide.decision_items || [])];
                            next[i] = { ...next[i], deadline: e.target.value };
                            setDraftSlide({ ...draftSlide, decision_items: next });
                          }}
                          className="input-field px-2 py-1 text-[11px]"
                        />
                        <input
                          type="text"
                          value={d.impact || ""}
                          placeholder="Impact"
                          onChange={(e) => {
                            const next = [...(draftSlide.decision_items || [])];
                            next[i] = { ...next[i], impact: e.target.value };
                            setDraftSlide({ ...draftSlide, decision_items: next });
                          }}
                          className="input-field px-2 py-1 text-[11px]"
                        />
                      </div>
                    </div>
                  ))}
                </div>

                {/* Mermaid diagram source */}
                <div className="space-y-1.5 pt-2 border-t border-[var(--border-hairline)]">
                  <label className="text-[12px] font-semibold text-[var(--text-primary)] block">
                    Architecture diagram (Mermaid source)
                  </label>
                  <textarea
                    rows={4}
                    value={draftSlide.mermaid_diagram || ""}
                    placeholder={"graph LR\nA[Input] --> B[Core Engine]\nB --> C[Executive View]"}
                    onChange={(e) => setDraftSlide({ ...draftSlide, mermaid_diagram: e.target.value })}
                    className="input-field w-full px-3 py-2 text-[11.5px] font-mono"
                  />
                </div>

                {/* Pricing tiers (v3.0) */}
                <div className="space-y-2 pt-3 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Pricing tiers
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDraftSlide({
                          ...draftSlide,
                          pricing_tiers: [
                            ...(draftSlide.pricing_tiers || []),
                            {
                              name: "New Tier",
                              price: "Rp 0",
                              period: "/ year",
                              badge: "",
                              highlighted: false,
                              ideal_for: "",
                              features: ["Feature 1", "Feature 2"],
                            },
                          ],
                        })
                      }
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add tier
                    </button>
                  </div>
                  {(draftSlide.pricing_tiers || []).map((tier, i) => (
                    <div key={i} className="space-y-1.5 rounded-lg bg-[var(--bg-subtle)] p-2.5">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={tier.name || ""}
                          placeholder="Tier name"
                          onChange={(e) => {
                            const next = [...(draftSlide.pricing_tiers || [])];
                            next[i] = { ...next[i], name: e.target.value };
                            setDraftSlide({ ...draftSlide, pricing_tiers: next });
                          }}
                          className="input-field flex-1 px-2 py-1 text-[11.5px] font-medium"
                        />
                        <label className="inline-flex items-center gap-1 text-[10.5px] text-[var(--text-secondary)] shrink-0 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={Boolean(tier.highlighted)}
                            onChange={(e) => {
                              const next = [...(draftSlide.pricing_tiers || [])];
                              next[i] = { ...next[i], highlighted: e.target.checked };
                              setDraftSlide({ ...draftSlide, pricing_tiers: next });
                            }}
                            className="accent-[var(--accent)]"
                          />
                          Recommended
                        </label>
                        <button
                          type="button"
                          onClick={() =>
                            setDraftSlide({
                              ...draftSlide,
                              pricing_tiers: (draftSlide.pricing_tiers || []).filter((_, idx) => idx !== i),
                            })
                          }
                          className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <div className="grid grid-cols-3 gap-1.5">
                        <input
                          type="text"
                          value={tier.price || ""}
                          placeholder="Price"
                          onChange={(e) => {
                            const next = [...(draftSlide.pricing_tiers || [])];
                            next[i] = { ...next[i], price: e.target.value };
                            setDraftSlide({ ...draftSlide, pricing_tiers: next });
                          }}
                          className="input-field px-2 py-1 text-[11.5px] font-mono tabular-nums"
                        />
                        <input
                          type="text"
                          value={tier.period || ""}
                          placeholder="/ year"
                          onChange={(e) => {
                            const next = [...(draftSlide.pricing_tiers || [])];
                            next[i] = { ...next[i], period: e.target.value };
                            setDraftSlide({ ...draftSlide, pricing_tiers: next });
                          }}
                          className="input-field px-2 py-1 text-[11px]"
                        />
                        <input
                          type="text"
                          value={tier.badge || ""}
                          placeholder="Badge label"
                          onChange={(e) => {
                            const next = [...(draftSlide.pricing_tiers || [])];
                            next[i] = { ...next[i], badge: e.target.value };
                            setDraftSlide({ ...draftSlide, pricing_tiers: next });
                          }}
                          className="input-field px-2 py-1 text-[11px]"
                        />
                      </div>
                      <input
                        type="text"
                        value={tier.ideal_for || ""}
                        placeholder="Ideal for (footer note)"
                        onChange={(e) => {
                          const next = [...(draftSlide.pricing_tiers || [])];
                          next[i] = { ...next[i], ideal_for: e.target.value };
                          setDraftSlide({ ...draftSlide, pricing_tiers: next });
                        }}
                        className="input-field w-full px-2 py-1 text-[11px]"
                      />
                      <textarea
                        rows={3}
                        value={(tier.features || []).join("\n")}
                        placeholder="Features (1 per line)"
                        onChange={(e) => {
                          const next = [...(draftSlide.pricing_tiers || [])];
                          next[i] = {
                            ...next[i],
                            features: e.target.value.split("\n"),
                          };
                          setDraftSlide({ ...draftSlide, pricing_tiers: next });
                        }}
                        className="input-field w-full px-2 py-1 text-[11px]"
                      />
                    </div>
                  ))}
                </div>

                {/* Case study spotlight (v3.0) */}
                <div className="space-y-2 pt-3 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Case study spotlight
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        const cs = draftSlide.case_study || {};
                        setDraftSlide({
                          ...draftSlide,
                          case_study: {
                            ...cs,
                            metrics: [...(cs.metrics || []), { label: "Metric", value: "0%" }],
                          },
                        });
                      }}
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add KPI
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      value={draftSlide.case_study?.client || ""}
                      placeholder="Client name"
                      onChange={(e) =>
                        setDraftSlide({
                          ...draftSlide,
                          case_study: { ...draftSlide.case_study, client: e.target.value },
                        })
                      }
                      className="input-field px-2.5 py-1.5 text-[11.5px]"
                    />
                    <input
                      type="text"
                      value={draftSlide.case_study?.industry || ""}
                      placeholder="Industry"
                      onChange={(e) =>
                        setDraftSlide({
                          ...draftSlide,
                          case_study: { ...draftSlide.case_study, industry: e.target.value },
                        })
                      }
                      className="input-field px-2.5 py-1.5 text-[11.5px]"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <textarea
                      rows={3}
                      value={draftSlide.case_study?.challenge || ""}
                      placeholder="Challenge"
                      onChange={(e) =>
                        setDraftSlide({
                          ...draftSlide,
                          case_study: { ...draftSlide.case_study, challenge: e.target.value },
                        })
                      }
                      className="input-field px-2.5 py-1.5 text-[11.5px]"
                    />
                    <textarea
                      rows={3}
                      value={draftSlide.case_study?.solution || ""}
                      placeholder="Solution"
                      onChange={(e) =>
                        setDraftSlide({
                          ...draftSlide,
                          case_study: { ...draftSlide.case_study, solution: e.target.value },
                        })
                      }
                      className="input-field px-2.5 py-1.5 text-[11.5px]"
                    />
                  </div>
                  <input
                    type="text"
                    value={draftSlide.case_study?.quote || ""}
                    placeholder="Optional executive quote"
                    onChange={(e) =>
                      setDraftSlide({
                        ...draftSlide,
                        case_study: { ...draftSlide.case_study, quote: e.target.value },
                      })
                    }
                    className="input-field w-full px-2.5 py-1.5 text-[11.5px]"
                  />
                  {(draftSlide.case_study?.metrics || []).map((m, i) => (
                    <div key={i} className="grid grid-cols-[1fr_0.8fr_auto] gap-1.5 items-center">
                      <input
                        type="text"
                        value={m.label}
                        placeholder="Impact label"
                        onChange={(e) => {
                          const metrics = [...(draftSlide.case_study?.metrics || [])];
                          metrics[i] = { ...metrics[i], label: e.target.value };
                          setDraftSlide({ ...draftSlide, case_study: { ...draftSlide.case_study, metrics } });
                        }}
                        className="input-field px-2 py-1 text-[11.5px]"
                      />
                      <input
                        type="text"
                        value={m.value}
                        placeholder="Value"
                        onChange={(e) => {
                          const metrics = [...(draftSlide.case_study?.metrics || [])];
                          metrics[i] = { ...metrics[i], value: e.target.value };
                          setDraftSlide({ ...draftSlide, case_study: { ...draftSlide.case_study, metrics } });
                        }}
                        className="input-field px-2 py-1 text-[11.5px] font-mono tabular-nums"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          const metrics = (draftSlide.case_study?.metrics || []).filter((_, idx) => idx !== i);
                          setDraftSlide({ ...draftSlide, case_study: { ...draftSlide.case_study, metrics } });
                        }}
                        className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>

                {/* Agenda navigator items (v3.0) */}
                <div className="space-y-2 pt-3 border-t border-[var(--border-hairline)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Agenda items
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDraftSlide({
                          ...draftSlide,
                          agenda_items: [
                            ...(draftSlide.agenda_items || []),
                            {
                              number: String((draftSlide.agenda_items?.length || 0) + 1).padStart(2, "0"),
                              title: "Chapter title",
                              subtitle: "",
                              duration: "10 min",
                            },
                          ],
                        })
                      }
                      className="btn-secondary inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium"
                    >
                      <Plus className="h-3 w-3" /> Add item
                    </button>
                  </div>
                  {(draftSlide.agenda_items || []).map((it, i) => (
                    <div key={i} className="space-y-1 rounded-lg bg-[var(--bg-subtle)] p-2">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={it.number || ""}
                          placeholder="01"
                          onChange={(e) => {
                            const next = [...(draftSlide.agenda_items || [])];
                            next[i] = { ...next[i], number: e.target.value };
                            setDraftSlide({ ...draftSlide, agenda_items: next });
                          }}
                          className="input-field w-12 px-2 py-1 text-[11px] font-mono tabular-nums"
                        />
                        <input
                          type="text"
                          value={it.title || ""}
                          placeholder="Chapter title"
                          onChange={(e) => {
                            const next = [...(draftSlide.agenda_items || [])];
                            next[i] = { ...next[i], title: e.target.value };
                            setDraftSlide({ ...draftSlide, agenda_items: next });
                          }}
                          className="input-field flex-1 px-2 py-1 text-[11.5px]"
                        />
                        <input
                          type="text"
                          value={it.duration || ""}
                          placeholder="10 min"
                          onChange={(e) => {
                            const next = [...(draftSlide.agenda_items || [])];
                            next[i] = { ...next[i], duration: e.target.value };
                            setDraftSlide({ ...draftSlide, agenda_items: next });
                          }}
                          className="input-field w-20 px-2 py-1 text-[11px] tabular-nums"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setDraftSlide({
                              ...draftSlide,
                              agenda_items: (draftSlide.agenda_items || []).filter((_, idx) => idx !== i),
                            })
                          }
                          className="rounded p-1 text-[var(--text-muted)] hover:text-rose-600 cursor-pointer"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <input
                        type="text"
                        value={it.subtitle || ""}
                        placeholder="Subtitle / focus area"
                        onChange={(e) => {
                          const next = [...(draftSlide.agenda_items || [])];
                          next[i] = { ...next[i], subtitle: e.target.value };
                          setDraftSlide({ ...draftSlide, agenda_items: next });
                        }}
                        className="input-field w-full px-2 py-1 text-[11px]"
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* SECTION: NOTES & PROVENANCE */}
            {editorSection === "notes" && (
              <div className="space-y-3.5">
                <div>
                  <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                    Source note (visible in slide footer)
                  </label>
                  <input
                    type="text"
                    value={draftSlide.source_note}
                    onChange={(e) => setDraftSlide({ ...draftSlide, source_note: e.target.value })}
                    placeholder="e.g. Verified FY2025 Finance Workbook"
                    className="input-field w-full px-3 py-2 text-[12px]"
                  />
                </div>

                <div>
                  <label className="text-[11.5px] font-medium text-[var(--text-muted)] block mb-1">
                    Speaker notes (stripped in Client-Safe exports)
                  </label>
                  <textarea
                    rows={6}
                    value={draftSlide.speaker_notes}
                    onChange={(e) => setDraftSlide({ ...draftSlide, speaker_notes: e.target.value })}
                    className="input-field w-full px-3 py-2 text-[12px]"
                  />
                </div>

                <div className="pt-2 border-t border-[var(--border-hairline)] space-y-2">
                  <label className="inline-flex items-center gap-2 text-[12px] text-[var(--text-secondary)] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={learnEdit}
                      onChange={(e) => setLearnEdit(e.target.checked)}
                      className="accent-[var(--accent)]"
                    />
                    <span className="inline-flex items-center gap-1.5">
                      <BookOpen className="h-3.5 w-3.5 text-[var(--accent)]" />
                      Record correction in AI Learning Memory
                    </span>
                  </label>
                  {learnEdit && (
                    <input
                      type="text"
                      value={learnNote}
                      onChange={(e) => setLearnNote(e.target.value)}
                      placeholder="e.g. Keep bullets under 12 words for board decks"
                      className="input-field w-full px-3 py-1.5 text-[12px]"
                    />
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </SlideOverDrawer>
    </div>
  );
}
