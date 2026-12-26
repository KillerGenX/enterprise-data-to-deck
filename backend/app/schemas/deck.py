"""Domain schemas for DeckArchitect — Universal Data & Story to Consulting Deck Studio (App #3)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

CurrencyCode = Literal["IDR", "USD"]
OutputLanguage = Literal["id", "en"]
ExecutionMode = Literal["free_python", "live_byok"]
DeckStatus = Literal["INTAKE", "DISCUSSING", "OUTLINED", "READY"]
DensityMode = Literal["visual_crisp", "balanced", "executive_detail"]
ThemeId = Literal[
    "navy-emerald",
    "clean-slate",
    "editorial-ivory",
    "corporate-dark",
    "custom",
    "obsidian-gold",
    "midnight-cobalt",
    "forest-editorial",
    "terracotta-warm",
    "nordic-mono",
]
SlideLayoutType = Literal[
    "cover",
    "kpi_grid",
    "chart_insight",
    "comparison_split",
    "data_table",
    "timeline_roadmap",
    "process_architecture",
    "executive_takeaways",
    "process_chevron",
    "architecture_diagram",
    "matrix_2x2",
    "commercial_pricing",
    "section_divider",
    "hero_visual_split",
    "pricing_tiers",
    "case_study_spotlight",
    "agenda_navigator",
]
VisualStyleType = Literal[
    "cinematic_photo",
    "editorial_3d",
    "architectural_blueprint",
    "abstract_silk",
    "flat_vector",
]
ChartType = Literal[
    "bar",
    "horizontal_bar",
    "stacked_bar",
    "combo",
    "waterfall",
    "line",
    "area",
    "donut",
    "none",
]
StoryStrategy = Literal[
    "auto",
    "customer_pitch",
    "board_review",
    "qbr_success",
    "technical_proposal",
]
VerificationBadge = Literal[
    "sql_verified",
    "doc_grounded",
    "catalog_grounded",
    "ai_synthesis",
]
ExportMode = Literal["client", "internal"]
ModelRoutingMode = Literal["single", "smart_multi"]
ProductTreatment = Literal["Connectivity", "Cloud & DC", "ICT Service", "License Software", "Hardware / CPE"]


# ==============================================================================
# PII GUARDRAIL
# ==============================================================================
class PIIRedactionReport(BaseModel):
    pii_detected: bool
    total_redactions: int
    redactions_by_type: dict[str, int] = Field(default_factory=dict)
    sanitized_preview: str


# ==============================================================================
# SHARED MY COMPANY & VAULT SCHEMAS (100% Unified with App #1 & App #2!)
# ==============================================================================
class SellerCompanyProfile(BaseModel):
    company_name: str = Field(default="", max_length=160)
    business_unit: str = Field(default="", max_length=160)
    tagline: str = Field(default="", max_length=240)
    core_offerings: list[str] = Field(default_factory=list)
    key_differentiators: list[str] = Field(default_factory=list)
    certifications_sla: str = Field(default="", max_length=300)
    presenter_team: str = Field(default="Tim Enterprise Solution", max_length=120)
    brand_color: str = Field(default="#059669", max_length=32)
    brand_logo_data_url: str = ""
    corporate_template_filename: str = ""
    proof_points: list[str] = Field(default_factory=list)
    updated_at: str = ""


class CompanyAutoResearchRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=160)
    website_url: str = Field(default="", max_length=300)


class SellerCatalogItemCreate(BaseModel):
    service_id: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=150)
    treatment: ProductTreatment = "ICT Service"
    billing_model: str = "OTC+MRC"
    uom: str = "Unit / Bulan"
    otc_idr: float = Field(default=0.0, ge=0)
    mrc_idr: float = Field(default=0.0, ge=0)
    margin_pct: float = Field(default=35.0, ge=0, le=95)
    notes: str = ""


class CatalogBulkSaveRequest(BaseModel):
    items: list[SellerCatalogItemCreate] = Field(..., min_length=1, max_length=100)


class CatalogExtractTextRequest(BaseModel):
    text: str = Field(..., min_length=10, max_length=40000)
    source_name: str = Field(default="Pasted Quotation", max_length=120)


class KbSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=300)
    category: str = ""
    top_k: int = Field(default=6, ge=1, le=20)


class KbQaRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=600)
    category: str = ""
    execution_mode: ExecutionMode = "free_python"


class MemoryPinRequest(BaseModel):
    pinned: bool


class ManualSopCreateRequest(BaseModel):
    summary: str = Field(..., min_length=4, max_length=500)
    category: str = Field(default="deck_rule", max_length=64)
    pinned: bool = True


class ByokVaultSaveRequest(BaseModel):
    default_provider: Literal["gemini", "vertex", "openai"] = "gemini"
    embedding_mode: Literal["local_free", "byok_api"] = "local_free"
    routing_mode: ModelRoutingMode = "smart_multi"
    fast_model: str | None = None
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    gemini_model: str | None = None
    openai_model: str | None = None
    vertex_service_account_json: str | None = None
    vertex_project_id: str | None = None
    vertex_location: str | None = None
    vertex_model: str | None = None


class VaultModelScanRequest(BaseModel):
    provider: Literal["gemini", "vertex", "openai"]
    api_key: str | None = None
    openai_base_url: str | None = None
    vertex_service_account_json: str | None = None
    vertex_project_id: str | None = None
    vertex_location: str | None = None


# ==============================================================================
# STAGE 1: UNIVERSAL INTAKE & DUCKDB MEDALLION DATA PROFILING
# ==============================================================================
class DeckSourceItem(BaseModel):
    source_id: str
    filename: str
    source_type: Literal["excel", "csv", "json", "pdf", "docx", "pptx", "image", "eml", "url", "text"] = "text"
    row_count: int = 0
    page_count: int = 1
    char_count: int = 0
    excerpt: str = ""
    table_names: list[str] = Field(default_factory=list)


class DuckDbColumnProfile(BaseModel):
    name: str
    dtype: str
    null_pct: float = 0.0
    distinct_count: int = 0
    sample_values: list[str] = Field(default_factory=list)
    min_val: float | None = None
    max_val: float | None = None
    sum_val: float | None = None
    avg_val: float | None = None


class DuckDbTableSummary(BaseModel):
    table_name: str
    source_filename: str
    row_count: int
    col_count: int
    columns: list[DuckDbColumnProfile] = Field(default_factory=list)
    preview_rows: list[dict[str, Any]] = Field(default_factory=list)
    auto_kpis: list[dict[str, str]] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
    analytics_insights: dict[str, Any] = Field(default_factory=dict)
    data_warnings: list[str] = Field(default_factory=list)


# ==============================================================================
# STAGE 2: AI BRIEFING & INTERACTIVE DISCUSSION
# ==============================================================================
class DiscussionMessage(BaseModel):
    msg_id: str
    role: Literal["assistant", "user"]
    content: str
    quick_replies: list[str] = Field(default_factory=list)
    timestamp: str = ""


class LockedDeckBrief(BaseModel):
    audience: str = "Executive / BoD"
    goal: str = "Executive Decision & Strategic Alignment"
    core_thesis: str = ""
    data_angles: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    slide_count: int = Field(default=8, ge=4, le=16)
    density: DensityMode = "balanced"
    output_language: OutputLanguage = "id"
    currency: CurrencyCode = "IDR"
    theme_id: ThemeId = "navy-emerald"
    brand_color: str = "#059669"
    brand_name: str = ""
    brand_logo_data_url: str = ""
    story_strategy: StoryStrategy = "customer_pitch"
    customer_name: str = ""
    customer_industry: str = ""
    call_to_action: str = ""
    recipe_id: str = ""
    confirmed: bool = False


class DiscussionReplyRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=4000)
    execution_mode: ExecutionMode = "free_python"
    brief_overrides: dict[str, Any] | None = None


class BriefUpdateRequest(BaseModel):
    audience: str | None = None
    goal: str | None = None
    core_thesis: str | None = None
    data_angles: list[str] | None = None
    constraints: list[str] | None = None
    slide_count: int | None = Field(default=None, ge=4, le=16)
    density: DensityMode | None = None
    output_language: OutputLanguage | None = None
    currency: CurrencyCode | None = None
    theme_id: ThemeId | None = None
    brand_color: str | None = None
    brand_name: str | None = None
    brand_logo_data_url: str | None = None
    story_strategy: StoryStrategy | None = None
    customer_name: str | None = None
    customer_industry: str | None = None
    call_to_action: str | None = None
    recipe_id: str | None = None
    confirmed: bool | None = None


# ==============================================================================
# STAGE 3: EDITABLE OUTLINE & NL-TO-SQL DATA EXPLORER
# ==============================================================================
class OutlineSlideItem(BaseModel):
    slide_number: int
    layout: SlideLayoutType = "chart_insight"
    action_title: str
    objective: str = ""
    key_points: list[str] = Field(default_factory=list)
    chart_type: ChartType = "none"
    sql_query: str = ""
    pinned_chart_data: dict[str, Any] | None = None


class OutlineSaveRequest(BaseModel):
    outline: list[OutlineSlideItem] = Field(..., min_length=3, max_length=18)


class SqlExploreRequest(BaseModel):
    question: str = Field(default="", max_length=600)
    raw_sql: str = Field(default="", max_length=3000)
    execution_mode: ExecutionMode = "free_python"


class SqlExploreResponse(BaseModel):
    question: str
    sql_executed: str
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int = 0
    chart_type: ChartType = "bar"
    chart_series: list[dict[str, Any]] = Field(default_factory=list)
    insight_summary: str = ""


class PinSqlSlideRequest(BaseModel):
    action_title: str = Field(..., min_length=3, max_length=160)
    insight_summary: str = ""
    sql_query: str = ""
    chart_type: ChartType = "bar"
    chart_series: list[dict[str, Any]] = Field(default_factory=list)
    table_headers: list[str] = Field(default_factory=list)
    table_rows: list[list[str]] = Field(default_factory=list)


# ==============================================================================
# STAGE 4 & 5: LIVE 16:9 SLIDE STUDIO & PER-SLIDE AI REFINE
# ==============================================================================
class DeckSlide(BaseModel):
    slide_number: int
    layout: SlideLayoutType = "chart_insight"
    action_title: str
    subtitle: str = ""
    kicker: str = ""
    key_metric_label: str = ""
    key_metric_value: str = ""
    bullets: list[str] = Field(default_factory=list)
    kpi_cards: list[dict[str, str]] = Field(default_factory=list)
    chart_type: ChartType = "none"
    chart_title: str = ""
    chart_unit: str = ""
    chart_series: list[dict[str, Any]] = Field(default_factory=list)
    table_headers: list[str] = Field(default_factory=list)
    table_rows: list[list[str]] = Field(default_factory=list)
    left_column: dict[str, Any] = Field(default_factory=dict)
    right_column: dict[str, Any] = Field(default_factory=dict)
    timeline_items: list[dict[str, str]] = Field(default_factory=list)
    speaker_notes: str = ""
    data_verified: bool = True
    source_note: str = ""
    takeaway_callout: str = ""
    series_names: list[str] = Field(default_factory=list)
    chart_number_format: str = ""
    highlight_label: str = ""
    mermaid_diagram: str = ""
    process_steps: list[dict[str, str]] = Field(default_factory=list)
    matrix_quadrants: list[dict[str, Any]] = Field(default_factory=list)
    decision_items: list[dict[str, str]] = Field(default_factory=list)
    sql_provenance: str = ""
    verification_badge: VerificationBadge = "ai_synthesis"
    hero_image_data_url: str = ""
    hero_image_prompt: str = ""
    hero_image_style: str = "cinematic_photo"
    visual_caption: str = ""
    pricing_tiers: list[dict[str, Any]] = Field(default_factory=list)
    case_study: dict[str, Any] = Field(default_factory=dict)
    agenda_items: list[dict[str, str]] = Field(default_factory=list)
    icon_name: str = ""


class RecipeSlideSlot(BaseModel):
    slide_number: int
    layout: SlideLayoutType = "chart_insight"
    role_title: str
    guidance: str = ""
    default_chart: ChartType = "none"
    needs_visual: bool = False


class DeckRecipe(BaseModel):
    recipe_id: str
    name: str
    category: str = "Customer Pitch"
    description: str = ""
    story_strategy: StoryStrategy = "customer_pitch"
    recommended_theme: ThemeId = "navy-emerald"
    slide_count: int = 8
    is_builtin: bool = True
    clarification_questions: list[str] = Field(default_factory=list)
    slots: list[RecipeSlideSlot] = Field(default_factory=list)
    created_at: str = ""


class VisualAssetItem(BaseModel):
    asset_id: str
    title: str
    category: str = "Executive Strategy & Boardroom"
    style: str = "cinematic_photo"
    tags: list[str] = Field(default_factory=list)
    data_url: str = ""
    is_builtin: bool = True
    created_at: str = ""


class GenerateVisualRequest(BaseModel):
    prompt: str = ""
    style: VisualStyleType = "cinematic_photo"
    execution_mode: ExecutionMode = "free_python"
    use_ai_if_available: bool = True


class MasterTemplateProfile(BaseModel):
    filename: str = ""
    font_major: str = ""
    font_minor: str = ""
    theme_colors: dict[str, str] = Field(default_factory=dict)
    layout_count: int = 0
    layout_names: list[str] = Field(default_factory=list)
    safe_top_in: float = 0.85
    safe_bottom_in: float = 6.95
    aspect_ratio: str = "16:9"


class HandoffSourceItem(BaseModel):
    source_app: Literal["rfp_architect", "account_pilot"]
    record_id: str
    title: str
    client_name: str
    industry: str = ""
    summary: str = ""
    value_label: str = ""
    updated_at: str = ""


class HandoffImportRequest(BaseModel):
    source_app: Literal["rfp_architect", "account_pilot"]
    record_id: str
    recipe_id: str = "commercial-solution-proposal"
    theme_id: ThemeId = "navy-emerald"
    execution_mode: ExecutionMode = "free_python"


class SlideAddRequest(BaseModel):
    slide: DeckSlide | None = None
    layout: SlideLayoutType = "executive_takeaways"
    action_title: str = "New Executive Slide"
    insert_after: int | None = None


class SlideReorderRequest(BaseModel):
    slide_numbers: list[int] = Field(..., min_length=1, max_length=25)


class SlidesSaveRequest(BaseModel):
    slides: list[DeckSlide] = Field(..., min_length=1, max_length=20)
    record_learning: bool = False
    learning_note: str = ""


class SlideRefineRequest(BaseModel):
    instruction: str = Field(..., min_length=3, max_length=1000)
    execution_mode: ExecutionMode = "free_python"
    learn_preference: bool = True


class GenerateStageRequest(BaseModel):
    execution_mode: ExecutionMode = "free_python"


class DeckCreateJsonRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=180)
    prompt: str = Field(default="", max_length=60000)
    url: str = Field(default="", max_length=500)
    audience: str = "Executive / BoD"
    slide_count: int = Field(default=8, ge=4, le=16)
    output_language: OutputLanguage = "id"
    currency: CurrencyCode = "IDR"
    density: DensityMode = "balanced"
    theme_id: ThemeId = "navy-emerald"
    story_strategy: StoryStrategy = "customer_pitch"
    customer_name: str = ""
    execution_mode: ExecutionMode = "free_python"


class DeckProjectRecord(BaseModel):
    deck_id: str
    user_id: str
    title: str
    status: DeckStatus = "INTAKE"
    sources: list[DeckSourceItem] = Field(default_factory=list)
    raw_corpus: str = ""
    tables: list[DuckDbTableSummary] = Field(default_factory=list)
    discussion: list[DiscussionMessage] = Field(default_factory=list)
    brief: LockedDeckBrief = Field(default_factory=LockedDeckBrief)
    outline: list[OutlineSlideItem] = Field(default_factory=list)
    slides: list[DeckSlide] = Field(default_factory=list)
    quality_score: int | None = None
    critique_notes: list[str] = Field(default_factory=list)
    memory_sources_used: list[str] = Field(default_factory=list)
    llm_provider_used: str = ""
    llm_warning: str = ""
    revision_count: int = 0
    pii_redacted_count: int = 0
    custom_template_filename: str = ""
    created_at: str = ""
    updated_at: str = ""


class DeckPortfolioMetrics(BaseModel):
    total_decks: int = 0
    ready_decks: int = 0
    total_slides_generated: int = 0
    total_datasets_indexed: int = 0
    avg_quality_score: int | None = None
