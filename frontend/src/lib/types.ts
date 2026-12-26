export type OutputLanguage = "id" | "en";
export type CurrencyCode = "IDR" | "USD";
export type ExecutionMode = "free_python" | "live_byok";
export type DeckStatus = "INTAKE" | "DISCUSSING" | "OUTLINED" | "READY";
export type DensityMode = "visual_crisp" | "balanced" | "executive_detail";
export type ThemeId =
  | "navy-emerald"
  | "clean-slate"
  | "editorial-ivory"
  | "corporate-dark"
  | "custom"
  | "obsidian-gold"
  | "midnight-cobalt"
  | "forest-editorial"
  | "terracotta-warm"
  | "nordic-mono";
export type SlideLayoutType =
  | "cover"
  | "kpi_grid"
  | "chart_insight"
  | "comparison_split"
  | "data_table"
  | "timeline_roadmap"
  | "process_architecture"
  | "executive_takeaways"
  | "process_chevron"
  | "architecture_diagram"
  | "matrix_2x2"
  | "commercial_pricing"
  | "section_divider"
  | "hero_visual_split"
  | "pricing_tiers"
  | "case_study_spotlight"
  | "agenda_navigator";
export type VisualStyleType =
  | "cinematic_photo"
  | "editorial_3d"
  | "architectural_blueprint"
  | "abstract_silk"
  | "flat_vector";
export type ChartType =
  | "bar"
  | "horizontal_bar"
  | "stacked_bar"
  | "combo"
  | "waterfall"
  | "line"
  | "area"
  | "donut"
  | "none";
export type StoryStrategy =
  | "auto"
  | "customer_pitch"
  | "board_review"
  | "qbr_success"
  | "technical_proposal";
export type VerificationBadge =
  | "sql_verified"
  | "doc_grounded"
  | "catalog_grounded"
  | "ai_synthesis";
export type ExportMode = "client" | "internal";
export type ModelRoutingMode = "single" | "smart_multi";

export interface SellerCompanyProfile {
  company_name: string;
  business_unit: string;
  tagline: string;
  core_offerings: string[];
  key_differentiators: string[];
  certifications_sla: string;
  presenter_team: string;
  brand_color?: string;
  brand_logo_data_url?: string;
  corporate_template_filename?: string;
  proof_points?: string[];
  updated_at?: string;
}

export interface VaultSummary {
  user_id: string;
  default_provider: "gemini" | "vertex" | "openai";
  embedding_mode: "local_free" | "byok_api";
  routing_mode?: ModelRoutingMode;
  fast_model?: string;
  has_gemini_key: boolean;
  gemini_key_masked: string;
  gemini_model: string;
  has_openai_key: boolean;
  openai_key_masked: string;
  openai_base_url: string;
  openai_model: string;
  has_vertex_key?: boolean;
  vertex_service_account_email?: string;
  vertex_project_id?: string;
  vertex_location?: string;
  vertex_model?: string;
  shared_suite_vault?: boolean;
}

export interface LearnedMemoryItem {
  memory_id: string;
  account_id: string;
  company_name: string;
  industry: string;
  memory_type: string;
  summary: string;
  pinned?: boolean;
  created_at: string;
}

export interface SuiteSyncData {
  seller_profile?: SellerCompanyProfile;
  profile_sync_status?: string;
  rate_card_source: string;
  rate_card_count: number;
  rate_card: Array<{
    service_id: string;
    name: string;
    treatment: string;
    billing_model: string;
    uom: string;
    otc_idr: number;
    mrc_idr: number;
    margin_pct: number;
    notes?: string;
  }>;
  kb_source: string;
  kb_count: number;
  kb_documents: Array<{
    doc_id: string;
    filename: string;
    source_type: string;
    page_count: number;
    chunk_count: number;
    embedding_mode: string;
    category?: string;
    preview?: string;
  }>;
  memory_sync_status?: string;
  memories_count?: number;
  memories?: LearnedMemoryItem[];
}

export interface DeckSourceItem {
  source_id: string;
  filename: string;
  source_type: "excel" | "csv" | "json" | "pdf" | "docx" | "pptx" | "image" | "eml" | "url" | "text";
  row_count: number;
  page_count: number;
  char_count: number;
  excerpt: string;
  table_names: string[];
}

export interface DuckDbColumnProfile {
  name: string;
  dtype: string;
  null_pct: number;
  distinct_count: number;
  sample_values: string[];
  min_val?: number | null;
  max_val?: number | null;
  sum_val?: number | null;
  avg_val?: number | null;
}

export interface DuckDbTableSummary {
  table_name: string;
  source_filename: string;
  row_count: number;
  col_count: number;
  columns: DuckDbColumnProfile[];
  preview_rows: Array<Record<string, unknown>>;
  auto_kpis: Array<{ label: string; value: string; detail?: string }>;
  suggested_questions: string[];
  analytics_insights?: {
    pareto?: Array<{ dimension: string; metric: string; top_share_pct: number; top_count: number; summary: string }>;
    trends?: Array<{ period_col: string; metric: string; latest_period: string; prior_period: string; delta_pct: number; summary: string }>;
    anomalies?: Array<{ column: string; row_label: string; value: number; z_score: number; summary: string }>;
    join_candidates?: string[];
  };
  data_warnings?: string[];
}

export interface DiscussionMessage {
  msg_id: string;
  role: "assistant" | "user";
  content: string;
  quick_replies: string[];
  timestamp: string;
}

export interface LockedDeckBrief {
  audience: string;
  goal: string;
  core_thesis: string;
  data_angles: string[];
  constraints: string[];
  slide_count: number;
  density: DensityMode;
  output_language: OutputLanguage;
  currency: CurrencyCode;
  theme_id: ThemeId;
  brand_color: string;
  brand_name: string;
  brand_logo_data_url: string;
  story_strategy?: StoryStrategy;
  customer_name?: string;
  customer_industry?: string;
  call_to_action?: string;
  recipe_id?: string;
  confirmed: boolean;
}

export interface OutlineSlideItem {
  slide_number: number;
  layout: SlideLayoutType;
  action_title: string;
  objective: string;
  key_points: string[];
  chart_type: ChartType;
  sql_query: string;
  pinned_chart_data?: Record<string, unknown> | null;
}

export interface ChartPoint {
  label: string;
  value: number;
  secondary_value?: number | null;
  tertiary_value?: number | null;
  is_total?: boolean;
  series?: Record<string, number>;
}

export interface SqlExploreResponse {
  question: string;
  sql_executed: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  row_count: number;
  chart_type: ChartType;
  chart_series: ChartPoint[];
  insight_summary: string;
  provider_used?: string;
  warning?: string;
}

export interface DeckSlide {
  slide_number: number;
  layout: SlideLayoutType;
  action_title: string;
  subtitle: string;
  kicker: string;
  key_metric_label: string;
  key_metric_value: string;
  bullets: string[];
  kpi_cards: Array<{ label: string; value: string; delta?: string }>;
  chart_type: ChartType;
  chart_title: string;
  chart_unit: string;
  chart_series: ChartPoint[];
  table_headers: string[];
  table_rows: string[][];
  left_column: { title?: string; items?: string[] };
  right_column: { title?: string; items?: string[] };
  timeline_items: Array<{ phase: string; owner: string; milestone: string }>;
  speaker_notes: string;
  data_verified: boolean;
  source_note: string;
  takeaway_callout?: string;
  series_names?: string[];
  chart_number_format?: string;
  highlight_label?: string;
  mermaid_diagram?: string;
  process_steps?: Array<{ step?: string; title?: string; detail?: string; owner?: string }>;
  matrix_quadrants?: Array<{ label?: string; items?: string[]; tone?: string }>;
  decision_items?: Array<{ decision?: string; owner?: string; deadline?: string; impact?: string }>;
  sql_provenance?: string;
  verification_badge?: VerificationBadge;
  hero_image_data_url?: string;
  hero_image_prompt?: string;
  hero_image_style?: string;
  visual_caption?: string;
  pricing_tiers?: Array<{
    name?: string;
    price?: string;
    period?: string;
    badge?: string;
    highlighted?: boolean;
    ideal_for?: string;
    features?: string[];
  }>;
  case_study?: {
    client?: string;
    industry?: string;
    challenge?: string;
    solution?: string;
    quote?: string;
    metrics?: Array<{ label: string; value: string }>;
  };
  agenda_items?: Array<{ number?: string; title?: string; subtitle?: string; duration?: string }>;
  icon_name?: string;
}

export interface RecipeSlideSlot {
  slide_number: number;
  layout: SlideLayoutType;
  role_title: string;
  guidance?: string;
  default_chart?: ChartType;
  needs_visual?: boolean;
}

export interface DeckRecipe {
  recipe_id: string;
  name: string;
  category: string;
  description: string;
  story_strategy: StoryStrategy;
  recommended_theme: ThemeId;
  slide_count: number;
  is_builtin: boolean;
  clarification_questions: string[];
  slots: RecipeSlideSlot[];
  created_at?: string;
}

export interface VisualAssetItem {
  asset_id: string;
  title: string;
  category: string;
  style: string;
  tags: string[];
  data_url: string;
  is_builtin: boolean;
  created_at?: string;
}

export interface MasterTemplateProfile {
  filename: string;
  font_major: string;
  font_minor: string;
  theme_colors: Record<string, string>;
  layout_count: number;
  layout_names: string[];
  safe_top_in: number;
  safe_bottom_in: number;
  aspect_ratio: string;
}

export interface HandoffSourceItem {
  source_app: "rfp_architect" | "account_pilot";
  record_id: string;
  title: string;
  client_name: string;
  industry?: string;
  summary?: string;
  value_label?: string;
  updated_at?: string;
}

export interface DeckProjectRecord {
  deck_id: string;
  user_id: string;
  title: string;
  status: DeckStatus;
  sources: DeckSourceItem[];
  raw_corpus: string;
  tables: DuckDbTableSummary[];
  discussion: DiscussionMessage[];
  brief: LockedDeckBrief;
  outline: OutlineSlideItem[];
  slides: DeckSlide[];
  quality_score: number | null;
  critique_notes: string[];
  memory_sources_used: string[];
  llm_provider_used: string;
  llm_warning: string;
  revision_count: number;
  pii_redacted_count: number;
  custom_template_filename: string;
  created_at: string;
  updated_at: string;
}

export interface DeckPortfolioMetrics {
  total_decks: number;
  ready_decks: number;
  total_slides_generated: number;
  total_datasets_indexed: number;
  avg_quality_score: number | null;
}

export interface ToastItem {
  id: string;
  type: "success" | "error" | "info";
  message: string;
}
