"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence } from "framer-motion";
import {
  RefreshCw,
  Save,
  Upload,
  Plus,
  Trash2,
  Loader2,
  FileText,
  Building2,
  Sparkles,
  Database,
  Check,
  Copy,
  AlertCircle,
  Search,
  ClipboardPaste,
  ChevronDown,
  ChevronUp,
  Palette,
  Image as ImageIcon,
  FileSpreadsheet,
  MessageSquare,
  Pin,
  PinOff,
  BookOpen,
  Package,
  Brain,
  X,
  Layers,
  Ruler,
  Type as TypeIcon,
} from "lucide-react";
import type { LearnedMemoryItem, MasterTemplateProfile, SuiteSyncData } from "@/lib/types";
import { api, formatMoney } from "@/lib/api";
import {
  ConfirmButton,
  FocusStage,
  SegmentedControl,
  StyledSelect,
} from "@/components/ui/MotionPrimitives";

interface SharedSuiteSyncViewProps {
  syncData: SuiteSyncData | null;
  loading: boolean;
  token: string | null;
  isDemo?: boolean;
  hasByokKey?: boolean;
  onOpenVault?: () => void;
  onRefresh: () => void;
  notify: (type: "success" | "error" | "info", msg: string) => void;
}

interface SuggestedSku {
  service_id: string;
  name: string;
  treatment: string;
  billing_model: string;
  uom: string;
  otc_idr: number;
  mrc_idr: number;
  margin_pct: number;
  notes: string;
}

type CompanyTab = "profile" | "kb" | "catalog" | "memory";
type MemoryFilter = "all" | "pinned" | "preferences" | "corrections" | "patterns";
type KbMode = "qa" | "search";

const KB_CATEGORIES: Array<{ value: string; label: string }> = [
  { value: "company_profile", label: "Company Profile" },
  { value: "product_spec_sla", label: "Product Spec & SLA" },
  { value: "sertifikat_iso_tkdn", label: "Sertifikat ISO/TKDN" },
  { value: "case_study", label: "Case Study" },
  { value: "legal", label: "Legal" },
  { value: "general", label: "General" },
];

const KB_CATEGORY_LABEL: Record<string, string> = Object.fromEntries(
  KB_CATEGORIES.map((c) => [c.value, c.label]),
);

const TREATMENT_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "Connectivity", label: "Connectivity" },
  { value: "Cloud & DC", label: "Cloud & DC" },
  { value: "ICT Service", label: "ICT Service" },
  { value: "License Software", label: "License Software" },
  { value: "Hardware / CPE", label: "Hardware / CPE" },
];

const BILLING_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "OTC+MRC", label: "OTC+MRC" },
  { value: "MRC", label: "MRC (OpEx)" },
  { value: "ARC", label: "ARC (Annual)" },
  { value: "One-Time", label: "One-Time" },
];

const SOP_CATEGORY_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "sop_rule", label: "Permanent SOP rule" },
  { value: "style_preference", label: "Style & tone preference" },
  { value: "deck_correction", label: "Deck correction" },
  { value: "narrative_pattern", label: "Narrative pattern" },
];

const BRAND_SWATCHES = [
  "#059669",
  "#18181B",
  "#0F172A",
  "#1E3A5F",
  "#7C2D12",
  "#4A5568",
];

const MIGRATION_SQL = `-- Run once in Supabase SQL Editor (enterprise-ai-suite)
create table if not exists public.seller_profiles (
  user_id uuid primary key references auth.users (id) on delete cascade,
  company_name text not null default '',
  business_unit text not null default '',
  payload_json jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
alter table public.seller_profiles enable row level security;
drop policy if exists "Users manage own seller_profiles" on public.seller_profiles;
create policy "Users manage own seller_profiles"
  on public.seller_profiles for all
  using (auth.uid() = user_id) with check (auth.uid() = user_id);

create table if not exists public.agent_memory (
  memory_id text primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  account_id text not null default '',
  company_name text not null default '',
  industry text not null default '',
  memory_type text not null default 'field_intel',
  summary text not null,
  detail_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
alter table public.agent_memory enable row level security;
drop policy if exists "Users manage own agent_memory" on public.agent_memory;
create policy "Users manage own agent_memory"
  on public.agent_memory for all
  using (auth.uid() = user_id) with check (auth.uid() = user_id);`;

function syncPill(status?: string): { bg: string; fg: string; label: string } {
  if (status === "supabase_live" || status === "local+supabase") {
    return { bg: "var(--status-ok-bg)", fg: "var(--status-ok)", label: "Synced to Supabase" };
  }
  if (status === "schema_missing") {
    return { bg: "var(--status-warn-bg)", fg: "var(--status-warn)", label: "Run Supabase SQL once" };
  }
  if (status === "demo_sandbox") {
    return { bg: "var(--bg-subtle)", fg: "var(--text-muted)", label: "Demo sandbox" };
  }
  return { bg: "var(--bg-subtle)", fg: "var(--text-muted)", label: "Local DB" };
}

function treatmentBadgeStyle(treatment: string): { bg: string; fg: string } {
  switch (treatment) {
    case "Connectivity":
      return { bg: "var(--status-ok-bg)", fg: "var(--status-ok)" };
    case "Cloud & DC":
      return { bg: "var(--status-info-bg)", fg: "var(--status-info)" };
    case "ICT Service":
      return { bg: "var(--bg-subtle)", fg: "var(--text-primary)" };
    case "License Software":
      return { bg: "var(--status-warn-bg)", fg: "var(--status-warn)" };
    default:
      return { bg: "var(--bg-subtle)", fg: "var(--text-secondary)" };
  }
}

function humanizeMemoryType(raw: string): string {
  const clean = (raw || "pattern").replace(/[_-]+/g, " ").trim();
  return clean.charAt(0).toUpperCase() + clean.slice(1).toLowerCase();
}

function matchesMemoryFilter(m: LearnedMemoryItem, filter: MemoryFilter): boolean {
  if (filter === "all") return true;
  const t = (m.memory_type || "").toLowerCase();
  if (filter === "pinned") return Boolean(m.pinned) || t.includes("sop");
  if (filter === "preferences") return t.includes("pref") || t.includes("style") || t.includes("tone");
  if (filter === "corrections") {
    return t.includes("correct") || t.includes("edit") || t.includes("refine") || t.includes("feedback");
  }
  if (filter === "patterns") {
    return (
      !t.includes("pref") &&
      !t.includes("style") &&
      !t.includes("tone") &&
      !t.includes("correct") &&
      !t.includes("edit") &&
      !t.includes("refine") &&
      !t.includes("feedback") &&
      !t.includes("sop")
    );
  }
  return true;
}

function normalizeTemplateDna(raw: unknown): MasterTemplateProfile | null {
  if (!raw || typeof raw !== "object") return null;
  const obj = raw as Record<string, unknown>;
  if (obj.has_template === false || obj.uploaded === false) return null;
  const candidate =
    obj.profile && typeof obj.profile === "object"
      ? (obj.profile as Record<string, unknown>)
      : obj.template && typeof obj.template === "object"
        ? (obj.template as Record<string, unknown>)
        : obj.dna && typeof obj.dna === "object"
          ? (obj.dna as Record<string, unknown>)
          : obj;
  const filename = typeof candidate.filename === "string" ? candidate.filename.trim() : "";
  if (!filename && !candidate.font_major && !candidate.layout_count) return null;
  return {
    filename,
    font_major: typeof candidate.font_major === "string" ? candidate.font_major : "",
    font_minor: typeof candidate.font_minor === "string" ? candidate.font_minor : "",
    theme_colors:
      candidate.theme_colors && typeof candidate.theme_colors === "object"
        ? (candidate.theme_colors as Record<string, string>)
        : {},
    layout_count: Number(candidate.layout_count) || 0,
    layout_names: Array.isArray(candidate.layout_names)
      ? candidate.layout_names.filter((x): x is string => typeof x === "string")
      : [],
    safe_top_in: Number(candidate.safe_top_in) || 0,
    safe_bottom_in: Number(candidate.safe_bottom_in) || 0,
    aspect_ratio: typeof candidate.aspect_ratio === "string" ? candidate.aspect_ratio : "16:9",
  };
}

function normalizeHexColor(val: string): string {
  const clean = (val || "").trim();
  if (!clean) return "#71717A";
  return clean.startsWith("#") ? clean.toUpperCase() : `#${clean.toUpperCase()}`;
}

export default function SharedSuiteSyncView({
  syncData,
  loading,
  token,
  isDemo = false,
  hasByokKey = false,
  onOpenVault,
  onRefresh,
  notify,
}: SharedSuiteSyncViewProps) {
  const [activeTab, setActiveTab] = useState<CompanyTab>("profile");
  const [showSql, setShowSql] = useState(false);

  // Tab 1: AI Auto-Research (smart collapsed when profile exists)
  const [researchOpen, setResearchOpen] = useState(true);
  const researchInitRef = useRef(false);
  const [researchQuery, setResearchQuery] = useState("");
  const [researchWebsite, setResearchWebsite] = useState("");
  const [researching, setResearching] = useState(false);
  const [suggestedSkus, setSuggestedSkus] = useState<SuggestedSku[]>([]);
  const [selectedSkuIds, setSelectedSkuIds] = useState<Record<string, boolean>>({});
  const [addingSuggested, setAddingSuggested] = useState(false);

  // Tab 1: Editable Company Profile & Brand Kit
  const [companyName, setCompanyName] = useState("");
  const [businessUnit, setBusinessUnit] = useState("");
  const [tagline, setTagline] = useState("");
  const [presenterTeam, setPresenterTeam] = useState("Enterprise Solution Team");
  const [certifications, setCertifications] = useState("");
  const [offeringsText, setOfferingsText] = useState("");
  const [diffText, setDiffText] = useState("");
  const [proofPointsText, setProofPointsText] = useState("");
  const [brandColor, setBrandColor] = useState("#059669");
  const [brandLogoDataUrl, setBrandLogoDataUrl] = useState("");
  const [corporateTemplateName, setCorporateTemplateName] = useState("");
  const [uploadingTemplate, setUploadingTemplate] = useState(false);
  const [templateDna, setTemplateDna] = useState<MasterTemplateProfile | null>(null);
  const [loadingTemplateDna, setLoadingTemplateDna] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const logoInputRef = useRef<HTMLInputElement>(null);
  const templateInputRef = useRef<HTMLInputElement>(null);

  const loadTemplateDna = async () => {
    const inspectFn = (
      api as unknown as {
        inspectCompanyTemplate?: (t?: string | null) => Promise<unknown>;
      }
    ).inspectCompanyTemplate;
    if (typeof inspectFn !== "function") {
      setTemplateDna(null);
      return;
    }
    setLoadingTemplateDna(true);
    try {
      const res = await inspectFn(token);
      setTemplateDna(normalizeTemplateDna(res));
    } catch {
      setTemplateDna(null);
    } finally {
      setLoadingTemplateDna(false);
    }
  };

  useEffect(() => {
    if (activeTab !== "profile") return;
    void loadTemplateDna();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, token, syncData?.seller_profile?.corporate_template_filename]);

  // Tab 2: Knowledge Base + Categories + RAG Q&A Playground
  const [kbCategory, setKbCategory] = useState("company_profile");
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [kbMode, setKbMode] = useState<KbMode>("qa");
  const [kbFilterCategory, setKbFilterCategory] = useState("all");
  const [qaQuestion, setQaQuestion] = useState("");
  const [qaCategory, setQaCategory] = useState("all");
  const [qaLoading, setQaLoading] = useState(false);
  const [qaResult, setQaResult] = useState<{
    question: string;
    answer: string;
    citations: Array<{
      filename: string;
      page_number?: number;
      content?: string;
      category?: string;
      score?: number;
    }>;
  } | null>(null);
  const [kbQuery, setKbQuery] = useState("");
  const [kbSearching, setKbSearching] = useState(false);
  const [kbHits, setKbHits] = useState<
    Array<{
      chunk_id: string;
      filename: string;
      page_number: number;
      content: string;
      score: number;
      source: string;
    }>
  >([]);
  const [kbSearchedOnce, setKbSearchedOnce] = useState(false);
  const docInputRef = useRef<HTMLInputElement>(null);

  // Tab 3: Product Catalog
  const [catalogFilter, setCatalogFilter] = useState("all");
  const [skuOpen, setSkuOpen] = useState(false);
  const [skuName, setSkuName] = useState("");
  const [skuTreatment, setSkuTreatment] = useState("Connectivity");
  const [skuBilling, setSkuBilling] = useState("OTC+MRC");
  const [skuUom, setSkuUom] = useState("Site / Bulan");
  const [skuOtc, setSkuOtc] = useState("0");
  const [skuMrc, setSkuMrc] = useState("0");
  const [savingSku, setSavingSku] = useState(false);
  const [extractingCatalog, setExtractingCatalog] = useState(false);
  const [pasteQuoteOpen, setPasteQuoteOpen] = useState(false);
  const [pasteQuoteText, setPasteQuoteText] = useState("");
  const [extractedPreview, setExtractedPreview] = useState<{
    summary: string;
    source_name: string;
    model_used: string;
    items: Array<SuggestedSku & { checked: boolean }>;
  } | null>(null);
  const [savingExtracted, setSavingExtracted] = useState(false);
  const anyCatalogInputRef = useRef<HTMLInputElement>(null);

  // Tab 4: AI Memory & Permanent SOP Rules
  const [memoryFilter, setMemoryFilter] = useState<MemoryFilter>("all");
  const [sopText, setSopText] = useState("");
  const [sopCategory, setSopCategory] = useState("sop_rule");
  const [savingSop, setSavingSop] = useState(false);
  const [togglingPinId, setTogglingPinId] = useState<string | null>(null);

  useEffect(() => {
    const p = syncData?.seller_profile;
    if (!p) return;
    setCompanyName(p.company_name || "");
    setBusinessUnit(p.business_unit || "");
    setTagline(p.tagline || "");
    setPresenterTeam(p.presenter_team || "Enterprise Solution Team");
    setCertifications(p.certifications_sla || "");
    setOfferingsText((p.core_offerings || []).join("\n"));
    setDiffText((p.key_differentiators || []).join("\n"));
    setProofPointsText((p.proof_points || []).join("\n"));
    if (p.brand_color) setBrandColor(p.brand_color);
    setBrandLogoDataUrl(p.brand_logo_data_url || "");
    setCorporateTemplateName(p.corporate_template_filename || "");
    if (!researchInitRef.current) {
      setResearchOpen(!(p.company_name || "").trim());
      researchInitRef.current = true;
    }
  }, [syncData?.seller_profile]);

  const buildProfilePayload = (overrides?: Partial<{
    company_name: string;
    business_unit: string;
    tagline: string;
    presenter_team: string;
    certifications_sla: string;
    core_offerings: string[];
    key_differentiators: string[];
    proof_points: string[];
    brand_color: string;
    brand_logo_data_url: string;
    corporate_template_filename: string;
  }>) => ({
    company_name: companyName.trim(),
    business_unit: businessUnit.trim(),
    tagline: tagline.trim(),
    presenter_team: presenterTeam.trim() || "Enterprise Solution Team",
    certifications_sla: certifications.trim(),
    core_offerings: offeringsText
      .split("\n")
      .map((x) => x.trim())
      .filter(Boolean),
    key_differentiators: diffText
      .split("\n")
      .map((x) => x.trim())
      .filter(Boolean),
    proof_points: proofPointsText
      .split("\n")
      .map((x) => x.trim())
      .filter(Boolean),
    brand_color: brandColor.trim() || "#059669",
    brand_logo_data_url: brandLogoDataUrl,
    corporate_template_filename: corporateTemplateName,
    ...(overrides || {}),
  });

  const handleAutoResearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = (researchQuery || companyName).trim();
    if (!name) return;
    setResearching(true);
    try {
      const res = await api.autoResearchCompany(
        { company_name: name, website_url: researchWebsite.trim() },
        token,
      );
      const p = res.seller_profile;
      setCompanyName(p.company_name || name);
      setBusinessUnit(p.business_unit || "");
      setTagline(p.tagline || "");
      setPresenterTeam(p.presenter_team || "Enterprise Solution Team");
      setCertifications(p.certifications_sla || "");
      setOfferingsText((p.core_offerings || []).join("\n"));
      setDiffText((p.key_differentiators || []).join("\n"));
      if (p.proof_points?.length) setProofPointsText(p.proof_points.join("\n"));

      const skus = res.suggested_catalog || [];
      setSuggestedSkus(skus);
      const sel: Record<string, boolean> = {};
      skus.forEach((s) => {
        sel[s.service_id] = true;
      });
      setSelectedSkuIds(sel);

      const savedRes = await api.saveCompanyProfile(
        buildProfilePayload({
          company_name: p.company_name || name,
          business_unit: p.business_unit || "",
          tagline: p.tagline || "",
          presenter_team: p.presenter_team || "Enterprise Solution Team",
          certifications_sla: p.certifications_sla || "",
          core_offerings: p.core_offerings || [],
          key_differentiators: p.key_differentiators || [],
          proof_points: p.proof_points || proofPointsText.split("\n").map((x) => x.trim()).filter(Boolean),
        }),
        token,
      );
      onRefresh();
      notify(
        "success",
        `Researched ${p.company_name || name} (${res.model_used}) and saved (${savedRes.profile_sync_status}).`,
      );
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "AI auto-research failed");
    } finally {
      setResearching(false);
    }
  };

  const handleAddSelectedSuggested = async () => {
    const chosen = suggestedSkus.filter((s) => selectedSkuIds[s.service_id]);
    if (chosen.length === 0) return;
    setAddingSuggested(true);
    try {
      await api.saveCatalogBulk(chosen, token);
      setSuggestedSkus([]);
      onRefresh();
      notify("success", `Added ${chosen.length} product(s) to your Product Catalog.`);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to save suggested products");
    } finally {
      setAddingSuggested(false);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      const res = await api.saveCompanyProfile(buildProfilePayload(), token);
      onRefresh();
      notify(
        res.profile_sync_status === "schema_missing" ? "info" : "success",
        res.profile_sync_status === "supabase_live"
          ? "Company profile and Brand Kit saved to Supabase."
          : res.profile_sync_status === "schema_missing"
            ? "Saved locally. Run the SQL snippet once in Supabase SQL Editor to enable cloud sync."
            : "Company profile and Brand Kit saved.",
      );
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSavingProfile(false);
    }
  };

  const handleLogoUpload = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const file = files[0];
    if (file.size > 1_500_000) {
      notify("error", "Logo image must be smaller than 1.5 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setBrandLogoDataUrl(reader.result);
        notify("info", "Logo loaded. Click Save Profile & Brand Kit to apply globally.");
      }
    };
    reader.readAsDataURL(file);
    if (logoInputRef.current) logoInputRef.current.value = "";
  };

  const handleTemplateUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploadingTemplate(true);
    try {
      const res = await api.uploadCompanyTemplate(files[0], token);
      const fname = res.template_filename || res.filename || files[0].name;
      setCorporateTemplateName(fname);
      await loadTemplateDna();
      onRefresh();
      notify("success", `Corporate master template "${files[0].name}" uploaded.`);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Template upload failed");
    } finally {
      setUploadingTemplate(false);
      if (templateInputRef.current) templateInputRef.current.value = "";
    }
  };

  const handleUploadDocs = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploadingDoc(true);
    try {
      const res = await api.uploadCompanyDocsWithCategory(Array.from(files), kbCategory, token);
      onRefresh();
      notify(
        "success",
        `Uploaded ${res.added.length} document(s) under ${KB_CATEGORY_LABEL[kbCategory] || kbCategory}.`,
      );
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setUploadingDoc(false);
      if (docInputRef.current) docInputRef.current.value = "";
    }
  };

  const handleAskKb = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!qaQuestion.trim()) return;
    setQaLoading(true);
    try {
      const res = await api.askCompanyKb(
        {
          question: qaQuestion.trim(),
          category: qaCategory === "all" ? undefined : qaCategory,
          execution_mode: hasByokKey && !isDemo ? "live_byok" : "free_python",
        },
        token,
      );
      setQaResult({
        question: qaQuestion.trim(),
        answer: res.answer,
        citations: res.citations || [],
      });
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Knowledge Base Q&A failed");
    } finally {
      setQaLoading(false);
    }
  };

  const handleKbSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!kbQuery.trim()) return;
    setKbSearching(true);
    setKbSearchedOnce(true);
    try {
      const res = await api.searchCompanyKb(kbQuery.trim(), 6, token);
      setKbHits(res.hits || []);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "KB search failed");
    } finally {
      setKbSearching(false);
    }
  };

  const handleAddSku = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!skuName.trim()) return;
    setSavingSku(true);
    try {
      await api.addCompanyCatalogItem(
        {
          name: skuName.trim(),
          treatment: skuTreatment,
          billing_model: skuBilling,
          uom: skuUom.trim() || "Unit / Bulan",
          otc_idr: Number(skuOtc) || 0,
          mrc_idr: Number(skuMrc) || 0,
        },
        token,
      );
      setSkuName("");
      setSkuOtc("0");
      setSkuMrc("0");
      setSkuOpen(false);
      onRefresh();
      notify("success", "Product added to catalog and synced.");
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to add product");
    } finally {
      setSavingSku(false);
    }
  };

  const handleExtractCatalogFile = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setExtractingCatalog(true);
    try {
      const res = await api.extractCatalogFromFile(files[0], token);
      setExtractedPreview({
        summary: res.summary,
        source_name: res.source_name,
        model_used: res.model_used,
        items: (res.items || []).map((it) => ({ ...it, checked: true })),
      });
      notify(
        "success",
        `Extracted ${res.items.length} product(s) from ${res.source_name}. Review and save below.`,
      );
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "AI catalog extraction failed");
    } finally {
      setExtractingCatalog(false);
      if (anyCatalogInputRef.current) anyCatalogInputRef.current.value = "";
    }
  };

  const handleExtractCatalogText = async (e: React.FormEvent) => {
    e.preventDefault();
    if (pasteQuoteText.trim().length < 10) return;
    setExtractingCatalog(true);
    try {
      const res = await api.extractCatalogFromText(
        pasteQuoteText.trim(),
        "Pasted Quotation",
        token,
      );
      setExtractedPreview({
        summary: res.summary,
        source_name: res.source_name,
        model_used: res.model_used,
        items: (res.items || []).map((it) => ({ ...it, checked: true })),
      });
      setPasteQuoteOpen(false);
      setPasteQuoteText("");
      notify("success", `Extracted ${res.items.length} product(s) from pasted quote.`);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "AI text extraction failed");
    } finally {
      setExtractingCatalog(false);
    }
  };

  const handleSaveExtractedCatalog = async () => {
    if (!extractedPreview) return;
    const chosen = extractedPreview.items.filter((it) => it.checked && it.name.trim());
    if (chosen.length === 0) return;
    setSavingExtracted(true);
    try {
      await api.saveCatalogBulk(
        chosen.map(({ checked: _c, ...rest }) => rest),
        token,
      );
      setExtractedPreview(null);
      onRefresh();
      notify("success", `Saved ${chosen.length} SKU(s) to your Product Catalog.`);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to save catalog items");
    } finally {
      setSavingExtracted(false);
    }
  };

  const handleAddSopRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sopText.trim()) return;
    setSavingSop(true);
    try {
      await api.createManualSop(
        {
          summary: sopText.trim(),
          category: sopCategory,
          pinned: true,
        },
        token,
      );
      setSopText("");
      onRefresh();
      notify("success", "Permanent SOP rule pinned as Rank #0 across your workspace.");
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to save SOP rule");
    } finally {
      setSavingSop(false);
    }
  };

  const handleTogglePin = async (mem: LearnedMemoryItem) => {
    setTogglingPinId(mem.memory_id);
    try {
      const nextPinned = !mem.pinned;
      await api.pinMemory(mem.memory_id, nextPinned, token);
      onRefresh();
      notify(
        "success",
        nextPinned
          ? "Pinned as permanent Rank #0 SOP rule."
          : "Unpinned back to standard learning memory.",
      );
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Could not update pin state");
    } finally {
      setTogglingPinId(null);
    }
  };

  const filteredKbDocs = useMemo(() => {
    const docs = syncData?.kb_documents || [];
    if (kbFilterCategory === "all") return docs;
    return docs.filter((d) => (d.category || "general") === kbFilterCategory);
  }, [syncData?.kb_documents, kbFilterCategory]);

  const filteredCatalog = useMemo(() => {
    const items = syncData?.rate_card || [];
    if (catalogFilter === "all") return items;
    return items.filter((it) => it.treatment === catalogFilter);
  }, [syncData?.rate_card, catalogFilter]);

  const sortedFilteredMemories = useMemo(() => {
    const all = [...(syncData?.memories || [])];
    all.sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));
    return all.filter((m) => matchesMemoryFilter(m, memoryFilter));
  }, [syncData?.memories, memoryFilter]);

  const profBadge = syncPill(syncData?.profile_sync_status);
  const needsSqlMigration =
    !isDemo &&
    (syncData?.profile_sync_status === "schema_missing" ||
      syncData?.memory_sync_status === "schema_missing");

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-[24px] font-semibold tracking-[-0.025em] text-[var(--text-primary)]">
              My Company
            </h1>
            <span
              className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11.5px] font-medium"
              style={{ backgroundColor: profBadge.bg, color: profBadge.fg }}
            >
              <Database className="h-3 w-3" />
              {profBadge.label}
            </span>
          </div>
          <p className="mt-1 text-[13px] text-[var(--text-muted)]">
            Global brand kit, grounded knowledge base, product catalog, and permanent SOP rules applied to every DeckArchitect presentation.
          </p>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="btn-secondary inline-flex h-9 items-center gap-1.5 rounded-lg px-3.5 text-[12.5px] font-medium"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* One-time Supabase Migration Notice */}
      {needsSqlMigration && (
        <div
          className="rounded-[12px] border px-4 py-3.5 text-[12.5px]"
          style={{
            backgroundColor: "var(--status-warn-bg)",
            borderColor: "rgba(180, 83, 9, 0.28)",
            color: "var(--text-primary)",
          }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-medium">
              <AlertCircle className="h-4 w-4 shrink-0 text-[var(--status-warn)]" />
              <span>
                Run this one-time SQL snippet in Supabase to enable cloud sync for{" "}
                <code className="font-mono text-[11.5px]">seller_profiles</code> and{" "}
                <code className="font-mono text-[11.5px]">agent_memory</code>.
              </span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowSql((v) => !v)}
                className="btn-secondary rounded-lg px-2.5 py-1 text-[12px] font-medium"
              >
                {showSql ? "Hide SQL" : "Show SQL"}
              </button>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard.writeText(MIGRATION_SQL);
                  notify("success", "SQL copied! Paste into Supabase SQL Editor and click Run.");
                }}
                className="btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[12px] font-medium"
              >
                <Copy className="h-3.5 w-3.5" />
                Copy SQL
              </button>
            </div>
          </div>
          {showSql && (
            <pre className="mt-3 max-h-56 overflow-auto rounded-lg bg-[#141312] p-3 font-mono text-[11px] text-emerald-300">
              {MIGRATION_SQL}
            </pre>
          )}
        </div>
      )}

      {/* Primary 4-Tab SegmentedControl */}
      <div className="overflow-x-auto pb-0.5">
        <SegmentedControl<CompanyTab>
          layoutGroup="my-company-tabs"
          value={activeTab}
          onChange={setActiveTab}
          options={[
            {
              id: "profile",
              label: "Profile & Brand Kit",
              icon: <Building2 className="h-3.5 w-3.5" />,
            },
            {
              id: "kb",
              label: "Knowledge Base",
              badge: syncData?.kb_count ?? 0,
              icon: <BookOpen className="h-3.5 w-3.5" />,
            },
            {
              id: "catalog",
              label: "Product Catalog",
              badge: syncData?.rate_card_count ?? 0,
              icon: <Package className="h-3.5 w-3.5" />,
            },
            {
              id: "memory",
              label: "AI Memory",
              badge: syncData?.memories_count ?? 0,
              icon: <Brain className="h-3.5 w-3.5" />,
            },
          ]}
        />
      </div>

      {/* Active Tab Stage */}
      <AnimatePresence mode="wait">
        {/* ================================================================ */}
        {/* TAB 1: PROFILE & BRAND KIT                                       */}
        {/* ================================================================ */}
        {activeTab === "profile" && (
          <FocusStage stageKey="company-tab-profile" className="space-y-5">
            {/* Collapsible AI Auto-Research Bar */}
            <div className="surface-card overflow-hidden">
              <button
                type="button"
                onClick={() => setResearchOpen((v) => !v)}
                className="flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left transition-colors hover:bg-[var(--bg-subtle)]/50 cursor-pointer"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Sparkles className="h-4 w-4 shrink-0 text-[var(--accent)]" />
                  <span className="text-[13.5px] font-semibold text-[var(--text-primary)]">
                    AI auto-research company profile
                  </span>
                  <span className="hidden text-[12px] text-[var(--text-muted)] sm:inline">
                    Populate identity, capabilities, and starter SKUs from a company name
                  </span>
                </div>
                <div className="flex items-center gap-2 shrink-0 text-[var(--text-muted)]">
                  {!hasByokKey && !isDemo && onOpenVault && (
                    <span
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpenVault();
                      }}
                      className="text-[12px] font-medium text-[var(--accent-strong)] hover:underline"
                    >
                      Add API key
                    </span>
                  )}
                  {researchOpen ? (
                    <ChevronUp className="h-4 w-4" />
                  ) : (
                    <ChevronDown className="h-4 w-4" />
                  )}
                </div>
              </button>

              {researchOpen && (
                <form
                  onSubmit={handleAutoResearch}
                  className="space-y-3 border-t border-[var(--border-hairline)] px-5 py-4"
                >
                  <div className="grid grid-cols-1 gap-2.5 md:grid-cols-12">
                    <input
                      value={researchQuery}
                      onChange={(e) => setResearchQuery(e.target.value)}
                      disabled={researching}
                      placeholder="Company name (e.g. PT Nusantara Digital Telco)"
                      className="input-field h-10 px-3.5 text-[13px] md:col-span-5"
                    />
                    <input
                      value={researchWebsite}
                      onChange={(e) => setResearchWebsite(e.target.value)}
                      disabled={researching}
                      placeholder="Website URL (optional)"
                      className="input-field h-10 px-3 text-[13px] md:col-span-4"
                    />
                    <button
                      type="submit"
                      disabled={researching || isDemo || !hasByokKey}
                      className="btn-primary inline-flex h-10 items-center justify-center gap-2 rounded-[10px] px-4 text-[13px] font-medium md:col-span-3"
                    >
                      {researching ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin" />
                          Researching...
                        </>
                      ) : (
                        <>
                          <Sparkles className="h-4 w-4" />
                          Research &amp; fill
                        </>
                      )}
                    </button>
                  </div>

                  {suggestedSkus.length > 0 && (
                    <div className="surface-recessed space-y-3 p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="text-[13px] font-semibold text-[var(--text-primary)]">
                            {suggestedSkus.length} suggested starter products for {companyName}
                          </div>
                          <p className="text-[12px] text-[var(--text-muted)]">
                            Select items to import into your Product Catalog.
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={handleAddSelectedSuggested}
                          disabled={addingSuggested}
                          className="btn-primary inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-[12px] font-medium"
                        >
                          {addingSuggested ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Check className="h-3.5 w-3.5" />
                          )}
                          Add selected
                        </button>
                      </div>
                      <div className="divide-y divide-[var(--border-hairline)] overflow-hidden rounded-lg bg-[var(--bg-surface)]">
                        {suggestedSkus.map((s) => (
                          <label
                            key={s.service_id}
                            className="flex cursor-pointer items-center gap-3 px-3.5 py-2.5 text-[12.5px] hover:bg-[var(--bg-subtle)]/50"
                          >
                            <input
                              type="checkbox"
                              checked={Boolean(selectedSkuIds[s.service_id])}
                              onChange={(e) =>
                                setSelectedSkuIds((prev) => ({
                                  ...prev,
                                  [s.service_id]: e.target.checked,
                                }))
                              }
                              className="h-3.5 w-3.5 accent-[var(--accent)]"
                            />
                            <div className="min-w-0 flex-1">
                              <div className="truncate font-medium text-[var(--text-primary)]">
                                {s.name}
                              </div>
                              <div className="text-[11.5px] text-[var(--text-muted)] tabular-nums">
                                OTC {formatMoney(s.otc_idr, "IDR")} · MRC {formatMoney(s.mrc_idr, "IDR")}/{s.uom}
                              </div>
                            </div>
                            <span className="shrink-0 rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                              {s.treatment}
                            </span>
                          </label>
                        ))}
                      </div>
                    </div>
                  )}
                </form>
              )}
            </div>

            {/* Unified Profile & Global Brand Kit Form */}
            <form onSubmit={handleSaveProfile} className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              {/* Left 8 cols: Company Identity & Proof Points */}
              <div className="surface-card overflow-hidden lg:col-span-8">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-5 py-3.5">
                  <div className="flex items-center gap-2 text-[14px] font-semibold text-[var(--text-primary)]">
                    <Building2 className="h-4 w-4 text-[var(--accent)]" />
                    Company identity &amp; positioning
                  </div>
                  <button
                    type="submit"
                    disabled={savingProfile}
                    className="btn-primary inline-flex h-8.5 items-center gap-1.5 rounded-lg px-3.5 text-[12.5px] font-medium"
                  >
                    {savingProfile ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Save className="h-3.5 w-3.5" />
                    )}
                    Save profile &amp; brand kit
                  </button>
                </div>

                <div className="space-y-4 p-5">
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                      <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                        Company name
                      </label>
                      <input
                        value={companyName}
                        onChange={(e) => setCompanyName(e.target.value)}
                        placeholder="e.g. PT Nusantara Digital Telco"
                        className="input-field h-9.5 w-full px-3 text-[13px]"
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                        Business unit
                      </label>
                      <input
                        value={businessUnit}
                        onChange={(e) => setBusinessUnit(e.target.value)}
                        placeholder="e.g. Enterprise Solutions & ICT"
                        className="input-field h-9.5 w-full px-3 text-[13px]"
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                        Executive tagline
                      </label>
                      <input
                        value={tagline}
                        onChange={(e) => setTagline(e.target.value)}
                        placeholder="e.g. Accelerating Indonesia's digital infrastructure"
                        className="input-field h-9.5 w-full px-3 text-[13px]"
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                        Default presenter team
                      </label>
                      <input
                        value={presenterTeam}
                        onChange={(e) => setPresenterTeam(e.target.value)}
                        placeholder="e.g. Enterprise Solution Architecture"
                        className="input-field h-9.5 w-full px-3 text-[13px]"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                      SLA &amp; certifications
                    </label>
                    <input
                      value={certifications}
                      onChange={(e) => setCertifications(e.target.value)}
                      placeholder="e.g. ISO 27001, ISO 9001, Tier-III/IV DC, SLA 99.95%"
                      className="input-field h-9.5 w-full px-3 text-[13px]"
                    />
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                      <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                        Core offerings (one per line)
                      </label>
                      <textarea
                        rows={4}
                        value={offeringsText}
                        onChange={(e) => setOfferingsText(e.target.value)}
                        placeholder={"Managed SD-WAN & Dedicated Fiber\nPrivate LTE / 5G Industri\nSovereign Cloud & Data Center\nManaged SOC 24x7"}
                        className="input-field w-full p-3 text-[13px]"
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                        Key differentiators (one per line)
                      </label>
                      <textarea
                        rows={4}
                        value={diffText}
                        onChange={(e) => setDiffText(e.target.value)}
                        placeholder={"Nationwide redundant fiber backbone\n24x7 local on-site field engineers\nSingle SLA contract billed in IDR"}
                        className="input-field w-full p-3 text-[13px]"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
                      Proof points &amp; case metrics (one per line)
                    </label>
                    <textarea
                      rows={3}
                      value={proofPointsText}
                      onChange={(e) => setProofPointsText(e.target.value)}
                      placeholder={"Delivered 99.98% uptime across 140+ bank branches in FY2025\nReduced WAN latency by 42% for national retail logistics client\n18+ years operating Tier-III sovereign data centers"}
                      className="input-field w-full p-3 text-[13px]"
                    />
                    <p className="mt-1 text-[11.5px] text-[var(--text-muted)]">
                      Injected into DeckArchitect executive summaries and credential slides.
                    </p>
                  </div>
                </div>
              </div>

              {/* Right 4 cols: Company Brand Kit (synced globally to every deck) */}
              <div className="surface-card flex flex-col overflow-hidden lg:col-span-4">
                <div className="border-b border-[var(--border-hairline)] px-5 py-3.5">
                  <div className="flex items-center gap-2 text-[14px] font-semibold text-[var(--text-primary)]">
                    <Palette className="h-4 w-4 text-[var(--accent)]" />
                    Brand Kit
                  </div>
                  <p className="mt-0.5 text-[12px] text-[var(--text-muted)]">
                    Synced globally across every new presentation and export.
                  </p>
                </div>

                <div className="flex-1 divide-y divide-[var(--border-hairline)]">
                  {/* Brand Color */}
                  <div className="space-y-3 p-5">
                    <label className="block text-[12px] font-medium text-[var(--text-secondary)]">
                      Primary brand color
                    </label>
                    <div className="flex items-center gap-2.5">
                      <input
                        type="color"
                        aria-label="Pick brand hex color"
                        value={/^#[0-9a-fA-F]{6}$/.test(brandColor) ? brandColor : "#059669"}
                        onChange={(e) => setBrandColor(e.target.value)}
                        className="h-9.5 w-11 shrink-0 cursor-pointer rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-0.5"
                      />
                      <input
                        value={brandColor}
                        onChange={(e) => setBrandColor(e.target.value)}
                        placeholder="#059669"
                        className="input-field h-9.5 flex-1 px-3 font-mono text-[12.5px]"
                      />
                    </div>
                    <div className="flex items-center gap-1.5">
                      {BRAND_SWATCHES.map((hex) => (
                        <button
                          key={hex}
                          type="button"
                          onClick={() => setBrandColor(hex)}
                          aria-label={`Select ${hex}`}
                          className={`h-6 w-6 rounded-full border transition-transform cursor-pointer hover:scale-110 ${
                            brandColor.toLowerCase() === hex.toLowerCase()
                              ? "ring-2 ring-[var(--text-primary)] ring-offset-2 ring-offset-[var(--bg-surface)] border-transparent"
                              : "border-[var(--border-strong)]"
                          }`}
                          style={{ backgroundColor: hex }}
                        />
                      ))}
                    </div>
                    {/* Live Slide Accent Preview */}
                    <div className="surface-recessed flex items-center justify-between px-3 py-2.5">
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          className="h-3 w-3 shrink-0 rounded-full"
                          style={{ backgroundColor: brandColor || "#059669" }}
                        />
                        <span className="truncate text-[12px] font-medium text-[var(--text-primary)]">
                          {companyName || "Your Company"}
                        </span>
                      </div>
                      <span
                        className="rounded px-2 py-0.5 text-[10.5px] font-medium text-white shrink-0"
                        style={{
                          backgroundColor: /^#[0-9a-fA-F]{6}$/.test(brandColor)
                            ? brandColor
                            : "#059669",
                        }}
                      >
                        Slide accent
                      </span>
                    </div>
                  </div>

                  {/* Company Logo Upload */}
                  <div className="space-y-3 p-5">
                    <div className="flex items-center justify-between">
                      <label className="text-[12px] font-medium text-[var(--text-secondary)]">
                        Company logo
                      </label>
                      {brandLogoDataUrl && (
                        <button
                          type="button"
                          onClick={() => setBrandLogoDataUrl("")}
                          className="inline-flex items-center gap-1 text-[11.5px] text-[var(--text-muted)] hover:text-[var(--status-danger)] cursor-pointer"
                        >
                          <X className="h-3 w-3" />
                          Clear
                        </button>
                      )}
                    </div>
                    <input
                      ref={logoInputRef}
                      type="file"
                      accept="image/png,image/jpeg,image/svg+xml,image/webp"
                      onChange={(e) => handleLogoUpload(e.target.files)}
                      className="hidden"
                    />
                    {brandLogoDataUrl ? (
                      <div className="surface-recessed flex h-24 items-center justify-center p-3">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={brandLogoDataUrl}
                          alt="Company logo preview"
                          className="max-h-full max-w-full object-contain"
                        />
                      </div>
                    ) : (
                      <div className="surface-recessed flex h-24 flex-col items-center justify-center gap-1.5 text-[12px] text-[var(--text-muted)]">
                        <ImageIcon className="h-5 w-5 opacity-60" />
                        <span>PNG, JPG, or SVG (max 1.5 MB)</span>
                      </div>
                    )}
                    <button
                      type="button"
                      onClick={() => logoInputRef.current?.click()}
                      className="btn-secondary flex h-9 w-full items-center justify-center gap-1.5 rounded-lg text-[12.5px] font-medium"
                    >
                      <Upload className="h-3.5 w-3.5" />
                      {brandLogoDataUrl ? "Replace logo" : "Upload logo"}
                    </button>
                  </div>

                  {/* Corporate .pptx Master Template */}
                  <div className="space-y-3 p-5">
                    <label className="block text-[12px] font-medium text-[var(--text-secondary)]">
                      Corporate .pptx master template
                    </label>
                    <input
                      ref={templateInputRef}
                      type="file"
                      accept=".pptx"
                      onChange={(e) => handleTemplateUpload(e.target.files)}
                      className="hidden"
                    />
                    {corporateTemplateName ? (
                      <div className="surface-recessed flex items-center gap-2.5 px-3 py-2.5 text-[12px]">
                        <FileSpreadsheet className="h-4 w-4 shrink-0 text-[var(--accent)]" />
                        <span className="truncate font-medium text-[var(--text-primary)]">
                          {corporateTemplateName}
                        </span>
                      </div>
                    ) : (
                      <p className="text-[12px] text-[var(--text-muted)]">
                        Upload your corporate PowerPoint master so exported slides inherit native headers and footers.
                      </p>
                    )}
                    <button
                      type="button"
                      disabled={uploadingTemplate}
                      onClick={() => templateInputRef.current?.click()}
                      className="btn-secondary flex h-9 w-full items-center justify-center gap-1.5 rounded-lg text-[12.5px] font-medium"
                    >
                      {uploadingTemplate ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Upload className="h-3.5 w-3.5" />
                      )}
                      {corporateTemplateName ? "Replace .pptx master" : "Upload .pptx template"}
                    </button>

                    {/* Corporate .pptx Master DNA Card */}
                    <div className="rounded-xl bg-[var(--bg-subtle)]/75 overflow-hidden">
                      <div className="flex items-center justify-between gap-2 px-3.5 py-2.5 border-b border-[var(--border-hairline)]">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <Layers className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]" />
                          <span className="text-[12px] font-semibold text-[var(--text-primary)] truncate">
                            Corporate master DNA
                          </span>
                        </div>
                        {templateDna ? (
                          <div className="flex items-center gap-1.5 shrink-0">
                            <span className="rounded bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10.5px] font-medium tabular-nums text-[var(--text-secondary)]">
                              {templateDna.aspect_ratio || "16:9"}
                            </span>
                            <button
                              type="button"
                              disabled={loadingTemplateDna}
                              onClick={() => void loadTemplateDna()}
                              title="Re-inspect .pptx master DNA"
                              aria-label="Re-inspect template DNA"
                              className="rounded p-0.5 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer transition-colors"
                            >
                              <RefreshCw
                                className={`h-3 w-3 ${loadingTemplateDna ? "animate-spin" : ""}`}
                              />
                            </button>
                          </div>
                        ) : loadingTemplateDna ? (
                          <Loader2 className="h-3 w-3 animate-spin text-[var(--text-muted)] shrink-0" />
                        ) : null}
                      </div>

                      {loadingTemplateDna && !templateDna ? (
                        <div className="px-3.5 py-4 text-[11.5px] text-[var(--text-muted)] flex items-center gap-2">
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent)]" />
                          Inspecting theme1.xml, fonts, and master layouts...
                        </div>
                      ) : !templateDna ? (
                        <div className="px-3.5 py-3.5 text-[11.5px] leading-relaxed text-[var(--text-muted)]">
                          No corporate .pptx master uploaded yet. Upload a PowerPoint template above to inspect its extracted fonts, theme1.xml palette swatches, aspect ratio, layouts, and safe margins.
                        </div>
                      ) : (
                        <div className="divide-y divide-[var(--border-hairline)] text-[11.5px]">
                          {/* Corporate Fonts (major / minor) */}
                          <div className="px-3.5 py-2.5 space-y-1">
                            <div className="flex items-center gap-1.5 text-[11px] font-medium text-[var(--text-muted)]">
                              <TypeIcon className="h-3 w-3" />
                              Corporate fonts (major / minor)
                            </div>
                            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 font-medium text-[var(--text-primary)]">
                              <span>{templateDna.font_major || "System default"}</span>
                              <span className="text-[var(--text-muted)]">/</span>
                              <span className="text-[var(--text-secondary)]">
                                {templateDna.font_minor || "System default"}
                              </span>
                            </div>
                          </div>

                          {/* Extracted Theme Palette Color Swatches */}
                          {Object.keys(templateDna.theme_colors || {}).length > 0 && (
                            <div className="px-3.5 py-2.5 space-y-2">
                              <div className="text-[11px] font-medium text-[var(--text-muted)]">
                                Extracted theme palette (theme1.xml)
                              </div>
                              <div className="grid grid-cols-2 gap-1.5">
                                {Object.entries(templateDna.theme_colors)
                                  .slice(0, 10)
                                  .map(([role, rawHex]) => {
                                    const hex = normalizeHexColor(rawHex);
                                    return (
                                      <button
                                        key={role}
                                        type="button"
                                        onClick={() => {
                                          navigator.clipboard.writeText(hex);
                                          notify("info", `Copied ${hex} (${role})`);
                                        }}
                                        title={`Copy ${hex}`}
                                        className="flex items-center gap-2 rounded-lg bg-[var(--bg-surface)] px-2 py-1.5 text-left hover:opacity-90 cursor-pointer transition-opacity min-w-0"
                                      >
                                        <span
                                          className="h-4 w-4 shrink-0 rounded border border-black/15"
                                          style={{ backgroundColor: hex }}
                                        />
                                        <div className="min-w-0 flex-1 leading-tight">
                                          <div className="truncate text-[10.5px] font-medium text-[var(--text-secondary)]">
                                            {role}
                                          </div>
                                          <div className="font-mono text-[10px] tabular-nums text-[var(--text-muted)]">
                                            {hex}
                                          </div>
                                        </div>
                                      </button>
                                    );
                                  })}
                              </div>
                            </div>
                          )}

                          {/* Layout Count & Sample Layout Names */}
                          <div className="px-3.5 py-2.5 space-y-1.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[11px] font-medium text-[var(--text-muted)]">
                                Master layouts
                              </span>
                              <span className="font-mono text-[11px] font-semibold tabular-nums text-[var(--text-primary)]">
                                {templateDna.layout_count} layouts
                              </span>
                            </div>
                            {templateDna.layout_names.length > 0 && (
                              <div className="flex flex-wrap gap-1">
                                {templateDna.layout_names.slice(0, 6).map((name, idx) => (
                                  <span
                                    key={`${name}-${idx}`}
                                    className="rounded bg-[var(--bg-surface)] px-2 py-0.5 text-[10.5px] text-[var(--text-secondary)] truncate max-w-[160px]"
                                    title={name}
                                  >
                                    {name}
                                  </span>
                                ))}
                                {templateDna.layout_names.length > 6 && (
                                  <span className="px-1.5 py-0.5 font-mono text-[10.5px] tabular-nums text-[var(--text-muted)]">
                                    +{templateDna.layout_names.length - 6} more
                                  </span>
                                )}
                              </div>
                            )}
                          </div>

                          {/* Safe Header / Footer Margins */}
                          <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[var(--text-muted)]">
                              <Ruler className="h-3 w-3" />
                              Safe margins
                            </span>
                            <span className="font-mono text-[11px] tabular-nums text-[var(--text-primary)]">
                              Top {Number(templateDna.safe_top_in || 0).toFixed(2)}&quot; · Bottom{" "}
                              {Number(templateDna.safe_bottom_in || 0).toFixed(2)}&quot;
                            </span>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </form>
          </FocusStage>
        )}

        {/* ================================================================ */}
        {/* TAB 2: KNOWLEDGE BASE + 6 CATEGORIES + RAG Q&A PLAYGROUND        */}
        {/* ================================================================ */}
        {activeTab === "kb" && (
          <FocusStage stageKey="company-tab-kb" className="space-y-5">
            {/* Upload Bar with 6 Categories */}
            <div className="surface-card p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
                <div>
                  <h2 className="text-[14.5px] font-semibold text-[var(--text-primary)]">
                    Upload grounded documents
                  </h2>
                  <p className="mt-0.5 text-[12.5px] text-[var(--text-muted)]">
                    PDF, PPTX, Word, Excel, or text files are auto-chunked into Supabase{" "}
                    <code className="font-mono text-[11.5px]">kb_chunks</code> for verified slide citations.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="w-48">
                    <StyledSelect
                      value={kbCategory}
                      onChange={setKbCategory}
                      options={KB_CATEGORIES}
                      ariaLabel="Knowledge Base document category"
                    />
                  </div>
                  <input
                    ref={docInputRef}
                    type="file"
                    multiple
                    accept=".pdf,.docx,.pptx,.xlsx,.csv,.txt,.md"
                    onChange={(e) => handleUploadDocs(e.target.files)}
                    className="hidden"
                  />
                  <button
                    type="button"
                    disabled={uploadingDoc}
                    onClick={() => docInputRef.current?.click()}
                    className="btn-primary inline-flex h-[38px] items-center gap-1.5 rounded-lg px-4 text-[12.5px] font-medium"
                  >
                    {uploadingDoc ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Upload className="h-3.5 w-3.5" />
                    )}
                    Upload files
                  </button>
                </div>
              </div>
            </div>

            {/* Interactive RAG Q&A Playground + Raw Chunk Search */}
            <div className="surface-card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-5 py-3.5">
                <div className="flex items-center gap-2">
                  <MessageSquare className="h-4 w-4 text-[var(--accent)]" />
                  <h2 className="text-[14px] font-semibold text-[var(--text-primary)]">
                    Knowledge Base playground
                  </h2>
                </div>
                <SegmentedControl<KbMode>
                  layoutGroup="kb-playground-mode"
                  size="sm"
                  value={kbMode}
                  onChange={setKbMode}
                  options={[
                    { id: "qa", label: "Ask AI (RAG Q&A)" },
                    { id: "search", label: "Search chunks" },
                  ]}
                />
              </div>

              <div className="p-5 space-y-4">
                {kbMode === "qa" ? (
                  <>
                    <form onSubmit={handleAskKb} className="flex flex-col gap-2 sm:flex-row">
                      <input
                        value={qaQuestion}
                        onChange={(e) => setQaQuestion(e.target.value)}
                        placeholder='Ask across your docs (e.g. "What is our Tier-III SLA uptime guarantee?")'
                        className="input-field h-10 flex-1 px-3.5 text-[13px]"
                      />
                      <div className="w-full sm:w-44">
                        <StyledSelect
                          value={qaCategory}
                          onChange={setQaCategory}
                          options={[{ value: "all", label: "All categories" }, ...KB_CATEGORIES]}
                          ariaLabel="Filter Q&A by category"
                          className="h-10"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={qaLoading || !qaQuestion.trim()}
                        className="btn-primary inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-[10px] px-4 text-[13px] font-medium"
                      >
                        {qaLoading ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <Sparkles className="h-3.5 w-3.5" />
                        )}
                        Ask KB
                      </button>
                    </form>

                    {qaResult && (
                      <div className="surface-recessed space-y-3 p-4">
                        <div className="flex items-start justify-between gap-3">
                          <p className="text-[12px] font-medium text-[var(--text-muted)]">
                            Answer for &ldquo;{qaResult.question}&rdquo;
                          </p>
                          <button
                            type="button"
                            onClick={() => setQaResult(null)}
                            className="text-[11.5px] text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                          >
                            Clear
                          </button>
                        </div>
                        <p className="whitespace-pre-line text-[13.5px] leading-relaxed text-[var(--text-primary)]">
                          {qaResult.answer}
                        </p>
                        {qaResult.citations.length > 0 && (
                          <div className="space-y-2 border-t border-[var(--border-hairline)] pt-3">
                            <div className="text-[11.5px] font-medium text-[var(--text-muted)] tabular-nums">
                              Cited sources ({qaResult.citations.length})
                            </div>
                            <div className="divide-y divide-[var(--border-hairline)] overflow-hidden rounded-lg bg-[var(--bg-surface)]">
                              {qaResult.citations.map((c, idx) => (
                                <div key={`${c.filename}-${idx}`} className="p-3 text-[12px]">
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="font-mono text-[11.5px] font-medium text-[var(--accent-strong)]">
                                      {c.filename}
                                      {c.page_number ? ` · Page ${c.page_number}` : ""}
                                    </span>
                                    <div className="flex items-center gap-1.5">
                                      {c.category && (
                                        <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[10.5px] text-[var(--text-secondary)]">
                                          {KB_CATEGORY_LABEL[c.category] || c.category}
                                        </span>
                                      )}
                                      {typeof c.score === "number" && (
                                        <span className="font-mono text-[10.5px] tabular-nums text-[var(--text-muted)]">
                                          score {c.score.toFixed(2)}
                                        </span>
                                      )}
                                    </div>
                                  </div>
                                  {c.content && (
                                    <p className="mt-1 line-clamp-3 text-[var(--text-secondary)]">
                                      {c.content}
                                    </p>
                                  )}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    <form onSubmit={handleKbSearch} className="flex flex-col gap-2 sm:flex-row">
                      <div className="relative flex-1">
                        <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                        <input
                          value={kbQuery}
                          onChange={(e) => setKbQuery(e.target.value)}
                          placeholder='Search raw indexed chunks (e.g. "Private 5G", "ISO 27001")'
                          className="input-field h-10 w-full pl-9 pr-3 text-[13px]"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={kbSearching || !kbQuery.trim()}
                        className="btn-secondary inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-[10px] px-4 text-[13px] font-medium"
                      >
                        {kbSearching ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Search className="h-3.5 w-3.5" />
                        )}
                        Search
                      </button>
                    </form>

                    {kbSearchedOnce && (
                      <div className="surface-recessed space-y-2.5 p-4">
                        <div className="flex items-center justify-between text-[12px] text-[var(--text-secondary)]">
                          <span className="tabular-nums">
                            Retrieved {kbHits.length} chunk(s) for &ldquo;{kbQuery}&rdquo;
                          </span>
                          <button
                            type="button"
                            onClick={() => {
                              setKbSearchedOnce(false);
                              setKbHits([]);
                            }}
                            className="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                          >
                            Clear
                          </button>
                        </div>
                        {kbHits.length === 0 ? (
                          <p className="text-[12.5px] text-[var(--text-muted)]">
                            No matching chunks found. Upload documents in that topic first.
                          </p>
                        ) : (
                          <div className="divide-y divide-[var(--border-hairline)] overflow-hidden rounded-lg bg-[var(--bg-surface)]">
                            {kbHits.slice(0, 6).map((h) => (
                              <div key={h.chunk_id} className="p-3 text-[12px]">
                                <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                                  <span className="text-[var(--accent-strong)]">
                                    {h.filename} · Page {h.page_number}
                                  </span>
                                  <span className="tabular-nums text-[var(--text-muted)]">
                                    {h.source} · {h.score}
                                  </span>
                                </div>
                                <p className="mt-1 line-clamp-3 text-[var(--text-secondary)]">
                                  {h.content}
                                </p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>

            {/* Uploaded Documents List */}
            <div className="surface-card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-5 py-3.5">
                <h2 className="text-[14px] font-semibold text-[var(--text-primary)] tabular-nums">
                  Indexed documents ({filteredKbDocs.length})
                </h2>
                <div className="w-48">
                  <StyledSelect
                    value={kbFilterCategory}
                    onChange={setKbFilterCategory}
                    options={[{ value: "all", label: "All categories" }, ...KB_CATEGORIES]}
                    ariaLabel="Filter indexed documents by category"
                  />
                </div>
              </div>

              {filteredKbDocs.length === 0 ? (
                <div className="px-5 py-10 text-center text-[13px] text-[var(--text-muted)]">
                  No documents indexed in this category yet. Upload company profiles, SLAs, or ISO certificates above.
                </div>
              ) : (
                <div className="divide-y divide-[var(--border-hairline)]">
                  {filteredKbDocs.map((doc) => {
                    const cat = doc.category || "general";
                    return (
                      <div
                        key={doc.doc_id}
                        className="flex items-center justify-between gap-3 px-5 py-3.5 hover:bg-[var(--bg-subtle)]/35 transition-colors"
                      >
                        <div className="flex min-w-0 items-start gap-3">
                          <FileText className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]" />
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="truncate font-medium text-[var(--text-primary)]">
                                {doc.filename}
                              </span>
                              <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                                {KB_CATEGORY_LABEL[cat] || cat}
                              </span>
                            </div>
                            <div className="mt-0.5 text-[12px] text-[var(--text-muted)] tabular-nums">
                              {doc.page_count} pages · {doc.chunk_count} chunks ·{" "}
                              {doc.source_type.toUpperCase()}
                            </div>
                          </div>
                        </div>
                        <ConfirmButton
                          onConfirm={async () => {
                            await api.deleteCompanyDoc(doc.doc_id, token);
                            onRefresh();
                            notify("info", "Document removed.");
                          }}
                          confirmLabel="Delete?"
                          className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--status-danger-bg)] hover:text-[var(--status-danger)] cursor-pointer transition-colors"
                          title="Delete document"
                        >
                          <Trash2 className="h-4 w-4" />
                        </ConfirmButton>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </FocusStage>
        )}

        {/* ================================================================ */}
        {/* TAB 3: PRODUCT CATALOG                                           */}
        {/* ================================================================ */}
        {activeTab === "catalog" && (
          <FocusStage stageKey="company-tab-catalog" className="surface-card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-5 py-4">
              <div>
                <h2 className="text-[14.5px] font-semibold text-[var(--text-primary)] tabular-nums">
                  Product catalog &amp; pricing ({syncData?.rate_card_count ?? 0})
                </h2>
                <p className="mt-0.5 text-[12px] text-[var(--text-muted)]">
                  Structured SKUs power pricing slides, commercial tables, and solution scoping.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  ref={anyCatalogInputRef}
                  type="file"
                  accept=".pdf,.docx,.pptx,.xlsx,.xlsm,.csv,.txt"
                  onChange={(e) => handleExtractCatalogFile(e.target.files)}
                  className="hidden"
                />
                <button
                  type="button"
                  disabled={extractingCatalog}
                  onClick={() => anyCatalogInputRef.current?.click()}
                  className="btn-secondary inline-flex h-8.5 items-center gap-1.5 rounded-lg px-3 text-[12.5px] font-medium"
                >
                  {extractingCatalog ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
                  )}
                  AI import file
                </button>
                <button
                  type="button"
                  onClick={() => setPasteQuoteOpen((v) => !v)}
                  className="btn-secondary inline-flex h-8.5 items-center gap-1.5 rounded-lg px-3 text-[12.5px] font-medium"
                >
                  <ClipboardPaste className="h-3.5 w-3.5" />
                  Paste quote
                </button>
                <button
                  type="button"
                  onClick={() => setSkuOpen((v) => !v)}
                  className="btn-primary inline-flex h-8.5 items-center gap-1.5 rounded-lg px-3 text-[12.5px] font-medium"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add SKU
                </button>
              </div>
            </div>

            {/* Treatment Filter Strip */}
            <div className="flex flex-wrap items-center gap-1.5 border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/35 px-5 py-2.5">
              {[{ value: "all", label: "All categories" }, ...TREATMENT_OPTIONS].map((t) => {
                const active = catalogFilter === t.value;
                return (
                  <button
                    key={t.value}
                    type="button"
                    onClick={() => setCatalogFilter(t.value)}
                    className={`rounded-full px-3 py-1 text-[12px] font-medium transition-colors cursor-pointer ${
                      active
                        ? "bg-[var(--cta-bg)] text-[var(--cta-fg)]"
                        : "bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-[var(--border-hairline)]"
                    }`}
                  >
                    {t.label}
                  </button>
                );
              })}
            </div>

            {/* Paste Quotation Text Form */}
            {pasteQuoteOpen && (
              <form
                onSubmit={handleExtractCatalogText}
                className="space-y-3 border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40 p-5"
              >
                <textarea
                  rows={4}
                  value={pasteQuoteText}
                  onChange={(e) => setPasteQuoteText(e.target.value)}
                  placeholder="Paste any quotation email, pricing message, or BoQ table here. AI converts every line into structured SKUs."
                  className="input-field w-full p-3 text-[12.5px]"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setPasteQuoteOpen(false)}
                    className="btn-secondary h-8.5 rounded-lg px-3 text-[12px] font-medium"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={extractingCatalog || pasteQuoteText.trim().length < 10}
                    className="btn-primary inline-flex h-8.5 items-center gap-1.5 rounded-lg px-3.5 text-[12.5px] font-medium"
                  >
                    {extractingCatalog ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Sparkles className="h-3.5 w-3.5" />
                    )}
                    Extract SKUs
                  </button>
                </div>
              </form>
            )}

            {/* AI Extracted Preview Table */}
            {extractedPreview && (
              <div className="space-y-3 border-b border-[var(--border-hairline)] bg-[var(--accent-soft)]/35 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-[13.5px] font-semibold text-[var(--text-primary)] tabular-nums">
                      Extracted {extractedPreview.items.length} product(s) from{" "}
                      {extractedPreview.source_name}{" "}
                      <span className="font-mono text-[11px] font-normal text-[var(--text-muted)]">
                        ({extractedPreview.model_used})
                      </span>
                    </div>
                    <p className="text-[12px] text-[var(--text-muted)]">
                      {extractedPreview.summary}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setExtractedPreview(null)}
                      className="btn-secondary h-8.5 rounded-lg px-3 text-[12px] font-medium"
                    >
                      Discard
                    </button>
                    <button
                      type="button"
                      onClick={handleSaveExtractedCatalog}
                      disabled={savingExtracted}
                      className="btn-primary inline-flex h-8.5 items-center gap-1.5 rounded-lg px-3.5 text-[12px] font-medium tabular-nums"
                    >
                      {savingExtracted ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Check className="h-3.5 w-3.5" />
                      )}
                      Save {extractedPreview.items.filter((i) => i.checked).length} SKUs
                    </button>
                  </div>
                </div>

                <div className="max-h-72 overflow-auto rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
                  <table className="w-full text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 text-[11.5px] text-[var(--text-muted)]">
                        <th className="p-2.5 w-9"></th>
                        <th className="p-2.5 font-medium">Product / service</th>
                        <th className="p-2.5 font-medium w-44">Category</th>
                        <th className="p-2.5 font-medium w-24">Billing</th>
                        <th className="p-2.5 text-right font-medium w-32">OTC (IDR)</th>
                        <th className="p-2.5 text-right font-medium w-32">MRC (IDR)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-hairline)]">
                      {extractedPreview.items.map((it, idx) => (
                        <tr key={`${it.service_id}-${idx}`}>
                          <td className="p-2.5">
                            <input
                              type="checkbox"
                              checked={it.checked}
                              onChange={(e) =>
                                setExtractedPreview((prev) =>
                                  prev
                                    ? {
                                        ...prev,
                                        items: prev.items.map((x, i) =>
                                          i === idx ? { ...x, checked: e.target.checked } : x,
                                        ),
                                      }
                                    : null,
                                )
                              }
                              className="h-3.5 w-3.5 accent-[var(--accent)]"
                            />
                          </td>
                          <td className="p-2.5">
                            <input
                              value={it.name}
                              onChange={(e) =>
                                setExtractedPreview((prev) =>
                                  prev
                                    ? {
                                        ...prev,
                                        items: prev.items.map((x, i) =>
                                          i === idx ? { ...x, name: e.target.value } : x,
                                        ),
                                      }
                                    : null,
                                )
                              }
                              className="input-field w-full px-2.5 py-1 text-[12px]"
                            />
                            {it.notes && (
                              <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                                {it.notes}
                              </div>
                            )}
                          </td>
                          <td className="p-2.5">
                            <StyledSelect
                              value={it.treatment}
                              onChange={(val) =>
                                setExtractedPreview((prev) =>
                                  prev
                                    ? {
                                        ...prev,
                                        items: prev.items.map((x, i) =>
                                          i === idx ? { ...x, treatment: val } : x,
                                        ),
                                      }
                                    : null,
                                )
                              }
                              options={TREATMENT_OPTIONS}
                              ariaLabel="Extracted SKU category"
                            />
                          </td>
                          <td className="p-2.5 font-mono text-[11.5px] text-[var(--text-secondary)]">
                            {it.billing_model}
                          </td>
                          <td className="p-2.5 text-right">
                            <input
                              type="number"
                              value={it.otc_idr}
                              onChange={(e) =>
                                setExtractedPreview((prev) =>
                                  prev
                                    ? {
                                        ...prev,
                                        items: prev.items.map((x, i) =>
                                          i === idx
                                            ? { ...x, otc_idr: Math.max(0, Number(e.target.value) || 0) }
                                            : x,
                                        ),
                                      }
                                    : null,
                                )
                              }
                              className="input-field w-full px-2 py-1 text-right font-mono text-[11.5px] tabular-nums"
                            />
                          </td>
                          <td className="p-2.5 text-right">
                            <input
                              type="number"
                              value={it.mrc_idr}
                              onChange={(e) =>
                                setExtractedPreview((prev) =>
                                  prev
                                    ? {
                                        ...prev,
                                        items: prev.items.map((x, i) =>
                                          i === idx
                                            ? { ...x, mrc_idr: Math.max(0, Number(e.target.value) || 0) }
                                            : x,
                                        ),
                                      }
                                    : null,
                                )
                              }
                              className="input-field w-full px-2 py-1 text-right font-mono text-[11.5px] tabular-nums"
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Manual Add SKU Form */}
            {skuOpen && (
              <form
                onSubmit={handleAddSku}
                className="grid grid-cols-1 gap-3 border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40 p-5 md:grid-cols-12"
              >
                <input
                  required
                  value={skuName}
                  onChange={(e) => setSkuName(e.target.value)}
                  placeholder="Product or service name"
                  className="input-field h-9.5 px-3 text-[13px] md:col-span-4"
                />
                <div className="md:col-span-2">
                  <StyledSelect
                    value={skuTreatment}
                    onChange={setSkuTreatment}
                    options={TREATMENT_OPTIONS}
                    ariaLabel="SKU category"
                    className="h-9.5"
                  />
                </div>
                <div className="md:col-span-2">
                  <StyledSelect
                    value={skuBilling}
                    onChange={setSkuBilling}
                    options={BILLING_OPTIONS}
                    ariaLabel="SKU billing model"
                    className="h-9.5"
                  />
                </div>
                <input
                  type="number"
                  min={0}
                  value={skuOtc}
                  onChange={(e) => setSkuOtc(e.target.value)}
                  placeholder="OTC (IDR)"
                  className="input-field h-9.5 px-2.5 text-[12.5px] tabular-nums md:col-span-2"
                />
                <input
                  type="number"
                  min={0}
                  value={skuMrc}
                  onChange={(e) => setSkuMrc(e.target.value)}
                  placeholder="MRC / month (IDR)"
                  className="input-field h-9.5 px-2.5 text-[12.5px] tabular-nums md:col-span-2"
                />
                <div className="flex flex-wrap items-center justify-between gap-2 md:col-span-12">
                  <input
                    value={skuUom}
                    onChange={(e) => setSkuUom(e.target.value)}
                    placeholder="Unit (e.g. Site / Bulan)"
                    className="input-field h-8.5 w-64 px-3 text-[12.5px]"
                  />
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setSkuOpen(false)}
                      className="btn-secondary h-8.5 rounded-lg px-3 text-[12px] font-medium"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={savingSku}
                      className="btn-primary inline-flex h-8.5 items-center gap-1.5 rounded-lg px-4 text-[12.5px] font-medium"
                    >
                      {savingSku && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                      Save SKU
                    </button>
                  </div>
                </div>
              </form>
            )}

            {/* Catalog Table */}
            {filteredCatalog.length === 0 ? (
              <div className="px-5 py-10 text-center text-[13px] text-[var(--text-muted)]">
                No products in this view. Use AI import, paste a quotation, or add a SKU manually.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40 text-[12px] text-[var(--text-muted)]">
                      <th className="py-3 pl-5 pr-4 font-medium">Service</th>
                      <th className="px-4 py-3 font-medium">Category</th>
                      <th className="px-4 py-3 font-medium">Billing</th>
                      <th className="px-4 py-3 text-right font-medium">OTC</th>
                      <th className="px-4 py-3 text-right font-medium">MRC / ARC</th>
                      <th className="py-3 pl-3 pr-5 text-right font-medium w-16"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-hairline)]">
                    {filteredCatalog.map((sku) => {
                      const badge = treatmentBadgeStyle(sku.treatment);
                      return (
                        <tr
                          key={sku.service_id}
                          className="hover:bg-[var(--bg-subtle)]/30 transition-colors"
                        >
                          <td className="py-3 pl-5 pr-4">
                            <div className="font-medium text-[var(--text-primary)]">{sku.name}</div>
                            <div className="font-mono text-[11px] text-[var(--text-muted)]">
                              {sku.service_id} · {sku.uom}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className="inline-flex rounded-md px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap"
                              style={{ backgroundColor: badge.bg, color: badge.fg }}
                            >
                              {sku.treatment}
                            </span>
                          </td>
                          <td className="px-4 py-3 font-mono text-[12px] text-[var(--text-secondary)]">
                            {sku.billing_model}
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums text-[var(--text-primary)]">
                            {formatMoney(sku.otc_idr, "IDR")}
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums font-medium text-[var(--text-primary)]">
                            {formatMoney(sku.mrc_idr, "IDR")}
                          </td>
                          <td className="py-3 pl-3 pr-5 text-right">
                            <ConfirmButton
                              onConfirm={async () => {
                                await api.deleteCompanyCatalogItem(sku.service_id, token);
                                onRefresh();
                                notify("info", "Product removed.");
                              }}
                              confirmLabel="Remove?"
                              className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--status-danger-bg)] hover:text-[var(--status-danger)] cursor-pointer transition-colors"
                              title="Remove product"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </ConfirmButton>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </FocusStage>
        )}

        {/* ================================================================ */}
        {/* TAB 4: AI MEMORY & PERMANENT SOP RULES                           */}
        {/* ================================================================ */}
        {activeTab === "memory" && (
          <FocusStage stageKey="company-tab-memory" className="space-y-5">
            {/* Add Permanent SOP Rule Form */}
            <form onSubmit={handleAddSopRule} className="surface-card space-y-3 p-5">
              <div>
                <h2 className="text-[14.5px] font-semibold text-[var(--text-primary)]">
                  Add permanent SOP rule
                </h2>
                <p className="mt-0.5 text-[12.5px] text-[var(--text-muted)]">
                  Pinned SOP rules apply at Rank #0 before every DeckArchitect storyline, slide layout, and critique pass.
                </p>
              </div>
              <div className="flex flex-col gap-2.5 sm:flex-row">
                <input
                  value={sopText}
                  onChange={(e) => setSopText(e.target.value)}
                  placeholder='e.g. Always cap CFO decks at 8 slides with bold-lead bullets'
                  className="input-field h-10 flex-1 px-3.5 text-[13px]"
                />
                <div className="w-full sm:w-48">
                  <StyledSelect
                    value={sopCategory}
                    onChange={setSopCategory}
                    options={SOP_CATEGORY_OPTIONS}
                    ariaLabel="SOP rule category"
                    className="h-10"
                  />
                </div>
                <button
                  type="submit"
                  disabled={savingSop || !sopText.trim()}
                  className="btn-primary inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-[10px] px-4 text-[13px] font-medium"
                >
                  {savingSop ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Pin className="h-3.5 w-3.5" />
                  )}
                  Pin SOP rule
                </button>
              </div>
            </form>

            {/* Learned Memory Feed */}
            <div className="surface-card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-5 py-3.5">
                <div>
                  <h2 className="text-[14px] font-semibold text-[var(--text-primary)] tabular-nums">
                    AI learning memory ({syncData?.memories_count ?? 0})
                  </h2>
                  <p className="text-[12px] text-[var(--text-muted)]">
                    Every slide refinement, style correction, brief confirmation, and note teaches DeckArchitect for future decks.
                  </p>
                </div>
                <span className="font-mono text-[11px] text-[var(--text-muted)]">
                  {syncData?.memory_sync_status === "supabase_live"
                    ? "Supabase RLS active"
                    : "Local cache"}
                </span>
              </div>

              {/* Filter SegmentedControl */}
              <div className="overflow-x-auto border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/35 px-5 py-2.5">
                <SegmentedControl<MemoryFilter>
                  layoutGroup="memory-filter"
                  size="sm"
                  value={memoryFilter}
                  onChange={setMemoryFilter}
                  options={[
                    { id: "all", label: "All" },
                    { id: "pinned", label: "Pinned SOP" },
                    { id: "preferences", label: "Preferences" },
                    { id: "corrections", label: "Corrections" },
                    { id: "patterns", label: "Patterns" },
                  ]}
                />
              </div>

              {sortedFilteredMemories.length === 0 ? (
                <div className="px-5 py-10 text-center text-[13px] text-[var(--text-muted)]">
                  No memory entries match this filter yet. Pin an SOP rule above or refine slides in DeckArchitect to teach your workspace.
                </div>
              ) : (
                <div className="divide-y divide-[var(--border-hairline)]">
                  {sortedFilteredMemories.map((m) => (
                    <div
                      key={m.memory_id}
                      className="flex items-start justify-between gap-3 px-5 py-3.5 hover:bg-[var(--bg-subtle)]/30 transition-colors"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          {m.pinned && (
                            <span
                              className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium"
                              style={{
                                backgroundColor: "var(--status-ok-bg)",
                                color: "var(--status-ok)",
                              }}
                            >
                              <Pin className="h-3 w-3" />
                              Pinned SOP
                            </span>
                          )}
                          <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                            {humanizeMemoryType(m.memory_type)}
                          </span>
                          {m.company_name && (
                            <span className="text-[12.5px] font-medium text-[var(--text-primary)]">
                              {m.company_name}
                            </span>
                          )}
                        </div>
                        <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--text-secondary)]">
                          {m.summary}
                        </p>
                      </div>

                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          disabled={togglingPinId === m.memory_id}
                          onClick={() => handleTogglePin(m)}
                          title={m.pinned ? "Unpin SOP rule" : "Pin as Rank #0 SOP rule"}
                          className={`rounded-lg p-1.5 transition-colors cursor-pointer ${
                            m.pinned
                              ? "text-[var(--accent)] hover:bg-[var(--accent-soft)]"
                              : "text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          {togglingPinId === m.memory_id ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : m.pinned ? (
                            <PinOff className="h-3.5 w-3.5" />
                          ) : (
                            <Pin className="h-3.5 w-3.5" />
                          )}
                        </button>

                        <ConfirmButton
                          onConfirm={async () => {
                            await api.deleteMemory(m.memory_id, token);
                            onRefresh();
                            notify("info", "Memory entry removed.");
                          }}
                          confirmLabel="Delete?"
                          className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--status-danger-bg)] hover:text-[var(--status-danger)] cursor-pointer transition-colors"
                          title="Delete memory entry"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </ConfirmButton>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </FocusStage>
        )}
      </AnimatePresence>
    </div>
  );
}
