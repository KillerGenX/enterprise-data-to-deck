"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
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
  Search,
  Zap,
  Image as ImageIcon,
  Mail,
  Presentation,
  AlertCircle,
  Check,
  Building2,
  FileUp,
  Layers,
  RefreshCw,
  CheckCircle2,
  BookOpen,
  ArrowUpRight,
} from "lucide-react";
import {
  AnimatedNumber,
  ConfirmButton,
  SegmentedControl,
  SlideOverDrawer,
  StyledSelect,
} from "@/components/ui/MotionPrimitives";
import { api } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import type {
  CurrencyCode,
  DeckPortfolioMetrics,
  DeckProjectRecord,
  DeckRecipe,
  DensityMode,
  ExecutionMode,
  HandoffSourceItem,
  OutputLanguage,
  StoryStrategy,
  ThemeId,
} from "@/lib/types";

interface DecksHubViewProps {
  decks: DeckProjectRecord[];
  metrics: DeckPortfolioMetrics | null;
  loading: boolean;
  isLiveReady: boolean;
  liveModelLabel: string;
  token?: string | null;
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
    brand_color?: string;
    execution_mode: ExecutionMode;
    auto_skip_discussion: boolean;
    defer_briefing: boolean;
    files: File[];
    story_strategy?: string;
    customer_name?: string;
    recipe_id?: string;
  }) => Promise<void>;
  onSelectDeck: (deckId: string) => void;
  onDeleteDeck: (deckId: string) => Promise<void>;
}

const MAX_FILES = 8;
const MAX_TOTAL_BYTES = 30 * 1024 * 1024; // 30 MB
const ACCEPTED_EXT =
  ".xlsx,.xlsm,.csv,.tsv,.json,.pdf,.docx,.pptx,.eml,.txt,.md,.png,.jpg,.jpeg,.webp";

const STRATEGY_PRESETS: Array<{ id: StoryStrategy; label: string; hint: string }> = [
  { id: "customer_pitch", label: "Customer Pitch", hint: "Value proposition, ROI & next steps" },
  { id: "board_review", label: "Board Review", hint: "Performance, risks & decisions" },
  { id: "qbr_success", label: "QBR", hint: "KPI trends, adoption & roadmap" },
  { id: "technical_proposal", label: "Tech Proposal", hint: "Architecture, SLA & rollout" },
  { id: "auto", label: "Auto", hint: "Let AI choose optimal flow" },
];

const STRATEGY_LABELS: Record<string, string> = {
  customer_pitch: "Customer Pitch",
  board_review: "Board Review",
  qbr_success: "QBR",
  technical_proposal: "Tech Proposal",
  auto: "Auto",
};

const THEME_SWATCHES: Array<{
  id: ThemeId;
  label: string;
  primary: string;
  canvas: string;
  accent: string;
}> = [
  { id: "navy-emerald", label: "Navy Emerald", primary: "#0B192C", canvas: "#FFFFFF", accent: "#059669" },
  { id: "clean-slate", label: "Clean Slate", primary: "#18181B", canvas: "#FAFAFA", accent: "#475569" },
  { id: "editorial-ivory", label: "Editorial Ivory", primary: "#1C1917", canvas: "#FAF8F5", accent: "#0F766E" },
  { id: "corporate-dark", label: "Corporate Dark", primary: "#0F172A", canvas: "#1E293B", accent: "#38BDF8" },
  { id: "obsidian-gold", label: "Obsidian Gold", primary: "#111110", canvas: "#181816", accent: "#C8A252" },
  { id: "midnight-cobalt", label: "Midnight Cobalt", primary: "#0B1220", canvas: "#F8FAFC", accent: "#2563EB" },
  { id: "forest-editorial", label: "Forest Editorial", primary: "#10241D", canvas: "#F6F8F6", accent: "#2D6A4F" },
  { id: "terracotta-warm", label: "Terracotta Warm", primary: "#231917", canvas: "#FBF7F4", accent: "#C2593F" },
  { id: "nordic-mono", label: "Nordic Mono", primary: "#18181B", canvas: "#FFFFFF", accent: "#71717A" },
  { id: "custom", label: "Custom Brand", primary: "#18181B", canvas: "#FFFFFF", accent: "#059669" },
];

const THEME_MAP = new Map(THEME_SWATCHES.map((s) => [s.id, s]));

const FALLBACK_RECIPES: DeckRecipe[] = [
  {
    recipe_id: "b2b-executive-pitch",
    name: "Enterprise Solution Pitch",
    category: "Customer Pitch",
    description: "Value narrative, current-state gaps, quantified TCO, proof points, and 90-day pilot plan.",
    story_strategy: "customer_pitch",
    recommended_theme: "navy-emerald",
    slide_count: 10,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "commercial-pricing-tiers",
    name: "Commercial Proposal & Tiers",
    category: "Customer Pitch",
    description: "Side-by-side commercial tier comparison, ROI payback math, SLA commitments, and sign-off.",
    story_strategy: "customer_pitch",
    recommended_theme: "obsidian-gold",
    slide_count: 8,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "customer-case-study",
    name: "Customer Transformation Story",
    category: "Customer Pitch",
    description: "Hero client challenge, deployed architecture, before/after KPI proof, and executive quote.",
    story_strategy: "customer_pitch",
    recommended_theme: "terracotta-warm",
    slide_count: 8,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "bod-quarterly-review",
    name: "Board of Directors Review",
    category: "Executive & Board",
    description: "Quarterly revenue bridge, margin variance, strategic risk matrix, and required approvals.",
    story_strategy: "board_review",
    recommended_theme: "editorial-ivory",
    slide_count: 12,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "qbr-account-success",
    name: "Executive QBR & Renewal",
    category: "Executive & Board",
    description: "Adoption trends, delivered SLA scorecards, business impact achieved, and expansion roadmap.",
    story_strategy: "qbr_success",
    recommended_theme: "forest-editorial",
    slide_count: 10,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "strategic-annual-plan",
    name: "Annual Strategy Brief",
    category: "Executive & Board",
    description: "Market outlook, 2x2 prioritization matrix, investment allocation, and milestone ownership.",
    story_strategy: "board_review",
    recommended_theme: "clean-slate",
    slide_count: 10,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "cfo-investment-memo",
    name: "CFO Business Case Memo",
    category: "Executive & Board",
    description: "CapEx vs OpEx sensitivity, payback horizon, cash-flow waterfall, and governance risks.",
    story_strategy: "board_review",
    recommended_theme: "nordic-mono",
    slide_count: 8,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "cloud-ai-architecture",
    name: "Data & AI Architecture",
    category: "Technical",
    description: "Target system diagram, security & PII guardrails, integration flow, and migration waves.",
    story_strategy: "technical_proposal",
    recommended_theme: "midnight-cobalt",
    slide_count: 12,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "technical-rfp-response",
    name: "Technical RFP Response",
    category: "Technical",
    description: "Compliance checklist, solution topology, SLA matrix, delivery governance, and team bios.",
    story_strategy: "technical_proposal",
    recommended_theme: "corporate-dark",
    slide_count: 12,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
  {
    recipe_id: "security-readiness-brief",
    name: "Security & Governance Brief",
    category: "Technical",
    description: "Zero-trust controls, data residency posture, audit evidence, and incident response SLAs.",
    story_strategy: "technical_proposal",
    recommended_theme: "navy-emerald",
    slide_count: 8,
    is_builtin: true,
    clarification_questions: [],
    slots: [],
  },
];

const QUICK_EXAMPLES: Array<{
  label: string;
  strategy: StoryStrategy;
  audience: string;
  prompt: string;
}> = [
  {
    label: "Q4 Board Review",
    strategy: "board_review",
    audience: "Board of Directors (BoD) & CFO",
    prompt:
      "Prepare a Q4 Board Review for the Directors and CFO. Highlight revenue momentum, unit margins by segment, and 3 key decisions required.",
  },
  {
    label: "B2B Customer Pitch",
    strategy: "customer_pitch",
    audience: "Enterprise Client Executive Committee",
    prompt:
      "Build an executive solution pitch for a client CIO and CFO. Focus on cost optimization, 36-month OpEx TCO comparison, and a 90-day PoC roadmap.",
  },
  {
    label: "Data & AI Blueprint",
    strategy: "technical_proposal",
    audience: "CIO / CTO & Enterprise Architecture",
    prompt:
      "Create a data & AI modernization blueprint for the CTO. Cover target architecture, PII governance, migration phases, and ROI forecast.",
  },
];

type RecipeFilter = "all" | "customer_pitch" | "executive_board" | "technical" | "custom";
type LibraryFilter = "all" | "DISCUSSING" | "OUTLINED" | "READY";
type HandoffFilter = "all" | "rfp_architect" | "account_pilot";

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} B`;
}

function formatRelativeDate(iso?: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSec < 60) return "Just now";
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  if (diffSec < 604800) return `${Math.floor(diffSec / 86400)}d ago`;
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function fileIcon(name: string) {
  if (/\.(xlsx|xlsm|csv|tsv|json)$/i.test(name)) {
    return <FileSpreadsheet className="h-3.5 w-3.5 text-[var(--accent-strong)] shrink-0" />;
  }
  if (/\.(png|jpg|jpeg|webp)$/i.test(name)) {
    return <ImageIcon className="h-3.5 w-3.5 text-[var(--text-secondary)] shrink-0" />;
  }
  if (/\.eml$/i.test(name)) {
    return <Mail className="h-3.5 w-3.5 text-[var(--text-secondary)] shrink-0" />;
  }
  if (/\.pptx$/i.test(name)) {
    return <Presentation className="h-3.5 w-3.5 text-[var(--text-secondary)] shrink-0" />;
  }
  return <FileText className="h-3.5 w-3.5 text-[var(--text-secondary)] shrink-0" />;
}

function stageBadge(status: string): { label: string; tone: "ok" | "info" | "neutral" } {
  if (status === "READY") return { label: "Ready", tone: "ok" };
  if (status === "OUTLINED") return { label: "Outlined", tone: "info" };
  return { label: "Discussing", tone: "neutral" };
}

function matchRecipeFilter(recipe: DeckRecipe, filter: RecipeFilter): boolean {
  if (filter === "all") return true;
  const cat = (recipe.category || "").toLowerCase();
  const strat = (recipe.story_strategy || "").toLowerCase();
  if (filter === "custom") {
    return !recipe.is_builtin || cat.includes("custom") || cat.includes("clone");
  }
  if (filter === "technical") {
    return (
      cat.includes("tech") ||
      cat.includes("arch") ||
      cat.includes("data") ||
      cat.includes("security") ||
      strat === "technical_proposal"
    );
  }
  if (filter === "executive_board") {
    return (
      cat.includes("exec") ||
      cat.includes("board") ||
      cat.includes("qbr") ||
      cat.includes("review") ||
      cat.includes("strategy") ||
      strat === "board_review" ||
      strat === "qbr_success"
    );
  }
  // customer_pitch
  return (
    cat.includes("customer") ||
    cat.includes("pitch") ||
    cat.includes("sales") ||
    cat.includes("commercial") ||
    cat.includes("case") ||
    strat === "customer_pitch"
  );
}

function safeThemeId(raw?: string): ThemeId {
  if (raw && THEME_MAP.has(raw as ThemeId)) return raw as ThemeId;
  return "navy-emerald";
}

function safeStoryStrategy(raw?: string): StoryStrategy {
  if (
    raw === "auto" ||
    raw === "customer_pitch" ||
    raw === "board_review" ||
    raw === "qbr_success" ||
    raw === "technical_proposal"
  ) {
    return raw;
  }
  return "customer_pitch";
}

export default function DecksHubView({
  decks,
  metrics,
  loading,
  isLiveReady,
  liveModelLabel,
  token: tokenProp,
  onIntake,
  onSelectDeck,
  onDeleteDeck,
}: DecksHubViewProps) {
  const [sessionToken, setSessionToken] = useState<string | null>(null);

  useEffect(() => {
    if (tokenProp !== undefined) return;
    let active = true;
    const supabase = getSupabaseClient();
    if (!supabase) return;
    supabase.auth
      .getSession()
      .then(({ data }) => {
        if (active) setSessionToken(data.session?.access_token ?? null);
      })
      .catch(() => {
        // Silent fallback for demo sandbox
      });
    return () => {
      active = false;
    };
  }, [tokenProp]);

  const effectiveToken = tokenProp !== undefined ? tokenProp : sessionToken;

  // Inline feedback banner (for clone / delete recipe / handoff errors)
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; message: string } | null>(
    null,
  );
  const showFeedback = useCallback((type: "success" | "error", message: string) => {
    setFeedback({ type, message });
  }, []);

  useEffect(() => {
    if (!feedback) return;
    const t = window.setTimeout(() => setFeedback(null), 5000);
    return () => window.clearTimeout(t);
  }, [feedback]);

  // Intake form state
  const [storyStrategy, setStoryStrategy] = useState<StoryStrategy>("customer_pitch");
  const [customerName, setCustomerName] = useState("");
  const [title, setTitle] = useState("");
  const [prompt, setPrompt] = useState("");
  const [url, setUrl] = useState("");
  const [showUrlInput, setShowUrlInput] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [fileWarning, setFileWarning] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);

  const [themeId, setThemeId] = useState<ThemeId>("navy-emerald");
  const [brandColor, setBrandColor] = useState("#059669");

  const [showOptions, setShowOptions] = useState(false);
  const [audience, setAudience] = useState("Board of Directors (BoD) & CFO");
  const [slideCount, setSlideCount] = useState(8);
  const [language, setLanguage] = useState<OutputLanguage>("id");
  const [currency, setCurrency] = useState<CurrencyCode>("IDR");
  const [density, setDensity] = useState<DensityMode>("balanced");

  const [submittingMode, setSubmittingMode] = useState<"discuss" | "fast" | null>(null);

  // Recipe gallery state
  const [recipes, setRecipes] = useState<DeckRecipe[]>(FALLBACK_RECIPES);
  const [recipesLoadedFromApi, setRecipesLoadedFromApi] = useState(false);
  const [loadingRecipes, setLoadingRecipes] = useState(false);
  const [recipeFilter, setRecipeFilter] = useState<RecipeFilter>("all");
  const [selectedRecipeId, setSelectedRecipeId] = useState<string | null>(null);
  const [cloningPptx, setCloningPptx] = useState(false);

  // Cross-app handoff drawer state
  const [handoffOpen, setHandoffOpen] = useState(false);
  const [handoffLoading, setHandoffLoading] = useState(false);
  const [handoffError, setHandoffError] = useState<string | null>(null);
  const [handoffSources, setHandoffSources] = useState<HandoffSourceItem[]>([]);
  const [handoffFilter, setHandoffFilter] = useState<HandoffFilter>("all");
  const [importingRecordKey, setImportingRecordKey] = useState<string | null>(null);

  // Portfolio library search & filter
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<LibraryFilter>("all");

  const fileInputRef = useRef<HTMLInputElement>(null);
  const cloneInputRef = useRef<HTMLInputElement>(null);
  const intakeSectionRef = useRef<HTMLElement>(null);

  const selectedRecipe = useMemo(
    () => recipes.find((r) => r.recipe_id === selectedRecipeId) || null,
    [recipes, selectedRecipeId],
  );

  const loadRecipes = useCallback(async () => {
    setLoadingRecipes(true);
    try {
      const res = await api.listRecipes(effectiveToken);
      if (Array.isArray(res.recipes) && res.recipes.length > 0) {
        setRecipes(res.recipes);
        setRecipesLoadedFromApi(true);
      }
    } catch {
      // Silent graceful fallback if backend v3 recipe endpoint is offline
    } finally {
      setLoadingRecipes(false);
    }
  }, [effectiveToken]);

  useEffect(() => {
    void loadRecipes();
  }, [loadRecipes]);

  const loadHandoffSources = useCallback(async () => {
    setHandoffLoading(true);
    setHandoffError(null);
    try {
      const res = await api.listHandoffSources(effectiveToken);
      setHandoffSources(Array.isArray(res.sources) ? res.sources : []);
    } catch (e) {
      setHandoffSources([]);
      setHandoffError(
        e instanceof Error
          ? e.message
          : "Could not load records from RFP Architect and AccountPilot.",
      );
    } finally {
      setHandoffLoading(false);
    }
  }, [effectiveToken]);

  const openHandoffDrawer = useCallback(() => {
    setHandoffOpen(true);
    void loadHandoffSources();
  }, [loadHandoffSources]);

  // Listen for custom DOM events dispatched by CommandPalette
  useEffect(() => {
    const onTriggerClone = () => {
      cloneInputRef.current?.click();
    };
    const onTriggerHandoff = () => {
      openHandoffDrawer();
    };
    window.addEventListener("trigger-clone-pptx", onTriggerClone);
    window.addEventListener("trigger-suite-handoff", onTriggerHandoff);
    return () => {
      window.removeEventListener("trigger-clone-pptx", onTriggerClone);
      window.removeEventListener("trigger-suite-handoff", onTriggerHandoff);
    };
  }, [openHandoffDrawer]);

  const applyRecipe = useCallback((recipe: DeckRecipe) => {
    setSelectedRecipeId((prev) => {
      if (prev === recipe.recipe_id) return null;
      if (Number.isFinite(recipe.slide_count) && recipe.slide_count >= 4) {
        setSlideCount(Math.min(30, Math.round(recipe.slide_count)));
      }
      setThemeId(safeThemeId(recipe.recommended_theme));
      setStoryStrategy(safeStoryStrategy(recipe.story_strategy));
      return recipe.recipe_id;
    });
  }, []);

  const handleClonePptx = async (file: File | undefined) => {
    if (!file) return;
    if (!/\.pptx$/i.test(file.name)) {
      showFeedback("error", "Please select a valid PowerPoint (.pptx) file to clone.");
      return;
    }
    setCloningPptx(true);
    try {
      const res = await api.cloneRecipeFromPptx(file, "", effectiveToken);
      const cloned = res.recipe;
      await loadRecipes();
      if (cloned?.recipe_id) {
        setSelectedRecipeId(cloned.recipe_id);
        setRecipeFilter("custom");
        if (Number.isFinite(cloned.slide_count) && cloned.slide_count >= 4) {
          setSlideCount(Math.min(30, Math.round(cloned.slide_count)));
        }
        setThemeId(safeThemeId(cloned.recommended_theme));
        setStoryStrategy(safeStoryStrategy(cloned.story_strategy));
        showFeedback(
          "success",
          `Cloned "${cloned.name}" (${cloned.slide_count} slides) and synced into your deck brief.`,
        );
      } else {
        showFeedback("success", `Cloned blueprint from "${file.name}".`);
      }
    } catch (e) {
      showFeedback("error", e instanceof Error ? e.message : "Failed to clone .pptx blueprint.");
    } finally {
      setCloningPptx(false);
    }
  };

  const handleDeleteRecipe = async (recipe: DeckRecipe) => {
    try {
      await api.deleteRecipe(recipe.recipe_id, effectiveToken);
      setRecipes((prev) => prev.filter((r) => r.recipe_id !== recipe.recipe_id));
      if (selectedRecipeId === recipe.recipe_id) setSelectedRecipeId(null);
      showFeedback("success", `Removed blueprint "${recipe.name}".`);
    } catch (e) {
      showFeedback("error", e instanceof Error ? e.message : "Failed to delete blueprint.");
    }
  };

  const handleImportHandoff = async (item: HandoffSourceItem) => {
    const key = `${item.source_app}:${item.record_id}`;
    setImportingRecordKey(key);
    setHandoffError(null);
    try {
      const created = await api.importHandoffDeck(
        {
          source_app: item.source_app,
          record_id: item.record_id,
          recipe_id: selectedRecipeId || undefined,
          theme_id: themeId,
          execution_mode: isLiveReady ? "live_byok" : "free_python",
        },
        effectiveToken,
      );
      setHandoffOpen(false);
      onSelectDeck(created.deck_id);
    } catch (e) {
      setHandoffError(
        e instanceof Error ? e.message : "Failed to turn suite record into a customer deck.",
      );
    } finally {
      setImportingRecordKey(null);
    }
  };

  const totalBytes = useMemo(() => files.reduce((sum, f) => sum + f.size, 0), [files]);

  const addPickedFiles = (list: FileList | null) => {
    if (!list) return;
    setFileWarning(null);
    const incoming = Array.from(list);
    setFiles((prev) => {
      const seen = new Set(prev.map((f) => `${f.name}-${f.size}`));
      const unique = incoming.filter((f) => !seen.has(`${f.name}-${f.size}`));
      const merged: File[] = [...prev];
      let runningBytes = prev.reduce((acc, f) => acc + f.size, 0);
      let skippedCount = false;
      let skippedSize = false;

      for (const f of unique) {
        if (merged.length >= MAX_FILES) {
          skippedCount = true;
          continue;
        }
        if (runningBytes + f.size > MAX_TOTAL_BYTES) {
          skippedSize = true;
          continue;
        }
        merged.push(f);
        runningBytes += f.size;
      }

      if (skippedCount && skippedSize) {
        setFileWarning(`Limit reached: max ${MAX_FILES} files and 30 MB total per deck.`);
      } else if (skippedCount) {
        setFileWarning(`Only the first ${MAX_FILES} files were kept (8-file limit per intake).`);
      } else if (skippedSize) {
        setFileWarning("Some files were skipped because total size exceeds the 30 MB guardrail.");
      }
      return merged;
    });
  };

  const canContinue =
    Boolean(prompt.trim() || url.trim() || files.length > 0) && submittingMode === null;

  const handleSubmit = async (fastTrack: boolean) => {
    if (!canContinue) return;
    setSubmittingMode(fastTrack ? "fast" : "discuss");
    try {
      await onIntake({
        title: title.trim() || undefined,
        prompt: prompt.trim() || undefined,
        url: url.trim() || undefined,
        audience,
        slide_count: slideCount,
        output_language: language,
        currency,
        density,
        theme_id: themeId,
        brand_color: themeId === "custom" ? brandColor : undefined,
        execution_mode: isLiveReady ? "live_byok" : "free_python",
        auto_skip_discussion: fastTrack,
        defer_briefing: !fastTrack,
        files,
        story_strategy: storyStrategy,
        customer_name: customerName.trim() || undefined,
        recipe_id: selectedRecipeId || undefined,
      });
      setPrompt("");
      setTitle("");
      setCustomerName("");
      setUrl("");
      setShowUrlInput(false);
      setFiles([]);
      setFileWarning(null);
      setSelectedRecipeId(null);
    } finally {
      setSubmittingMode(null);
    }
  };

  const recipeCounts = useMemo(() => {
    const counts = { all: recipes.length, customer_pitch: 0, executive_board: 0, technical: 0, custom: 0 };
    for (const r of recipes) {
      if (matchRecipeFilter(r, "customer_pitch")) counts.customer_pitch++;
      if (matchRecipeFilter(r, "executive_board")) counts.executive_board++;
      if (matchRecipeFilter(r, "technical")) counts.technical++;
      if (matchRecipeFilter(r, "custom")) counts.custom++;
    }
    return counts;
  }, [recipes]);

  const filteredRecipes = useMemo(
    () => recipes.filter((r) => matchRecipeFilter(r, recipeFilter)),
    [recipes, recipeFilter],
  );

  const filteredHandoff = useMemo(() => {
    if (handoffFilter === "all") return handoffSources;
    return handoffSources.filter((s) => s.source_app === handoffFilter);
  }, [handoffSources, handoffFilter]);

  const handoffCounts = useMemo(() => {
    let rfp = 0;
    let ap = 0;
    for (const s of handoffSources) {
      if (s.source_app === "rfp_architect") rfp++;
      else if (s.source_app === "account_pilot") ap++;
    }
    return { all: handoffSources.length, rfp, ap };
  }, [handoffSources]);

  const slideCountOptions = useMemo(() => {
    const base = new Set([6, 8, 10, 12, 14, 16]);
    if (Number.isFinite(slideCount) && slideCount >= 4) base.add(slideCount);
    return Array.from(base)
      .sort((a, b) => a - b)
      .map((n) => ({ value: String(n), label: `${n} slides` }));
  }, [slideCount]);

  const statusCounts = useMemo(() => {
    let discussing = 0;
    let outlined = 0;
    let ready = 0;
    for (const d of decks) {
      if (d.status === "READY") ready++;
      else if (d.status === "OUTLINED") outlined++;
      else discussing++;
    }
    return { all: decks.length, discussing, outlined, ready };
  }, [decks]);

  const filteredDecks = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return decks.filter((d) => {
      if (statusFilter === "READY" && d.status !== "READY") return false;
      if (statusFilter === "OUTLINED" && d.status !== "OUTLINED") return false;
      if (statusFilter === "DISCUSSING" && (d.status === "READY" || d.status === "OUTLINED")) {
        return false;
      }
      if (!q) return true;
      const hay = [
        d.title,
        d.brief.customer_name || "",
        d.brief.audience || "",
        d.brief.story_strategy || "",
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [decks, searchQuery, statusFilter]);

  const computedMetrics: DeckPortfolioMetrics = metrics || {
    total_decks: decks.length,
    ready_decks: statusCounts.ready,
    total_slides_generated: decks.reduce((s, d) => s + d.slides.length, 0),
    total_datasets_indexed: decks.reduce((s, d) => s + d.tables.length, 0),
    avg_quality_score: (() => {
      const scored = decks.map((d) => d.quality_score).filter((n): n is number => n !== null);
      if (scored.length === 0) return null;
      return Math.round(scored.reduce((a, b) => a + b, 0) / scored.length);
    })(),
  };

  return (
    <div className="max-w-5xl mx-auto py-3 space-y-7">
      {/* Hidden input for Clone My .pptx Blueprint */}
      <input
        ref={cloneInputRef}
        type="file"
        accept=".pptx"
        className="hidden"
        onChange={(e) => {
          const picked = e.target.files?.[0];
          void handleClonePptx(picked);
          e.target.value = "";
        }}
      />

      {/* Header Title Block */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-[24px] font-semibold tracking-tight text-[var(--text-primary)] leading-tight">
            Executive Deck Studio
          </h1>
          <p className="text-[13.5px] text-[var(--text-secondary)]">
            Turn spreadsheets, PDFs, images, emails, or suite deals into customer-ready consulting decks.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={openHandoffDrawer}
            className="btn-secondary inline-flex items-center gap-1.5 rounded-[10px] px-3.5 py-2 text-[12px] font-medium"
          >
            <Layers className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
            Import from Suite
          </button>

          <button
            type="button"
            disabled={cloningPptx}
            onClick={() => cloneInputRef.current?.click()}
            className="btn-secondary inline-flex items-center gap-1.5 rounded-[10px] px-3.5 py-2 text-[12px] font-medium"
          >
            {cloningPptx ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Cloning...
              </>
            ) : (
              <>
                <FileUp className="h-3.5 w-3.5 text-[var(--accent)]" />
                Clone My .pptx
              </>
            )}
          </button>

          <div className="hidden lg:inline-flex items-center gap-2 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1.5 text-[11.5px] text-[var(--text-secondary)]">
            <span
              className="h-1.5 w-1.5 rounded-full shrink-0"
              style={{ backgroundColor: isLiveReady ? "var(--accent)" : "var(--text-muted)" }}
            />
            <span className="truncate max-w-[180px]">
              {isLiveReady ? liveModelLabel : "Demo Sandbox"}
            </span>
          </div>
        </div>
      </div>

      {/* Inline Status Feedback Banner */}
      {feedback && (
        <div
          className="flex items-center justify-between gap-3 rounded-xl px-4 py-2.5 text-[12.5px] font-medium border"
          style={{
            backgroundColor:
              feedback.type === "success" ? "var(--status-ok-bg)" : "var(--status-danger-bg)",
            borderColor:
              feedback.type === "success" ? "var(--accent-border)" : "rgba(225, 29, 72, 0.25)",
            color: feedback.type === "success" ? "var(--status-ok)" : "var(--status-danger)",
          }}
        >
          <span className="inline-flex items-center gap-2 min-w-0">
            {feedback.type === "success" ? (
              <CheckCircle2 className="h-4 w-4 shrink-0" />
            ) : (
              <AlertCircle className="h-4 w-4 shrink-0" />
            )}
            <span className="truncate">{feedback.message}</span>
          </span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="opacity-70 hover:opacity-100 cursor-pointer shrink-0"
            aria-label="Dismiss notification"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Warm Boutique Command Center Intake Card */}
      <section
        ref={intakeSectionRef}
        className="surface-card overflow-hidden transition-colors"
        style={{
          borderColor: dragOver ? "var(--accent)" : undefined,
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
        {/* Top Strategy Pill Strip */}
        <div className="px-5 py-3.5 border-b border-[var(--border-hairline)] flex flex-wrap items-center justify-between gap-3 bg-[var(--bg-app)]/50">
          <div className="flex flex-wrap items-center gap-1.5">
            {STRATEGY_PRESETS.map((preset) => {
              const active = storyStrategy === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => setStoryStrategy(preset.id)}
                  title={preset.hint}
                  className={`rounded-full px-3 py-1 text-[12px] font-medium transition-colors cursor-pointer ${
                    active
                      ? "bg-[var(--cta-bg)] text-[var(--cta-fg)]"
                      : "bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {preset.label}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2">
            {selectedRecipe ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-soft)] border border-[var(--accent-border)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--accent-strong)]">
                <BookOpen className="h-3 w-3 shrink-0" />
                <span className="max-w-[190px] truncate">{selectedRecipe.name}</span>
                <button
                  type="button"
                  onClick={() => setSelectedRecipeId(null)}
                  aria-label="Clear selected blueprint"
                  className="ml-0.5 hover:opacity-70 cursor-pointer"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            ) : (
              <span className="text-[11.5px] text-[var(--text-muted)] hidden md:inline">
                {STRATEGY_PRESETS.find((p) => p.id === storyStrategy)?.hint}
              </span>
            )}
          </div>
        </div>

        {/* Main Intake Workspace Body */}
        <div className="p-5 space-y-4">
          {/* Customer Name & Optional Title Row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="relative flex items-center">
              <Building2 className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-[var(--text-muted)]" />
              <input
                type="text"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                placeholder="Customer name (optional)"
                aria-label="Customer name"
                className="input-field w-full py-2 pl-9 pr-3 text-[12.5px]"
              />
            </div>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Deck title (auto-generated if blank)"
              aria-label="Deck title"
              className="input-field w-full py-2 px-3 text-[12.5px]"
            />
          </div>

          {/* Primary Context Prompt */}
          <textarea
            rows={3}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe your deck objective, key story angle, or executive decisions to highlight..."
            className="input-field w-full px-3.5 py-2.5 text-[13px] leading-relaxed resize-y"
          />

          {/* Quick Starters when clean */}
          {!prompt && files.length === 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11.5px] text-[var(--text-muted)]">Start from example:</span>
              {QUICK_EXAMPLES.map((ex) => (
                <button
                  key={ex.label}
                  type="button"
                  onClick={() => {
                    setPrompt(ex.prompt);
                    setAudience(ex.audience);
                    setStoryStrategy(ex.strategy);
                  }}
                  className="rounded-lg bg-[var(--bg-subtle)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer transition-colors"
                >
                  {ex.label}
                </button>
              ))}
            </div>
          )}

          {/* Drag-and-Drop Multi-File Intake Zone */}
          <div className="space-y-2.5">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept={ACCEPTED_EXT}
              className="hidden"
              onChange={(e) => {
                addPickedFiles(e.target.files);
                e.target.value = "";
              }}
            />

            <div className="flex flex-col sm:flex-row gap-2.5 items-stretch">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="flex-1 rounded-[11px] border border-dashed px-4 py-3.5 flex items-center justify-between gap-3 text-left transition-colors cursor-pointer"
                style={{
                  backgroundColor: dragOver ? "var(--accent-soft)" : "var(--bg-app)",
                  borderColor: dragOver ? "var(--accent)" : "var(--border-strong)",
                }}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div className="h-8 w-8 rounded-lg bg-[var(--bg-surface)] flex items-center justify-center shrink-0">
                    <Upload className="h-4 w-4 text-[var(--text-secondary)]" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-[12.5px] font-medium text-[var(--text-primary)]">
                      Drop files here or click to attach
                    </div>
                    <div className="text-[11px] text-[var(--text-muted)] truncate">
                      Excel, CSV, JSON, PDF, DOCX, PPTX, EML, Markdown, PNG/JPG/WEBP
                    </div>
                  </div>
                </div>
                <span className="font-mono text-[11px] tabular-nums text-[var(--text-muted)] shrink-0 hidden sm:inline">
                  {files.length}/{MAX_FILES} · {formatBytes(totalBytes)}/30 MB
                </span>
              </button>

              <button
                type="button"
                onClick={() => setShowUrlInput((v) => !v)}
                className={`inline-flex items-center justify-center gap-1.5 rounded-[11px] border px-4 py-2.5 text-[12px] font-medium shrink-0 cursor-pointer transition-colors ${
                  showUrlInput || url.trim()
                    ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent-strong)]"
                    : "border-[var(--border-hairline)] bg-[var(--bg-app)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--border-strong)]"
                }`}
              >
                <Globe className="h-3.5 w-3.5" />
                {url.trim() ? "URL attached" : "Add URL"}
              </button>
            </div>

            {showUrlInput && (
              <div className="flex items-center gap-2">
                <div className="relative flex-1 flex items-center">
                  <Globe className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-[var(--text-muted)]" />
                  <input
                    type="url"
                    value={url}
                    onChange={(e) => setUrl(e.target.value)}
                    placeholder="https://example.com/report-or-article"
                    aria-label="Reference URL"
                    className="input-field w-full py-2 pl-9 pr-3 text-[12.5px]"
                  />
                </div>
                {url && (
                  <button
                    type="button"
                    onClick={() => setUrl("")}
                    className="btn-ghost rounded-lg p-2 text-[var(--text-muted)]"
                    title="Clear URL"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            )}

            {fileWarning && (
              <div className="flex items-center gap-2 rounded-lg bg-[var(--status-warn-bg)] px-3 py-2 text-[11.5px] font-medium text-[var(--status-warn)]">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                <span>{fileWarning}</span>
              </div>
            )}

            {files.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {files.map((f, idx) => (
                  <span
                    key={`${f.name}-${f.size}-${idx}`}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--bg-subtle)] px-2.5 py-1.5 text-[12px] text-[var(--text-primary)]"
                  >
                    {fileIcon(f.name)}
                    <span className="max-w-[210px] truncate font-medium">{f.name}</span>
                    <span className="font-mono text-[10.5px] tabular-nums text-[var(--text-muted)]">
                      {formatBytes(f.size)}
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setFileWarning(null);
                        setFiles((prev) => prev.filter((_, i) => i !== idx));
                      }}
                      className="ml-0.5 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                      aria-label={`Remove ${f.name}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* 10 Executive Dual-Tone Visual Theme Swatches */}
          <div className="pt-3.5 border-t border-[var(--border-hairline)] space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="text-[12px] font-medium text-[var(--text-secondary)]">
                  Executive theme
                </span>
                <span className="font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                  {THEME_SWATCHES.length} palettes
                </span>
              </div>

              <div className="flex items-center gap-2">
                {themeId === "custom" && (
                  <label className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--bg-subtle)] px-2 py-1 text-[11px] font-mono text-[var(--text-secondary)] cursor-pointer">
                    <input
                      type="color"
                      value={brandColor}
                      onChange={(e) => setBrandColor(e.target.value)}
                      className="h-4 w-4 rounded cursor-pointer border-0 bg-transparent p-0"
                    />
                    {brandColor.toUpperCase()}
                  </label>
                )}

                <button
                  type="button"
                  onClick={() => setShowOptions((v) => !v)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12px] font-medium transition-colors cursor-pointer ${
                    showOptions
                      ? "bg-[var(--bg-subtle)] text-[var(--text-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]/60"
                  }`}
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" />
                  {showOptions ? "Hide options" : "Options"}
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
              {THEME_SWATCHES.map((sw) => {
                const active = themeId === sw.id;
                const displayAccent = sw.id === "custom" ? brandColor : sw.accent;
                return (
                  <button
                    key={sw.id}
                    type="button"
                    onClick={() => setThemeId(sw.id)}
                    className={`group flex items-center gap-2 rounded-[9px] px-2 py-2 text-left transition-all cursor-pointer ${
                      active
                        ? "bg-[var(--bg-subtle)] text-[var(--text-primary)] ring-1 ring-[var(--border-strong)]"
                        : "bg-[var(--bg-app)]/70 text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]/70 hover:text-[var(--text-primary)]"
                    }`}
                    title={`${sw.label} (${sw.primary} / ${displayAccent})`}
                  >
                    <span className="inline-flex h-5 w-7 rounded-[5px] overflow-hidden shrink-0 ring-1 ring-black/15">
                      <span className="h-full w-1/2" style={{ backgroundColor: sw.primary }} />
                      <span className="h-full w-1/2" style={{ backgroundColor: displayAccent }} />
                    </span>
                    <span className="text-[11.5px] font-medium truncate flex-1">{sw.label}</span>
                    {active && <Check className="h-3 w-3 shrink-0 text-[var(--accent)]" />}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Expandable Options Strip */}
          {showOptions && (
            <div className="pt-3 border-t border-[var(--border-hairline)] grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              <div>
                <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                  Target audience
                </label>
                <StyledSelect
                  value={audience}
                  onChange={setAudience}
                  ariaLabel="Target audience"
                  options={[
                    { value: "Board of Directors (BoD) & CFO", label: "BoD & CFO" },
                    { value: "Enterprise Client Executive Committee", label: "Client Executives" },
                    { value: "CIO / CTO & Enterprise Architecture", label: "CIO / Architecture" },
                    { value: "Sales & Account Leadership", label: "Sales / QBR" },
                    { value: "Cross-Functional Operations Team", label: "Operations Team" },
                  ]}
                />
              </div>

              <div>
                <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                  Slide count
                </label>
                <StyledSelect
                  value={String(slideCount)}
                  onChange={(v) => setSlideCount(Number(v))}
                  ariaLabel="Slide count"
                  options={slideCountOptions}
                />
              </div>

              <div>
                <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                  Output language
                </label>
                <StyledSelect
                  value={language}
                  onChange={(v) => {
                    const next = v as OutputLanguage;
                    setLanguage(next);
                    setCurrency(next === "en" ? "USD" : "IDR");
                  }}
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
                  value={currency}
                  onChange={(v) => setCurrency(v as CurrencyCode)}
                  ariaLabel="Currency"
                  options={[
                    { value: "IDR", label: "IDR (Rupiah)" },
                    { value: "USD", label: "USD (Dollar)" },
                  ]}
                />
              </div>

              <div>
                <label className="block text-[11.5px] font-medium text-[var(--text-muted)] mb-1">
                  Copy density
                </label>
                <StyledSelect
                  value={density}
                  onChange={(v) => setDensity(v as DensityMode)}
                  ariaLabel="Copy density"
                  options={[
                    { value: "visual_crisp", label: "Visual & Crisp" },
                    { value: "balanced", label: "Balanced" },
                    { value: "executive_detail", label: "Executive Detail" },
                  ]}
                />
              </div>
            </div>
          )}

          {/* Action Footer */}
          <div className="pt-3 border-t border-[var(--border-hairline)] flex flex-wrap items-center justify-between gap-3">
            <div className="text-[12px] text-[var(--text-muted)]">
              <span className="tabular-nums font-medium text-[var(--text-secondary)]">
                {slideCount} slides
              </span>
              {" · "}
              <span>{language === "id" ? "Indonesian" : "English"}</span>
              {" · "}
              <span>{currency}</span>
              {" · "}
              <span>{audience.split("&")[0].trim()}</span>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                disabled={!canContinue}
                onClick={() => handleSubmit(true)}
                className="btn-secondary inline-flex items-center gap-1.5 rounded-[10px] px-4 py-2 text-[12.5px] font-medium"
              >
                {submittingMode === "fast" ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Building...
                  </>
                ) : (
                  <>
                    <Zap className="h-3.5 w-3.5 text-[var(--accent)]" />
                    Fast-Track Build
                  </>
                )}
              </button>

              <button
                type="button"
                disabled={!canContinue}
                onClick={() => handleSubmit(false)}
                className="btn-primary inline-flex items-center gap-2 rounded-[10px] px-5 py-2 text-[12.5px] font-medium"
              >
                {submittingMode === "discuss" ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Parsing sources...
                  </>
                ) : (
                  <>
                    Start AI Discussion
                    <ArrowRight className="h-3.5 w-3.5" />
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Interactive Playbook Recipe Gallery (10 Built-In + Custom Cloned .pptx Blueprints) */}
      <section className="space-y-3.5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="space-y-0.5">
            <h2 className="text-[16px] font-semibold tracking-tight text-[var(--text-primary)]">
              Playbook blueprints
            </h2>
            <p className="text-[12.5px] text-[var(--text-secondary)]">
              Select a consulting blueprint to sync slide count, narrative flow, and palette — or clone your own PowerPoint.
            </p>
          </div>

          <button
            type="button"
            disabled={cloningPptx}
            onClick={() => cloneInputRef.current?.click()}
            className="btn-secondary inline-flex items-center gap-1.5 rounded-[10px] px-3 py-1.5 text-[12px] font-medium shrink-0"
          >
            {cloningPptx ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <FileUp className="h-3.5 w-3.5 text-[var(--accent)]" />
            )}
            Clone .pptx
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="overflow-x-auto max-w-full pb-0.5">
            <SegmentedControl<RecipeFilter>
              layoutGroup="hub-recipe-filter"
              size="sm"
              value={recipeFilter}
              onChange={setRecipeFilter}
              options={[
                { id: "all", label: "All", badge: recipeCounts.all },
                { id: "customer_pitch", label: "Customer Pitch", badge: recipeCounts.customer_pitch },
                { id: "executive_board", label: "Executive & Board", badge: recipeCounts.executive_board },
                { id: "technical", label: "Technical", badge: recipeCounts.technical },
                { id: "custom", label: "Custom", badge: recipeCounts.custom },
              ]}
            />
          </div>

          {!recipesLoadedFromApi && !loadingRecipes && (
            <span className="text-[11px] text-[var(--text-muted)]">
              Showing default catalog
            </span>
          )}
        </div>

        {filteredRecipes.length === 0 ? (
          <div className="surface-card py-8 px-6 text-center space-y-2">
            <div className="text-[13px] font-medium text-[var(--text-primary)]">
              {recipeFilter === "custom" ? "No custom blueprints yet" : "No blueprints in this category"}
            </div>
            <p className="text-[12px] text-[var(--text-muted)] max-w-md mx-auto">
              {recipeFilter === "custom"
                ? "Upload an existing company PowerPoint (.pptx) to extract its structure, slide count, and theme palette as a reusable blueprint."
                : "Try switching to another filter pill or clone your own .pptx template."}
            </p>
            {recipeFilter === "custom" && (
              <button
                type="button"
                onClick={() => cloneInputRef.current?.click()}
                className="btn-secondary mt-1 inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12px] font-medium"
              >
                <FileUp className="h-3.5 w-3.5 text-[var(--accent)]" />
                Clone My .pptx
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {filteredRecipes.map((recipe) => {
              const active = selectedRecipeId === recipe.recipe_id;
              const swatch = THEME_MAP.get(safeThemeId(recipe.recommended_theme)) || THEME_SWATCHES[0];
              return (
                <div
                  key={recipe.recipe_id}
                  onClick={() => applyRecipe(recipe)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      applyRecipe(recipe);
                    }
                  }}
                  className={`group rounded-[12px] p-4 border text-left transition-all cursor-pointer flex flex-col justify-between gap-3 ${
                    active
                      ? "bg-[var(--bg-surface)] border-[var(--accent-border)] ring-1 ring-[var(--accent-border)]"
                      : "bg-[var(--bg-surface)] border-[var(--border-hairline)] hover:border-[var(--border-strong)]"
                  }`}
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-1.5">
                          <h3 className="text-[13px] font-semibold text-[var(--text-primary)] truncate">
                            {recipe.name}
                          </h3>
                          {active && (
                            <CheckCircle2 className="h-3.5 w-3.5 text-[var(--accent)] shrink-0" />
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--text-secondary)]">
                            {recipe.is_builtin ? recipe.category : "Custom"}
                          </span>
                          <span className="font-mono text-[10.5px] tabular-nums text-[var(--text-muted)]">
                            {recipe.slide_count} slides
                          </span>
                        </div>
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        <span
                          className="inline-flex items-center -space-x-1"
                          title={`Theme: ${swatch.label}`}
                        >
                          <span
                            className="h-3 w-3 rounded-full ring-1 ring-black/15"
                            style={{ backgroundColor: swatch.primary }}
                          />
                          <span
                            className="h-3 w-3 rounded-full ring-1 ring-black/10"
                            style={{ backgroundColor: swatch.accent }}
                          />
                        </span>

                        {!recipe.is_builtin && (
                          <span onClick={(e) => e.stopPropagation()}>
                            <ConfirmButton
                              onConfirm={() => handleDeleteRecipe(recipe)}
                              confirmLabel="Delete?"
                              title={`Delete ${recipe.name}`}
                              className="rounded-md p-1 text-[var(--text-muted)] hover:text-[var(--status-danger)] hover:bg-[var(--status-danger-bg)] transition-colors cursor-pointer"
                            >
                              <Trash2 className="h-3 w-3" />
                            </ConfirmButton>
                          </span>
                        )}
                      </div>
                    </div>

                    <p className="text-[12px] leading-relaxed text-[var(--text-secondary)] line-clamp-2">
                      {recipe.description}
                    </p>
                  </div>

                  <div className="flex items-center justify-between text-[11px] pt-2 border-t border-[var(--border-hairline)]">
                    <span className="text-[var(--text-muted)] truncate">{swatch.label}</span>
                    <span
                      className={`font-medium shrink-0 ${
                        active ? "text-[var(--accent-strong)]" : "text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {active ? "Synced to brief" : "Use blueprint"}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Compact 4-Column Hairline Portfolio KPI Strip */}
      <section className="surface-card grid grid-cols-2 md:grid-cols-4 divide-y md:divide-y-0 md:divide-x divide-[var(--border-hairline)] overflow-hidden">
        <div className="px-5 py-4">
          <div className="text-[12px] text-[var(--text-muted)]">Total decks</div>
          <div className="mt-1 text-[22px] font-semibold tracking-tight text-[var(--text-primary)]">
            <AnimatedNumber value={computedMetrics.total_decks} format={(n) => `${Math.round(n)}`} />
          </div>
        </div>

        <div className="px-5 py-4">
          <div className="text-[12px] text-[var(--text-muted)]">Ready to export</div>
          <div className="mt-1 text-[22px] font-semibold tracking-tight text-[var(--text-primary)] flex items-baseline gap-2">
            <AnimatedNumber value={computedMetrics.ready_decks} format={(n) => `${Math.round(n)}`} />
            {computedMetrics.total_decks > 0 && (
              <span className="text-[11.5px] font-medium tabular-nums text-[var(--accent-strong)]">
                {Math.round((computedMetrics.ready_decks / computedMetrics.total_decks) * 100)}%
              </span>
            )}
          </div>
        </div>

        <div className="px-5 py-4">
          <div className="text-[12px] text-[var(--text-muted)]">Slides generated</div>
          <div className="mt-1 text-[22px] font-semibold tracking-tight text-[var(--text-primary)]">
            <AnimatedNumber
              value={computedMetrics.total_slides_generated}
              format={(n) => Math.round(n).toLocaleString("en-US")}
            />
          </div>
        </div>

        <div className="px-5 py-4">
          <div className="text-[12px] text-[var(--text-muted)]">Average quality</div>
          <div className="mt-1 text-[22px] font-semibold tracking-tight text-[var(--text-primary)]">
            {computedMetrics.avg_quality_score !== null ? (
              <AnimatedNumber
                value={computedMetrics.avg_quality_score}
                format={(n) => `${Math.round(n)}/100`}
              />
            ) : (
              <span className="text-[var(--text-muted)] font-normal tabular-nums">—</span>
            )}
          </div>
        </div>
      </section>

      {/* Searchable & Filterable Decks Library */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SegmentedControl<LibraryFilter>
            layoutGroup="hub-status-filter"
            size="sm"
            value={statusFilter}
            onChange={setStatusFilter}
            options={[
              { id: "all", label: "All", badge: statusCounts.all },
              { id: "DISCUSSING", label: "Discussing", badge: statusCounts.discussing },
              { id: "OUTLINED", label: "Outlined", badge: statusCounts.outlined },
              { id: "READY", label: "Ready", badge: statusCounts.ready },
            ]}
          />

          <div className="relative flex items-center w-full sm:w-[260px]">
            <Search className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-[var(--text-muted)]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search title or customer..."
              aria-label="Search decks"
              className="input-field w-full py-1.5 pl-8 pr-3 text-[12.5px]"
            />
          </div>
        </div>

        {loading && decks.length === 0 ? (
          <div className="surface-card py-12 flex items-center justify-center gap-2 text-[12.5px] text-[var(--text-muted)]">
            <Clock className="h-4 w-4 animate-spin" />
            Loading deck library...
          </div>
        ) : filteredDecks.length === 0 ? (
          <div className="surface-card py-12 px-6 text-center space-y-1.5">
            <div className="text-[13.5px] font-medium text-[var(--text-primary)]">
              {decks.length === 0 ? "No decks created yet" : "No decks match this filter"}
            </div>
            <p className="text-[12.5px] text-[var(--text-muted)]">
              {decks.length === 0
                ? "Attach your files, pick a blueprint, or import a record from the suite to build your first executive deck."
                : "Try clearing the search query or switching to the All tab."}
            </p>
          </div>
        ) : (
          <div className="surface-card divide-y divide-[var(--border-hairline)] overflow-hidden">
            {filteredDecks.map((d) => {
              const badge = stageBadge(d.status);
              const strategyText =
                d.brief.story_strategy && STRATEGY_LABELS[d.brief.story_strategy]
                  ? STRATEGY_LABELS[d.brief.story_strategy]
                  : null;
              const updatedText = formatRelativeDate(d.updated_at || d.created_at);
              return (
                <div
                  key={d.deck_id}
                  onClick={() => onSelectDeck(d.deck_id)}
                  className="px-5 py-3.5 flex items-center justify-between gap-4 cursor-pointer transition-colors hover:bg-[var(--bg-subtle)]/60"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2 min-w-0">
                      <span className="text-[13.5px] font-medium text-[var(--text-primary)] truncate">
                        {d.title}
                      </span>
                      {strategyText && (
                        <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)] shrink-0">
                          {strategyText}
                        </span>
                      )}
                      {d.brief.customer_name && (
                        <span className="inline-flex items-center gap-1 text-[11.5px] text-[var(--text-muted)] shrink-0">
                          <Building2 className="h-3 w-3" />
                          {d.brief.customer_name}
                        </span>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] text-[var(--text-muted)]">
                      <span>{d.brief.audience}</span>
                      <span>·</span>
                      <span className="tabular-nums">
                        {d.slides.length > 0 ? `${d.slides.length} slides` : `${d.brief.slide_count} target`}
                      </span>
                      {d.tables.length > 0 && (
                        <>
                          <span>·</span>
                          <span className="inline-flex items-center gap-1 text-[var(--accent-strong)] font-medium tabular-nums">
                            <Database className="h-3 w-3" />
                            {d.tables.length} {d.tables.length === 1 ? "dataset" : "datasets"}
                          </span>
                        </>
                      )}
                      {updatedText && (
                        <>
                          <span>·</span>
                          <span className="tabular-nums">{updatedText}</span>
                        </>
                      )}
                    </div>
                  </div>

                  <div
                    className="flex items-center gap-2.5 shrink-0"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {d.quality_score !== null && (
                      <span
                        className="font-mono text-[11.5px] font-medium tabular-nums rounded-md px-2 py-0.5"
                        style={{
                          backgroundColor:
                            d.quality_score >= 85
                              ? "var(--status-ok-bg)"
                              : d.quality_score >= 70
                              ? "var(--status-warn-bg)"
                              : "var(--bg-subtle)",
                          color:
                            d.quality_score >= 85
                              ? "var(--status-ok)"
                              : d.quality_score >= 70
                              ? "var(--status-warn)"
                              : "var(--text-secondary)",
                        }}
                        title="Quality audit score"
                      >
                        {d.quality_score}/100
                      </span>
                    )}

                    <span
                      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11.5px] font-medium"
                      style={{
                        backgroundColor:
                          badge.tone === "ok"
                            ? "var(--status-ok-bg)"
                            : badge.tone === "info"
                            ? "var(--status-info-bg)"
                            : "var(--bg-subtle)",
                        color:
                          badge.tone === "ok"
                            ? "var(--status-ok)"
                            : badge.tone === "info"
                            ? "var(--status-info)"
                            : "var(--text-secondary)",
                      }}
                    >
                      <span
                        className="h-1.5 w-1.5 rounded-full"
                        style={{
                          backgroundColor:
                            badge.tone === "ok"
                              ? "var(--accent)"
                              : badge.tone === "info"
                              ? "var(--status-info)"
                              : "var(--text-muted)",
                        }}
                      />
                      {badge.label}
                    </span>

                    <ConfirmButton
                      onConfirm={() => onDeleteDeck(d.deck_id)}
                      confirmLabel="Delete?"
                      title="Delete deck"
                      className="rounded-lg p-1.5 text-[var(--text-muted)] hover:text-[var(--status-danger)] hover:bg-[var(--status-danger-bg)] transition-colors cursor-pointer"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </ConfirmButton>

                    <button
                      type="button"
                      onClick={() => onSelectDeck(d.deck_id)}
                      className="rounded-lg p-1.5 text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer"
                      aria-label={`Open ${d.title}`}
                    >
                      <ChevronRight className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Portalized Cross-App Handoff SlideOverDrawer */}
      <SlideOverDrawer
        open={handoffOpen}
        onClose={() => setHandoffOpen(false)}
        title="Import from Suite"
        subtitle="Turn live records from RFP Architect and AccountPilot into customer-ready decks."
        widthClass="max-w-[520px]"
        footer={
          <div className="flex items-center justify-between gap-3 text-[12px]">
            <span className="text-[var(--text-muted)] truncate">
              {selectedRecipe
                ? `Using blueprint: ${selectedRecipe.name}`
                : `Active theme: ${THEME_MAP.get(themeId)?.label || themeId}`}
            </span>
            <button
              type="button"
              onClick={() => void loadHandoffSources()}
              disabled={handoffLoading}
              className="btn-secondary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium shrink-0"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${handoffLoading ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>
        }
      >
        <div className="space-y-4">
          <SegmentedControl<HandoffFilter>
            layoutGroup="hub-handoff-filter"
            size="sm"
            value={handoffFilter}
            onChange={setHandoffFilter}
            options={[
              { id: "all", label: "All", badge: handoffCounts.all },
              { id: "rfp_architect", label: "RFP Architect", badge: handoffCounts.rfp },
              { id: "account_pilot", label: "AccountPilot", badge: handoffCounts.ap },
            ]}
          />

          {handoffError && (
            <div className="flex items-start gap-2 rounded-lg bg-[var(--status-danger-bg)] px-3.5 py-2.5 text-[12px] text-[var(--status-danger)]">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div>{handoffError}</div>
              </div>
            </div>
          )}

          {handoffLoading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-[12.5px] text-[var(--text-muted)]">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading suite records...
            </div>
          ) : filteredHandoff.length === 0 ? (
            <div className="rounded-xl bg-[var(--bg-subtle)]/70 py-10 px-5 text-center space-y-1.5">
              <div className="text-[13px] font-medium text-[var(--text-primary)]">
                No suite records available
              </div>
              <p className="text-[12px] text-[var(--text-muted)] leading-relaxed">
                Create a bid in RFP Architect or an account plan in AccountPilot to pull structured data directly into DeckArchitect.
              </p>
            </div>
          ) : (
            <div className="divide-y divide-[var(--border-hairline)]">
              {filteredHandoff.map((item) => {
                const key = `${item.source_app}:${item.record_id}`;
                const isImporting = importingRecordKey === key;
                const isRfp = item.source_app === "rfp_architect";
                const updated = formatRelativeDate(item.updated_at);
                return (
                  <div key={key} className="py-4 first:pt-1 space-y-2.5">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className="inline-flex items-center rounded-md px-2 py-0.5 text-[10.5px] font-medium"
                            style={{
                              backgroundColor: isRfp ? "var(--accent-soft)" : "var(--status-info-bg)",
                              color: isRfp ? "var(--accent-strong)" : "var(--status-info)",
                            }}
                          >
                            {isRfp ? "RFP Architect" : "AccountPilot"}
                          </span>
                          {item.industry && (
                            <span className="text-[11px] text-[var(--text-muted)] truncate">
                              {item.industry}
                            </span>
                          )}
                        </div>
                        <h4 className="text-[13.5px] font-semibold text-[var(--text-primary)] leading-snug">
                          {item.title}
                        </h4>
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[12px] text-[var(--text-secondary)]">
                          <span className="inline-flex items-center gap-1">
                            <Building2 className="h-3 w-3 text-[var(--text-muted)]" />
                            {item.client_name}
                          </span>
                          {updated && (
                            <>
                              <span className="text-[var(--text-muted)]">·</span>
                              <span className="text-[var(--text-muted)] tabular-nums">{updated}</span>
                            </>
                          )}
                        </div>
                      </div>

                      {item.value_label && (
                        <span className="font-mono text-[12px] font-semibold tabular-nums text-[var(--text-primary)] bg-[var(--bg-subtle)] rounded-md px-2 py-1 shrink-0">
                          {item.value_label}
                        </span>
                      )}
                    </div>

                    {item.summary && (
                      <p className="text-[12px] leading-relaxed text-[var(--text-secondary)] line-clamp-3">
                        {item.summary}
                      </p>
                    )}

                    <div className="pt-0.5">
                      <button
                        type="button"
                        disabled={Boolean(importingRecordKey)}
                        onClick={() => void handleImportHandoff(item)}
                        className="btn-primary inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12px] font-medium"
                      >
                        {isImporting ? (
                          <>
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            Importing deck...
                          </>
                        ) : (
                          <>
                            Turn into Customer Deck
                            <ArrowUpRight className="h-3.5 w-3.5" />
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </SlideOverDrawer>
    </div>
  );
}
