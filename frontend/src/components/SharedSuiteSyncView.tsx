"use client";

import React, { useEffect, useRef, useState } from "react";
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
} from "lucide-react";
import type { SuiteSyncData } from "@/lib/types";
import { api, formatMoney } from "@/lib/api";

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
  // 1-Box AI Auto-Research for My Company
  const [researchQuery, setResearchQuery] = useState("");
  const [researchWebsite, setResearchWebsite] = useState("");
  const [researching, setResearching] = useState(false);
  const [suggestedSkus, setSuggestedSkus] = useState<SuggestedSku[]>([]);
  const [selectedSkuIds, setSelectedSkuIds] = useState<Record<string, boolean>>({});
  const [addingSuggested, setAddingSuggested] = useState(false);
  const [showSql, setShowSql] = useState(false);

  // Editable Profile Form
  const [companyName, setCompanyName] = useState("");
  const [businessUnit, setBusinessUnit] = useState("");
  const [tagline, setTagline] = useState("");
  const [presenterTeam, setPresenterTeam] = useState("Tim Enterprise Solution");
  const [certifications, setCertifications] = useState("");
  const [offeringsText, setOfferingsText] = useState("");
  const [diffText, setDiffText] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);

  // Manual SKU form
  const [skuOpen, setSkuOpen] = useState(false);
  const [skuName, setSkuName] = useState("");
  const [skuTreatment, setSkuTreatment] = useState("Connectivity");
  const [skuBilling, setSkuBilling] = useState("OTC+MRC");
  const [skuUom, setSkuUom] = useState("Site / Bulan");
  const [skuOtc, setSkuOtc] = useState("0");
  const [skuMrc, setSkuMrc] = useState("0");
  const [savingSku, setSavingSku] = useState(false);

  const [uploadingDoc, setUploadingDoc] = useState(false);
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

  // Real RAG Knowledge Base Search Test
  const [kbQuery, setKbQuery] = useState("");
  const [kbSearching, setKbSearching] = useState(false);
  const [kbHits, setKbHits] = useState<
    Array<{ chunk_id: string; filename: string; page_number: number; content: string; score: number; source: string }>
  >([]);
  const [kbSearchedOnce, setKbSearchedOnce] = useState(false);

  const docInputRef = useRef<HTMLInputElement>(null);
  const anyCatalogInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const p = syncData?.seller_profile;
    if (!p) return;
    setCompanyName(p.company_name || "");
    setBusinessUnit(p.business_unit || "");
    setTagline(p.tagline || "");
    setPresenterTeam(p.presenter_team || "Tim Enterprise Solution");
    setCertifications(p.certifications_sla || "");
    setOfferingsText((p.core_offerings || []).join("\n"));
    setDiffText((p.key_differentiators || []).join("\n"));
  }, [syncData?.seller_profile]);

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
      const p = res.seller_profile as {
        company_name?: string;
        business_unit?: string;
        tagline?: string;
        presenter_team?: string;
        certifications_sla?: string;
        core_offerings?: string[];
        key_differentiators?: string[];
      };
      setCompanyName(p.company_name || name);
      setBusinessUnit(p.business_unit || "");
      setTagline(p.tagline || "");
      setPresenterTeam(p.presenter_team || "Tim Enterprise Solution");
      setCertifications(p.certifications_sla || "");
      setOfferingsText((p.core_offerings || []).join("\n"));
      setDiffText((p.key_differentiators || []).join("\n"));

      const skus = res.suggested_catalog || [];
      setSuggestedSkus(skus);
      const sel: Record<string, boolean> = {};
      skus.forEach((s) => {
        sel[s.service_id] = true;
      });
      setSelectedSkuIds(sel);

      // Immediately save researched profile to Supabase + SQLite so it is never lost!
      const savedRes = await api.saveCompanyProfile(
        {
          company_name: p.company_name || name,
          business_unit: p.business_unit || "",
          tagline: p.tagline || "",
          presenter_team: p.presenter_team || "Tim Enterprise Solution",
          certifications_sla: p.certifications_sla || "",
          core_offerings: p.core_offerings || [],
          key_differentiators: p.key_differentiators || [],
        },
        token,
      );
      onRefresh();
      notify(
        "success",
        `AI researched ${p.company_name || name} (${res.model_used}) & saved profile (${savedRes.profile_sync_status}). Review ${skus.length} suggested products below!`,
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
      for (const s of chosen) {
        await api.addCompanyCatalogItem(s as unknown as Record<string, unknown>, token);
      }
      setSuggestedSkus([]);
      onRefresh();
      notify("success", `Added ${chosen.length} product(s) to your Supabase Product Catalog.`);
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
      const res = await api.saveCompanyProfile(
        {
          company_name: companyName.trim(),
          business_unit: businessUnit.trim(),
          tagline: tagline.trim(),
          presenter_team: presenterTeam.trim() || "Tim Enterprise Solution",
          certifications_sla: certifications.trim(),
          core_offerings: offeringsText
            .split("\n")
            .map((x) => x.trim())
            .filter(Boolean),
          key_differentiators: diffText
            .split("\n")
            .map((x) => x.trim())
            .filter(Boolean),
        },
        token,
      );
      onRefresh();
      notify(
        res.profile_sync_status === "schema_missing" ? "info" : "success",
        res.profile_sync_status === "supabase_live"
          ? "Company profile saved & synced to Supabase."
          : res.profile_sync_status === "schema_missing"
            ? "Saved locally. Run the short SQL snippet above once in Supabase SQL Editor to enable cloud table sync."
            : "Company profile saved.",
      );
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSavingProfile(false);
    }
  };

  const handleUploadDocs = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploadingDoc(true);
    try {
      const res = await api.uploadCompanyDocs(Array.from(files), token);
      onRefresh();
      notify("success", `Uploaded ${res.added.length} company document(s) into AI knowledge.`);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setUploadingDoc(false);
      if (docInputRef.current) docInputRef.current.value = "";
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
      notify("success", `AI extracted ${res.items.length} product(s) from ${res.source_name}. Review and save below.`);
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
      const res = await api.extractCatalogFromText(pasteQuoteText.trim(), "Pasted Quotation", token);
      setExtractedPreview({
        summary: res.summary,
        source_name: res.source_name,
        model_used: res.model_used,
        items: (res.items || []).map((it) => ({ ...it, checked: true })),
      });
      setPasteQuoteOpen(false);
      setPasteQuoteText("");
      notify("success", `AI extracted ${res.items.length} product(s) from pasted text.`);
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
      notify("success", `Saved ${chosen.length} SKU(s) to your Supabase Product Catalog.`);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to save catalog items");
    } finally {
      setSavingExtracted(false);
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

  const profBadge = syncPill(syncData?.profile_sync_status);
  const needsSqlMigration =
    !isDemo &&
    (syncData?.profile_sync_status === "schema_missing" || syncData?.memory_sync_status === "schema_missing");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-[24px] font-semibold tracking-[-0.025em]">My Company</h1>
            <span
              className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11.5px] font-medium"
              style={{ backgroundColor: profBadge.bg, color: profBadge.fg }}
            >
              <Database className="h-3 w-3" />
              {profBadge.label}
            </span>
          </div>
          <p className="text-[13px] text-[var(--text-muted)]">
            Type your company name for AI auto-research, refine capabilities &amp; pricing, and sync directly to Supabase.
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3.5 text-[13px] font-medium text-[var(--text-secondary)] hover:border-[var(--border-strong)]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* ONE-TIME SUPABASE MIGRATION NOTICE (ONLY SHOWN IF TABLES MISSING) */}
      {needsSqlMigration && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-[12.5px] text-amber-950 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-100">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-medium">
              <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
              Supabase tables <code className="font-mono">seller_profiles</code> &amp;{" "}
              <code className="font-mono">agent_memory</code> need to be created once in SQL Editor.
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowSql((v) => !v)}
                className="rounded-lg border border-amber-400/60 bg-white/80 px-2.5 py-1 text-[12px] font-medium text-amber-900 dark:bg-black/30 dark:text-amber-100"
              >
                {showSql ? "Hide SQL" : "Show SQL"}
              </button>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard.writeText(MIGRATION_SQL);
                  notify("success", "SQL copied! Paste into Supabase SQL Editor and click Run.");
                }}
                className="inline-flex items-center gap-1 rounded-lg bg-amber-600 px-2.5 py-1 text-[12px] font-medium text-white hover:bg-amber-700"
              >
                <Copy className="h-3.5 w-3.5" />
                Copy SQL
              </button>
            </div>
          </div>
          {showSql && (
            <pre className="mt-3 max-h-56 overflow-auto rounded-lg bg-slate-950 p-3 font-mono text-[11px] text-emerald-300">
              {MIGRATION_SQL}
            </pre>
          )}
        </div>
      )}

      {/* SECTION 0: 1-BOX AI AUTO-RESEARCH MY COMPANY */}
      <form onSubmit={handleAutoResearch} className="surface-card space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-[14px] font-semibold">
            <Sparkles className="h-4 w-4 text-[var(--accent-strong)]" />
            Auto-fill with AI research
          </div>
          {!hasByokKey && !isDemo && (
            <button
              type="button"
              onClick={onOpenVault}
              className="text-[12px] font-medium text-[var(--accent-strong)] hover:underline"
            >
              Add API key first →
            </button>
          )}
        </div>
        <div className="grid grid-cols-1 gap-2.5 md:grid-cols-12">
          <input
            value={researchQuery}
            onChange={(e) => setResearchQuery(e.target.value)}
            disabled={researching}
            placeholder="Enter your company name (e.g. PT Nusantara Digital Telco, Enterprise Cloud Corp)..."
            className="h-10 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] px-3.5 text-[13.5px] md:col-span-6"
          />
          <input
            value={researchWebsite}
            onChange={(e) => setResearchWebsite(e.target.value)}
            disabled={researching}
            placeholder="Company website URL (optional)"
            className="h-10 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] px-3 text-[13px] md:col-span-3"
          />
          <button
            type="submit"
            disabled={researching || isDemo || !hasByokKey}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-[#10B981] px-4 text-[13px] font-medium text-white shadow-xs hover:bg-[#059669] disabled:opacity-50 md:col-span-3"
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

        {/* AI-SUGGESTED STARTER PRODUCTS TO ADD WITH 1 CLICK */}
        {suggestedSkus.length > 0 && (
          <div className="mt-3 rounded-xl border border-[var(--accent)]/40 bg-[var(--accent-soft)]/50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
              <div>
                <div className="text-[13px] font-semibold text-[var(--text-primary)]">
                  AI found {suggestedSkus.length} starter products for {companyName}
                </div>
                <div className="text-[12px] text-[var(--text-muted)]">
                  Select which items to add to your Product Catalog (you can adjust prices anytime).
                </div>
              </div>
              <button
                type="button"
                onClick={handleAddSelectedSuggested}
                disabled={addingSuggested}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#10B981] px-3.5 text-[12.5px] font-medium text-white hover:bg-[#059669]"
              >
                {addingSuggested ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                Add selected to catalog
              </button>
            </div>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
              {suggestedSkus.map((s) => (
                <label
                  key={s.service_id}
                  className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 text-[12.5px]"
                >
                  <input
                    type="checkbox"
                    checked={Boolean(selectedSkuIds[s.service_id])}
                    onChange={(e) =>
                      setSelectedSkuIds((prev) => ({ ...prev, [s.service_id]: e.target.checked }))
                    }
                    className="mt-0.5 accent-[#10B981]"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium">{s.name}</span>
                      <span className="shrink-0 font-mono text-[11px] text-[var(--text-muted)]">{s.treatment}</span>
                    </div>
                    <div className="mt-0.5 text-[11.5px] text-[var(--text-muted)]">
                      OTC {formatMoney(s.otc_idr, "IDR")} · MRC {formatMoney(s.mrc_idr, "IDR")}/{s.uom}
                    </div>
                  </div>
                </label>
              ))}
            </div>
          </div>
        )}
      </form>

      {/* SECTION 1: COMPANY IDENTITY & STRENGTHS */}
      <form onSubmit={handleSaveProfile} className="surface-card space-y-4 p-6">
        <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-3">
          <div className="flex items-center gap-2 text-[14px] font-semibold">
            <Building2 className="h-4 w-4 text-[var(--accent-strong)]" />
            Company profile
          </div>
          <button
            type="submit"
            disabled={savingProfile}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#10B981] px-4 text-[13px] font-medium text-white shadow-xs hover:bg-[#059669]"
          >
            {savingProfile ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            Save to database
          </button>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="mb-1 block text-[12px] font-medium text-[var(--text-secondary)]">Company name</label>
            <input
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="e.g. PT Nusantara Digital Telco / Your Company"
              className="h-9 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] px-3 text-[13px]"
            />
          </div>
          <div>
            <label className="mb-1 block text-[12px] font-medium text-[var(--text-secondary)]">Business unit</label>
            <input
              value={businessUnit}
              onChange={(e) => setBusinessUnit(e.target.value)}
              placeholder="e.g. Enterprise Solutions & ICT"
              className="h-9 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] px-3 text-[13px]"
            />
          </div>
          <div>
            <label className="mb-1 block text-[12px] font-medium text-[var(--text-secondary)]">SLA &amp; certifications</label>
            <input
              value={certifications}
              onChange={(e) => setCertifications(e.target.value)}
              placeholder="e.g. ISO 27001, Tier-III/IV DC, SLA 99.95%"
              className="h-9 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] px-3 text-[13px]"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-[12px] font-medium text-[var(--text-secondary)]">
              Core products &amp; services (one per line)
            </label>
            <textarea
              rows={4}
              value={offeringsText}
              onChange={(e) => setOfferingsText(e.target.value)}
              placeholder={"Managed SD-WAN & Dedicated Fiber\nPrivate LTE / 5G Industri\nSovereign Cloud & Data Center Lokal\nManaged SOC 24x7"}
              className="w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] p-3 text-[13px]"
            />
          </div>
          <div>
            <label className="mb-1 block text-[12px] font-medium text-[var(--text-secondary)]">
              Key strengths &amp; why clients choose you (one per line)
            </label>
            <textarea
              rows={4}
              value={diffText}
              onChange={(e) => setDiffText(e.target.value)}
              placeholder={"Jaringan backbone nasional terluas\nDukungan engineer lokal on-site 24x7\nSatu kontrak SLA & pembayaran Rupiah (OpEx)"}
              className="w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-app)] p-3 text-[13px]"
            />
          </div>
        </div>
      </form>

      {/* SECTION 2: REAL CHUNKED RAG KNOWLEDGE BASE (SYNCED WITH SUPABASE `kb_chunks`) */}
      <section className="surface-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-5 py-3.5">
          <div>
            <h2 className="text-[14px] font-semibold">
              Company Knowledge Base — RAG ({syncData?.kb_count ?? 0} docs)
            </h2>
            <p className="text-[12px] text-[var(--text-muted)]">
              Upload Company Profile PDF, Solution Deck PPTX, Word, or Excel — auto-chunked into Supabase{" "}
              <code className="font-mono">kb_chunks</code> &amp; shared with App #1.
            </p>
          </div>
          <div>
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
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#10B981] px-4 text-[13px] font-medium text-white shadow-xs hover:bg-[#059669]"
            >
              {uploadingDoc ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
              Upload PDF / PPTX / DOCX
            </button>
          </div>
        </div>

        {/* Live KB Retrieval Test Bar */}
        <form
          onSubmit={handleKbSearch}
          className="flex flex-wrap items-center gap-2 border-b border-[var(--border-hairline)] bg-[var(--bg-app)]/70 px-5 py-2.5"
        >
          <div className="relative flex-1 min-w-[200px]">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              value={kbQuery}
              onChange={(e) => setKbQuery(e.target.value)}
              placeholder='Test what AI reads from your docs (e.g. "Private 5G", "SLA", "Data Center")...'
              className="h-8 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] pl-8 pr-3 text-[12.5px]"
            />
          </div>
          <button
            type="submit"
            disabled={kbSearching || !kbQuery.trim()}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[12px] font-medium text-[var(--text-primary)] hover:border-[var(--accent)] disabled:opacity-50"
          >
            {kbSearching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
            Test RAG search
          </button>
        </form>

        {kbSearchedOnce && (
          <div className="border-b border-[var(--border-hairline)] bg-[var(--accent-soft)]/30 px-5 py-3">
            <div className="mb-2 flex items-center justify-between text-[11.5px] font-medium text-[var(--text-secondary)]">
              <span>Retrieved {kbHits.length} relevant chunk(s) for “{kbQuery}”</span>
              <button
                type="button"
                onClick={() => {
                  setKbSearchedOnce(false);
                  setKbHits([]);
                }}
                className="text-[var(--text-muted)] hover:underline"
              >
                Clear
              </button>
            </div>
            {kbHits.length === 0 ? (
              <div className="text-[12px] text-[var(--text-muted)]">No indexed chunks matched yet. Upload a document first.</div>
            ) : (
              <div className="space-y-2">
                {kbHits.slice(0, 4).map((h) => (
                  <div
                    key={h.chunk_id}
                    className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-2.5 text-[12px]"
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[11px] text-[var(--accent-strong)]">
                      <span>
                        {h.filename} · Hal {h.page_number}
                      </span>
                      <span className="text-[var(--text-muted)]">
                        {h.source} · score {h.score}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-3 text-[var(--text-secondary)]">{h.content}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {!syncData || syncData.kb_documents.length === 0 ? (
          <div className="px-5 py-8 text-center text-[13px] text-[var(--text-muted)]">
            No company documents uploaded yet. Upload your company profile or product brochure above.
          </div>
        ) : (
          <div className="divide-y divide-[var(--border-hairline)]">
            {syncData.kb_documents.map((doc) => (
              <div key={doc.doc_id} className="flex items-center justify-between gap-3 px-5 py-3">
                <div className="flex min-w-0 items-start gap-2.5">
                  <FileText className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent-strong)]" />
                  <div className="min-w-0">
                    <div className="truncate font-medium">{doc.filename}</div>
                    <div className="text-[12px] text-[var(--text-muted)]">
                      {doc.page_count} pages · {doc.chunk_count} RAG chunks · {doc.source_type.toUpperCase()}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteCompanyDoc(doc.doc_id, token);
                    onRefresh();
                    notify("info", "Document removed.");
                  }}
                  className="rounded-lg p-1.5 text-[var(--text-muted)] hover:text-[var(--status-danger)]"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* SECTION 3: PRODUCT CATALOG / RATE CARD + UNIVERSAL AI EXTRACTOR (PDF/WORD/EXCEL/PPTX/TEXT) */}
      <section className="surface-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-5 py-3.5">
          <div>
            <h2 className="text-[14px] font-semibold">Product catalog &amp; pricing ({syncData?.rate_card_count ?? 0})</h2>
            <p className="text-[12px] text-[var(--text-muted)]">
              Import from ANY file (PDF quotation, Excel BoQ, Word, PPTX, CSV) or paste price text — AI converts it into structured SKUs.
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
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--accent)] bg-[var(--accent-soft)] px-3 text-[12.5px] font-medium text-[var(--accent-strong)] hover:bg-[#10B981] hover:text-white"
            >
              {extractingCatalog ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              AI Import (PDF / Word / Excel / PPTX)
            </button>
            <button
              type="button"
              onClick={() => setPasteQuoteOpen((v) => !v)}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[12.5px] font-medium text-[var(--text-secondary)] hover:border-[var(--border-strong)]"
            >
              <ClipboardPaste className="h-3.5 w-3.5" />
              Paste Quote
            </button>
            <button
              type="button"
              onClick={() => setSkuOpen((v) => !v)}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#10B981] px-3 text-[12.5px] font-medium text-white hover:bg-[#059669]"
            >
              <Plus className="h-3.5 w-3.5" />
              Manual SKU
            </button>
          </div>
        </div>

        {/* Paste Raw Price Quote / Email / WhatsApp Drawer */}
        {pasteQuoteOpen && (
          <form
            onSubmit={handleExtractCatalogText}
            className="space-y-2.5 border-b border-[var(--border-hairline)] bg-[var(--bg-app)] p-4"
          >
            <textarea
              rows={4}
              value={pasteQuoteText}
              onChange={(e) => setPasteQuoteText(e.target.value)}
              placeholder="Paste any quotation email, WhatsApp pricing message, or BoQ table here... AI will convert every line into clean Product Catalog SKUs."
              className="w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 text-[12.5px]"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPasteQuoteOpen(false)}
                className="h-8 rounded-lg border border-[var(--border-hairline)] px-3 text-[12px] text-[var(--text-secondary)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={extractingCatalog || pasteQuoteText.trim().length < 10}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#10B981] px-4 text-[12.5px] font-medium text-white disabled:opacity-50"
              >
                {extractingCatalog ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                Extract SKUs with AI
              </button>
            </div>
          </form>
        )}

        {/* AI-EXTRACTED SKU REVIEW & INLINE EDIT PREVIEW BEFORE SAVING TO SUPABASE */}
        {extractedPreview && (
          <div className="border-b border-[var(--accent)]/40 bg-[var(--accent-soft)]/35 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-[13px] font-semibold">
                  AI Extracted {extractedPreview.items.length} product(s) from {extractedPreview.source_name}{" "}
                  <span className="font-mono text-[11px] font-normal text-[var(--text-muted)]">
                    ({extractedPreview.model_used})
                  </span>
                </div>
                <div className="text-[12px] text-[var(--text-muted)]">{extractedPreview.summary}</div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setExtractedPreview(null)}
                  className="h-8 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[12px]"
                >
                  Discard
                </button>
                <button
                  type="button"
                  onClick={handleSaveExtractedCatalog}
                  disabled={savingExtracted}
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#10B981] px-3.5 text-[12.5px] font-medium text-white hover:bg-[#059669]"
                >
                  {savingExtracted ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                  Save {extractedPreview.items.filter((i) => i.checked).length} SKUs to Supabase
                </button>
              </div>
            </div>
            <div className="max-h-72 overflow-auto rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
              <table className="w-full text-left text-[12px]">
                <thead>
                  <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-app)] text-[11px] text-[var(--text-muted)]">
                    <th className="p-2"></th>
                    <th className="p-2">Product / Service</th>
                    <th className="p-2">Category</th>
                    <th className="p-2">Billing</th>
                    <th className="p-2 text-right">OTC (IDR)</th>
                    <th className="p-2 text-right">MRC (IDR)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-hairline)]">
                  {extractedPreview.items.map((it, idx) => (
                    <tr key={`${it.service_id}-${idx}`}>
                      <td className="p-2">
                        <input
                          type="checkbox"
                          checked={it.checked}
                          onChange={(e) =>
                            setExtractedPreview((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    items: prev.items.map((x, i) => (i === idx ? { ...x, checked: e.target.checked } : x)),
                                  }
                                : null,
                            )
                          }
                          className="accent-[#10B981]"
                        />
                      </td>
                      <td className="p-2">
                        <input
                          value={it.name}
                          onChange={(e) =>
                            setExtractedPreview((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    items: prev.items.map((x, i) => (i === idx ? { ...x, name: e.target.value } : x)),
                                  }
                                : null,
                            )
                          }
                          className="w-full rounded border border-[var(--border-hairline)] bg-[var(--bg-app)] px-2 py-1 text-[12px]"
                        />
                        {it.notes && <div className="mt-0.5 text-[10.5px] text-[var(--text-muted)]">{it.notes}</div>}
                      </td>
                      <td className="p-2">
                        <select
                          value={it.treatment}
                          onChange={(e) =>
                            setExtractedPreview((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    items: prev.items.map((x, i) => (i === idx ? { ...x, treatment: e.target.value } : x)),
                                  }
                                : null,
                            )
                          }
                          className="rounded border border-[var(--border-hairline)] bg-[var(--bg-app)] px-1.5 py-1 text-[11.5px]"
                        >
                          <option value="Connectivity">Connectivity</option>
                          <option value="Cloud & DC">Cloud &amp; DC</option>
                          <option value="ICT Service">ICT Service</option>
                          <option value="License Software">License Software</option>
                          <option value="Hardware / CPE">Hardware / CPE</option>
                        </select>
                      </td>
                      <td className="p-2 font-mono text-[11px]">{it.billing_model}</td>
                      <td className="p-2 text-right">
                        <input
                          type="number"
                          value={it.otc_idr}
                          onChange={(e) =>
                            setExtractedPreview((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    items: prev.items.map((x, i) =>
                                      i === idx ? { ...x, otc_idr: Math.max(0, Number(e.target.value) || 0) } : x,
                                    ),
                                  }
                                : null,
                            )
                          }
                          className="w-28 rounded border border-[var(--border-hairline)] bg-[var(--bg-app)] px-2 py-1 text-right font-mono text-[11.5px]"
                        />
                      </td>
                      <td className="p-2 text-right">
                        <input
                          type="number"
                          value={it.mrc_idr}
                          onChange={(e) =>
                            setExtractedPreview((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    items: prev.items.map((x, i) =>
                                      i === idx ? { ...x, mrc_idr: Math.max(0, Number(e.target.value) || 0) } : x,
                                    ),
                                  }
                                : null,
                            )
                          }
                          className="w-28 rounded border border-[var(--border-hairline)] bg-[var(--bg-app)] px-2 py-1 text-right font-mono text-[11.5px]"
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {skuOpen && (
          <form
            onSubmit={handleAddSku}
            className="grid grid-cols-1 gap-3 border-b border-[var(--border-hairline)] bg-[var(--bg-app)] p-4 md:grid-cols-12"
          >
            <input
              required
              value={skuName}
              onChange={(e) => setSkuName(e.target.value)}
              placeholder="Product / service name"
              className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[13px] md:col-span-4"
            />
            <select
              value={skuTreatment}
              onChange={(e) => setSkuTreatment(e.target.value)}
              className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 text-[12.5px] md:col-span-2"
            >
              <option value="Connectivity">Connectivity</option>
              <option value="Cloud & DC">Cloud &amp; DC</option>
              <option value="ICT Service">ICT Service</option>
              <option value="License Software">License Software</option>
              <option value="Hardware / CPE">Hardware / CPE</option>
            </select>
            <select
              value={skuBilling}
              onChange={(e) => setSkuBilling(e.target.value)}
              className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 text-[12.5px] md:col-span-2"
            >
              <option value="OTC+MRC">OTC+MRC</option>
              <option value="MRC">MRC (OpEx)</option>
              <option value="ARC">ARC (Annual)</option>
              <option value="One-Time">One-Time</option>
            </select>
            <input
              type="number"
              min={0}
              value={skuOtc}
              onChange={(e) => setSkuOtc(e.target.value)}
              placeholder="OTC (IDR)"
              className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-[12.5px] md:col-span-2"
            />
            <input
              type="number"
              min={0}
              value={skuMrc}
              onChange={(e) => setSkuMrc(e.target.value)}
              placeholder="MRC / bln (IDR)"
              className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-[12.5px] md:col-span-2"
            />
            <div className="flex items-center justify-between gap-2 md:col-span-12">
              <input
                value={skuUom}
                onChange={(e) => setSkuUom(e.target.value)}
                placeholder="Unit (e.g. Site / Bulan, Klaster / Bulan)"
                className="h-8 w-64 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[12.5px]"
              />
              <button
                type="submit"
                disabled={savingSku}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#10B981] px-4 text-[12.5px] font-medium text-white"
              >
                {savingSku && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Save SKU
              </button>
            </div>
          </form>
        )}

        {!syncData || syncData.rate_card.length === 0 ? (
          <div className="px-5 py-8 text-center text-[13px] text-[var(--text-muted)]">
            No products yet. Use &ldquo;Research &amp; fill&rdquo; above, add manually, or import an Excel/CSV pricelist.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead>
                <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-app)]/70 text-[12px] text-[var(--text-muted)]">
                  <th className="py-3 pl-5 pr-4 font-medium">Service</th>
                  <th className="px-4 py-3 font-medium">Category</th>
                  <th className="px-4 py-3 font-medium">Billing</th>
                  <th className="px-4 py-3 text-right font-medium">OTC</th>
                  <th className="px-4 py-3 text-right font-medium">MRC / ARC</th>
                  <th className="py-3 pl-3 pr-5 text-right font-medium"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {syncData.rate_card.map((sku) => (
                  <tr key={sku.service_id}>
                    <td className="py-3 pl-5 pr-4">
                      <div className="font-medium">{sku.name}</div>
                      <div className="font-mono text-[11px] text-[var(--text-muted)]">
                        {sku.service_id} · {sku.uom}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-[var(--text-secondary)]">{sku.treatment}</td>
                    <td className="px-4 py-3 font-mono text-[12px]">{sku.billing_model}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{formatMoney(sku.otc_idr, "IDR")}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{formatMoney(sku.mrc_idr, "IDR")}</td>
                    <td className="py-3 pl-3 pr-5 text-right">
                      <button
                        type="button"
                        onClick={async () => {
                          await api.deleteCompanyCatalogItem(sku.service_id, token);
                          onRefresh();
                          notify("info", "Product removed.");
                        }}
                        className="rounded-lg p-1.5 text-[var(--text-muted)] hover:text-[var(--status-danger)]"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* SECTION 4: CUMULATIVE AI LEARNING MEMORY */}
      <section className="surface-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-5 py-3.5">
          <div>
            <h2 className="text-[14px] font-semibold">
              AI learning memory ({syncData?.memories_count ?? 0})
            </h2>
            <p className="text-[12px] text-[var(--text-muted)]">
              Every Deal Sizer correction, field note, uploaded file, and approval teaches AccountPilot for future runs.
            </p>
          </div>
          <span className="font-mono text-[11px] text-[var(--text-muted)]">
            {syncData?.memory_sync_status === "supabase_live" ? "Supabase RLS active" : "Local cache"}
          </span>
        </div>

        {!syncData?.memories || syncData.memories.length === 0 ? (
          <div className="px-5 py-7 text-center text-[13px] text-[var(--text-muted)]">
            No learned memories yet. As you edit Deal Sizer values, add field notes, or approve plans, AI learns automatically.
          </div>
        ) : (
          <div className="divide-y divide-[var(--border-hairline)]">
            {syncData.memories.map((m) => (
              <div key={m.memory_id} className="flex items-start justify-between gap-3 px-5 py-3 text-[12.5px]">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[10.5px] uppercase text-[var(--text-secondary)]">
                      {m.memory_type.replace("_", " ")}
                    </span>
                    {m.company_name && <span className="font-medium">{m.company_name}</span>}
                  </div>
                  <p className="mt-1 text-[var(--text-secondary)]">{m.summary}</p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteMemory(m.memory_id, token);
                    onRefresh();
                    notify("info", "Memory entry removed.");
                  }}
                  className="shrink-0 rounded-lg p-1.5 text-[var(--text-muted)] hover:text-[var(--status-danger)]"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
