"""DeckArchitect v3.0 — Boardroom-Grade Native PowerPoint (.pptx 16:9) Exporter.

Features:
- All 10 curated executive themes (`navy-emerald`, `clean-slate`, `editorial-ivory`,
  `corporate-dark`, `custom`, `obsidian-gold`, `midnight-cobalt`, `forest-editorial`,
  `terracotta-warm`, `nordic-mono`) honoring `deck.brief.brand_color` with luminance-safe
  dark/light contrast.
- True Corporate `.pptx` Master Analyzer integration (inherits `font_major`/`font_minor`,
  `theme_colors['accent1']`, and `safe_top_in`/`safe_bottom_in` vertical margins).
- Cinematic full-bleed visuals (`hero_image_data_url`) with Pillow `ImageOps.fit` cropping
  and OOXML translucent dark scrim overlay (`<a:alpha val="62000"/>`) on `cover` and
  `section_divider`.
- Anti-slop executive geometry (`adjustments[0] = 0.025`, hairline borders, inset accent rules,
  dynamic action-title & KPI font sizing, bold-lead bullet parsing, word-boundary trimming).
- ALL 17 declared slide layouts including `hero_visual_split`, `pricing_tiers`,
  `case_study_spotlight`, and `agenda_navigator` with zero fallthrough stubs.
- Native OOXML charts (`bar`, `horizontal_bar`, `stacked_bar`, `line`, `area`, `donut`) with
  McKinsey `highlight_label` focus coloring, real `series_names` legends, unit-aware formats,
  stripped outer borders, dark-mode readable axes/labels, AND 2× supersampled Pillow PNG charts
  for `combo` and `waterfall` bridges!
- Dual-Mode Confidentiality (`mode="client"` | `"internal"`):
  * `client`: ZERO speaker notes, SQL stripped from citations, ZERO internal QA/LLM metadata.
  * `internal`: Speaker notes (+ `sql_provenance`) + Internal Fact-Check & Governance Scorecard slide.
"""

from __future__ import annotations

import base64
import io
import re
from pathlib import Path
from typing import Any, Literal

from PIL import Image as PILImage
from PIL import ImageDraw as PILImageDraw
from PIL import ImageOps as PILImageOps
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (
    XL_CHART_TYPE,
    XL_LABEL_POSITION,
    XL_LEGEND_POSITION,
    XL_MARKER_STYLE,
)
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from app.schemas.deck import DeckProjectRecord, DeckSlide
from app.services.diagram_renderer import (
    darken_rgb,
    parse_hex_rgb,
    render_consulting_chart_png,
    render_mermaid_diagram_png,
    tint_rgb,
)

SLIDE_W = 13.333
SLIDE_H = 7.5
MARGIN_X = 0.60
CONTENT_W = SLIDE_W - 2 * MARGIN_X  # 12.133 in
DIVIDER_Y = 1.38
BODY_TOP = 1.56
TAKEAWAY_Y = 6.28
TAKEAWAY_H = 0.56
FOOTER_RULE_Y = 7.04
FONT_FAMILY = "Calibri"


# ---------------------------------------------------------------------------
# Color & Theme System (10 curated themes + brand_color override + master info)
# ---------------------------------------------------------------------------

_CURATED_THEME_ACCENTS: dict[str, str] = {
    "obsidian-gold": "#C8A252",
    "midnight-cobalt": "#2563EB",
    "forest-editorial": "#2D6A4F",
    "terracotta-warm": "#C2593F",
    "nordic-mono": "#18181B",
}


def _lum(rgb: tuple[int, int, int]) -> float:
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _rgb_hex(rgb: RGBColor | tuple[int, int, int]) -> str:
    return f"{int(rgb[0]):02X}{int(rgb[1]):02X}{int(rgb[2]):02X}"


def _build_palette(
    theme_id: str,
    brand_color: str,
    master_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tid = (theme_id or "navy-emerald").strip().lower()
    raw_brand_str = (brand_color or "").strip()
    is_default_green = raw_brand_str.lower() in {"", "#059669", "059669"}

    # Respect curated v3.0 theme accent when brand_color wasn't explicitly customized
    if tid in _CURATED_THEME_ACCENTS and is_default_green:
        effective_brand = _CURATED_THEME_ACCENTS[tid]
    else:
        effective_brand = raw_brand_str or _CURATED_THEME_ACCENTS.get(tid, "#059669")

    # Inherit corporate master accent1 if theme is custom or brand_color wasn't overridden
    if master_profile and isinstance(master_profile.get("theme_colors"), dict):
        m_acc1 = str(master_profile["theme_colors"].get("accent1") or "").strip()
        if m_acc1 and (tid == "custom" or is_default_green):
            effective_brand = m_acc1 if m_acc1.startswith("#") else f"#{m_acc1}"

    raw_brand = parse_hex_rgb(effective_brand, (5, 150, 105))

    font_major = FONT_FAMILY
    font_minor = FONT_FAMILY
    safe_top_in = BODY_TOP
    safe_bottom_in = FOOTER_RULE_Y
    if master_profile:
        fmaj = str(master_profile.get("font_major") or "").strip()
        fmin = str(master_profile.get("font_minor") or "").strip()
        if fmaj:
            font_major = fmaj
        if fmin:
            font_minor = fmin
        try:
            st = float(master_profile.get("safe_top_in") or 0.0)
            if 0.6 <= st <= 2.2:
                safe_top_in = max(BODY_TOP, st)
        except Exception:
            pass
        try:
            sb = float(master_profile.get("safe_bottom_in") or 0.0)
            if 5.8 <= sb <= 7.25:
                safe_bottom_in = min(FOOTER_RULE_Y, sb)
        except Exception:
            pass

    if tid == "obsidian-gold":
        br = raw_brand if _lum(raw_brand) >= 110 else tint_rgb(raw_brand, 0.25)
        br_soft = (
            int(br[0] * 0.20 + 28 * 0.80),
            int(br[1] * 0.20 + 27 * 0.80),
            int(br[2] * 0.20 + 25 * 0.80),
        )
        br_dark = tint_rgb(br, 0.36)
        return {
            "theme_id": tid,
            "is_dark": True,
            "font_major": font_major,
            "font_minor": font_minor,
            "safe_top_in": safe_top_in,
            "safe_bottom_in": safe_bottom_in,
            "bg": RGBColor(17, 17, 16),           # #111110 obsidian
            "cover_bg": RGBColor(11, 11, 10),     # #0B0B0A
            "cover_card": RGBColor(28, 27, 25),   # #1C1B19
            "cover_border": RGBColor(58, 52, 42),
            "cover_ink": RGBColor(247, 245, 240), # #F7F5F0 ivory
            "cover_muted": RGBColor(176, 168, 152),
            "card": RGBColor(28, 27, 25),         # #1C1B19
            "card_alt": RGBColor(38, 36, 32),     # #262420
            "ink": RGBColor(247, 245, 240),       # #F7F5F0
            "ink_body": RGBColor(224, 219, 208),
            "muted": RGBColor(168, 160, 146),
            "border": RGBColor(54, 50, 44),
            "border_hex": "36322C",
            "grid": RGBColor(46, 42, 36),
            "brand": RGBColor(*br),
            "brand_hex": _rgb_hex(br),
            "brand_soft": RGBColor(*br_soft),
            "brand_dark": RGBColor(*br_dark),
            "brand_on_fill": RGBColor(17, 17, 16) if _lum(br) > 135 else RGBColor(247, 245, 240),
            "calm_bar": RGBColor(82, 77, 68),
            "emerald": RGBColor(94, 196, 150),
            "amber": RGBColor(218, 178, 92),
            "rose": RGBColor(229, 115, 115),
            "blue": RGBColor(125, 172, 224),
            "series_colors": [
                RGBColor(*br),
                RGBColor(168, 160, 146),
                RGBColor(125, 172, 224),
                RGBColor(94, 196, 150),
                RGBColor(218, 178, 92),
                RGBColor(229, 115, 115),
            ],
        }

    if tid == "corporate-dark":
        # Brighten overly dark brand colors so they pop on dark navy slate
        br = tint_rgb(raw_brand, 0.28) if _lum(raw_brand) < 95 else raw_brand
        br_soft = (
            int(br[0] * 0.20 + 19 * 0.80),
            int(br[1] * 0.20 + 28 * 0.80),
            int(br[2] * 0.20 + 49 * 0.80),
        )
        br_dark = tint_rgb(br, 0.42)
        return {
            "theme_id": tid,
            "is_dark": True,
            "font_major": font_major,
            "font_minor": font_minor,
            "safe_top_in": safe_top_in,
            "safe_bottom_in": safe_bottom_in,
            "bg": RGBColor(11, 17, 32),           # #0B1120
            "cover_bg": RGBColor(7, 11, 22),      # #070B16
            "cover_card": RGBColor(19, 28, 49),   # #131C31
            "cover_border": RGBColor(40, 53, 80),
            "cover_ink": RGBColor(248, 250, 252),
            "cover_muted": RGBColor(148, 163, 184),
            "card": RGBColor(19, 28, 49),         # #131C31
            "card_alt": RGBColor(26, 37, 62),     # #1A253E
            "ink": RGBColor(248, 250, 252),       # #F8FAFC
            "ink_body": RGBColor(226, 232, 240),  # #E2E8F0
            "muted": RGBColor(148, 163, 184),     # #94A3B8
            "border": RGBColor(45, 58, 84),
            "border_hex": "2D3A54",
            "grid": RGBColor(38, 50, 74),
            "brand": RGBColor(*br),
            "brand_hex": _rgb_hex(br),
            "brand_soft": RGBColor(*br_soft),
            "brand_dark": RGBColor(*br_dark),
            "brand_on_fill": RGBColor(11, 17, 32) if _lum(br) > 165 else RGBColor(255, 255, 255),
            "calm_bar": RGBColor(71, 85, 105),
            "emerald": RGBColor(52, 211, 153),
            "amber": RGBColor(251, 191, 36),
            "rose": RGBColor(251, 113, 133),
            "blue": RGBColor(96, 165, 250),
            "series_colors": [
                RGBColor(*br),
                RGBColor(96, 165, 250),
                RGBColor(251, 191, 36),
                RGBColor(167, 139, 250),
                RGBColor(52, 211, 153),
                RGBColor(251, 113, 133),
            ],
        }

    if tid == "midnight-cobalt":
        bg_t = (248, 250, 252)      # #F8FAFC
        card_t = (255, 255, 255)
        alt_t = (239, 246, 255)     # subtle cobalt tint
        cover_bg_t = (11, 18, 32)   # #0B1220
        cover_card_t = (21, 34, 58)
        border_t = (219, 228, 240)
        ink_t = (11, 18, 32)
        ink_body_t = (41, 53, 72)
        muted_t = (94, 112, 138)
        accent_alt = RGBColor(14, 165, 233)  # #0EA5E9
    elif tid == "forest-editorial":
        bg_t = (248, 247, 242)      # #F8F7F2 warm parchment
        card_t = (255, 255, 255)
        alt_t = (238, 242, 236)
        cover_bg_t = (16, 36, 29)   # #10241D botanical pine
        cover_card_t = (27, 67, 50) # #1B4332 deep forest
        border_t = (218, 222, 211)
        ink_t = (20, 38, 31)
        ink_body_t = (54, 68, 60)
        muted_t = (100, 115, 105)
        accent_alt = RGBColor(27, 67, 50)
    elif tid == "terracotta-warm":
        bg_t = (250, 246, 242)      # #FAF6F2 archival cream
        card_t = (255, 255, 255)
        alt_t = (243, 234, 226)
        cover_bg_t = (35, 25, 23)   # #231917 warm espresso
        cover_card_t = (54, 39, 36)
        border_t = (230, 218, 208)
        ink_t = (31, 29, 28)        # #1F1D1C charcoal
        ink_body_t = (71, 63, 59)
        muted_t = (126, 114, 106)
        accent_alt = RGBColor(140, 62, 42)
    elif tid == "nordic-mono":
        bg_t = (255, 255, 255)      # #FFFFFF gallery white
        card_t = (250, 250, 250)
        alt_t = (244, 244, 245)
        cover_bg_t = (24, 24, 27)   # #18181B
        cover_card_t = (39, 39, 42)
        border_t = (228, 228, 231)
        ink_t = (24, 24, 27)
        ink_body_t = (63, 63, 70)
        muted_t = (113, 113, 122)
        accent_alt = RGBColor(82, 82, 91)    # #52525B
    elif tid == "clean-slate":
        bg_t = (255, 255, 255)
        card_t = (248, 250, 252)
        alt_t = (241, 245, 249)
        cover_bg_t = (15, 23, 42)
        cover_card_t = (30, 41, 59)
        border_t = (226, 232, 240)
        ink_t = (15, 23, 42)
        ink_body_t = (51, 65, 85)
        muted_t = (100, 116, 139)
        accent_alt = RGBColor(30, 58, 138)
    elif tid == "editorial-ivory":
        bg_t = (251, 248, 243)
        card_t = (255, 255, 255)
        alt_t = (244, 240, 232)
        cover_bg_t = (28, 25, 23)
        cover_card_t = (41, 37, 36)
        border_t = (228, 222, 211)
        ink_t = (28, 25, 23)
        ink_body_t = (68, 64, 60)
        muted_t = (120, 113, 108)
        accent_alt = RGBColor(63, 98, 88)
    elif tid == "custom":
        bg_t = tint_rgb(raw_brand, 0.96)
        card_t = (255, 255, 255)
        alt_t = tint_rgb(raw_brand, 0.91)
        cover_bg_t = darken_rgb(raw_brand, 0.30)
        cover_card_t = darken_rgb(raw_brand, 0.42)
        border_t = tint_rgb(raw_brand, 0.80)
        ink_t = (20, 24, 32)
        ink_body_t = (52, 58, 70)
        muted_t = (100, 108, 122)
        accent_alt = RGBColor(*darken_rgb(raw_brand, 0.65))
    else:
        # navy-emerald default
        bg_t = (250, 249, 246)
        card_t = (255, 255, 255)
        alt_t = (243, 242, 237)
        cover_bg_t = (15, 23, 42)
        cover_card_t = (30, 41, 59)
        border_t = (226, 223, 216)
        ink_t = (15, 23, 42)
        ink_body_t = (39, 39, 42)
        muted_t = (100, 116, 139)
        accent_alt = RGBColor(30, 58, 138)

    br = raw_brand
    br_soft = tint_rgb(br, 0.90)
    br_dark = darken_rgb(br, 0.72)
    return {
        "theme_id": tid,
        "is_dark": False,
        "font_major": font_major,
        "font_minor": font_minor,
        "safe_top_in": safe_top_in,
        "safe_bottom_in": safe_bottom_in,
        "bg": RGBColor(*bg_t),
        "cover_bg": RGBColor(*cover_bg_t),
        "cover_card": RGBColor(*cover_card_t),
        "cover_border": RGBColor(*tint_rgb(cover_card_t, 0.18)),
        "cover_ink": RGBColor(255, 255, 255),
        "cover_muted": RGBColor(196, 203, 214),
        "card": RGBColor(*card_t),
        "card_alt": RGBColor(*alt_t),
        "ink": RGBColor(*ink_t),
        "ink_body": RGBColor(*ink_body_t),
        "muted": RGBColor(*muted_t),
        "border": RGBColor(*border_t),
        "border_hex": _rgb_hex(border_t),
        "grid": RGBColor(*tint_rgb(muted_t, 0.72)),
        "brand": RGBColor(*br),
        "brand_hex": _rgb_hex(br),
        "brand_soft": RGBColor(*br_soft),
        "brand_dark": RGBColor(*br_dark),
        "brand_on_fill": RGBColor(255, 255, 255) if _lum(br) < 175 else RGBColor(15, 23, 42),
        "calm_bar": RGBColor(186, 196, 210),
        "emerald": RGBColor(4, 120, 87),
        "amber": RGBColor(180, 83, 9),
        "rose": RGBColor(190, 18, 60),
        "blue": RGBColor(29, 78, 216),
        "series_colors": [
            RGBColor(*br),
            accent_alt,
            RGBColor(100, 116, 139),
            RGBColor(217, 119, 6),
            RGBColor(124, 58, 237),
            RGBColor(225, 29, 72),
        ],
    }


# ---------------------------------------------------------------------------
# Template, Shape, Logo & Text Helpers
# ---------------------------------------------------------------------------

def _clear_existing_slides(prs: Presentation) -> None:
    """Safely clear pre-existing slides from a corporate master `.pptx` template."""
    sld_id_lst = prs.slides._sldIdLst
    for sld_id in list(sld_id_lst):
        r_id = sld_id.get(qn("r:id"))
        if r_id:
            try:
                prs.part.drop_rel(r_id)
            except Exception:
                pass
        sld_id_lst.remove(sld_id)


def _load_presentation(template_path: Path | None) -> tuple[Presentation, bool, dict[str, Any] | None]:
    """Load corporate template `.pptx` if valid, analyze master profile, else return fresh 16:9 Presentation."""
    master_profile: dict[str, Any] | None = None
    if template_path is not None:
        p = Path(template_path)
        if p.is_file() and p.suffix.lower() == ".pptx":
            try:
                raw_bytes = p.read_bytes()
                try:
                    from app.services import pptx_master_analyzer as pma
                    fn = getattr(pma, "analyze_pptx_master", None)
                    if callable(fn):
                        prof = fn(raw_bytes, p.name)
                        if hasattr(prof, "model_dump"):
                            master_profile = prof.model_dump()
                        elif isinstance(prof, dict):
                            master_profile = dict(prof)
                except Exception:
                    master_profile = None
                prs = Presentation(io.BytesIO(raw_bytes))
                _clear_existing_slides(prs)
                prs.slide_width = Inches(SLIDE_W)
                prs.slide_height = Inches(SLIDE_H)
                return prs, True, master_profile
            except Exception:
                pass
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    return prs, False, None


def _get_blank_layout(prs: Presentation):
    """Pick the cleanest blank layout (works cleanly on custom corporate templates)."""
    return min(prs.slide_layouts, key=lambda lay: len(lay.placeholders))


def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(
    slide,
    left,
    top,
    width,
    height,
    fill_rgb: RGBColor,
    border_rgb: RGBColor | None = None,
    border_pt: float = 0.75,
    rounded: bool = True,
    radius: float = 0.025,
):
    stype = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(stype, left, top, width, height)
    if rounded:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_rgb
    if border_rgb is not None:
        shp.line.color.rgb = border_rgb
        shp.line.width = Pt(border_pt)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def _add_oval(slide, left, top, width, height, fill_rgb: RGBColor, border_rgb: RGBColor | None = None, border_pt: float = 1.0):
    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, left, top, width, height)
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_rgb
    if border_rgb is not None:
        shp.line.color.rgb = border_rgb
        shp.line.width = Pt(border_pt)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def _add_text(
    slide,
    left,
    top,
    width,
    height,
    text: str,
    size: float = 11,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = RGBColor(15, 23, 42),
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    line_spacing: float = 1.15,
    font_name: str | None = None,
):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = Pt(2)
    tf.margin_top = tf.margin_bottom = Pt(1)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = str(text or "")
    run.font.name = font_name or FONT_FAMILY
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return box


def _split_bold_lead(text: str) -> tuple[str, str]:
    """Parse '**Bold Lead:** body explanation' into (lead, body)."""
    s = str(text or "").strip()
    m = re.match(r"^\*\*(.+?)\*\*\s*[:\-–—]?\s*(.*)$", s)
    if m:
        lead = m.group(1).strip().rstrip(":")
        rest = m.group(2).strip()
        if rest:
            return f"{lead}: ", rest
        return lead, ""
    # Also handle plain 'Lead Label: longer sentence' when lead is short
    s_clean = s.replace("**", "").replace("`", "")
    return "", s_clean


def _add_rich_bullets(
    slide,
    left,
    top,
    width,
    height,
    bullets: list[str],
    pal: dict[str, Any],
    size: float = 10.5,
    space_after_pt: float = 7.0,
    max_items: int = 6,
    lead_color: RGBColor | None = None,
    body_color: RGBColor | None = None,
) -> Any:
    items = [str(b).strip() for b in (bullets or []) if str(b).strip()][:max_items]
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Pt(2)
    tf.margin_top = tf.margin_bottom = Pt(2)
    lc = lead_color or pal["ink"]
    bc = body_color or pal["ink_body"]
    fn_body = pal.get("font_minor") or FONT_FAMILY

    for idx, raw in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.line_spacing = 1.18
        p.space_after = Pt(space_after_pt)

        # Crisp bullet glyph in brand color
        rb = p.add_run()
        rb.text = "▸  "
        rb.font.name = fn_body
        rb.font.size = Pt(size - 0.5)
        rb.font.bold = True
        rb.font.color.rgb = pal["brand"]

        lead, body = _split_bold_lead(raw)
        if lead:
            rl = p.add_run()
            rl.text = lead
            rl.font.name = fn_body
            rl.font.size = Pt(size)
            rl.font.bold = True
            rl.font.color.rgb = lc
        if body:
            rt = p.add_run()
            rt.text = body.replace("**", "").replace("`", "")
            rt.font.name = fn_body
            rt.font.size = Pt(size)
            rt.font.color.rgb = bc
    return box


def _word_trim(text: str, max_chars: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) <= max_chars:
        return s
    cut = s[:max_chars].rsplit(" ", 1)[0].rstrip(",;:-")
    return f"{cut}…" if cut else f"{s[:max_chars - 1]}…"


def _chunk(items: list[Any], size: int) -> list[list[Any]]:
    if not items:
        return [[]]
    return [items[i : i + size] for i in range(0, len(items), size)]


def _decode_logo_bytes(data_url: str) -> bytes | None:
    s = (data_url or "").strip()
    if not s or not s.startswith("data:image/"):
        return None
    parts = s.split(",", 1)
    if len(parts) != 2:
        return None
    try:
        return base64.b64decode(parts[1])
    except Exception:
        return None


def _fit_cover_image_bytes(img_bytes: bytes, target_w_px: int, target_h_px: int) -> bytes | None:
    """Crop/cover image cleanly to exact aspect ratio using Pillow ImageOps.fit."""
    if not img_bytes:
        return None
    try:
        resample = getattr(PILImage, "Resampling", PILImage).LANCZOS
        with PILImage.open(io.BytesIO(img_bytes)) as im:
            fitted = PILImageOps.fit(im.convert("RGB"), (target_w_px, target_h_px), method=resample)
            out = io.BytesIO()
            fitted.save(out, format="JPEG", quality=88, optimize=True)
            return out.getvalue()
    except Exception:
        return None


def _add_scrim_rect(slide, left, top, width, height, fill_rgb: tuple[int, int, int] = (10, 14, 22), alpha_val: int = 62000) -> None:
    """Add a semi-transparent dark scrim overlay using OOXML `<a:alpha val="62000"/>`."""
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shp.fill.solid()
    shp.fill.fore_color.rgb = RGBColor(*fill_rgb)
    shp.line.fill.background()
    shp.shadow.inherit = False
    try:
        spPr = shp._element.spPr
        solid_fill = spPr.find(qn("a:solidFill"))
        if solid_fill is not None:
            srgb = solid_fill.find(qn("a:srgbClr"))
            if srgb is not None:
                for old in list(srgb):
                    if old.tag == qn("a:alpha"):
                        srgb.remove(old)
                alpha_el = OxmlElement("a:alpha")
                alpha_el.set("val", str(int(alpha_val)))
                srgb.append(alpha_el)
    except Exception:
        pass


def _render_procedural_visual_bytes(pal: dict[str, Any], width_px: int = 1280, height_px: int = 960) -> bytes:
    """Tasteful procedural geometric visual fallback for hero_visual_split when no image is supplied."""
    bg_t = (int(pal["cover_bg"][0]), int(pal["cover_bg"][1]), int(pal["cover_bg"][2]))
    br_t = (int(pal["brand"][0]), int(pal["brand"][1]), int(pal["brand"][2]))
    im = PILImage.new("RGB", (width_px, height_px), bg_t)
    draw = PILImageDraw.Draw(im)
    # Subtle diagonal ambient bands
    for step in range(0, width_px, 6):
        frac = step / max(1, width_px)
        r = int(bg_t[0] + (br_t[0] - bg_t[0]) * 0.28 * (frac ** 1.4))
        g = int(bg_t[1] + (br_t[1] - bg_t[1]) * 0.28 * (frac ** 1.4))
        b = int(bg_t[2] + (br_t[2] - bg_t[2]) * 0.28 * (frac ** 1.4))
        draw.line([(step, 0), (step, height_px)], fill=(r, g, b), width=6)
    # Fine architectural grid lines
    grid_col = (min(255, bg_t[0] + 24), min(255, bg_t[1] + 24), min(255, bg_t[2] + 24))
    for gx in range(0, width_px, 80):
        draw.line([(gx, 0), (gx, height_px)], fill=grid_col, width=1)
    for gy in range(0, height_px, 80):
        draw.line([(0, gy), (width_px, gy)], fill=grid_col, width=1)
    # Concentric editorial rings
    cx, cy = int(width_px * 0.62), int(height_px * 0.46)
    for rad, w in ((380, 3), (275, 2), (180, 2), (96, 4)):
        col = br_t if rad in (275, 96) else tint_rgb(bg_t, 0.22)
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=col, width=w)
    # Ascending data bar motif
    bar_x0 = int(width_px * 0.14)
    for i, bh in enumerate((0.20, 0.30, 0.26, 0.40, 0.52)):
        bx = bar_x0 + i * 74
        by_top = int(height_px * (0.82 - bh))
        by_bot = int(height_px * 0.82)
        col = br_t if i == 4 else tint_rgb(bg_t, 0.18 + i * 0.05)
        draw.rounded_rectangle([bx, by_top, bx + 48, by_bot], radius=8, fill=col)
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=88)
    return out.getvalue()


def _resolve_hero_visual_bytes(ds: DeckSlide, pal: dict[str, Any], allow_fallback: bool = False) -> bytes | None:
    """Decode slide.hero_image_data_url or optionally invoke visual_asset_engine fallback."""
    raw = _decode_logo_bytes(getattr(ds, "hero_image_data_url", "") or "")
    if raw:
        return raw
    if not allow_fallback:
        return None
    try:
        from app.services import visual_asset_engine as vae
        fn = getattr(vae, "generate_or_render_slide_visual", None)
        if callable(fn):
            res = fn(
                title=ds.action_title or "",
                prompt=getattr(ds, "hero_image_prompt", "") or ds.action_title or "",
                style=getattr(ds, "hero_image_style", "cinematic_photo") or "cinematic_photo",
                theme_id=pal.get("theme_id", "navy-emerald"),
                accent_hex=f"#{pal['brand_hex']}",
            )
            if isinstance(res, bytes) and len(res) > 200:
                return res
            if isinstance(res, str):
                dec = _decode_logo_bytes(res)
                if dec:
                    return dec
            if isinstance(res, dict):
                dec = _decode_logo_bytes(str(res.get("data_url") or ""))
                if dec:
                    return dec
    except Exception:
        pass
    return _render_procedural_visual_bytes(pal)


def _add_picture_cover(slide, img_bytes: bytes, left_in: float, top_in: float, width_in: float, height_in: float, target_px: tuple[int, int] = (1440, 1080)) -> bool:
    """Render an image cleanly cropped/covered inside a box using ImageOps.fit."""
    fitted = _fit_cover_image_bytes(img_bytes, target_px[0], target_px[1])
    if not fitted:
        return False
    try:
        slide.shapes.add_picture(io.BytesIO(fitted), Inches(left_in), Inches(top_in), width=Inches(width_in), height=Inches(height_in))
        return True
    except Exception:
        return False


def _add_logo(
    slide,
    logo_bytes: bytes | None,
    left_in: float,
    top_in: float,
    max_w_in: float,
    max_h_in: float,
    right_align: bool = False,
) -> bool:
    """Aspect-ratio-safe Pillow logo placement bounded by BOTH max_w_in and max_h_in."""
    if not logo_bytes:
        return False
    try:
        with PILImage.open(io.BytesIO(logo_bytes)) as im:
            iw, ih = im.size
            if iw <= 0 or ih <= 0:
                return False
            ratio = min(max_w_in / iw, max_h_in / ih)
            fw = iw * ratio
            fh = ih * ratio
            x = (left_in + max_w_in - fw) if right_align else left_in
            y = top_in + (max_h_in - fh) / 2.0
            slide.shapes.add_picture(io.BytesIO(logo_bytes), Inches(x), Inches(y), width=Inches(fw), height=Inches(fh))
            return True
    except Exception:
        return False


def _add_picture_fit(slide, img_bytes: bytes, box_left: float, box_top: float, box_w: float, box_h: float) -> None:
    """Center-fit an image byte buffer inside a bounding box preserving aspect ratio."""
    try:
        with PILImage.open(io.BytesIO(img_bytes)) as im:
            iw, ih = im.size
            if iw <= 0 or ih <= 0:
                return
            ratio = min(box_w / iw, box_h / ih)
            fw, fh = iw * ratio, ih * ratio
            x = box_left + (box_w - fw) / 2.0
            y = box_top + (box_h - fh) / 2.0
            slide.shapes.add_picture(io.BytesIO(img_bytes), Inches(x), Inches(y), width=Inches(fw), height=Inches(fh))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Security & Source Citation Cleaning (Dual-Mode Confidentiality)
# ---------------------------------------------------------------------------

_SQL_LEAK_RE = re.compile(
    r"(?is)\b(?:sql\s*[:\-]|select\s+.+?\s+from\s+|with\s+\w+\s+as\s*\(|group\s+by\s+|duckdb\s+sql\s*[:\-])"
)


def _clean_client_text(text: str, is_internal: bool) -> str:
    txt = str(text or "")
    if is_internal or not txt:
        return txt
    txt = re.sub(r"(?i)\bsql\s*:\s*[^|;\n]*", "", txt)
    txt = re.sub(r"(?i)\bselect\s+.+?\bfrom\s+\S+(?:\s+where\s+[^|;\n]*)?", "", txt)
    txt = re.sub(
        r"(?i)\b(?:quality_score|critique_notes|llm_provider_used|verification_badge|sql_provenance|ai_synthesis|sql_verified|doc_grounded|catalog_grounded)\b\s*[:=]?\s*[^|;\n]*",
        "",
        txt,
    )
    txt = re.sub(r"\s{2,}", " ", txt).strip()
    return txt


def _clean_source_note(note: str, is_internal: bool) -> str:
    txt = re.sub(r"\s+", " ", str(note or "")).strip()
    if not txt:
        return ""
    if is_internal:
        return txt
    # Strip raw SQL snippets or SQL prefixes in client mode
    txt = re.sub(r"(?i)^sql\s*[:\-]\s*", "", txt).strip()
    if _SQL_LEAK_RE.search(txt):
        return "Verified Source Analytics"
    txt = re.sub(r"(?i)\bduckdb\s+verified\s+sql\b", "Verified Data Analytics", txt)
    txt = re.sub(r"(?i)\bduckdb\s+sql\b", "Verified Data", txt)
    txt = re.sub(r"(?i)\bsql\s+verified\b", "Verified Data", txt)
    return _word_trim(txt, 110)


def _apply_speaker_notes(slide, deck_slide: DeckSlide, is_internal: bool, include_notes: bool) -> None:
    """Strictly omit speaker notes in client mode; attach notes + SQL provenance in internal mode."""
    if not is_internal or not include_notes:
        return
    parts: list[str] = []
    if (deck_slide.speaker_notes or "").strip():
        parts.append(deck_slide.speaker_notes.strip())
    if (deck_slide.sql_provenance or "").strip():
        parts.append(f"SQL Provenance: {deck_slide.sql_provenance.strip()}")
    if (deck_slide.verification_badge or "").strip():
        parts.append(f"Verification: {deck_slide.verification_badge}")
    if parts:
        try:
            notes_slide = slide.notes_slide
            notes_slide.notes_text_frame.text = "\n\n".join(parts)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Table XML Helpers (battle-tested from RFP Architect)
# ---------------------------------------------------------------------------

def _clear_table_style(table) -> None:
    """Strip PowerPoint's default blue Office table style XML flags."""
    tblPr = table._tbl.tblPr
    for attr in ("bandRow", "firstRow", "bandCol", "firstCol", "lastRow", "lastCol"):
        tblPr.set(attr, "0")
    for child in list(tblPr):
        if child.tag == qn("a:tableStyleId"):
            tblPr.remove(child)


def _set_cell_borders(
    cell,
    top_hex: str | None = None,
    bottom_hex: str | None = "E2E8F0",
    left_hex: str | None = None,
    right_hex: str | None = None,
    width_emu: int = 6350,
) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for tag, h_col in (("lnL", left_hex), ("lnR", right_hex), ("lnT", top_hex), ("lnB", bottom_hex)):
        for old in list(tcPr):
            if old.tag == qn(f"a:{tag}"):
                tcPr.remove(old)
        ln = OxmlElement(f"a:{tag}")
        if h_col:
            hx = h_col.lstrip("#").upper()
            ln.set("w", str(width_emu))
            ln.set("cap", "flat")
            ln.set("cmpd", "sng")
            ln.set("algn", "ctr")
            sf = OxmlElement("a:solidFill")
            clr = OxmlElement("a:srgbClr")
            clr.set("val", hx)
            sf.append(clr)
            ln.append(sf)
        else:
            ln.set("w", "0")
            ln.append(OxmlElement("a:noFill"))
        tcPr.append(ln)


def _style_cell(
    cell,
    text: str,
    fill_rgb: RGBColor,
    text_rgb: RGBColor,
    size: float = 9.2,
    bold: bool = False,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.MIDDLE,
    pad_lr: float = 7.0,
    pad_tb: float = 5.0,
    bottom_border_hex: str | None = "E2E8F0",
    top_border_hex: str | None = None,
    border_w_emu: int = 6350,
) -> None:
    cell.fill.solid()
    cell.fill.fore_color.rgb = fill_rgb
    cell.vertical_anchor = valign
    cell.margin_left = Pt(pad_lr)
    cell.margin_right = Pt(pad_lr)
    cell.margin_top = Pt(pad_tb)
    cell.margin_bottom = Pt(pad_tb)
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = 1.08
    run = p.add_run()
    run.text = str(text or "")
    run.font.name = FONT_FAMILY
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = text_rgb
    _set_cell_borders(cell, top_hex=top_border_hex, bottom_hex=bottom_border_hex, width_emu=border_w_emu)


def _looks_numeric_cell(val: str) -> bool:
    s = str(val or "").strip()
    if not s or s in {"-", "—", "N/A"}:
        return False
    return bool(re.match(r"^[+\-−]?\s*(?:Rp\.?|IDR|USD|\$|€)?\s*[\d.,]+\s*(?:%|M|B|K|jt|rb|T|x|bps)?$", s, re.IGNORECASE))


def _is_total_row(row: list[str]) -> bool:
    if not row:
        return False
    head = str(row[0] or "").strip().lower()
    return any(head.startswith(kw) for kw in ("total", "grand total", "subtotal", "jumlah", "net ", "dpp", "ppn", "net total"))


def _compute_col_widths(headers: list[str], rows: list[list[str]], total_w_in: float) -> list[float]:
    n = max(1, len(headers))
    weights: list[float] = []
    for ci in range(n):
        max_len = len(str(headers[ci]))
        for r in rows[:20]:
            if ci < len(r):
                max_len = max(max_len, len(str(r[ci])))
        # Cap outliers while rewarding narrative columns
        w = max(8.0, min(44.0, float(max_len)))
        if ci == 0 and n >= 4:
            w = max(w, 14.0)
        weights.append(w)
    s = sum(weights) or float(n)
    raw = [(w / s) * total_w_in for w in weights]
    # Ensure no column gets crushed below 0.72 in
    min_w = min(0.72, total_w_in / n)
    raw = [max(min_w, x) for x in raw]
    scale = total_w_in / sum(raw)
    return [x * scale for x in raw]


# ---------------------------------------------------------------------------
# Native OOXML Chart Builder (Dark-Mode Safe + Highlight Focus + Donut %)
# ---------------------------------------------------------------------------

def _guess_number_format(unit: str, custom_fmt: str) -> str:
    if (custom_fmt or "").strip():
        return custom_fmt.strip()
    u = (unit or "").lower()
    if "%" in u:
        return '0.0"%"'
    if "rp" in u or "idr" in u:
        return '#,##0.0'
    if "$" in u or "usd" in u:
        return '"$"#,##0.0'
    return '#,##0.##'


def _strip_chart_border(chart) -> None:
    cs = chart._chartSpace
    spPr = cs.find(qn("c:spPr"))
    if spPr is None:
        spPr = OxmlElement("c:spPr")
        cs.append(spPr)
    # Remove any fill so chart sits seamlessly on slide card
    for tag in ("a:solidFill", "a:gradFill", "a:noFill"):
        old = spPr.find(qn(tag))
        if old is not None:
            spPr.remove(old)
    spPr.append(OxmlElement("a:noFill"))
    old_ln = spPr.find(qn("a:ln"))
    if old_ln is not None:
        spPr.remove(old_ln)
    no_ln = OxmlElement("a:ln")
    no_ln.append(OxmlElement("a:noFill"))
    spPr.append(no_ln)


def _extract_native_series(ds: DeckSlide) -> tuple[list[str], list[tuple[str, list[float]]]]:
    raw = [pt for pt in (ds.chart_series or []) if isinstance(pt, dict)]
    if not raw:
        return [], []
    labels = [_word_trim(str(pt.get("label") or pt.get("category") or pt.get("name") or ""), 22) for pt in raw]

    def _f(v: Any) -> float:
        try:
            return float(v)
        except (ValueError, TypeError):
            return 0.0

    # Multi-segment dict support
    seg_keys: list[str] = []
    for pt in raw:
        segs = pt.get("segments") or pt.get("values")
        if isinstance(segs, dict):
            for k in segs.keys():
                if str(k) not in seg_keys:
                    seg_keys.append(str(k))
    if seg_keys:
        out = []
        for idx, k in enumerate(seg_keys):
            nm = ds.series_names[idx] if idx < len(ds.series_names) else k
            out.append((nm, [_f((pt.get("segments") or pt.get("values") or {}).get(k, 0.0)) for pt in raw]))
        return labels, out

    s1 = [_f(pt.get("value", 0.0)) for pt in raw]
    has_s2 = any(pt.get("secondary_value") is not None or pt.get("value2") is not None for pt in raw)
    has_s3 = any(pt.get("tertiary_value") is not None or pt.get("value3") is not None for pt in raw)
    names = list(ds.series_names or [])
    n1 = names[0] if len(names) > 0 and names[0] else (ds.chart_unit or "Value")
    out = [(n1, s1)]
    if has_s2:
        n2 = names[1] if len(names) > 1 and names[1] else "Comparison"
        s2 = [_f(pt.get("secondary_value") if pt.get("secondary_value") is not None else pt.get("value2", 0.0)) for pt in raw]
        out.append((n2, s2))
    if has_s3:
        n3 = names[2] if len(names) > 2 and names[2] else "Series 3"
        s3 = [_f(pt.get("tertiary_value") if pt.get("tertiary_value") is not None else pt.get("value3", 0.0)) for pt in raw]
        out.append((n3, s3))
    return labels, out


def _add_native_chart(slide, ds: DeckSlide, left: float, top: float, width: float, height: float, pal: dict[str, Any]) -> bool:
    """Render native OOXML chart for bar, horizontal_bar, stacked_bar, line, area, donut."""
    ctype = (ds.chart_type or "bar").strip().lower()
    if ctype in {"combo", "waterfall", "none"}:
        return False

    labels, series_tuples = _extract_native_series(ds)
    if not labels or not series_tuples:
        return False

    xl_map = {
        "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "horizontal_bar": XL_CHART_TYPE.BAR_CLUSTERED,
        "stacked_bar": XL_CHART_TYPE.COLUMN_STACKED,
        "line": XL_CHART_TYPE.LINE_MARKERS,
        "area": XL_CHART_TYPE.AREA,
        "donut": XL_CHART_TYPE.DOUGHNUT,
    }
    xl_type = xl_map.get(ctype)
    if xl_type is None:
        return False

    try:
        cdata = CategoryChartData()
        cdata.categories = labels
        if ctype == "donut":
            cdata.add_series(series_tuples[0][0], [max(0.0, v) for v in series_tuples[0][1]])
        else:
            for nm, vals in series_tuples:
                cdata.add_series(nm, vals)

        frame = slide.shapes.add_chart(xl_type, Inches(left), Inches(top), Inches(width), Inches(height), cdata)
        chart = frame.chart
        _strip_chart_border(chart)

        # Title
        chart.has_title = bool((ds.chart_title or "").strip())
        if chart.has_title:
            title_txt = ds.chart_title.strip()
            if (ds.chart_unit or "").strip():
                title_txt = f"{title_txt}  ({ds.chart_unit.strip()})"
            chart.chart_title.text_frame.text = title_txt
            for p in chart.chart_title.text_frame.paragraphs:
                for r in p.runs:
                    r.font.name = FONT_FAMILY
                    r.font.size = Pt(11)
                    r.font.bold = True
                    r.font.color.rgb = pal["ink"]

        # Legend
        show_legend = ctype == "donut" or len(series_tuples) > 1
        chart.has_legend = show_legend
        if show_legend:
            chart.legend.include_in_layout = False
            chart.legend.position = XL_LEGEND_POSITION.RIGHT if ctype == "donut" else XL_LEGEND_POSITION.TOP
            chart.legend.font.name = FONT_FAMILY
            chart.legend.font.size = Pt(9)
            chart.legend.font.color.rgb = pal["ink_body"]

        plot = chart.plots[0]
        unit_fmt = _guess_number_format(ds.chart_unit, ds.chart_number_format)
        s_colors: list[RGBColor] = pal["series_colors"]
        hl = (ds.highlight_label or "").strip().lower()

        if ctype in {"bar", "horizontal_bar", "stacked_bar"}:
            plot.gap_width = 85 if len(series_tuples) == 1 else 110
            for si, ser in enumerate(plot.series):
                base_col = s_colors[si % len(s_colors)]
                ser.format.fill.solid()
                ser.format.fill.fore_color.rgb = base_col
                ser.format.line.fill.background()
                # McKinsey highlight focus accent for single-series bar/hbar
                if hl and len(series_tuples) == 1 and ctype in {"bar", "horizontal_bar"}:
                    for pi, lbl in enumerate(labels):
                        pt = ser.points[pi]
                        pt.format.fill.solid()
                        pt.format.fill.fore_color.rgb = pal["brand"] if hl in lbl.lower() else pal["calm_bar"]

            if ctype in {"bar", "horizontal_bar"}:
                plot.has_data_labels = True
                dl = plot.data_labels
                dl.show_value = True
                dl.position = XL_LABEL_POSITION.OUTSIDE_END
                dl.number_format = unit_fmt
                dl.font.name = FONT_FAMILY
                dl.font.size = Pt(8.5)
                dl.font.bold = True
                dl.font.color.rgb = pal["ink"]

        elif ctype == "line":
            for si, ser in enumerate(plot.series):
                col = s_colors[si % len(s_colors)]
                ser.format.line.color.rgb = col
                ser.format.line.width = Pt(2.5)
                ser.marker.style = XL_MARKER_STYLE.CIRCLE
                ser.marker.size = 7
                ser.marker.format.fill.solid()
                ser.marker.format.fill.fore_color.rgb = pal["card"]
                ser.marker.format.line.color.rgb = col
                ser.marker.format.line.width = Pt(1.8)
            plot.has_data_labels = len(series_tuples) <= 2 and len(labels) <= 8
            if plot.has_data_labels:
                dl = plot.data_labels
                dl.show_value = True
                dl.position = XL_LABEL_POSITION.ABOVE
                dl.number_format = unit_fmt
                dl.font.name = FONT_FAMILY
                dl.font.size = Pt(8.2)
                dl.font.bold = True
                dl.font.color.rgb = pal["ink"]

        elif ctype == "area":
            for si, ser in enumerate(plot.series):
                col = s_colors[si % len(s_colors)]
                ser.format.fill.solid()
                ser.format.fill.fore_color.rgb = col
                ser.format.line.color.rgb = col
                ser.format.line.width = Pt(1.2)

        elif ctype == "donut":
            plot.vary_by_categories = True
            ser = plot.series[0]
            for pi, lbl in enumerate(labels):
                pt = ser.points[pi]
                col = s_colors[pi % len(s_colors)]
                if hl and hl not in lbl.lower():
                    col = pal["calm_bar"]
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = col
                pt.format.line.color.rgb = pal["card"]
                pt.format.line.width = Pt(1.5)
            plot.has_data_labels = True
            dl = plot.data_labels
            dl.show_percentage = True
            dl.show_value = False
            dl.show_category_name = False
            dl.number_format = "0%"
            dl.font.name = FONT_FAMILY
            dl.font.size = Pt(8.5)
            dl.font.bold = True
            dl.font.color.rgb = RGBColor(255, 255, 255)

        # Axes styling (proper light colors on corporate-dark!)
        if ctype != "donut":
            cat_ax = chart.category_axis
            cat_ax.tick_labels.font.name = FONT_FAMILY
            cat_ax.tick_labels.font.size = Pt(8.5)
            cat_ax.tick_labels.font.color.rgb = pal["ink_body"]
            cat_ax.format.line.color.rgb = pal["border"]
            cat_ax.has_major_gridlines = False

            val_ax = chart.value_axis
            val_ax.tick_labels.font.name = FONT_FAMILY
            val_ax.tick_labels.font.size = Pt(8.2)
            val_ax.tick_labels.font.color.rgb = pal["muted"]
            val_ax.tick_labels.number_format = unit_fmt
            val_ax.format.line.fill.background()
            val_ax.has_major_gridlines = True
            val_ax.major_gridlines.format.line.color.rgb = pal["grid"]
            val_ax.major_gridlines.format.line.width = Pt(0.5)

        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Slide Chrome Helpers
# ---------------------------------------------------------------------------

def _title_font_size(text: str) -> float:
    ln = len(str(text or ""))
    if ln <= 68:
        return 20.0
    if ln <= 98:
        return 17.5
    return 15.5


def _kpi_font_size(text: str) -> float:
    ln = len(str(text or ""))
    if ln <= 9:
        return 26.0
    if ln <= 15:
        return 20.0
    return 15.5


def _tone_color(tone: str, pal: dict[str, Any]) -> RGBColor:
    t = (tone or "").strip().lower()
    if any(k in t for k in ("emerald", "green", "positive", "good", "win", "high")):
        return pal["emerald"]
    if any(k in t for k in ("amber", "warn", "yellow", "medium", "caution")):
        return pal["amber"]
    if any(k in t for k in ("rose", "red", "risk", "negative", "low", "danger")):
        return pal["rose"]
    if any(k in t for k in ("blue", "info", "sky")):
        return pal["blue"]
    return pal["brand"]


def _add_takeaway_bar(slide, text: str, pal: dict[str, Any]) -> None:
    clean = str(text or "").strip()
    if not clean:
        return
    _add_rect(slide, Inches(MARGIN_X), Inches(TAKEAWAY_Y), Inches(CONTENT_W), Inches(TAKEAWAY_H), pal["brand_soft"], pal["border"], border_pt=0.6, rounded=True, radius=0.025)
    # Inset accent dot/bar inside left edge (not protruding)
    _add_rect(slide, Inches(MARGIN_X + 0.14), Inches(TAKEAWAY_Y + 0.14), Inches(0.06), Inches(TAKEAWAY_H - 0.28), pal["brand"], rounded=False)
    _add_text(slide, Inches(MARGIN_X + 0.30), Inches(TAKEAWAY_Y + 0.06), Inches(1.25), Inches(0.44), "KEY TAKEAWAY", size=7.8, bold=True, color=pal["brand_dark"], valign=MSO_ANCHOR.MIDDLE)
    _add_text(slide, Inches(MARGIN_X + 1.56), Inches(TAKEAWAY_Y + 0.05), Inches(CONTENT_W - 1.78), Inches(0.46), _word_trim(clean.replace("**", ""), 180), size=9.6, bold=True, color=pal["ink"], valign=MSO_ANCHOR.MIDDLE)


def _add_chrome(
    slide,
    ds: DeckSlide,
    deck: DeckProjectRecord,
    pal: dict[str, Any],
    logo_bytes: bytes | None,
    has_template: bool,
    is_internal: bool,
    page_counter_shapes: list[Any],
    title_override: str | None = None,
) -> None:
    if not has_template:
        _set_bg(slide, pal["bg"])
        # Subtle top brand accent bar (skip on corporate master templates)
        _add_rect(slide, Inches(0), Inches(0), Inches(SLIDE_W), Inches(0.07), pal["brand"], rounded=False)

    fn_title = pal.get("font_major") or FONT_FAMILY
    fn_body = pal.get("font_minor") or FONT_FAMILY
    safe_bottom = float(pal.get("safe_bottom_in") or FOOTER_RULE_Y)

    # Kicker / eyebrow
    kicker_txt = _clean_client_text(ds.kicker or f"{ds.slide_number:02d} · INSIGHT", is_internal).upper()
    _add_text(slide, Inches(MARGIN_X), Inches(0.24), Inches(8.8), Inches(0.24), kicker_txt, size=8.3, bold=True, color=pal["brand_dark"], font_name=fn_body)

    # Dynamic Action Title (never collides with y=1.38 divider!)
    raw_title = _clean_client_text(title_override or ds.action_title or deck.title, is_internal)
    t_sz = _title_font_size(raw_title)
    t_w = 10.1 if logo_bytes else 11.2
    _add_text(slide, Inches(MARGIN_X), Inches(0.47), Inches(t_w), Inches(0.82), _word_trim(raw_title, 150), size=t_sz, bold=True, color=pal["ink"], line_spacing=1.08, valign=MSO_ANCHOR.MIDDLE, font_name=fn_title)

    # Optional aspect-safe logo top-right
    if logo_bytes:
        _add_logo(slide, logo_bytes, SLIDE_W - MARGIN_X - 1.95, 0.24, 1.35, 0.48, right_align=True)

    # Crisp divider rule at y=1.38
    _add_rect(slide, Inches(MARGIN_X), Inches(DIVIDER_Y), Inches(CONTENT_W), Inches(0.014), pal["border"], rounded=False)
    # Short brand highlight segment on divider
    _add_rect(slide, Inches(MARGIN_X), Inches(DIVIDER_Y - 0.004), Inches(1.45), Inches(0.024), pal["brand"], rounded=False)

    # Bottom footer rule + brand/customer + source + page number (respects safe_bottom_in)
    f_rule_y = min(FOOTER_RULE_Y, max(6.72, safe_bottom))
    _add_rect(slide, Inches(MARGIN_X), Inches(f_rule_y), Inches(CONTENT_W), Inches(0.010), pal["border"], rounded=False)
    brand_lbl = _clean_client_text((deck.brief.brand_name or deck.brief.customer_name or "DeckArchitect").strip(), is_internal)
    src = _clean_source_note(ds.source_note, is_internal)
    foot_l = f"{brand_lbl}  ·  {_clean_client_text(deck.title, is_internal)}"
    if src:
        foot_l = f"{foot_l}  ·  Source: {src}"
    _add_text(slide, Inches(MARGIN_X), Inches(f_rule_y + 0.06), Inches(9.5), Inches(0.28), _word_trim(foot_l, 130), size=7.8, color=pal["muted"], font_name=fn_body)

    cls_lbl = "INTERNAL" if is_internal else "CONFIDENTIAL"
    cnt_box = _add_text(slide, Inches(SLIDE_W - MARGIN_X - 2.2), Inches(f_rule_y + 0.06), Inches(2.2), Inches(0.28), cls_lbl, size=7.8, bold=True, color=pal["muted"], align=PP_ALIGN.RIGHT, font_name=fn_body)
    page_counter_shapes.append((cnt_box, cls_lbl))


# ---------------------------------------------------------------------------
# Individual Slide Layout Renderers (ALL 13 DECLARED LAYOUTS!)
# ---------------------------------------------------------------------------

def _render_cover(slide, ds: DeckSlide, deck: DeckProjectRecord, pal: dict[str, Any], logo_bytes: bytes | None, has_template: bool, is_internal: bool) -> None:
    fn_title = pal.get("font_major") or FONT_FAMILY
    fn_body = pal.get("font_minor") or FONT_FAMILY
    hero_bytes = _resolve_hero_visual_bytes(ds, pal, allow_fallback=False)
    has_hero = False
    if hero_bytes:
        _set_bg(slide, pal["cover_bg"])
        has_hero = _add_picture_cover(slide, hero_bytes, 0.0, 0.0, SLIDE_W, SLIDE_H, target_px=(1920, 1080))
        if has_hero:
            # Refined translucent dark scrim so white headline typography stays razor-sharp
            cov_t = (int(pal["cover_bg"][0]), int(pal["cover_bg"][1]), int(pal["cover_bg"][2]))
            _add_scrim_rect(slide, Inches(0), Inches(0), Inches(SLIDE_W), Inches(SLIDE_H), fill_rgb=cov_t, alpha_val=62000)
            _add_rect(slide, Inches(0), Inches(0), Inches(0.18), Inches(SLIDE_H), pal["brand"], rounded=False)
    if not has_hero and not has_template:
        _set_bg(slide, pal["cover_bg"])
        _add_rect(slide, Inches(0), Inches(0), Inches(0.18), Inches(SLIDE_H), pal["brand"], rounded=False)

    # Logo top-right
    _add_logo(slide, logo_bytes, SLIDE_W - 0.85 - 2.4, 0.56, 2.4, 0.78, right_align=True)

    # Optional customer_name pill
    y_cursor = 1.05
    cust = _clean_client_text((deck.brief.customer_name or "").strip(), is_internal)
    if cust:
        pw = min(5.4, max(2.2, 0.13 * len(cust) + 0.75))
        _add_rect(slide, Inches(0.85), Inches(y_cursor), Inches(pw), Inches(0.36), pal["cover_card"], pal["brand"], border_pt=0.9, rounded=True, radius=0.40)
        _add_text(slide, Inches(0.95), Inches(y_cursor + 0.03), Inches(pw - 0.2), Inches(0.30), f"PREPARED FOR  ·  {cust.upper()}", size=8.0, bold=True, color=pal["brand"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, font_name=fn_body)
        y_cursor += 0.58
    else:
        kicker = _clean_client_text(ds.kicker or deck.brief.audience or "EXECUTIVE PRESENTATION", is_internal).upper()
        _add_text(slide, Inches(0.85), Inches(y_cursor), Inches(9.2), Inches(0.30), kicker, size=9.8, bold=True, color=pal["brand"], font_name=fn_body)
        y_cursor += 0.44

    # Oversized Title
    title_txt = _clean_client_text(ds.action_title or deck.title, is_internal)
    t_sz = 34.0 if len(title_txt) <= 58 else (28.0 if len(title_txt) <= 92 else 24.0)
    _add_text(slide, Inches(0.85), Inches(y_cursor), Inches(11.3), Inches(1.75), title_txt, size=t_sz, bold=True, color=pal["cover_ink"], line_spacing=1.12, font_name=fn_title)
    y_cursor += 1.65

    # Subtitle
    sub_txt = _clean_client_text(ds.subtitle or deck.brief.core_thesis or deck.brief.goal, is_internal)
    if sub_txt:
        _add_text(slide, Inches(0.85), Inches(y_cursor), Inches(10.6), Inches(0.85), _word_trim(sub_txt, 220), size=14.0, color=pal["cover_muted"], line_spacing=1.22, font_name=fn_body)
        y_cursor += 0.96

    # Hairline brand rule
    _add_rect(slide, Inches(0.85), Inches(y_cursor), Inches(2.2), Inches(0.05), pal["brand"], rounded=False)
    y_cursor += 0.34

    # Optional 3-KPI hero strip
    kpis = (ds.kpi_cards or [])[:3]
    if kpis:
        cw = (11.5 - 0.30 * (len(kpis) - 1)) / len(kpis)
        ky = max(y_cursor, 4.72)
        for i, kc in enumerate(kpis):
            x = 0.85 + i * (cw + 0.30)
            _add_rect(slide, Inches(x), Inches(ky), Inches(cw), Inches(1.42), pal["cover_card"], pal["cover_border"], border_pt=0.8, rounded=True, radius=0.025)
            _add_rect(slide, Inches(x + 0.18), Inches(ky + 0.08), Inches(cw - 0.36), Inches(0.03), pal["brand"], rounded=False)
            _add_text(slide, Inches(x + 0.24), Inches(ky + 0.24), Inches(cw - 0.48), Inches(0.28), _clean_client_text(str(kc.get("label") or ""), is_internal).upper(), size=8.4, bold=True, color=pal["cover_muted"], font_name=fn_body)
            kv = _clean_client_text(str(kc.get("value") or ""), is_internal)
            _add_text(slide, Inches(x + 0.24), Inches(ky + 0.54), Inches(cw - 0.48), Inches(0.56), kv, size=_kpi_font_size(kv) - 2, bold=True, color=pal["brand"] if i == 0 else pal["cover_ink"], font_name=fn_title)
            if kc.get("delta"):
                _add_text(slide, Inches(x + 0.24), Inches(ky + 1.06), Inches(cw - 0.48), Inches(0.26), _clean_client_text(str(kc.get("delta")), is_internal), size=8.5, color=pal["cover_muted"], font_name=fn_body)

    # Presenter / date metadata bar
    meta_parts = []
    if deck.brief.brand_name:
        meta_parts.append(_clean_client_text(deck.brief.brand_name, is_internal))
    if deck.brief.audience:
        meta_parts.append(_clean_client_text(deck.brief.audience, is_internal))
    if deck.updated_at:
        meta_parts.append(deck.updated_at[:10])
    elif deck.created_at:
        meta_parts.append(deck.created_at[:10])
    meta_l = "  ·  ".join(meta_parts) or "Executive Briefing"
    cls = "INTERNAL REVIEW DRAFT" if is_internal else "CONFIDENTIAL · CLIENT PRESENTATION"
    _add_text(slide, Inches(0.85), Inches(6.76), Inches(7.5), Inches(0.32), meta_l, size=9.2, color=pal["cover_muted"], font_name=fn_body)
    _add_text(slide, Inches(8.6), Inches(6.76), Inches(3.88), Inches(0.32), cls, size=8.2, bold=True, color=pal["cover_muted"], align=PP_ALIGN.RIGHT, font_name=fn_body)


def _render_section_divider(slide, ds: DeckSlide, pal: dict[str, Any], logo_bytes: bytes | None, has_template: bool, sec_idx: int, is_internal: bool = False) -> None:
    fn_title = pal.get("font_major") or FONT_FAMILY
    fn_body = pal.get("font_minor") or FONT_FAMILY
    hero_bytes = _resolve_hero_visual_bytes(ds, pal, allow_fallback=False)
    has_hero = False
    if hero_bytes:
        _set_bg(slide, pal["cover_bg"])
        has_hero = _add_picture_cover(slide, hero_bytes, 0.0, 0.0, SLIDE_W, SLIDE_H, target_px=(1920, 1080))
        if has_hero:
            cov_t = (int(pal["cover_bg"][0]), int(pal["cover_bg"][1]), int(pal["cover_bg"][2]))
            _add_scrim_rect(slide, Inches(0), Inches(0), Inches(SLIDE_W), Inches(SLIDE_H), fill_rgb=cov_t, alpha_val=62000)
            _add_rect(slide, Inches(0), Inches(0), Inches(0.18), Inches(SLIDE_H), pal["brand"], rounded=False)
    if not has_hero and not has_template:
        _set_bg(slide, pal["cover_bg"])
        _add_rect(slide, Inches(0), Inches(0), Inches(0.18), Inches(SLIDE_H), pal["brand"], rounded=False)
    _add_logo(slide, logo_bytes, SLIDE_W - 0.85 - 2.0, 0.56, 2.0, 0.64, right_align=True)

    num_txt = f"{sec_idx:02d}"
    _add_text(slide, Inches(0.95), Inches(1.85), Inches(3.0), Inches(1.4), num_txt, size=72, bold=True, color=pal["brand"], font_name=fn_title)
    _add_rect(slide, Inches(0.95), Inches(3.26), Inches(2.0), Inches(0.05), pal["brand"], rounded=False)
    if ds.kicker:
        _add_text(slide, Inches(0.95), Inches(3.52), Inches(10.0), Inches(0.34), _clean_client_text(ds.kicker, is_internal).upper(), size=10.5, bold=True, color=pal["cover_muted"], font_name=fn_body)
    _add_text(slide, Inches(0.95), Inches(3.92), Inches(10.8), Inches(1.35), _clean_client_text(ds.action_title, is_internal), size=30, bold=True, color=pal["cover_ink"], line_spacing=1.14, font_name=fn_title)
    if ds.subtitle:
        _add_text(slide, Inches(0.95), Inches(5.36), Inches(10.2), Inches(0.75), _word_trim(_clean_client_text(ds.subtitle, is_internal), 200), size=13.5, color=pal["cover_muted"], font_name=fn_body)


def _render_kpi_grid(slide, ds: DeckSlide, pal: dict[str, Any]) -> None:
    cards = (ds.kpi_cards or [])[:4]
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    if cards:
        n = len(cards)
        gap = 0.24
        cw = (CONTENT_W - gap * (n - 1)) / n
        ch = 2.25 if ds.bullets else (3.30 if has_takeaway else 3.85)
        cy = BODY_TOP + (0.06 if ds.bullets else 0.35)
        for i, kc in enumerate(cards):
            x = MARGIN_X + i * (cw + gap)
            _add_rect(slide, Inches(x), Inches(cy), Inches(cw), Inches(ch), pal["card"], pal["border"], border_pt=0.8, rounded=True, radius=0.025)
            # Inset crisp top accent bar
            _add_rect(slide, Inches(x + 0.16), Inches(cy + 0.08), Inches(cw - 0.32), Inches(0.04), pal["brand"] if i == 0 else pal["border"], rounded=False)
            _add_text(slide, Inches(x + 0.22), Inches(cy + 0.28), Inches(cw - 0.44), Inches(0.42), str(kc.get("label") or "").upper(), size=8.6, bold=True, color=pal["muted"], line_spacing=1.15)
            val = str(kc.get("value") or "—")
            _add_text(slide, Inches(x + 0.22), Inches(cy + 0.78), Inches(cw - 0.44), Inches(0.70), val, size=_kpi_font_size(val), bold=True, color=pal["brand_dark"] if i == 0 else pal["ink"], valign=MSO_ANCHOR.MIDDLE)
            delta = str(kc.get("delta") or "").strip()
            if delta:
                is_neg = delta.startswith("-") or "turun" in delta.lower() or "drop" in delta.lower() or "down" in delta.lower()
                dc = pal["rose"] if is_neg else pal["emerald"]
                pill_bg = pal["card_alt"] if pal["is_dark"] else tint_rgb((dc[0], dc[1], dc[2]), 0.88)
                _add_rect(slide, Inches(x + 0.22), Inches(cy + ch - 0.56), Inches(cw - 0.44), Inches(0.36), RGBColor(*pill_bg) if isinstance(pill_bg, tuple) else pill_bg, rounded=True, radius=0.28)
                _add_text(slide, Inches(x + 0.30), Inches(cy + ch - 0.54), Inches(cw - 0.60), Inches(0.32), _word_trim(delta, 40), size=8.4, bold=True, color=dc, valign=MSO_ANCHOR.MIDDLE)

    if ds.bullets:
        by = (BODY_TOP + 2.52) if cards else BODY_TOP
        bh = (TAKEAWAY_Y - 0.16 - by) if has_takeaway else (FOOTER_RULE_Y - 0.18 - by)
        _add_rect(slide, Inches(MARGIN_X), Inches(by), Inches(CONTENT_W), Inches(bh), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
        _add_text(slide, Inches(MARGIN_X + 0.26), Inches(by + 0.18), Inches(4.0), Inches(0.24), "KEY DRIVERS & INSIGHTS", size=8.5, bold=True, color=pal["brand_dark"])
        _add_rich_bullets(slide, Inches(MARGIN_X + 0.26), Inches(by + 0.46), Inches(CONTENT_W - 0.52), Inches(bh - 0.58), ds.bullets, pal, size=10.5, space_after_pt=6.5, max_items=5)

    _add_takeaway_bar(slide, ds.takeaway_callout, pal)


def _render_chart_insight(slide, ds: DeckSlide, pal: dict[str, Any]) -> None:
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    body_h = (TAKEAWAY_Y - 0.16 - BODY_TOP) if has_takeaway else (FOOTER_RULE_Y - 0.18 - BODY_TOP)
    chart_w = 7.62
    right_x = MARGIN_X + chart_w + 0.28
    right_w = CONTENT_W - chart_w - 0.28

    has_chart_data = bool(ds.chart_series) and (ds.chart_type or "none") != "none"
    if has_chart_data:
        _add_rect(slide, Inches(MARGIN_X), Inches(BODY_TOP), Inches(chart_w), Inches(body_h), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
        ctype = (ds.chart_type or "bar").strip().lower()
        rendered_native = False
        if ctype not in {"combo", "waterfall"}:
            rendered_native = _add_native_chart(slide, ds, MARGIN_X + 0.14, BODY_TOP + 0.14, chart_w - 0.28, body_h - 0.28, pal)
        if not rendered_native:
            # High-DPI 2x supersampled Pillow consulting chart (combo, waterfall, or safe fallback)
            png_bytes = render_consulting_chart_png(ds, pal, width_px=1440, height_px=820)
            _add_picture_fit(slide, png_bytes, MARGIN_X + 0.14, BODY_TOP + 0.14, chart_w - 0.28, body_h - 0.28)
    else:
        # Clean editorial fallback when chart_type == 'none' or empty series
        _add_rect(slide, Inches(MARGIN_X), Inches(BODY_TOP), Inches(chart_w), Inches(body_h), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
        _add_text(slide, Inches(MARGIN_X + 0.36), Inches(BODY_TOP + 0.36), Inches(chart_w - 0.72), Inches(0.32), (ds.chart_title or "EXECUTIVE NARRATIVE").upper(), size=9.2, bold=True, color=pal["brand_dark"])
        _add_rich_bullets(slide, Inches(MARGIN_X + 0.36), Inches(BODY_TOP + 0.80), Inches(chart_w - 0.72), Inches(body_h - 1.05), ds.bullets, pal, size=11.0, space_after_pt=10.0, max_items=6)

    # Right Insight Panel: optional Hero Metric card + Bold-Lead bullets
    cur_y = BODY_TOP
    if (ds.key_metric_value or "").strip():
        hero_h = 1.38
        _add_rect(slide, Inches(right_x), Inches(cur_y), Inches(right_w), Inches(hero_h), pal["cover_bg"] if not pal["is_dark"] else pal["card_alt"], pal["border"] if pal["is_dark"] else None, border_pt=0.75, rounded=True, radius=0.025)
        _add_rect(slide, Inches(right_x + 0.18), Inches(cur_y + 0.10), Inches(right_w - 0.36), Inches(0.035), pal["brand"], rounded=False)
        _add_text(slide, Inches(right_x + 0.24), Inches(cur_y + 0.24), Inches(right_w - 0.48), Inches(0.28), (ds.key_metric_label or "KEY METRIC").upper(), size=8.4, bold=True, color=pal["cover_muted"])
        kv = ds.key_metric_value.strip()
        _add_text(slide, Inches(right_x + 0.24), Inches(cur_y + 0.56), Inches(right_w - 0.48), Inches(0.64), kv, size=_kpi_font_size(kv), bold=True, color=pal["brand"], valign=MSO_ANCHOR.MIDDLE)
        cur_y += hero_h + 0.22

    panel_h = (BODY_TOP + body_h) - cur_y
    _add_rect(slide, Inches(right_x), Inches(cur_y), Inches(right_w), Inches(panel_h), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
    _add_text(slide, Inches(right_x + 0.24), Inches(cur_y + 0.20), Inches(right_w - 0.48), Inches(0.26), "STRATEGIC IMPLICATIONS", size=8.5, bold=True, color=pal["brand_dark"])
    _add_rich_bullets(slide, Inches(right_x + 0.24), Inches(cur_y + 0.52), Inches(right_w - 0.48), Inches(panel_h - 0.66), ds.bullets, pal, size=10.2, space_after_pt=8.5, max_items=5)

    _add_takeaway_bar(slide, ds.takeaway_callout, pal)


def _render_comparison_split(slide, ds: DeckSlide, pal: dict[str, Any]) -> None:
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    body_h = (TAKEAWAY_Y - 0.16 - BODY_TOP) if has_takeaway else (FOOTER_RULE_Y - 0.18 - BODY_TOP)
    gap = 0.64
    col_w = (CONTENT_W - gap) / 2.0
    left_d = ds.left_column if isinstance(ds.left_column, dict) else {}
    right_d = ds.right_column if isinstance(ds.right_column, dict) else {}

    def _is_rec(col: dict[str, Any]) -> bool:
        if col.get("recommended") or col.get("highlight"):
            return True
        badge = str(col.get("badge") or "").lower()
        return any(k in badge for k in ("recommend", "target", "pilih", "optimal", "after", "to-be"))

    l_rec = _is_rec(left_d)
    r_rec = _is_rec(right_d)
    if not l_rec and not r_rec and right_d:
        # Subtle default accent on right side (To-Be / Option B)
        r_rec = False

    for side_idx, (x, col, is_rec) in enumerate(((MARGIN_X, left_d, l_rec), (MARGIN_X + col_w + gap, right_d, r_rec))):
        bdr = pal["brand"] if is_rec else pal["border"]
        bdr_pt = 1.6 if is_rec else 0.75
        _add_rect(slide, Inches(x), Inches(BODY_TOP), Inches(col_w), Inches(body_h), pal["card"], bdr, border_pt=bdr_pt, rounded=True, radius=0.025)
        _add_rect(slide, Inches(x + 0.18), Inches(BODY_TOP + 0.10), Inches(col_w - 0.36), Inches(0.045), pal["brand"] if is_rec else (pal["muted"] if side_idx == 0 else pal["blue"]), rounded=False)

        badge_txt = str(col.get("badge") or ("RECOMMENDED" if is_rec else ("OPTION A" if side_idx == 0 else "OPTION B"))).upper()
        bw = min(2.3, max(1.15, 0.10 * len(badge_txt) + 0.40))
        _add_rect(slide, Inches(x + 0.28), Inches(BODY_TOP + 0.28), Inches(bw), Inches(0.28), pal["brand"] if is_rec else pal["card_alt"], rounded=True, radius=0.40)
        _add_text(slide, Inches(x + 0.32), Inches(BODY_TOP + 0.30), Inches(bw - 0.08), Inches(0.24), badge_txt, size=7.6, bold=True, color=pal["brand_on_fill"] if is_rec else pal["muted"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

        c_title = str(col.get("title") or ("Current State" if side_idx == 0 else "Proposed State"))
        _add_text(slide, Inches(x + 0.28), Inches(BODY_TOP + 0.68), Inches(col_w - 0.56), Inches(0.46), c_title, size=15.5, bold=True, color=pal["ink"])
        c_sub = str(col.get("subtitle") or "").strip()
        iy = BODY_TOP + 1.18
        if c_sub:
            _add_text(slide, Inches(x + 0.28), Inches(iy), Inches(col_w - 0.56), Inches(0.32), c_sub, size=9.6, color=pal["muted"])
            iy += 0.38
        _add_rect(slide, Inches(x + 0.28), Inches(iy), Inches(col_w - 0.56), Inches(0.012), pal["border"], rounded=False)
        items = [str(it) for it in (col.get("items") or col.get("bullets") or []) if str(it).strip()]
        if not items and ds.bullets:
            half = max(1, len(ds.bullets) // 2)
            items = ds.bullets[:half] if side_idx == 0 else ds.bullets[half:]
        _add_rich_bullets(slide, Inches(x + 0.28), Inches(iy + 0.20), Inches(col_w - 0.56), Inches(BODY_TOP + body_h - iy - 0.32), items, pal, size=10.6, space_after_pt=10.0, max_items=6)

    # Central VS / Arrow badge
    mid_x = MARGIN_X + col_w + (gap - 0.54) / 2.0
    mid_y = BODY_TOP + body_h / 2.0 - 0.27
    _add_oval(slide, Inches(mid_x), Inches(mid_y), Inches(0.54), Inches(0.54), pal["brand"], pal["bg"], border_pt=2.0)
    join_txt = "→" if ("as-is" in str(left_d.get("title", "")).lower() or "current" in str(left_d.get("title", "")).lower() or "sebelum" in str(left_d.get("title", "")).lower()) else "VS"
    _add_text(slide, Inches(mid_x), Inches(mid_y), Inches(0.54), Inches(0.54), join_txt, size=11.0 if join_txt == "VS" else 15.0, bold=True, color=pal["brand_on_fill"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    _add_takeaway_bar(slide, ds.takeaway_callout, pal)


def _render_data_table_pages(
    prs: Presentation,
    blank_layout,
    ds: DeckSlide,
    deck: DeckProjectRecord,
    pal: dict[str, Any],
    logo_bytes: bytes | None,
    has_template: bool,
    is_internal: bool,
    include_notes: bool,
    page_counter_shapes: list[Any],
) -> None:
    headers = [str(h) for h in (ds.table_headers or [])]
    all_rows = [list(r) for r in (ds.table_rows or [])]
    if not headers and all_rows:
        headers = [f"Col {i + 1}" for i in range(len(all_rows[0]))]
    if not headers:
        headers = ["Metric", "Value", "Notes"]
    row_chunks = _chunk(all_rows, 7)
    is_commercial = ds.layout == "commercial_pricing"
    has_takeaway = bool((ds.takeaway_callout or "").strip())

    col_widths = _compute_col_widths(headers, all_rows, CONTENT_W)

    for pi, grp in enumerate(row_chunks, start=1):
        sl = prs.slides.add_slide(blank_layout)
        suffix = f" ({pi}/{len(row_chunks)})" if len(row_chunks) > 1 else ""
        _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes, title_override=(ds.action_title or "") + suffix)

        avail_h = (TAKEAWAY_Y - 0.22 - BODY_TOP) if has_takeaway else (FOOTER_RULE_Y - 0.26 - BODY_TOP)
        n_rows = 1 + max(1, len(grp))
        max_tbl_h = min(avail_h - (0.95 if (ds.bullets and pi == len(row_chunks)) else 0.0), 0.50 + max(1, len(grp)) * 0.54)
        shape = sl.shapes.add_table(n_rows, len(headers), Inches(MARGIN_X), Inches(BODY_TOP + 0.04), Inches(CONTENT_W), Inches(max(1.2, max_tbl_h)))
        tbl = shape.table
        _clear_table_style(tbl)

        for ci, cw in enumerate(col_widths):
            tbl.columns[ci].width = Inches(cw)

        # Detect numeric columns across dataset
        num_cols: set[int] = set()
        for ci in range(len(headers)):
            samples = [str(r[ci]) for r in all_rows[:12] if ci < len(r) and str(r[ci]).strip()]
            if samples and sum(1 for s in samples if _looks_numeric_cell(s)) >= max(1, int(len(samples) * 0.6)):
                num_cols.add(ci)

        # Header row
        hdr_bg = pal["brand"] if is_commercial else (pal["card_alt"] if pal["is_dark"] else pal["cover_bg"])
        hdr_fg = pal["brand_on_fill"] if is_commercial else pal["cover_ink"]
        for ci, h in enumerate(headers):
            al = PP_ALIGN.RIGHT if ci in num_cols else PP_ALIGN.LEFT
            _style_cell(tbl.cell(0, ci), h, hdr_bg, hdr_fg, size=9.2, bold=True, align=al, bottom_border_hex=pal["brand_hex"], border_w_emu=12700)

        # Body rows
        if grp:
            for ri, row in enumerate(grp, start=1):
                tot = _is_total_row(row) or (is_commercial and pi == len(row_chunks) and ri == len(grp) and "total" in " ".join(str(x).lower() for x in row[:2]))
                bg = pal["brand_soft"] if tot else (pal["card"] if ri % 2 == 1 else pal["card_alt"])
                top_b = pal["brand_hex"] if tot else None
                bot_b = pal["brand_hex"] if tot else pal["border_hex"]
                for ci in range(len(headers)):
                    val = str(row[ci]) if ci < len(row) else ""
                    al = PP_ALIGN.RIGHT if (ci in num_cols or _looks_numeric_cell(val)) else PP_ALIGN.LEFT
                    tc = pal["brand_dark"] if tot else (pal["ink"] if (ci == 0 or tot or al == PP_ALIGN.RIGHT) else pal["ink_body"])
                    _style_cell(tbl.cell(ri, ci), val, bg, tc, size=9.0 if not tot else 9.4, bold=(tot or ci == 0), align=al, top_border_hex=top_b, bottom_border_hex=bot_b, border_w_emu=9525 if tot else 6350)
        else:
            tbl.cell(1, 0).merge(tbl.cell(1, len(headers) - 1))
            _style_cell(tbl.cell(1, 0), "No tabular rows provided", pal["card"], pal["muted"], size=9.2, align=PP_ALIGN.CENTER, bottom_border_hex=pal["border_hex"])

        # Compact footnote bullets on last page if space permits
        if ds.bullets and pi == len(row_chunks):
            by = BODY_TOP + 0.04 + max_tbl_h + 0.22
            bh = (TAKEAWAY_Y - 0.14 - by) if has_takeaway else (FOOTER_RULE_Y - 0.16 - by)
            if bh >= 0.72:
                _add_rich_bullets(sl, Inches(MARGIN_X), Inches(by), Inches(CONTENT_W), Inches(bh), ds.bullets, pal, size=9.4, space_after_pt=4.0, max_items=3)

        _add_takeaway_bar(sl, ds.takeaway_callout, pal)
        _apply_speaker_notes(sl, ds, is_internal, include_notes)


def _render_process_chevron(slide, ds: DeckSlide, pal: dict[str, Any]) -> None:
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    steps = list(ds.process_steps or [])
    if not steps and ds.timeline_items:
        steps = [{"step": str(i + 1), "title": t.get("phase", ""), "detail": t.get("milestone", ""), "owner": t.get("owner", "")} for i, t in enumerate(ds.timeline_items)]
    if not steps and ds.bullets:
        steps = [{"step": str(i + 1), "title": f"Step {i + 1}", "detail": b, "owner": ""} for i, b in enumerate(ds.bullets[:5])]
    steps = steps[:6]
    if not steps:
        _render_kpi_grid(slide, ds, pal)
        return

    n = len(steps)
    gap = 0.08
    sw = (CONTENT_W - gap * (n - 1)) / n
    chev_y = BODY_TOP + 0.22
    chev_h = 0.92
    card_y = chev_y + chev_h + 0.26
    card_h = (TAKEAWAY_Y - 0.18 - card_y) if has_takeaway else (FOOTER_RULE_Y - 0.22 - card_y)

    for i, st in enumerate(steps):
        x = MARGIN_X + i * (sw + gap)
        shp_type = MSO_SHAPE.PENTAGON if i == 0 else MSO_SHAPE.CHEVRON
        chev = slide.shapes.add_shape(shp_type, Inches(x), Inches(chev_y), Inches(sw), Inches(chev_h))
        try:
            chev.adjustments[0] = 0.18
        except Exception:
            pass
        fill_c = pal["brand"] if i == 0 else (pal["cover_bg"] if (not pal["is_dark"] and i % 2 == 1) else (pal["brand_dark"] if not pal["is_dark"] else pal["card_alt"]))
        chev.fill.solid()
        chev.fill.fore_color.rgb = fill_c
        chev.line.color.rgb = pal["brand"] if (pal["is_dark"] and i > 0) else pal["bg"]
        chev.line.width = Pt(1.0)
        chev.shadow.inherit = False

        num_lbl = str(st.get("step") or f"{i + 1:02d}")
        if len(num_lbl) == 1 and num_lbl.isdigit():
            num_lbl = f"0{num_lbl}"
        t_lbl = _word_trim(str(st.get("title") or st.get("phase") or f"Phase {i + 1}"), 28)
        pad_l = 0.16 if i == 0 else 0.28
        _add_text(slide, Inches(x + pad_l), Inches(chev_y + 0.14), Inches(sw - pad_l - 0.18), Inches(0.24), f"STEP {num_lbl}", size=7.8, bold=True, color=pal["brand_on_fill"] if i == 0 else pal["brand"], align=PP_ALIGN.CENTER)
        _add_text(slide, Inches(x + pad_l), Inches(chev_y + 0.38), Inches(sw - pad_l - 0.18), Inches(0.42), t_lbl, size=10.5, bold=True, color=pal["brand_on_fill"] if i == 0 else pal["cover_ink"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

        # Detail card underneath
        _add_rect(slide, Inches(x), Inches(card_y), Inches(sw), Inches(card_h), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
        _add_rect(slide, Inches(x + 0.14), Inches(card_y + 0.08), Inches(sw - 0.28), Inches(0.035), pal["brand"] if i == 0 else pal["border"], rounded=False)
        detail = str(st.get("detail") or st.get("description") or st.get("milestone") or "").strip()
        _add_text(slide, Inches(x + 0.18), Inches(card_y + 0.26), Inches(sw - 0.36), Inches(card_h - 0.84), detail, size=9.8, color=pal["ink_body"], line_spacing=1.22)
        owner = str(st.get("owner") or "").strip()
        if owner:
            _add_rect(slide, Inches(x + 0.18), Inches(card_y + card_h - 0.48), Inches(sw - 0.36), Inches(0.32), pal["card_alt"], rounded=True, radius=0.32)
            _add_text(slide, Inches(x + 0.24), Inches(card_y + card_h - 0.46), Inches(sw - 0.48), Inches(0.28), _word_trim(owner, 28), size=8.0, bold=True, color=pal["brand_dark"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    _add_takeaway_bar(slide, ds.takeaway_callout, pal)


def _render_architecture_diagram(slide, ds: DeckSlide, pal: dict[str, Any]) -> None:
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    has_notes = bool(ds.bullets or ds.process_steps)
    bottom_limit = (TAKEAWAY_Y - 0.16) if has_takeaway else (FOOTER_RULE_Y - 0.18)
    diag_h = (bottom_limit - BODY_TOP - 1.56) if has_notes else (bottom_limit - BODY_TOP)

    # Outer diagram frame
    _add_rect(slide, Inches(MARGIN_X), Inches(BODY_TOP), Inches(CONTENT_W), Inches(diag_h), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
    bg_t = (int(pal["card"][0]), int(pal["card"][1]), int(pal["card"][2]))
    png_bytes = render_mermaid_diagram_png(
        ds.mermaid_diagram or "",
        accent_hex=f"#{pal['brand_hex']}",
        bg_rgb=bg_t,
        dark_mode=pal["is_dark"],
        width_px=1600,
        height_px=760,
    )
    _add_picture_fit(slide, png_bytes, MARGIN_X + 0.12, BODY_TOP + 0.10, CONTENT_W - 0.24, diag_h - 0.20)

    # Architectural pillar summary strip underneath
    if has_notes:
        ny = BODY_TOP + diag_h + 0.18
        nh = bottom_limit - ny
        if ds.process_steps:
            pillars = ds.process_steps[:4]
            pw = (CONTENT_W - 0.22 * (len(pillars) - 1)) / len(pillars)
            for i, p in enumerate(pillars):
                px = MARGIN_X + i * (pw + 0.22)
                _add_rect(slide, Inches(px), Inches(ny), Inches(pw), Inches(nh), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
                _add_rect(slide, Inches(px + 0.14), Inches(ny + 0.08), Inches(pw - 0.28), Inches(0.03), pal["brand"], rounded=False)
                _add_text(slide, Inches(px + 0.18), Inches(ny + 0.18), Inches(pw - 0.36), Inches(0.28), _word_trim(str(p.get("title") or f"Pillar {i + 1}"), 36), size=9.6, bold=True, color=pal["ink"])
                _add_text(slide, Inches(px + 0.18), Inches(ny + 0.48), Inches(pw - 0.36), Inches(nh - 0.58), _word_trim(str(p.get("detail") or ""), 130), size=8.6, color=pal["muted"], line_spacing=1.15)
        else:
            b_items = ds.bullets[:4]
            pw = (CONTENT_W - 0.22 * (len(b_items) - 1)) / len(b_items)
            for i, b in enumerate(b_items):
                px = MARGIN_X + i * (pw + 0.22)
                _add_rect(slide, Inches(px), Inches(ny), Inches(pw), Inches(nh), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
                _add_rect(slide, Inches(px + 0.14), Inches(ny + 0.08), Inches(pw - 0.28), Inches(0.03), pal["brand"], rounded=False)
                lead, body = _split_bold_lead(b)
                _add_text(slide, Inches(px + 0.18), Inches(ny + 0.18), Inches(pw - 0.36), Inches(nh - 0.28), f"{lead}{body}" if lead else b, size=8.8, color=pal["ink_body"], line_spacing=1.16)

    _add_takeaway_bar(slide, ds.takeaway_callout, pal)


def _render_timeline_roadmap(slide, ds: DeckSlide, pal: dict[str, Any]) -> None:
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    items = list(ds.timeline_items or [])[:5]
    if not items and ds.process_steps:
        items = [{"phase": s.get("title", f"Phase {i + 1}"), "owner": s.get("owner", ""), "milestone": s.get("detail", "")} for i, s in enumerate(ds.process_steps[:5])]
    if not items:
        _render_executive_takeaways(slide, ds, pal)
        return

    n = len(items)
    gap = 0.24
    cw = (CONTENT_W - gap * (n - 1)) / n
    spine_y = BODY_TOP + 0.72
    # Horizontal milestone spine line
    first_cx = MARGIN_X + cw / 2.0
    last_cx = MARGIN_X + (n - 1) * (cw + gap) + cw / 2.0
    _add_rect(slide, Inches(first_cx), Inches(spine_y - 0.025), Inches(max(0.1, last_cx - first_cx)), Inches(0.05), pal["brand"], rounded=False)

    card_y = spine_y + 0.48
    card_h = (TAKEAWAY_Y - 0.18 - card_y) if has_takeaway else (FOOTER_RULE_Y - 0.24 - card_y)

    for i, it in enumerate(items):
        x = MARGIN_X + i * (cw + gap)
        cx = x + cw / 2.0

        # Duration / phase badge above node
        phase_lbl = str(it.get("phase") or f"Phase {i + 1}").strip()
        dur_lbl = str(it.get("duration") or "").strip()
        top_lbl = f"{phase_lbl} · {dur_lbl}" if dur_lbl else phase_lbl
        _add_text(slide, Inches(x + 0.06), Inches(BODY_TOP + 0.08), Inches(cw - 0.12), Inches(0.32), _word_trim(top_lbl.upper(), 28), size=8.6, bold=True, color=pal["brand_dark"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.BOTTOM)

        # Circular phase node on spine
        nr = 0.46
        _add_oval(slide, Inches(cx - nr / 2), Inches(spine_y - nr / 2), Inches(nr), Inches(nr), pal["brand"] if i == 0 else pal["card"], pal["brand"], border_pt=2.2)
        _add_text(slide, Inches(cx - nr / 2), Inches(spine_y - nr / 2), Inches(nr), Inches(nr), f"{i + 1:02d}", size=10.0, bold=True, color=pal["brand_on_fill"] if i == 0 else pal["brand_dark"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

        # Milestone card below spine
        _add_rect(slide, Inches(x), Inches(card_y), Inches(cw), Inches(card_h), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
        _add_rect(slide, Inches(x + 0.16), Inches(card_y + 0.08), Inches(cw - 0.32), Inches(0.035), pal["brand"] if i == 0 else pal["border"], rounded=False)
        _add_text(slide, Inches(x + 0.22), Inches(card_y + 0.26), Inches(cw - 0.44), Inches(0.46), _word_trim(phase_lbl, 44), size=12.5, bold=True, color=pal["ink"])
        owner = str(it.get("owner") or "").strip()
        if owner:
            _add_text(slide, Inches(x + 0.22), Inches(card_y + 0.72), Inches(cw - 0.44), Inches(0.28), f"Owner: {owner}", size=8.6, bold=True, color=pal["muted"])
        _add_rect(slide, Inches(x + 0.22), Inches(card_y + 1.04), Inches(cw - 0.44), Inches(0.012), pal["border"], rounded=False)
        ms = str(it.get("milestone") or it.get("deliverable") or "").strip()
        _add_text(slide, Inches(x + 0.22), Inches(card_y + 1.18), Inches(cw - 0.44), Inches(card_h - 1.40), ms, size=10.0, color=pal["ink_body"], line_spacing=1.22)

    _add_takeaway_bar(slide, ds.takeaway_callout, pal)


def _render_matrix_2x2(slide, ds: DeckSlide, pal: dict[str, Any]) -> None:
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    body_h = (TAKEAWAY_Y - 0.18 - BODY_TOP) if has_takeaway else (FOOTER_RULE_Y - 0.20 - BODY_TOP)
    quads = list(ds.matrix_quadrants or [])[:4]
    while len(quads) < 4:
        defaults = [
            {"title": "Quick Wins", "tone": "emerald", "bullets": []},
            {"title": "Major Strategic Bets", "tone": "blue", "bullets": []},
            {"title": "Fill-Ins", "tone": "slate", "bullets": []},
            {"title": "Deprioritize / Monitor", "tone": "amber", "bullets": []},
        ]
        quads.append(defaults[len(quads)])

    gap = 0.24
    qw = (CONTENT_W - gap) / 2.0
    qh = (body_h - gap) / 2.0

    # Subtle axis crosshair lines in center gap
    mid_x = MARGIN_X + qw + gap / 2.0
    mid_y = BODY_TOP + qh + gap / 2.0
    _add_rect(slide, Inches(mid_x - 0.01), Inches(BODY_TOP), Inches(0.02), Inches(body_h), pal["border"], rounded=False)
    _add_rect(slide, Inches(MARGIN_X), Inches(mid_y - 0.01), Inches(CONTENT_W), Inches(0.02), pal["border"], rounded=False)

    for idx, q in enumerate(quads):
        col = idx % 2
        row = idx // 2
        x = MARGIN_X + col * (qw + gap)
        y = BODY_TOP + row * (qh + gap)
        tc = _tone_color(str(q.get("tone") or ""), pal)
        _add_rect(slide, Inches(x), Inches(y), Inches(qw), Inches(qh), pal["card"], pal["border"], border_pt=0.8, rounded=True, radius=0.025)
        _add_rect(slide, Inches(x + 0.16), Inches(y + 0.08), Inches(qw - 0.32), Inches(0.04), tc, rounded=False)
        # Tone indicator dot
        _add_oval(slide, Inches(x + 0.24), Inches(y + 0.27), Inches(0.16), Inches(0.16), tc)
        q_title = str(q.get("title") or q.get("quadrant") or f"Quadrant {idx + 1}")
        _add_text(slide, Inches(x + 0.50), Inches(y + 0.20), Inches(qw - 0.78), Inches(0.32), q_title, size=11.5, bold=True, color=pal["ink"], valign=MSO_ANCHOR.MIDDLE)
        if q.get("quadrant") and q.get("title") and str(q.get("quadrant")) != str(q.get("title")):
            _add_text(slide, Inches(x + qw - 2.1), Inches(y + 0.22), Inches(1.85), Inches(0.26), str(q.get("quadrant")).upper(), size=7.6, bold=True, color=pal["muted"], align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)
        q_bullets = [str(b) for b in (q.get("bullets") or q.get("items") or []) if str(b).strip()]
        if not q_bullets and idx < len(ds.bullets):
            q_bullets = [ds.bullets[idx]]
        _add_rich_bullets(slide, Inches(x + 0.24), Inches(y + 0.62), Inches(qw - 0.48), Inches(qh - 0.74), q_bullets, pal, size=9.6, space_after_pt=5.5, max_items=4)

    _add_takeaway_bar(slide, ds.takeaway_callout, pal)


def _render_executive_takeaways(slide, ds: DeckSlide, pal: dict[str, Any]) -> None:
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    body_h = (TAKEAWAY_Y - 0.16 - BODY_TOP) if has_takeaway else (FOOTER_RULE_Y - 0.20 - BODY_TOP)
    decisions = list(ds.decision_items or [])[:4]

    if decisions:
        n = len(decisions)
        gap = 0.18
        # Optional left hero summary strip when key_metric_value set
        left_w = 3.15 if (ds.key_metric_value or "").strip() else 0.0
        if left_w > 0:
            _add_rect(slide, Inches(MARGIN_X), Inches(BODY_TOP), Inches(left_w), Inches(body_h), pal["cover_bg"] if not pal["is_dark"] else pal["card_alt"], pal["border"] if pal["is_dark"] else None, rounded=True, radius=0.025)
            _add_rect(slide, Inches(MARGIN_X + 0.20), Inches(BODY_TOP + 0.14), Inches(left_w - 0.40), Inches(0.045), pal["brand"], rounded=False)
            _add_text(slide, Inches(MARGIN_X + 0.26), Inches(BODY_TOP + 0.42), Inches(left_w - 0.52), Inches(0.32), (ds.key_metric_label or "EXPECTED IMPACT").upper(), size=8.6, bold=True, color=pal["cover_muted"])
            kv = ds.key_metric_value.strip()
            _add_text(slide, Inches(MARGIN_X + 0.26), Inches(BODY_TOP + 0.80), Inches(left_w - 0.52), Inches(0.95), kv, size=_kpi_font_size(kv) + 2, bold=True, color=pal["brand"], valign=MSO_ANCHOR.MIDDLE)
            if ds.subtitle:
                _add_text(slide, Inches(MARGIN_X + 0.26), Inches(BODY_TOP + 1.92), Inches(left_w - 0.52), Inches(body_h - 2.2), _word_trim(ds.subtitle, 190), size=9.8, color=pal["cover_muted"], line_spacing=1.22)

        list_x = MARGIN_X + (left_w + 0.28 if left_w > 0 else 0.0)
        list_w = CONTENT_W - (left_w + 0.28 if left_w > 0 else 0.0)
        ch = (body_h - gap * (n - 1)) / n

        for i, d in enumerate(decisions):
            y = BODY_TOP + i * (ch + gap)
            _add_rect(slide, Inches(list_x), Inches(y), Inches(list_w), Inches(ch), pal["card"], pal["border"], border_pt=0.8, rounded=True, radius=0.025)
            _add_rect(slide, Inches(list_x + 0.14), Inches(y + 0.14), Inches(0.06), Inches(ch - 0.28), pal["brand"], rounded=False)
            _add_text(slide, Inches(list_x + 0.34), Inches(y + 0.12), Inches(0.62), Inches(ch - 0.24), f"{i + 1:02d}", size=20.0, bold=True, color=pal["brand"], valign=MSO_ANCHOR.MIDDLE)
            title_txt = str(d.get("title") or d.get("action") or f"Decision {i + 1}")
            _add_text(slide, Inches(list_x + 1.02), Inches(y + 0.14), Inches(list_w - 4.10), Inches(ch - 0.28), title_txt, size=11.0, bold=True, color=pal["ink"], valign=MSO_ANCHOR.MIDDLE, line_spacing=1.18)

            # Owner, Timeline & Impact badges right side
            bx = list_x + list_w - 2.95
            owner = str(d.get("owner") or "").strip()
            timeline = str(d.get("timeline") or "").strip()
            impact = str(d.get("impact") or "").strip()
            badge_lines = []
            if impact:
                badge_lines.append(("IMPACT", impact, pal["brand_dark"]))
            if owner:
                badge_lines.append(("OWNER", owner, pal["ink_body"]))
            if timeline:
                badge_lines.append(("WHEN", timeline, pal["muted"]))
            by_cur = y + max(0.10, (ch - 0.24 * len(badge_lines)) / 2.0)
            for bl, bv, bc in badge_lines:
                _add_text(slide, Inches(bx), Inches(by_cur), Inches(2.74), Inches(0.22), f"{bl}: {_word_trim(bv, 26)}", size=8.0, bold=(bl == "IMPACT"), color=bc, align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)
                by_cur += 0.24
    else:
        # Clean fallback: Hero metric card on left + numbered action bullets on right
        left_w = 3.65
        _add_rect(slide, Inches(MARGIN_X), Inches(BODY_TOP), Inches(left_w), Inches(body_h), pal["cover_bg"] if not pal["is_dark"] else pal["card_alt"], pal["border"] if pal["is_dark"] else None, rounded=True, radius=0.025)
        _add_rect(slide, Inches(MARGIN_X + 0.20), Inches(BODY_TOP + 0.14), Inches(left_w - 0.40), Inches(0.045), pal["brand"], rounded=False)
        _add_text(slide, Inches(MARGIN_X + 0.28), Inches(BODY_TOP + 0.56), Inches(left_w - 0.56), Inches(0.32), (ds.key_metric_label or "STRATEGIC TARGET").upper(), size=8.8, bold=True, color=pal["cover_muted"])
        kv = (ds.key_metric_value or "ACTION READY").strip()
        _add_text(slide, Inches(MARGIN_X + 0.28), Inches(BODY_TOP + 0.96), Inches(left_w - 0.56), Inches(1.10), kv, size=_kpi_font_size(kv) + 2, bold=True, color=pal["brand"], valign=MSO_ANCHOR.MIDDLE)
        if ds.subtitle:
            _add_text(slide, Inches(MARGIN_X + 0.28), Inches(BODY_TOP + 2.25), Inches(left_w - 0.56), Inches(body_h - 2.55), _word_trim(ds.subtitle, 210), size=10.2, color=pal["cover_muted"], line_spacing=1.22)

        rx = MARGIN_X + left_w + 0.30
        rw = CONTENT_W - left_w - 0.30
        items = (ds.bullets or ["Confirm next-step owner and decision timeline."])[:4]
        gap = 0.20
        ch = (body_h - gap * (len(items) - 1)) / len(items)
        for i, b in enumerate(items):
            y = BODY_TOP + i * (ch + gap)
            _add_rect(slide, Inches(rx), Inches(y), Inches(rw), Inches(ch), pal["card"], pal["border"], border_pt=0.8, rounded=True, radius=0.025)
            _add_text(slide, Inches(rx + 0.26), Inches(y + 0.12), Inches(0.58), Inches(ch - 0.24), f"{i + 1:02d}", size=18.0, bold=True, color=pal["brand"], valign=MSO_ANCHOR.MIDDLE)
            lead, body = _split_bold_lead(b)
            txt = f"{lead}{body}" if lead else b
            _add_text(slide, Inches(rx + 0.94), Inches(y + 0.12), Inches(rw - 1.22), Inches(ch - 0.24), txt, size=10.8, color=pal["ink"], valign=MSO_ANCHOR.MIDDLE, line_spacing=1.20)

    _add_takeaway_bar(slide, ds.takeaway_callout, pal)


# ---------------------------------------------------------------------------
# v3.0 New Customer-Facing Layouts (17 Total!)
# ---------------------------------------------------------------------------

def _render_hero_visual_split(slide, ds: DeckSlide, pal: dict[str, Any], is_internal: bool = False) -> None:
    """52% editorial image frame + caption pill; 48% kicker, action title, 3 bold-lead pillars, optional hero metric."""
    fn_title = pal.get("font_major") or FONT_FAMILY
    fn_body = pal.get("font_minor") or FONT_FAMILY
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    body_top = max(BODY_TOP, float(pal.get("safe_top_in") or BODY_TOP))
    safe_bot = min(FOOTER_RULE_Y, max(6.72, float(pal.get("safe_bottom_in") or FOOTER_RULE_Y)))
    body_h = (TAKEAWAY_Y - 0.16 - body_top) if has_takeaway else (safe_bot - 0.22 - body_top)

    gap = 0.34
    img_w = (CONTENT_W - gap) * 0.52
    txt_x = MARGIN_X + img_w + gap
    txt_w = CONTENT_W - img_w - gap

    # Left 52% crisp editorial image frame
    _add_rect(slide, Inches(MARGIN_X), Inches(body_top), Inches(img_w), Inches(body_h), pal["card"], pal["border"], border_pt=0.8, rounded=True, radius=0.025)
    vis_bytes = _resolve_hero_visual_bytes(ds, pal, allow_fallback=True)
    if vis_bytes:
        _add_picture_cover(slide, vis_bytes, MARGIN_X + 0.05, body_top + 0.05, img_w - 0.10, body_h - 0.10, target_px=(1280, 960))
    # Subtle brand accent rail inside frame top
    _add_rect(slide, Inches(MARGIN_X + 0.18), Inches(body_top + 0.12), Inches(1.10), Inches(0.045), pal["brand"], rounded=False)

    # Optional floating visual_caption pill
    cap = _clean_client_text((getattr(ds, "visual_caption", "") or "").strip(), is_internal)
    if cap:
        pill_w = min(img_w - 0.44, max(1.8, 0.095 * len(cap) + 0.45))
        _add_rect(slide, Inches(MARGIN_X + 0.22), Inches(body_top + body_h - 0.56), Inches(pill_w), Inches(0.36), pal["cover_bg"], pal["brand"], border_pt=0.8, rounded=True, radius=0.40)
        _add_text(slide, Inches(MARGIN_X + 0.32), Inches(body_top + body_h - 0.54), Inches(pill_w - 0.20), Inches(0.32), _word_trim(cap, 60), size=8.0, bold=True, color=pal["cover_ink"], valign=MSO_ANCHOR.MIDDLE, font_name=fn_body)

    # Right 48% editorial narrative column
    cur_y = body_top + 0.08
    kicker_txt = _clean_client_text(ds.kicker or "STRATEGIC SPOTLIGHT", is_internal).upper()
    _add_text(slide, Inches(txt_x), Inches(cur_y), Inches(txt_w), Inches(0.26), kicker_txt, size=8.6, bold=True, color=pal["brand_dark"], font_name=fn_body)
    cur_y += 0.30

    headline = _clean_client_text(ds.subtitle or ds.action_title, is_internal)
    _add_text(slide, Inches(txt_x), Inches(cur_y), Inches(txt_w), Inches(0.95), _word_trim(headline, 130), size=16.5 if len(headline) <= 72 else 14.0, bold=True, color=pal["ink"], line_spacing=1.15, font_name=fn_title)
    cur_y += 0.98
    _add_rect(slide, Inches(txt_x), Inches(cur_y), Inches(1.25), Inches(0.04), pal["brand"], rounded=False)
    cur_y += 0.22

    # Optional hero key metric badge
    kv = _clean_client_text((ds.key_metric_value or "").strip(), is_internal)
    if kv:
        badge_h = 0.86
        _add_rect(slide, Inches(txt_x), Inches(cur_y), Inches(txt_w), Inches(badge_h), pal["brand_soft"], pal["brand"], border_pt=0.9, rounded=True, radius=0.04)
        _add_text(slide, Inches(txt_x + 0.22), Inches(cur_y + 0.14), Inches(txt_w - 0.44), Inches(0.22), _clean_client_text(ds.key_metric_label or "HEADLINE IMPACT", is_internal).upper(), size=7.8, bold=True, color=pal["brand_dark"], font_name=fn_body)
        _add_text(slide, Inches(txt_x + 0.22), Inches(cur_y + 0.34), Inches(txt_w - 0.44), Inches(0.42), kv, size=_kpi_font_size(kv) - 2, bold=True, color=pal["ink"], valign=MSO_ANCHOR.MIDDLE, font_name=fn_title)
        cur_y += badge_h + 0.22

    # Up to 3 bold-lead value pillars
    pillars = [_clean_client_text(b, is_internal) for b in (ds.bullets or []) if str(b).strip()][:3]
    if pillars:
        rem_h = max(0.8, (body_top + body_h) - cur_y)
        p_gap = 0.14
        p_h = min(0.95, (rem_h - p_gap * (len(pillars) - 1)) / len(pillars))
        for i, raw_p in enumerate(pillars):
            py = cur_y + i * (p_h + p_gap)
            _add_rect(slide, Inches(txt_x), Inches(py), Inches(txt_w), Inches(p_h), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.03)
            _add_rect(slide, Inches(txt_x + 0.12), Inches(py + 0.12), Inches(0.055), Inches(p_h - 0.24), pal["brand"], rounded=False)
            lead, body = _split_bold_lead(raw_p)
            display_txt = f"{lead}{body}" if lead else raw_p
            _add_text(slide, Inches(txt_x + 0.28), Inches(py + 0.08), Inches(txt_w - 0.40), Inches(p_h - 0.16), _word_trim(display_txt, 145), size=9.8, color=pal["ink_body"], valign=MSO_ANCHOR.MIDDLE, line_spacing=1.18, font_name=fn_body)

    _add_takeaway_bar(slide, _clean_client_text(ds.takeaway_callout, is_internal), pal)


def _render_pricing_tiers(slide, ds: DeckSlide, pal: dict[str, Any], is_internal: bool = False) -> None:
    """3 side-by-side commercial tier cards with highlighted Recommended tier, hero price, checkmarks & ideal_for footer."""
    fn_title = pal.get("font_major") or FONT_FAMILY
    fn_body = pal.get("font_minor") or FONT_FAMILY
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    body_top = max(BODY_TOP, float(pal.get("safe_top_in") or BODY_TOP))
    safe_bot = min(FOOTER_RULE_Y, max(6.72, float(pal.get("safe_bottom_in") or FOOTER_RULE_Y)))
    body_h = (TAKEAWAY_Y - 0.16 - body_top) if has_takeaway else (safe_bot - 0.20 - body_top)

    tiers = [t for t in (getattr(ds, "pricing_tiers", None) or []) if isinstance(t, dict)][:3]
    if not tiers:
        # Clean graceful fallback if empty
        _render_data_table_stub = [
            {"name": "Starter", "price": "—", "period": "/ month", "features": ds.bullets[:2] or ["Core capabilities"], "ideal_for": "Pilot teams", "highlighted": False},
            {"name": "Growth", "price": "—", "period": "/ month", "features": ds.bullets[:3] or ["Full platform access"], "ideal_for": "Scaling organizations", "highlighted": True},
            {"name": "Enterprise", "price": "Custom", "period": "annual", "features": ["Dedicated SLA & governance"], "ideal_for": "Large enterprises", "highlighted": False},
        ]
        tiers = _render_data_table_stub

    n = len(tiers)
    gap = 0.28
    cw = (CONTENT_W - gap * (n - 1)) / n

    for i, tier in enumerate(tiers):
        x = MARGIN_X + i * (cw + gap)
        is_hl = bool(tier.get("highlighted") or tier.get("recommended"))
        y_off = 0.0 if is_hl else 0.18
        ch = body_h - y_off
        cy = body_top + y_off

        bdr = pal["brand"] if is_hl else pal["border"]
        bdr_pt = 2.0 if is_hl else 0.8
        card_fill = pal["card_alt"] if (is_hl and pal["is_dark"]) else pal["card"]
        _add_rect(slide, Inches(x), Inches(cy), Inches(cw), Inches(ch), card_fill, bdr, border_pt=bdr_pt, rounded=True, radius=0.03)
        _add_rect(slide, Inches(x + 0.16), Inches(cy + 0.08), Inches(cw - 0.32), Inches(0.05 if is_hl else 0.03), pal["brand"] if is_hl else pal["border"], rounded=False)

        if is_hl:
            badge_lbl = _clean_client_text(str(tier.get("badge") or "RECOMMENDED"), is_internal).upper()
            bw = min(cw - 0.6, max(1.45, 0.105 * len(badge_lbl) + 0.42))
            bx = x + (cw - bw) / 2.0
            _add_rect(slide, Inches(bx), Inches(cy - 0.15), Inches(bw), Inches(0.30), pal["brand"], rounded=True, radius=0.42)
            _add_text(slide, Inches(bx), Inches(cy - 0.14), Inches(bw), Inches(0.28), badge_lbl, size=7.6, bold=True, color=pal["brand_on_fill"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, font_name=fn_body)

        t_name = _clean_client_text(str(tier.get("name") or tier.get("tier_name") or tier.get("title") or f"Tier {i + 1}"), is_internal)
        t_price = _clean_client_text(str(tier.get("price") or "Custom"), is_internal)
        t_period = _clean_client_text(str(tier.get("period") or tier.get("billing_period") or ""), is_internal)
        t_ideal = _clean_client_text(str(tier.get("ideal_for") or tier.get("best_for") or ""), is_internal)
        feats = [_clean_client_text(str(f), is_internal) for f in (tier.get("features") or tier.get("items") or tier.get("bullets") or []) if str(f).strip()][:7]

        _add_text(slide, Inches(x + 0.28), Inches(cy + 0.28), Inches(cw - 0.56), Inches(0.34), t_name, size=14.0, bold=True, color=pal["brand_dark"] if is_hl else pal["ink"], font_name=fn_title)
        _add_text(slide, Inches(x + 0.28), Inches(cy + 0.68), Inches(cw - 0.56), Inches(0.58), t_price, size=_kpi_font_size(t_price) + 1, bold=True, color=pal["ink"], valign=MSO_ANCHOR.MIDDLE, font_name=fn_title)
        if t_period:
            _add_text(slide, Inches(x + 0.28), Inches(cy + 1.24), Inches(cw - 0.56), Inches(0.26), t_period, size=9.0, color=pal["muted"], font_name=fn_body)

        div_y = cy + (1.56 if t_period else 1.38)
        _add_rect(slide, Inches(x + 0.28), Inches(div_y), Inches(cw - 0.56), Inches(0.012), pal["border"], rounded=False)

        # Checkmark feature list
        feat_h = max(0.9, (cy + ch - (0.68 if t_ideal else 0.22)) - (div_y + 0.16))
        box = slide.shapes.add_textbox(Inches(x + 0.28), Inches(div_y + 0.14), Inches(cw - 0.56), Inches(feat_h))
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Pt(1)
        tf.margin_top = tf.margin_bottom = Pt(1)
        for fi, feat in enumerate(feats):
            p = tf.paragraphs[0] if fi == 0 else tf.add_paragraph()
            p.line_spacing = 1.18
            p.space_after = Pt(6.0)
            rc = p.add_run()
            rc.text = "✓  "
            rc.font.name = fn_body
            rc.font.size = Pt(9.8)
            rc.font.bold = True
            rc.font.color.rgb = pal["brand"]
            rt = p.add_run()
            rt.text = _word_trim(feat.replace("**", ""), 72)
            rt.font.name = fn_body
            rt.font.size = Pt(9.5)
            rt.font.color.rgb = pal["ink_body"]

        if t_ideal:
            fy = cy + ch - 0.56
            _add_rect(slide, Inches(x + 0.20), Inches(fy), Inches(cw - 0.40), Inches(0.38), pal["brand_soft"] if is_hl else pal["card_alt"], rounded=True, radius=0.18)
            _add_text(slide, Inches(x + 0.30), Inches(fy + 0.02), Inches(cw - 0.60), Inches(0.34), _word_trim(f"Ideal for: {t_ideal}", 54), size=8.1, bold=True, color=pal["brand_dark"] if is_hl else pal["muted"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, font_name=fn_body)

    _add_takeaway_bar(slide, _clean_client_text(ds.takeaway_callout, is_internal), pal)


def _render_case_study_spotlight(slide, ds: DeckSlide, pal: dict[str, Any], is_internal: bool = False) -> None:
    """Executive proof card: client + industry pill, Challenge vs Solution 2-col, bottom 3-KPI impact strip, optional italic quote."""
    fn_title = pal.get("font_major") or FONT_FAMILY
    fn_body = pal.get("font_minor") or FONT_FAMILY
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    body_top = max(BODY_TOP, float(pal.get("safe_top_in") or BODY_TOP))
    safe_bot = min(FOOTER_RULE_Y, max(6.72, float(pal.get("safe_bottom_in") or FOOTER_RULE_Y)))
    body_h = (TAKEAWAY_Y - 0.14 - body_top) if has_takeaway else (safe_bot - 0.18 - body_top)

    cs = ds.case_study if isinstance(getattr(ds, "case_study", None), dict) else {}
    client = _clean_client_text(str(cs.get("client") or cs.get("client_name") or "Enterprise Client"), is_internal)
    industry = _clean_client_text(str(cs.get("industry") or ""), is_internal)
    challenge = _clean_client_text(str(cs.get("challenge") or (ds.bullets[0] if ds.bullets else "")), is_internal)
    solution = _clean_client_text(str(cs.get("solution") or (ds.bullets[1] if len(ds.bullets) > 1 else "")), is_internal)
    metrics = [m for m in (cs.get("metrics") or ds.kpi_cards or []) if isinstance(m, dict)][:3]
    quote = _clean_client_text(str(cs.get("quote") or ""), is_internal)
    q_author = _clean_client_text(str(cs.get("quote_author") or cs.get("author") or cs.get("attribution") or ""), is_internal)

    # Top client + industry bar
    cur_y = body_top
    hdr_h = 0.56
    _add_rect(slide, Inches(MARGIN_X), Inches(cur_y), Inches(CONTENT_W), Inches(hdr_h), pal["card"], pal["border"], border_pt=0.8, rounded=True, radius=0.04)
    _add_rect(slide, Inches(MARGIN_X + 0.12), Inches(cur_y + 0.12), Inches(0.06), Inches(hdr_h - 0.24), pal["brand"], rounded=False)
    _add_text(slide, Inches(MARGIN_X + 0.30), Inches(cur_y + 0.08), Inches(7.8), Inches(0.40), f"CLIENT SPOTLIGHT  ·  {client}", size=13.0, bold=True, color=pal["ink"], valign=MSO_ANCHOR.MIDDLE, font_name=fn_title)
    if industry:
        pw = min(3.2, max(1.3, 0.095 * len(industry) + 0.42))
        _add_rect(slide, Inches(MARGIN_X + CONTENT_W - pw - 0.18), Inches(cur_y + 0.12), Inches(pw), Inches(0.32), pal["brand_soft"], pal["brand"], border_pt=0.6, rounded=True, radius=0.40)
        _add_text(slide, Inches(MARGIN_X + CONTENT_W - pw - 0.12), Inches(cur_y + 0.13), Inches(pw - 0.12), Inches(0.30), industry.upper(), size=7.8, bold=True, color=pal["brand_dark"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, font_name=fn_body)
    cur_y += hdr_h + 0.18

    quote_h = 0.78 if quote else 0.0
    strip_h = 1.24 if metrics else 0.0
    rem_h = max(1.25, (body_top + body_h) - cur_y - strip_h - quote_h - (0.18 if metrics else 0.0) - (0.16 if quote else 0.0))

    # 2-column Challenge vs Solution panels
    gap = 0.28
    col_w = (CONTENT_W - gap) / 2.0
    for idx, (label, txt, accent_c) in enumerate((("THE CHALLENGE", challenge, pal["amber"]), ("OUR SOLUTION", solution, pal["brand"]))):
        px = MARGIN_X + idx * (col_w + gap)
        _add_rect(slide, Inches(px), Inches(cur_y), Inches(col_w), Inches(rem_h), pal["card"], pal["border"], border_pt=0.8, rounded=True, radius=0.03)
        _add_rect(slide, Inches(px + 0.16), Inches(cur_y + 0.09), Inches(col_w - 0.32), Inches(0.04), accent_c, rounded=False)
        _add_text(slide, Inches(px + 0.24), Inches(cur_y + 0.22), Inches(col_w - 0.48), Inches(0.24), label, size=8.4, bold=True, color=accent_c, font_name=fn_body)
        _add_text(slide, Inches(px + 0.24), Inches(cur_y + 0.50), Inches(col_w - 0.48), Inches(rem_h - 0.64), _word_trim(txt or "—", 320), size=10.2, color=pal["ink_body"], line_spacing=1.24, font_name=fn_body)
    cur_y += rem_h + 0.18

    # Bottom 3-KPI Verified Impact Strip
    if metrics:
        m_gap = 0.24
        mw = (CONTENT_W - m_gap * (len(metrics) - 1)) / len(metrics)
        for i, m in enumerate(metrics):
            mx = MARGIN_X + i * (mw + m_gap)
            _add_rect(slide, Inches(mx), Inches(cur_y), Inches(mw), Inches(strip_h), pal["cover_bg"] if not pal["is_dark"] else pal["card_alt"], pal["brand"] if i == 0 else pal["border"], border_pt=1.0 if i == 0 else 0.7, rounded=True, radius=0.03)
            _add_rect(slide, Inches(mx + 0.18), Inches(cur_y + 0.08), Inches(mw - 0.36), Inches(0.035), pal["brand"], rounded=False)
            m_lbl = _clean_client_text(str(m.get("label") or f"Impact {i + 1}"), is_internal).upper()
            m_val = _clean_client_text(str(m.get("value") or "—"), is_internal)
            m_del = _clean_client_text(str(m.get("delta") or ""), is_internal)
            _add_text(slide, Inches(mx + 0.22), Inches(cur_y + 0.20), Inches(mw - 0.44), Inches(0.24), m_lbl, size=7.8, bold=True, color=pal["cover_muted"], font_name=fn_body)
            _add_text(slide, Inches(mx + 0.22), Inches(cur_y + 0.44), Inches(mw - 0.44), Inches(0.50), m_val, size=_kpi_font_size(m_val) - 1, bold=True, color=pal["brand"] if i == 0 else pal["cover_ink"], valign=MSO_ANCHOR.MIDDLE, font_name=fn_title)
            if m_del:
                _add_text(slide, Inches(mx + 0.22), Inches(cur_y + 0.92), Inches(mw - 0.44), Inches(0.22), m_del, size=8.0, color=pal["cover_muted"], font_name=fn_body)
        cur_y += strip_h + 0.16

    # Optional italic quote callout
    if quote:
        _add_rect(slide, Inches(MARGIN_X), Inches(cur_y), Inches(CONTENT_W), Inches(quote_h), pal["brand_soft"], pal["border"], border_pt=0.6, rounded=True, radius=0.04)
        _add_rect(slide, Inches(MARGIN_X + 0.12), Inches(cur_y + 0.12), Inches(0.06), Inches(quote_h - 0.24), pal["brand"], rounded=False)
        q_txt = f"“{_word_trim(quote, 220)}”"
        _add_text(slide, Inches(MARGIN_X + 0.30), Inches(cur_y + 0.08), Inches(CONTENT_W - 3.0 if q_author else CONTENT_W - 0.56), Inches(quote_h - 0.16), q_txt, size=9.8, italic=True, color=pal["ink"], valign=MSO_ANCHOR.MIDDLE, line_spacing=1.18, font_name=fn_body)
        if q_author:
            _add_text(slide, Inches(MARGIN_X + CONTENT_W - 2.6), Inches(cur_y + 0.12), Inches(2.38), Inches(quote_h - 0.24), f"— {q_author}", size=8.4, bold=True, color=pal["brand_dark"], align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE, font_name=fn_body)

    _add_takeaway_bar(slide, _clean_client_text(ds.takeaway_callout, is_internal), pal)


def _render_agenda_navigator(slide, ds: DeckSlide, pal: dict[str, Any], is_internal: bool = False) -> None:
    """Numbered 01..06 structured chapter cards in a crisp 2-col or 3-col grid with duration pills & subtitle."""
    fn_title = pal.get("font_major") or FONT_FAMILY
    fn_body = pal.get("font_minor") or FONT_FAMILY
    has_takeaway = bool((ds.takeaway_callout or "").strip())
    body_top = max(BODY_TOP, float(pal.get("safe_top_in") or BODY_TOP))
    safe_bot = min(FOOTER_RULE_Y, max(6.72, float(pal.get("safe_bottom_in") or FOOTER_RULE_Y)))
    body_h = (TAKEAWAY_Y - 0.16 - body_top) if has_takeaway else (safe_bot - 0.20 - body_top)

    items = [a for a in (getattr(ds, "agenda_items", None) or []) if isinstance(a, dict)][:6]
    if not items and ds.bullets:
        items = [{"number": f"{i + 1:02d}", "title": _split_bold_lead(b)[0].rstrip(": ") or f"Chapter {i + 1}", "subtitle": _split_bold_lead(b)[1] or b, "duration": ""} for i, b in enumerate(ds.bullets[:6])]
    if not items:
        items = [{"number": "01", "title": "Executive Overview", "subtitle": ds.subtitle or "Key objectives & strategic context", "duration": "10 min"}]

    n = len(items)
    cols = 3 if n >= 5 else 2
    rows = (n + cols - 1) // cols
    gap_x = 0.24
    gap_y = 0.24
    cw = (CONTENT_W - gap_x * (cols - 1)) / cols
    ch = (body_h - gap_y * (rows - 1)) / rows

    for idx, item in enumerate(items):
        col_i = idx % cols
        row_i = idx // cols
        x = MARGIN_X + col_i * (cw + gap_x)
        y = body_top + row_i * (ch + gap_y)

        num_raw = _clean_client_text(str(item.get("number") or f"{idx + 1:02d}"), is_internal)
        if len(num_raw) == 1 and num_raw.isdigit():
            num_raw = f"0{num_raw}"
        a_title = _clean_client_text(str(item.get("title") or item.get("chapter") or item.get("topic") or f"Section {idx + 1}"), is_internal)
        a_sub = _clean_client_text(str(item.get("subtitle") or item.get("description") or item.get("detail") or ""), is_internal)
        a_dur = _clean_client_text(str(item.get("duration") or item.get("time") or ""), is_internal)

        _add_rect(slide, Inches(x), Inches(y), Inches(cw), Inches(ch), pal["card"], pal["border"], border_pt=0.8, rounded=True, radius=0.03)
        _add_rect(slide, Inches(x + 0.16), Inches(y + 0.08), Inches(cw - 0.32), Inches(0.04), pal["brand"] if idx == 0 else pal["border"], rounded=False)

        # Oversized crisp numeral
        _add_text(slide, Inches(x + 0.24), Inches(y + 0.22), Inches(0.95), Inches(0.56), num_raw, size=24.0, bold=True, color=pal["brand"], font_name=fn_title)

        # Duration pill top-right
        if a_dur:
            pw = min(1.55, max(0.85, 0.09 * len(a_dur) + 0.34))
            _add_rect(slide, Inches(x + cw - pw - 0.22), Inches(y + 0.28), Inches(pw), Inches(0.30), pal["brand_soft"], pal["brand"], border_pt=0.6, rounded=True, radius=0.40)
            _add_text(slide, Inches(x + cw - pw - 0.18), Inches(y + 0.29), Inches(pw - 0.08), Inches(0.28), a_dur, size=7.8, bold=True, color=pal["brand_dark"], align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, font_name=fn_body)

        # Chapter title + subtitle
        _add_text(slide, Inches(x + 0.24), Inches(y + 0.84), Inches(cw - 0.48), Inches(0.46), _word_trim(a_title, 48), size=12.5, bold=True, color=pal["ink"], line_spacing=1.12, font_name=fn_title)
        if a_sub:
            _add_text(slide, Inches(x + 0.24), Inches(y + 1.32), Inches(cw - 0.48), Inches(max(0.4, ch - 1.50)), _word_trim(a_sub, 140), size=9.4, color=pal["muted"], line_spacing=1.20, font_name=fn_body)

    _add_takeaway_bar(slide, _clean_client_text(ds.takeaway_callout, is_internal), pal)


def _render_internal_scorecard(
    prs: Presentation,
    blank_layout,
    deck: DeckProjectRecord,
    pal: dict[str, Any],
    logo_bytes: bytes | None,
    has_template: bool,
    page_counter_shapes: list[Any],
) -> None:
    """Append Internal Fact-Check & Governance Scorecard slide (mode='internal' ONLY!)."""
    sl = prs.slides.add_slide(blank_layout)
    dummy = DeckSlide(
        slide_number=len(prs.slides),
        layout="data_table",
        kicker="INTERNAL · FACT-CHECK & GOVERNANCE",
        action_title=f"Internal Quality Scorecard  ·  Score: {deck.quality_score if deck.quality_score is not None else 'N/A'}/100",
        source_note=f"Provider: {deck.llm_provider_used or 'N/A'}  ·  Revisions: {deck.revision_count}",
    )
    _add_chrome(sl, dummy, deck, pal, logo_bytes, has_template, True, page_counter_shapes)

    # Top 4 governance KPI cards
    g_kpis = [
        ("QUALITY SCORE", f"{deck.quality_score}/100" if deck.quality_score is not None else "Pending"),
        ("SQL VERIFIED SLIDES", str(sum(1 for s in deck.slides if s.verification_badge == "sql_verified"))),
        ("MEMORY SOURCES", str(len(deck.memory_sources_used or []))),
        ("PII REDACTIONS", str(deck.pii_redacted_count or 0)),
    ]
    gap = 0.22
    cw = (CONTENT_W - gap * 3) / 4.0
    for i, (lbl, val) in enumerate(g_kpis):
        x = MARGIN_X + i * (cw + gap)
        _add_rect(sl, Inches(x), Inches(BODY_TOP), Inches(cw), Inches(1.06), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
        _add_rect(sl, Inches(x + 0.14), Inches(BODY_TOP + 0.08), Inches(cw - 0.28), Inches(0.035), pal["amber"], rounded=False)
        _add_text(sl, Inches(x + 0.20), Inches(BODY_TOP + 0.20), Inches(cw - 0.40), Inches(0.24), lbl, size=7.8, bold=True, color=pal["muted"])
        _add_text(sl, Inches(x + 0.20), Inches(BODY_TOP + 0.46), Inches(cw - 0.40), Inches(0.46), val, size=18.0, bold=True, color=pal["ink"])

    # Left: Per-slide verification table
    t_rows = deck.slides[:10]
    shape = sl.shapes.add_table(1 + max(1, len(t_rows)), 4, Inches(MARGIN_X), Inches(2.86), Inches(7.70), Inches(min(3.85, 0.40 + max(1, len(t_rows)) * 0.34)))
    tbl = shape.table
    _clear_table_style(tbl)
    for ci, w in enumerate([0.60, 3.20, 1.45, 2.45]):
        tbl.columns[ci].width = Inches(w)
    for ci, h in enumerate(["#", "Slide Title", "Badge", "SQL / Source"]):
        _style_cell(tbl.cell(0, ci), h, pal["cover_bg"], pal["cover_ink"], size=8.0, bold=True, bottom_border_hex=pal["brand_hex"])
    for ri, s in enumerate(t_rows, start=1):
        bg = pal["card"] if ri % 2 == 1 else pal["card_alt"]
        badge_col = pal["emerald"] if s.verification_badge == "sql_verified" else (pal["blue"] if s.verification_badge in {"doc_grounded", "catalog_grounded"} else pal["amber"])
        _style_cell(tbl.cell(ri, 0), str(s.slide_number), bg, pal["muted"], size=7.6, bold=True, align=PP_ALIGN.CENTER)
        _style_cell(tbl.cell(ri, 1), _word_trim(s.action_title, 48), bg, pal["ink"], size=7.6)
        _style_cell(tbl.cell(ri, 2), s.verification_badge, bg, badge_col, size=7.4, bold=True)
        _style_cell(tbl.cell(ri, 3), _word_trim(s.sql_provenance or s.source_note or "—", 40), bg, pal["muted"], size=7.2)

    # Right: Critique notes & memory sources used
    rx = MARGIN_X + 7.98
    rw = CONTENT_W - 7.98
    _add_rect(sl, Inches(rx), Inches(2.86), Inches(rw), Inches(3.85), pal["card"], pal["border"], border_pt=0.75, rounded=True, radius=0.025)
    _add_text(sl, Inches(rx + 0.20), Inches(3.02), Inches(rw - 0.40), Inches(0.24), "CRITIQUE NOTES", size=8.2, bold=True, color=pal["amber"])
    c_notes = list(deck.critique_notes or []) or ["All automated checks passed."]
    _add_rich_bullets(sl, Inches(rx + 0.20), Inches(3.30), Inches(rw - 0.40), Inches(1.85), c_notes, pal, size=8.4, space_after_pt=4.5, max_items=5)
    _add_rect(sl, Inches(rx + 0.20), Inches(5.22), Inches(rw - 0.40), Inches(0.012), pal["border"], rounded=False)
    _add_text(sl, Inches(rx + 0.20), Inches(5.34), Inches(rw - 0.40), Inches(0.24), "MEMORY SOURCES USED", size=8.2, bold=True, color=pal["brand_dark"])
    m_srcs = list(deck.memory_sources_used or []) or ["None attached"]
    _add_text(sl, Inches(rx + 0.20), Inches(5.60), Inches(rw - 0.40), Inches(0.95), _word_trim(" · ".join(m_srcs), 240), size=8.2, color=pal["muted"], line_spacing=1.18)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def export_deck_to_pptx(
    deck: DeckProjectRecord,
    template_path: Path | None = None,
    mode: Literal["client", "internal"] = "client",
    include_notes: bool | None = None,
) -> bytes:
    """Export a `DeckProjectRecord` to a boardroom-grade 16:9 `.pptx` byte buffer.

    Args:
        deck: Complete deck record with brief, slides, and metadata.
        template_path: Optional corporate `.pptx` master template path.
        mode: `"client"` (zero speaker notes, zero SQL/internal metadata) or `"internal"`.
        include_notes: Defaults to `(mode == "internal")` when `None`.
    """
    is_internal = (mode or "client").strip().lower() == "internal"
    if include_notes is None:
        include_notes = is_internal
    if not is_internal:
        include_notes = False  # Enforce strict client-mode confidentiality

    prs, has_template, master_profile = _load_presentation(template_path)
    pal = _build_palette(deck.brief.theme_id, deck.brief.brand_color, master_profile=master_profile)
    logo_bytes = _decode_logo_bytes(deck.brief.brand_logo_data_url)
    blank = _get_blank_layout(prs)
    page_counter_shapes: list[tuple[Any, str]] = []
    sec_counter = 0

    slides = list(deck.slides or [])
    if not slides:
        slides = [
            DeckSlide(
                slide_number=1,
                layout="cover",
                action_title=deck.title,
                subtitle=deck.brief.core_thesis or deck.brief.goal,
            )
        ]

    for ds in slides:
        layout = (ds.layout or "chart_insight").strip().lower()

        if layout == "cover":
            sl = prs.slides.add_slide(blank)
            _render_cover(sl, ds, deck, pal, logo_bytes, has_template, is_internal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "section_divider":
            sec_counter += 1
            sl = prs.slides.add_slide(blank)
            _render_section_divider(sl, ds, pal, logo_bytes, has_template, sec_counter, is_internal=is_internal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "hero_visual_split":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_hero_visual_split(sl, ds, pal, is_internal=is_internal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "pricing_tiers":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_pricing_tiers(sl, ds, pal, is_internal=is_internal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "case_study_spotlight":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_case_study_spotlight(sl, ds, pal, is_internal=is_internal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "agenda_navigator":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_agenda_navigator(sl, ds, pal, is_internal=is_internal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout in {"data_table", "commercial_pricing"}:
            _render_data_table_pages(prs, blank, ds, deck, pal, logo_bytes, has_template, is_internal, include_notes, page_counter_shapes)

        elif layout == "kpi_grid":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_kpi_grid(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "chart_insight":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_chart_insight(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "comparison_split":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_comparison_split(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "process_chevron":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_process_chevron(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "architecture_diagram":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_architecture_diagram(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "process_architecture":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            if (ds.mermaid_diagram or "").strip():
                _render_architecture_diagram(sl, ds, pal)
            elif ds.process_steps:
                _render_process_chevron(sl, ds, pal)
            else:
                _render_timeline_roadmap(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "timeline_roadmap":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_timeline_roadmap(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "matrix_2x2":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_matrix_2x2(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        elif layout == "executive_takeaways":
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_executive_takeaways(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

        else:
            sl = prs.slides.add_slide(blank)
            _add_chrome(sl, ds, deck, pal, logo_bytes, has_template, is_internal, page_counter_shapes)
            _render_chart_insight(sl, ds, pal)
            _apply_speaker_notes(sl, ds, is_internal, include_notes)

    # Append Internal Fact-Check & Governance Scorecard in internal mode
    if is_internal:
        _render_internal_scorecard(prs, blank, deck, pal, logo_bytes, has_template, page_counter_shapes)

    # Dynamic accurate page numbering across content slides
    total = len(prs.slides)
    for slide_idx, slide in enumerate(prs.slides, start=1):
        for box, cls_lbl in page_counter_shapes:
            if box in slide.shapes:
                box.text_frame.paragraphs[0].runs[0].text = f"{cls_lbl}  ·  {slide_idx} / {total}"

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
