"""Executive 16:9 Widescreen Slide-Deck PDF Exporter for DeckArchitect v3.0.

Produces a true 13.333" x 7.5" landscape presentation PDF (1 slide per page)
using ReportLab low-level canvas + Platypus Paragraph wrapping.

Features:
- All 10 curated executive themes (navy-emerald, clean-slate, editorial-ivory,
  corporate-dark, custom, obsidian-gold, midnight-cobalt, forest-editorial,
  terracotta-warm, nordic-mono) honoring deck.brief.brand_color across every theme.
- Cinematic Pillow-composited full-bleed visuals with dark scrim overlay on
  cover and section_divider slides when hero_image_data_url is set.
- Aspect-ratio preserved brand logo rendering on Cover + Content slides.
- Full 17-layout visual parity including hero_visual_split, pricing_tiers,
  case_study_spotlight, agenda_navigator, native vector chevrons, 2x2 matrix,
  timeline spine, KPI tiles, comparison split, wrapped auto-paginated tables,
  architecture diagrams (via diagram_renderer.py), and consulting charts.
- Strict dual-mode confidentiality:
  * mode="client": ZERO speaker notes, ZERO raw SQL, ZERO quality score,
    ZERO critique notes, ZERO LLM provider names, ZERO verification badges.
  * mode="internal": subtle presenter cue strip, verification badges, and a
    paginated Internal Fact-Check & Presenter Notes Appendix.
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import math
import re
from pathlib import Path
from typing import Any, Literal
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from PIL import ImageDraw as PILImageDraw
from PIL import ImageOps as PILImageOps
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from app.schemas.deck import DeckProjectRecord, DeckSlide

# ---------------------------------------------------------------------------
# 16:9 Widescreen Canvas Constants
# ---------------------------------------------------------------------------

PAGE_W = 13.333 * inch  # ~959.98 pt
PAGE_H = 7.5 * inch     # 540.00 pt
MARGIN_X = 0.52 * inch
CONTENT_W = PAGE_W - 2 * MARGIN_X

MAX_TABLE_ROWS_PER_PAGE = 8

# ---------------------------------------------------------------------------
# Font Registration (Segoe UI preferred, Helvetica safe fallback)
# ---------------------------------------------------------------------------

_FONTS_INITIALIZED = False
FONT_REG = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
FONT_ITALIC = "Helvetica-Oblique"
FONT_BOLD_ITALIC = "Helvetica-BoldOblique"


def _ensure_fonts() -> None:
    global _FONTS_INITIALIZED, FONT_REG, FONT_BOLD, FONT_ITALIC, FONT_BOLD_ITALIC
    if _FONTS_INITIALIZED:
        return
    _FONTS_INITIALIZED = True
    candidates = [
        (
            "DeckSans",
            "C:/Windows/Fonts/segoeui.ttf",
            "DeckSans-Bold",
            "C:/Windows/Fonts/segoeuib.ttf",
            "DeckSans-Italic",
            "C:/Windows/Fonts/segoeuii.ttf",
            "DeckSans-BoldItalic",
            "C:/Windows/Fonts/segoeuiz.ttf",
        ),
        (
            "DeckSans",
            "C:/Windows/Fonts/arial.ttf",
            "DeckSans-Bold",
            "C:/Windows/Fonts/arialbd.ttf",
            "DeckSans-Italic",
            "C:/Windows/Fonts/ariali.ttf",
            "DeckSans-BoldItalic",
            "C:/Windows/Fonts/arialbi.ttf",
        ),
        (
            "DeckSans",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "DeckSans-Bold",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "DeckSans-Italic",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
            "DeckSans-BoldItalic",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
        ),
    ]
    for reg_n, reg_p, bold_n, bold_p, it_n, it_p, bi_n, bi_p in candidates:
        if Path(reg_p).exists() and Path(bold_p).exists():
            try:
                pdfmetrics.registerFont(TTFont(reg_n, reg_p))
                pdfmetrics.registerFont(TTFont(bold_n, bold_p))
                if Path(it_p).exists():
                    pdfmetrics.registerFont(TTFont(it_n, it_p))
                else:
                    it_n = reg_n
                if Path(bi_p).exists():
                    pdfmetrics.registerFont(TTFont(bi_n, bi_p))
                else:
                    bi_n = bold_n
                pdfmetrics.registerFontFamily(
                    reg_n, normal=reg_n, bold=bold_n, italic=it_n, boldItalic=bi_n
                )
                FONT_REG = reg_n
                FONT_BOLD = bold_n
                FONT_ITALIC = it_n
                FONT_BOLD_ITALIC = bi_n
                return
            except Exception:
                continue


# ---------------------------------------------------------------------------
# Color & Theme Palette Helpers (Shared across all 5 themes)
# ---------------------------------------------------------------------------

def _valid_hex(raw: str | None, fallback: str = "#059669") -> str:
    s = (raw or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return s.upper()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", s):
        return ("#" + "".join(c * 2 for c in s[1:])).upper()
    return fallback.upper()


def _hex_to_rgb(hex_color: str, fallback: tuple[int, int, int] = (5, 150, 105)) -> tuple[int, int, int]:
    h = _valid_hex(hex_color, "").lstrip("#")
    if len(h) == 6:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return fallback


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{max(0, min(255, int(rgb[0]))):02X}{max(0, min(255, int(rgb[1]))):02X}{max(0, min(255, int(rgb[2]))):02X}"


def _mix_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], ratio: float) -> tuple[int, int, int]:
    """Blend c1 toward c2 by ratio in [0, 1]."""
    t = max(0.0, min(1.0, ratio))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def _rl(hex_or_rgb: str | tuple[int, int, int]) -> colors.Color:
    if isinstance(hex_or_rgb, tuple):
        return colors.Color(hex_or_rgb[0] / 255.0, hex_or_rgb[1] / 255.0, hex_or_rgb[2] / 255.0)
    return colors.HexColor(_valid_hex(hex_or_rgb))


def _resolve_theme_palette(deck: DeckProjectRecord) -> dict[str, Any]:
    theme_id = (getattr(deck.brief, "theme_id", "navy-emerald") or "navy-emerald").strip().lower()
    raw_brand = (getattr(deck.brief, "brand_color", "") or "").strip()

    defaults = {
        "navy-emerald": "#059669",
        "clean-slate": "#2563EB",
        "editorial-ivory": "#B45309",
        "corporate-dark": "#10B981",
        "custom": "#059669",
        "obsidian-gold": "#C8A252",
        "midnight-cobalt": "#2563EB",
        "forest-editorial": "#2D6A4F",
        "terracotta-warm": "#C2593F",
        "nordic-mono": "#18181B",
    }
    curated_v3 = {"obsidian-gold", "midnight-cobalt", "forest-editorial", "terracotta-warm", "nordic-mono"}
    if theme_id in curated_v3 and raw_brand.lower() in {"", "#059669", "059669"}:
        accent_hex = defaults[theme_id]
    else:
        accent_hex = _valid_hex(raw_brand, defaults.get(theme_id, "#059669"))
    accent_rgb = _hex_to_rgb(accent_hex)

    if theme_id == "obsidian-gold":
        bg_hex = "#111110"
        surface_hex = "#1C1B19"
        surface_alt_hex = "#262420"
        cover_bg_hex = "#0B0B0A"
        primary_hex = "#F7F5F0"
        ink_hex = "#F7F5F0"
        muted_hex = "#A8A092"
        border_hex = "#36322C"
        grid_hex = "#2A2722"
        secondary_hex = "#A8A092"
        dark_mode = True
    elif theme_id == "midnight-cobalt":
        bg_hex = "#F8FAFC"
        surface_hex = "#FFFFFF"
        surface_alt_hex = "#EFF6FF"
        cover_bg_hex = "#0B1220"
        primary_hex = "#2563EB"
        ink_hex = "#0B1220"
        muted_hex = "#5E708A"
        border_hex = "#DBE4F0"
        grid_hex = "#E2E8F0"
        secondary_hex = "#0EA5E9"
        dark_mode = False
    elif theme_id == "forest-editorial":
        bg_hex = "#F8F7F2"
        surface_hex = "#FFFFFF"
        surface_alt_hex = "#EEF2EC"
        cover_bg_hex = "#10241D"
        primary_hex = "#1B4332"
        ink_hex = "#14261F"
        muted_hex = "#647369"
        border_hex = "#DADED3"
        grid_hex = "#E3E7DD"
        secondary_hex = "#2D6A4F"
        dark_mode = False
    elif theme_id == "terracotta-warm":
        bg_hex = "#FAF6F2"
        surface_hex = "#FFFFFF"
        surface_alt_hex = "#F3EAE2"
        cover_bg_hex = "#231917"
        primary_hex = "#1F1D1C"
        ink_hex = "#1F1D1C"
        muted_hex = "#7E726A"
        border_hex = "#E6DAD0"
        grid_hex = "#ECE2DA"
        secondary_hex = "#8C3E2A"
        dark_mode = False
    elif theme_id == "nordic-mono":
        bg_hex = "#FFFFFF"
        surface_hex = "#FAFAFA"
        surface_alt_hex = "#F4F4F5"
        cover_bg_hex = "#18181B"
        primary_hex = "#18181B"
        ink_hex = "#18181B"
        muted_hex = "#71717A"
        border_hex = "#E4E4E7"
        grid_hex = "#ECECEE"
        secondary_hex = "#52525B"
        dark_mode = False
    elif theme_id == "clean-slate":
        bg_hex = "#FFFFFF"
        surface_hex = "#F8FAFC"
        surface_alt_hex = "#F1F5F9"
        cover_bg_hex = _rgb_to_hex(_mix_rgb((15, 23, 42), accent_rgb, 0.14))
        primary_hex = "#0F172A"
        ink_hex = "#0F172A"
        muted_hex = "#64748B"
        border_hex = "#CBD5E1"
        grid_hex = "#E2E8F0"
        secondary_hex = "#334155"
        dark_mode = False
    elif theme_id == "editorial-ivory":
        bg_hex = "#FAF8F3"
        surface_hex = "#FFFFFF"
        surface_alt_hex = "#F3EFE6"
        cover_bg_hex = _rgb_to_hex(_mix_rgb((31, 36, 33), accent_rgb, 0.14))
        primary_hex = "#1C1917"
        ink_hex = "#1C1917"
        muted_hex = "#78716C"
        border_hex = "#E5DFD3"
        grid_hex = "#EAE4D8"
        secondary_hex = "#3F6258"
        dark_mode = False
    elif theme_id == "corporate-dark":
        bg_hex = "#0B1220"
        surface_hex = "#131D31"
        surface_alt_hex = "#19253D"
        cover_bg_hex = _rgb_to_hex(_mix_rgb((7, 12, 23), accent_rgb, 0.12))
        primary_hex = "#F1F5F9"
        ink_hex = "#F1F5F9"
        muted_hex = "#94A3B8"
        border_hex = "#263552"
        grid_hex = "#1E2B45"
        secondary_hex = "#60A5FA"
        dark_mode = True
    elif theme_id == "custom":
        bg_hex = "#FFFFFF"
        surface_hex = _rgb_to_hex(_mix_rgb(accent_rgb, (255, 255, 255), 0.96))
        surface_alt_hex = _rgb_to_hex(_mix_rgb(accent_rgb, (255, 255, 255), 0.92))
        cover_bg_hex = _rgb_to_hex(_mix_rgb(accent_rgb, (10, 16, 28), 0.62))
        primary_hex = _rgb_to_hex(_mix_rgb(accent_rgb, (15, 23, 42), 0.68))
        ink_hex = "#111827"
        muted_hex = "#64748B"
        border_hex = _rgb_to_hex(_mix_rgb(accent_rgb, (226, 232, 240), 0.78))
        grid_hex = "#E2E8F0"
        secondary_hex = _rgb_to_hex(_mix_rgb(accent_rgb, (15, 23, 42), 0.45))
        dark_mode = False
    else:  # navy-emerald
        bg_hex = "#F8FAFC"
        surface_hex = "#FFFFFF"
        surface_alt_hex = "#F1F5F9"
        cover_bg_hex = _rgb_to_hex(_mix_rgb((15, 23, 42), accent_rgb, 0.12))
        primary_hex = "#0F172A"
        ink_hex = "#0F172A"
        muted_hex = "#64748B"
        border_hex = "#E2E8F0"
        grid_hex = "#E2E8F0"
        secondary_hex = "#1E3A5F"
        dark_mode = False

    accent_dark_hex = _rgb_to_hex(_mix_rgb(accent_rgb, (0, 0, 0), 0.25))
    accent_light_hex = _rgb_to_hex(_mix_rgb(accent_rgb, (255, 255, 255), 0.35))
    accent_soft_hex = (
        _rgb_to_hex(_mix_rgb(accent_rgb, _hex_to_rgb(surface_hex), 0.80))
        if dark_mode
        else _rgb_to_hex(_mix_rgb(accent_rgb, (255, 255, 255), 0.90))
    )
    table_hdr_hex = _rgb_to_hex(_mix_rgb(_hex_to_rgb(primary_hex if not dark_mode else accent_dark_hex), accent_rgb, 0.32 if not dark_mode else 0.15))

    series_colors = [
        accent_hex,
        "#3B82F6" if dark_mode else secondary_hex,
        "#F59E0B" if dark_mode else "#D97706",
        "#A78BFA" if dark_mode else "#6366F1",
        "#FB7185" if dark_mode else "#0D9488",
        "#94A3B8" if dark_mode else "#64748B",
    ]

    return {
        "theme_id": theme_id,
        "dark_mode": dark_mode,
        "bg": _hex_to_rgb(bg_hex),
        "bg_hex": bg_hex,
        "surface_hex": surface_hex,
        "surface_alt_hex": surface_alt_hex,
        "cover_bg_hex": cover_bg_hex,
        "primary_hex": primary_hex,
        "ink_hex": ink_hex,
        "muted_hex": muted_hex,
        "border_hex": border_hex,
        "grid_hex": grid_hex,
        "accent": accent_hex,
        "accent_hex": accent_hex,
        "accent_rgb": accent_rgb,
        "accent_dark_hex": accent_dark_hex,
        "accent_light_hex": accent_light_hex,
        "accent_soft_hex": accent_soft_hex,
        "secondary_hex": secondary_hex,
        "table_hdr_hex": table_hdr_hex,
        "series_colors": series_colors,
        "pos_hex": "#10B981" if dark_mode else "#059669",
        "neg_hex": "#F87171" if dark_mode else "#DC2626",
        "warn_hex": "#FBBF24" if dark_mode else "#D97706",
    }


# ---------------------------------------------------------------------------
# Safe Text, Confidentiality, Formatting & Logo Helpers
# ---------------------------------------------------------------------------

_SQL_RE = re.compile(
    r"\b(?:SELECT|FROM|WHERE|GROUP\s+BY|ORDER\s+BY|INNER\s+JOIN|LEFT\s+JOIN|HAVING|SUM\s*\(|COUNT\s*\(|AVG\s*\(|MAX\s*\(|MIN\s*\()\b",
    re.IGNORECASE,
)


def _sanitize_client_text(text: str, llm_provider: str = "") -> str:
    """Strictly strip raw SQL, internal scoring, and LLM metadata."""
    if not text:
        return ""
    out = str(text)
    out = re.sub(r"(?i)\bsql\s*:\s*[^|;\n]*", "", out)
    out = re.sub(r"(?i)\bselect\s+.+?\bfrom\s+\S+(?:\s+where\s+[^|;\n]*)?", "", out)
    out = re.sub(
        r"(?i)\b(?:quality_score|critique_notes|llm_provider_used|verification_badge|sql_provenance|ai_synthesis|sql_verified|doc_grounded|catalog_grounded)\b\s*[:=]?\s*[^|;\n]*",
        "",
        out,
    )
    if llm_provider and llm_provider not in {"", "deterministic-python"}:
        out = out.replace(llm_provider, "")
    out = re.sub(r"[\s|·;,-]{2,}$", "", out)
    out = re.sub(r"^[\s|·;,-]+", "", out)
    out = re.sub(r"\s{2,}", " ", out)
    return out.strip()


def _clean_source_note(note: str, mode: str, llm_provider: str = "") -> str:
    if not note:
        return ""
    if mode == "client":
        cleaned = _sanitize_client_text(note, llm_provider)
        if _SQL_RE.search(cleaned):
            parts = [p.strip() for p in re.split(r"[|;]", cleaned) if p.strip() and not _SQL_RE.search(p)]
            cleaned = " · ".join(parts)
        return cleaned
    return str(note).strip()


def _safe_text(text: Any, mode: str = "client", llm_provider: str = "") -> str:
    s = str(text or "")
    if mode == "client":
        s = _sanitize_client_text(s, llm_provider)
    return s


def _rich_markup(text: Any, mode: str = "client", llm_provider: str = "", bold_color: str | None = None) -> str:
    """XML-escape text safely and convert **Bold Lead:** markup into <b> tags."""
    s = _safe_text(text, mode, llm_provider)
    if not s:
        return ""
    esc = escape(s)
    # Convert **bold** segments safely
    if bold_color:
        esc = re.sub(r"\*\*([^*]+?)\*\*", rf'<font color="{bold_color}"><b>\1</b></font>', esc)
    else:
        esc = re.sub(r"\*\*([^*]+?)\*\*", r"<b>\1</b>", esc)
    # Support plain "Lead: explanation" when concise lead <= 42 chars
    if "<b>" not in esc and ":" in esc:
        head, tail = esc.split(":", 1)
        if 2 <= len(head.strip()) <= 42 and tail.strip() and not re.search(r"https?$", head.strip(), re.I):
            if bold_color:
                esc = f'<font color="{bold_color}"><b>{head.strip()}:</b></font> {tail.strip()}'
            else:
                esc = f"<b>{head.strip()}:</b> {tail.strip()}"
    return esc.replace("\n", "<br/>")


def _pstyle(
    name: str,
    size: float = 10.0,
    leading: float | None = None,
    color_hex: str = "#0F172A",
    bold: bool = False,
    italic: bool = False,
    align: int = TA_LEFT,
) -> ParagraphStyle:
    font = FONT_BOLD_ITALIC if (bold and italic) else FONT_BOLD if bold else FONT_ITALIC if italic else FONT_REG
    return ParagraphStyle(
        name=name,
        fontName=font,
        fontSize=size,
        leading=leading if leading is not None else size * 1.32,
        textColor=_rl(color_hex),
        alignment=align,
    )


def _draw_para(
    c: rl_canvas.Canvas,
    markup: str,
    style: ParagraphStyle,
    x: float,
    y_top: float,
    w: float,
    max_h: float | None = None,
) -> float:
    """Wrap and draw Paragraph anchored at top-left (x, y_top). Returns drawn height."""
    if not markup:
        return 0.0
    p = Paragraph(markup, style)
    _, h = p.wrap(max(12.0, w), max_h if max_h is not None else PAGE_H)
    if max_h is not None and h > max_h and style.fontSize > 6.5:
        shrunk = ParagraphStyle(
            name=style.name + "_fit",
            parent=style,
            fontSize=max(6.5, style.fontSize * (max_h / h) * 0.94),
            leading=max(8.0, style.leading * (max_h / h) * 0.94),
        )
        p = Paragraph(markup, shrunk)
        _, h = p.wrap(max(12.0, w), max_h + 12.0)
    p.drawOn(c, x, y_top - h)
    return h


def _decode_logo_image(data_url: str) -> tuple[bytes, int, int] | None:
    if not data_url or not isinstance(data_url, str):
        return None
    raw = data_url.strip()
    try:
        if "," in raw and raw.lower().startswith("data:image"):
            raw = raw.split(",", 1)[1]
        data = base64.b64decode(raw, validate=False)
        if len(data) < 24:
            return None
        with PILImage.open(io.BytesIO(data)) as im:
            im = im.convert("RGBA")
            w, h = im.size
            if w <= 0 or h <= 0:
                return None
            out = io.BytesIO()
            im.save(out, format="PNG")
            return out.getvalue(), w, h
    except Exception:
        return None


def _decode_raw_image_bytes(data_url: str) -> bytes | None:
    s = (data_url or "").strip()
    if not s or not s.lower().startswith("data:image/") or "," not in s:
        return None
    try:
        raw = base64.b64decode(s.split(",", 1)[1], validate=False)
        return raw if len(raw) >= 24 else None
    except Exception:
        return None


def _build_scrimmed_cover_png(img_bytes: bytes, cover_rgb: tuple[int, int, int], width_px: int = 1920, height_px: int = 1080) -> bytes | None:
    """Pillow-composite a dark translucent gradient scrim over a fitted full-bleed cover image."""
    try:
        resample = getattr(PILImage, "Resampling", PILImage).LANCZOS
        with PILImage.open(io.BytesIO(img_bytes)) as im:
            base = PILImageOps.fit(im.convert("RGB"), (width_px, height_px), method=resample).convert("RGBA")
        # Horizontal gradient scrim: stronger on left (82%) for crisp white typography, softer on right (48%)
        overlay = PILImage.new("RGBA", (width_px, height_px), (0, 0, 0, 0))
        draw = PILImageDraw.Draw(overlay)
        for x in range(0, width_px, 8):
            frac = x / max(1, width_px)
            alpha = int(round(212 - 86 * frac))
            draw.rectangle([x, 0, x + 8, height_px], fill=(cover_rgb[0], cover_rgb[1], cover_rgb[2], max(110, min(225, alpha))))
        composited = PILImage.alpha_composite(base, overlay).convert("RGB")
        out = io.BytesIO()
        composited.save(out, format="JPEG", quality=88, optimize=True)
        return out.getvalue()
    except Exception:
        return None


def _fit_panel_image_jpeg(img_bytes: bytes, width_px: int = 1280, height_px: int = 960) -> bytes | None:
    try:
        resample = getattr(PILImage, "Resampling", PILImage).LANCZOS
        with PILImage.open(io.BytesIO(img_bytes)) as im:
            fitted = PILImageOps.fit(im.convert("RGB"), (width_px, height_px), method=resample)
            out = io.BytesIO()
            fitted.save(out, format="JPEG", quality=88, optimize=True)
            return out.getvalue()
    except Exception:
        return None


def _render_procedural_panel_jpeg(pal: dict[str, Any], width_px: int = 1280, height_px: int = 960) -> bytes:
    bg_t = _hex_to_rgb(pal["cover_bg_hex"], (15, 23, 42))
    br_t = pal["accent_rgb"]
    im = PILImage.new("RGB", (width_px, height_px), bg_t)
    draw = PILImageDraw.Draw(im)
    for step in range(0, width_px, 6):
        frac = step / max(1, width_px)
        col = _mix_rgb(bg_t, br_t, 0.28 * (frac ** 1.4))
        draw.line([(step, 0), (step, height_px)], fill=col, width=6)
    grid_col = tuple(min(255, v + 22) for v in bg_t)
    for gx in range(0, width_px, 80):
        draw.line([(gx, 0), (gx, height_px)], fill=grid_col, width=1)
    for gy in range(0, height_px, 80):
        draw.line([(0, gy), (width_px, gy)], fill=grid_col, width=1)
    cx, cy = int(width_px * 0.60), int(height_px * 0.46)
    for rad, w in ((360, 3), (260, 2), (170, 2), (90, 4)):
        col = br_t if rad in (260, 90) else _mix_rgb(bg_t, (255, 255, 255), 0.22)
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=col, width=w)
    bar_x0 = int(width_px * 0.14)
    for i, bh in enumerate((0.20, 0.30, 0.26, 0.40, 0.52)):
        bx = bar_x0 + i * 74
        by_top = int(height_px * (0.82 - bh))
        by_bot = int(height_px * 0.82)
        col = br_t if i == 4 else _mix_rgb(bg_t, (255, 255, 255), 0.18 + i * 0.05)
        draw.rounded_rectangle([bx, by_top, bx + 48, by_bot], radius=8, fill=col)
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=88)
    return out.getvalue()


def _resolve_hero_visual_raw(slide: DeckSlide, pal: dict[str, Any], allow_fallback: bool = False) -> bytes | None:
    raw = _decode_raw_image_bytes(getattr(slide, "hero_image_data_url", "") or "")
    if raw:
        return raw
    if not allow_fallback:
        return None
    try:
        from app.services import visual_asset_engine as vae
        fn = getattr(vae, "generate_or_render_slide_visual", None)
        if callable(fn):
            res = fn(
                title=slide.action_title or "",
                prompt=getattr(slide, "hero_image_prompt", "") or slide.action_title or "",
                style=getattr(slide, "hero_image_style", "cinematic_photo") or "cinematic_photo",
                theme_id=pal.get("theme_id", "navy-emerald"),
                accent_hex=pal["accent_hex"],
            )
            if isinstance(res, bytes) and len(res) > 200:
                return res
            if isinstance(res, str):
                dec = _decode_raw_image_bytes(res)
                if dec:
                    return dec
            if isinstance(res, dict):
                dec = _decode_raw_image_bytes(str(res.get("data_url") or ""))
                if dec:
                    return dec
    except Exception:
        pass
    return _render_procedural_panel_jpeg(pal)


def _draw_logo_box(
    c: rl_canvas.Canvas,
    logo: tuple[bytes, int, int] | None,
    x: float,
    y_top: float,
    max_w: float,
    max_h: float,
    align_right: bool = False,
) -> float:
    """Draw logo preserving aspect ratio inside (max_w, max_h). Returns drawn width."""
    if not logo:
        return 0.0
    data, iw, ih = logo
    scale = min(max_w / iw, max_h / ih)
    dw, dh = iw * scale, ih * scale
    dx = (x + max_w - dw) if align_right else x
    dy = y_top - dh - (max_h - dh) / 2.0
    try:
        c.drawImage(ImageReader(io.BytesIO(data)), dx, dy, width=dw, height=dh, mask="auto", preserveAspectRatio=True)
        return dw
    except Exception:
        return 0.0


def _draw_round_card(
    c: rl_canvas.Canvas,
    x: float,
    y_top: float,
    w: float,
    h: float,
    fill_hex: str,
    border_hex: str | None = None,
    radius: float = 8.0,
    top_accent_hex: str | None = None,
    left_accent_hex: str | None = None,
    line_width: float = 0.75,
) -> None:
    y = y_top - h
    c.saveState()
    c.setFillColor(_rl(fill_hex))
    if border_hex:
        c.setStrokeColor(_rl(border_hex))
        c.setLineWidth(line_width)
        c.roundRect(x, y, w, h, radius, stroke=1, fill=1)
    else:
        c.roundRect(x, y, w, h, radius, stroke=0, fill=1)
    if top_accent_hex:
        c.setFillColor(_rl(top_accent_hex))
        c.roundRect(x + radius * 0.55, y_top - 3.6, max(4.0, w - radius * 1.1), 3.6, 1.8, stroke=0, fill=1)
    if left_accent_hex:
        c.setFillColor(_rl(left_accent_hex))
        c.roundRect(x, y + 6, 4.0, max(6.0, h - 12), 2.0, stroke=0, fill=1)
    c.restoreState()


def _draw_pill(
    c: rl_canvas.Canvas,
    text: str,
    x: float,
    y_center: float,
    bg_hex: str,
    fg_hex: str,
    border_hex: str | None = None,
    font_size: float = 7.6,
    pad_x: float = 8.0,
    h: float = 16.5,
    bold: bool = True,
) -> float:
    label = (text or "").strip()
    if not label:
        return 0.0
    fn = FONT_BOLD if bold else FONT_REG
    tw = pdfmetrics.stringWidth(label, fn, font_size)
    pw = tw + pad_x * 2
    y = y_center - h / 2.0
    c.saveState()
    c.setFillColor(_rl(bg_hex))
    if border_hex:
        c.setStrokeColor(_rl(border_hex))
        c.setLineWidth(0.6)
        c.roundRect(x, y, pw, h, h / 2.0, stroke=1, fill=1)
    else:
        c.roundRect(x, y, pw, h, h / 2.0, stroke=0, fill=1)
    c.setFillColor(_rl(fg_hex))
    c.setFont(fn, font_size)
    c.drawString(x + pad_x, y_center - font_size * 0.34, label)
    c.restoreState()
    return pw


def _badge_meta(badge: str) -> tuple[str, str, str]:
    b = (badge or "ai_synthesis").lower()
    if b == "sql_verified":
        return ("SQL VERIFIED", "#ECFDF5", "#047857")
    if b == "doc_grounded":
        return ("DOC GROUNDED", "#EFF6FF", "#1D4ED8")
    if b == "catalog_grounded":
        return ("CATALOG GROUNDED", "#FFFBEB", "#B45309")
    return ("AI SYNTHESIS", "#F1F5F9", "#475569")


def _fit_font_size(text: str, font_name: str, max_width: float, start: float, minimum: float) -> float:
    sz = start
    while sz > minimum and pdfmetrics.stringWidth(text, font_name, sz) > max_width:
        sz -= 0.5
    return sz


def _fmt_num(val: float, fmt: str = "") -> str:
    if fmt == "%" or (isinstance(fmt, str) and "%" in fmt):
        return f"{val:,.1f}%"
    if abs(val) >= 1_000_000_000:
        return f"{val / 1_000_000_000:,.2f}B"
    if abs(val) >= 1_000_000:
        return f"{val / 1_000_000:,.1f}M"
    if abs(val) >= 10_000:
        return f"{val / 1_000:,.1f}K"
    if abs(val - round(val)) < 0.01:
        return f"{int(round(val)):,}"
    return f"{val:,.1f}"


def _is_numeric_cell(val: str) -> bool:
    s = (val or "").strip()
    if not s or s in {"-", "—", "N/A"}:
        return False
    return bool(re.fullmatch(r"[\+\-\(]?(?:Rp\.?\s*|\$\s*|USD\s*|IDR\s*|€\s*)?[\d.,]+\s*(?:%|B|M|K|Jt|Mlr|T|x|hari|bln|mo)?\)?", s, re.I))


def _safe_float(v: Any) -> float:
    try:
        return float(str(v).replace(",", "").strip())
    except Exception:
        return 0.0


def _is_non_blank_png(png_bytes: bytes, bg_rgb: tuple[int, int, int]) -> bool:
    """Return True if PNG looks like a real rendered chart/diagram (not a blank stub)."""
    if not png_bytes or len(png_bytes) < 2500:
        return False
    try:
        with PILImage.open(io.BytesIO(png_bytes)) as im:
            thumb = im.convert("RGB").resize((160, 90))
            px = list(thumb.getdata())
            diff = sum(
                1 for r, g, b in px
                if (abs(r - bg_rgb[0]) + abs(g - bg_rgb[1]) + abs(b - bg_rgb[2])) > 24
            )
            return (diff / max(1, len(px))) > 0.032
    except Exception:
        return False


# ---------------------------------------------------------------------------
# External Diagram / Chart Renderer Integration (with Crisp Vector Fallbacks)
# ---------------------------------------------------------------------------

def _try_render_mermaid_png(mermaid_code: str, pal: dict[str, Any], title: str = "") -> bytes | None:
    if not mermaid_code or not mermaid_code.strip():
        return None
    try:
        from app.services import diagram_renderer as dr
        bg_rgb = pal["bg"]
        accent_hex = pal["accent_hex"]
        dark_mode = bool(pal["dark_mode"])
        if hasattr(dr, "render_mermaid_diagram_png"):
            try:
                data = dr.render_mermaid_diagram_png(
                    mermaid_code,
                    accent_hex=accent_hex,
                    bg_rgb=bg_rgb,
                    dark_mode=dark_mode,
                    width_px=1600,
                    height_px=760,
                )
                if data and len(data) > 2000:
                    return data
            except TypeError:
                pass
        if hasattr(dr, "render_architecture_diagram_png"):
            data = dr.render_architecture_diagram_png(
                mermaid_code,
                title=title or "Architecture Blueprint",
                brand_hex=accent_hex,
                width=1600,
                height=760,
            )
            if data and len(data) > 2000:
                return data
    except Exception:
        return None
    return None


def _try_render_consulting_chart_png(slide: DeckSlide, pal: dict[str, Any]) -> bytes | None:
    try:
        from app.services.diagram_renderer import render_consulting_chart_png
        data = render_consulting_chart_png(slide, pal, width_px=1440, height_px=820)
        if data and _is_non_blank_png(data, pal["bg"]):
            return data
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Native Vector Consulting Charts (Fallback for all 8 chart types)
# ---------------------------------------------------------------------------

def _draw_vector_chart(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    x: float,
    y_top: float,
    w: float,
    h: float,
) -> None:
    series = slide.chart_series or []
    ctype = (slide.chart_type or "bar").lower()
    if not series:
        _draw_para(
            c,
            escape("No chart data series provided for this slide."),
            _pstyle("no_chart", 10, color_hex=pal["muted_hex"], align=TA_CENTER),
            x, y_top - h * 0.45, w,
        )
        return

    labels = [str(d.get("label", ""))[:18] for d in series]
    v1 = [_safe_float(d.get("value", 0)) for d in series]
    has_v2 = any(d.get("secondary_value") is not None for d in series)
    v2 = [_safe_float(d.get("secondary_value", 0)) for d in series] if has_v2 else []
    fmt = slide.chart_number_format or ""
    s_names = slide.series_names or ["Primary", "Secondary"]
    c1 = pal["accent_hex"]
    c2 = pal["series_colors"][1]
    c_ink = pal["ink_hex"]
    c_muted = pal["muted_hex"]
    c_grid = pal["grid_hex"]

    # Legend if secondary series or donut/stacked
    legend_h = 18.0 if (has_v2 or ctype == "combo") else 0.0
    if legend_h > 0:
        lx = x + 6
        ly = y_top - 9
        c.setFillColor(_rl(c1))
        c.rect(lx, ly - 3, 10, 7, stroke=0, fill=1)
        c.setFillColor(_rl(c_ink))
        c.setFont(FONT_BOLD, 7.6)
        n1 = str(s_names[0] if len(s_names) > 0 else "Primary")[:24]
        c.drawString(lx + 14, ly - 2.5, n1)
        lx += 28 + pdfmetrics.stringWidth(n1, FONT_BOLD, 7.6)
        c.setFillColor(_rl(c2))
        c.rect(lx, ly - 3, 10, 7, stroke=0, fill=1)
        c.setFillColor(_rl(c_ink))
        n2 = str(s_names[1] if len(s_names) > 1 else "Comparison")[:24]
        c.drawString(lx + 14, ly - 2.5, n2)

    px = x + 48
    py_bot = y_top - h + 34
    py_top = y_top - legend_h - 22
    pw = max(60.0, w - 64)
    ph = max(60.0, py_top - py_bot)

    if ctype == "donut":
        total = sum(max(0.0, v) for v in v1) or 1.0
        radius = min(pw * 0.34, ph * 0.44)
        cx = x + w * 0.34
        cy = py_bot + ph * 0.50
        inner_r = radius * 0.56
        angle = 90.0
        palette_seq = pal["series_colors"]
        for i, val in enumerate(v1[:8]):
            frac = max(0.0, val) / total
            extent = frac * 360.0
            if extent <= 0.1:
                continue
            col = palette_seq[i % len(palette_seq)]
            c.saveState()
            c.setFillColor(_rl(col))
            c.setStrokeColor(_rl(pal["surface_hex"]))
            c.setLineWidth(1.5)
            p = c.beginPath()
            p.moveTo(cx, cy)
            steps = max(4, int(extent / 3))
            for s in range(steps + 1):
                ang = math.radians(angle - extent * (s / steps))
                p.lineTo(cx + radius * math.cos(ang), cy + radius * math.sin(ang))
            p.close()
            c.drawPath(p, stroke=1, fill=1)
            c.restoreState()
            angle -= extent
        # Cut center hole
        c.saveState()
        c.setFillColor(_rl(pal["surface_hex"]))
        c.circle(cx, cy, inner_r, stroke=0, fill=1)
        c.setFillColor(_rl(c_ink))
        c.setFont(FONT_BOLD, 13.5)
        c.drawCentredString(cx, cy + 2, _fmt_num(total, fmt))
        c.setFillColor(_rl(c_muted))
        c.setFont(FONT_REG, 7.5)
        c.drawCentredString(cx, cy - 11, (slide.chart_unit or "TOTAL")[:16].upper())
        c.restoreState()

        # Right legend with percentages
        lx = cx + radius + 24
        ly_top = cy + min(len(v1[:8]), 8) * 12.0
        for i, (lbl, val) in enumerate(zip(labels[:8], v1[:8])):
            pct = (max(0.0, val) / total) * 100.0
            col = palette_seq[i % len(palette_seq)]
            ry = ly_top - i * 24.0
            c.setFillColor(_rl(col))
            c.roundRect(lx, ry - 4, 10, 10, 2.5, stroke=0, fill=1)
            c.setFillColor(_rl(c_ink))
            c.setFont(FONT_BOLD, 8.2)
            c.drawString(lx + 15, ry - 1.5, f"{lbl[:22]}")
            c.setFillColor(_rl(c_muted))
            c.setFont(FONT_REG, 7.6)
            c.drawString(lx + 15, ry - 11, f"{_fmt_num(val, fmt)}  ({pct:.1f}%)")
        return

    if ctype == "horizontal_bar":
        n = min(len(labels), 10)
        vals = v1[:n]
        lbls = labels[:n]
        max_v = max([abs(v) for v in vals] + [1.0]) * 1.16
        label_col_w = 104.0
        bx0 = x + label_col_w
        bw_max = max(40.0, w - label_col_w - 58)
        row_step = ph / max(1, n)
        bar_h = min(22.0, row_step * 0.62)
        c.saveState()
        c.setStrokeColor(_rl(c_grid))
        c.setLineWidth(0.5)
        for g in range(5):
            gx = bx0 + bw_max * (g / 4.0)
            c.line(gx, py_bot, gx, py_top)
            c.setFillColor(_rl(c_muted))
            c.setFont(FONT_REG, 6.8)
            c.drawCentredString(gx, py_bot - 12, _fmt_num(max_v * (g / 4.0), fmt))
        for i in range(n):
            ry = py_top - (i + 0.5) * row_step
            bw = max(2.0, (max(0.0, vals[i]) / max_v) * bw_max)
            bar_col = pal["accent_hex"] if (i == 0 or labels[i].lower() == (slide.highlight_label or "").lower()) else (pal["series_colors"][1] if i % 2 else pal["accent_light_hex"])
            c.setFillColor(_rl(bar_col))
            c.roundRect(bx0, ry - bar_h / 2, bw, bar_h, 3, stroke=0, fill=1)
            c.setFillColor(_rl(c_ink))
            c.setFont(FONT_REG, 8.0)
            c.drawRightString(bx0 - 8, ry - 2.6, lbls[i][:18])
            c.setFont(FONT_BOLD, 7.8)
            c.drawString(bx0 + bw + 5, ry - 2.6, _fmt_num(vals[i], fmt))
        c.restoreState()
        return

    if ctype == "waterfall":
        n = min(len(labels), 10)
        vals = v1[:n]
        lbls = labels[:n]
        running = [0.0]
        cum = 0.0
        for i, val in enumerate(vals):
            is_total = (i == n - 1 and re.search(r"total|net|end|final|jumlah", lbls[i], re.I)) or (i == 0)
            if is_total:
                cum = val
                running.append(cum)
            else:
                cum += val
                running.append(cum)
        all_pts = running + [0.0]
        lo, hi = min(all_pts), max(all_pts)
        span = max(1.0, hi - lo)
        lo -= span * 0.08
        hi += span * 0.16
        def y_map(v: float) -> float:
            return py_bot + ((v - lo) / (hi - lo)) * ph

        c.saveState()
        for g in range(5):
            gv = lo + (hi - lo) * (g / 4.0)
            gy = y_map(gv)
            c.setStrokeColor(_rl(c_grid))
            c.setLineWidth(0.5)
            c.line(px, gy, px + pw, gy)
            c.setFillColor(_rl(c_muted))
            c.setFont(FONT_REG, 6.8)
            c.drawRightString(px - 6, gy - 2.5, _fmt_num(gv, fmt))
        step = pw / max(1, n)
        bw = min(44.0, step * 0.62)
        prev_top = 0.0
        for i in range(n):
            cx = px + (i + 0.5) * step
            is_total = (i == n - 1 and re.search(r"total|net|end|final|jumlah", lbls[i], re.I)) or (i == 0)
            if is_total:
                y0, y1 = y_map(0.0), y_map(vals[i])
                col = pal["primary_hex"] if not pal["dark_mode"] else pal["accent_hex"]
                prev_top = vals[i]
            else:
                start = prev_top
                end = start + vals[i]
                y0, y1 = y_map(start), y_map(end)
                col = pal["pos_hex"] if vals[i] >= 0 else pal["neg_hex"]
                prev_top = end
            top_y, bot_y = max(y0, y1), min(y0, y1)
            c.setFillColor(_rl(col))
            c.roundRect(cx - bw / 2, bot_y, bw, max(2.0, top_y - bot_y), 2.5, stroke=0, fill=1)
            if i > 0 and not is_total:
                c.setStrokeColor(_rl(c_muted))
                c.setDash(2, 2)
                c.setLineWidth(0.6)
                c.line(cx - step + bw / 2, y0, cx - bw / 2, y0)
                c.setDash()
            c.setFillColor(_rl(c_ink))
            c.setFont(FONT_BOLD, 7.2)
            txt = _fmt_num(vals[i], fmt) if is_total else (("+" if vals[i] >= 0 else "") + _fmt_num(vals[i], fmt))
            c.drawCentredString(cx, top_y + 4, txt)
            c.setFillColor(_rl(c_muted))
            c.setFont(FONT_REG, 7.0)
            c.drawCentredString(cx, py_bot - 13, lbls[i][:12])
        c.restoreState()
        return

    # Vertical coordinate system for bar / stacked_bar / combo / line / area
    n = min(len(labels), 12)
    lbls = labels[:n]
    vals1 = v1[:n]
    vals2 = v2[:n] if has_v2 else []

    if ctype == "stacked_bar" and has_v2:
        max_v = max([a + b for a, b in zip(vals1, vals2)] + [1.0]) * 1.18
        min_v = 0.0
    else:
        combined = vals1 + (vals2 if (has_v2 and ctype != "combo") else [])
        max_v = max(combined + [1.0]) * 1.18
        min_v = min(0.0, min(combined))

    span = max(1.0, max_v - min_v)
    def y_of(v: float) -> float:
        return py_bot + ((v - min_v) / span) * ph

    c.saveState()
    # Gridlines & Y labels
    for g in range(5):
        gv = min_v + span * (g / 4.0)
        gy = y_of(gv)
        c.setStrokeColor(_rl(c_grid))
        c.setLineWidth(0.55)
        c.line(px, gy, px + pw, gy)
        c.setFillColor(_rl(c_muted))
        c.setFont(FONT_REG, 6.8)
        c.drawRightString(px - 6, gy - 2.5, _fmt_num(gv, fmt))
    # Baseline
    y_zero = y_of(0.0)
    c.setStrokeColor(_rl(pal["border_hex"]))
    c.setLineWidth(0.9)
    c.line(px, y_zero, px + pw, y_zero)

    step = pw / max(1, n)
    if ctype in {"line", "area"}:
        pts1 = [(px + (i + 0.5) * step, y_of(vals1[i])) for i in range(n)]
        if ctype == "area" and n >= 2:
            c.setFillColor(_rl(pal["accent_soft_hex"]))
            p = c.beginPath()
            p.moveTo(pts1[0][0], y_zero)
            for qx, qy in pts1:
                p.lineTo(qx, qy)
            p.lineTo(pts1[-1][0], y_zero)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
        c.setStrokeColor(_rl(c1))
        c.setLineWidth(2.2)
        for i in range(n - 1):
            c.line(pts1[i][0], pts1[i][1], pts1[i + 1][0], pts1[i + 1][1])
        for i, (qx, qy) in enumerate(pts1):
            c.setFillColor(_rl(pal["surface_hex"]))
            c.setStrokeColor(_rl(c1))
            c.setLineWidth(1.8)
            c.circle(qx, qy, 3.6, stroke=1, fill=1)
            c.setFillColor(_rl(c_ink))
            c.setFont(FONT_BOLD, 6.8)
            c.drawCentredString(qx, qy + 7, _fmt_num(vals1[i], fmt))
        if has_v2:
            pts2 = [(px + (i + 0.5) * step, y_of(vals2[i])) for i in range(n)]
            c.setStrokeColor(_rl(c2))
            c.setLineWidth(1.8)
            c.setDash(4, 2)
            for i in range(n - 1):
                c.line(pts2[i][0], pts2[i][1], pts2[i + 1][0], pts2[i + 1][1])
            c.setDash()
            for qx, qy in pts2:
                c.setFillColor(_rl(c2))
                c.circle(qx, qy, 3.0, stroke=0, fill=1)
    else:
        # bar | stacked_bar | combo
        bw = min(46.0, step * (0.58 if not (has_v2 and ctype == "bar") else 0.34))
        for i in range(n):
            cx = px + (i + 0.5) * step
            if ctype == "stacked_bar" and has_v2:
                y1 = y_of(vals1[i])
                y2 = y_of(vals1[i] + vals2[i])
                c.setFillColor(_rl(c1))
                c.rect(cx - bw / 2, y_zero, bw, max(1.0, y1 - y_zero), stroke=0, fill=1)
                c.setFillColor(_rl(c2))
                c.roundRect(cx - bw / 2, y1, bw, max(1.0, y2 - y1), 2, stroke=0, fill=1)
                c.setFillColor(_rl(c_ink))
                c.setFont(FONT_BOLD, 6.8)
                c.drawCentredString(cx, y2 + 4, _fmt_num(vals1[i] + vals2[i], fmt))
            elif ctype == "bar" and has_v2:
                y1 = y_of(vals1[i])
                y2 = y_of(vals2[i])
                c.setFillColor(_rl(c1))
                c.roundRect(cx - bw - 1.5, min(y_zero, y1), bw, max(1.5, abs(y1 - y_zero)), 2, stroke=0, fill=1)
                c.setFillColor(_rl(c2))
                c.roundRect(cx + 1.5, min(y_zero, y2), bw, max(1.5, abs(y2 - y_zero)), 2, stroke=0, fill=1)
                c.setFillColor(_rl(c_ink))
                c.setFont(FONT_BOLD, 6.2)
                c.drawCentredString(cx - bw / 2 - 1.5, max(y_zero, y1) + 3.5, _fmt_num(vals1[i], fmt))
            else:
                y1 = y_of(vals1[i])
                col = c1 if (i == n - 1 or lbls[i].lower() == (slide.highlight_label or "").lower()) else pal["series_colors"][0]
                if slide.highlight_label and lbls[i].lower() != slide.highlight_label.lower():
                    col = pal["accent_light_hex"] if not pal["dark_mode"] else pal["surface_alt_hex"]
                c.setFillColor(_rl(col))
                c.roundRect(cx - bw / 2, min(y_zero, y1), bw, max(1.5, abs(y1 - y_zero)), 2.5, stroke=0, fill=1)
                c.setFillColor(_rl(c_ink))
                c.setFont(FONT_BOLD, 7.0)
                c.drawCentredString(cx, max(y_zero, y1) + 4, _fmt_num(vals1[i], fmt))

        if ctype == "combo" and has_v2:
            m2 = max(vals2 + [1.0]) * 1.18
            mn2 = min(0.0, min(vals2))
            sp2 = max(1.0, m2 - mn2)
            pts2 = [(px + (i + 0.5) * step, py_bot + ((vals2[i] - mn2) / sp2) * ph) for i in range(n)]
            c.setStrokeColor(_rl(c2))
            c.setLineWidth(2.1)
            for i in range(n - 1):
                c.line(pts2[i][0], pts2[i][1], pts2[i + 1][0], pts2[i + 1][1])
            for i, (qx, qy) in enumerate(pts2):
                c.setFillColor(_rl(pal["surface_hex"]))
                c.setStrokeColor(_rl(c2))
                c.setLineWidth(1.6)
                c.circle(qx, qy, 3.3, stroke=1, fill=1)
                c.setFillColor(_rl(c2))
                c.setFont(FONT_BOLD, 6.4)
                c.drawCentredString(qx, qy + 6.5, _fmt_num(vals2[i], ""))

    # X labels
    for i in range(n):
        cx = px + (i + 0.5) * step
        c.setFillColor(_rl(c_muted))
        c.setFont(FONT_REG, 7.0)
        c.drawCentredString(cx, py_bot - 13, lbls[i][:13])
    c.restoreState()


# ---------------------------------------------------------------------------
# Slide Chrome (Header, Takeaway Bar, Footer, Internal Cue)
# ---------------------------------------------------------------------------

def _draw_slide_chrome(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    deck: DeckProjectRecord,
    pal: dict[str, Any],
    logo: tuple[bytes, int, int] | None,
    page_num: int,
    total_pages: int,
    mode: str,
    title_suffix: str = "",
) -> tuple[float, float]:
    """Draw slide background, header, takeaway bar, and footer.
    Returns (body_top_y, body_bottom_y) safe drawable region.
    """
    c.saveState()
    c.setFillColor(_rl(pal["bg_hex"]))
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
    # Top brand hairline bar
    c.setFillColor(_rl(pal["accent_hex"]))
    c.rect(0, PAGE_H - 4.5, PAGE_W, 4.5, stroke=0, fill=1)
    c.restoreState()

    llm_prov = deck.llm_provider_used or ""
    y_cursor = PAGE_H - 22.0

    # Top-right logo + optional internal verification badge
    right_reserve = 0.0
    if logo:
        dw = _draw_logo_box(c, logo, PAGE_W - MARGIN_X - 110, PAGE_H - 15, 110, 26, align_right=True)
        right_reserve = dw + 14
    if mode == "internal":
        b_lbl, b_bg, b_fg = _badge_meta(slide.verification_badge)
        bw = pdfmetrics.stringWidth(b_lbl, FONT_BOLD, 6.8) + 14
        _draw_pill(c, b_lbl, PAGE_W - MARGIN_X - right_reserve - bw, PAGE_H - 28, b_bg, b_fg, font_size=6.8, pad_x=7, h=14.5)
        right_reserve += bw + 10

    # Kicker
    kicker = _safe_text(slide.kicker or deck.brief.brand_name or slide.layout.replace("_", " "), mode, llm_prov).upper()
    c.setFillColor(_rl(pal["accent_hex"]))
    c.setFont(FONT_BOLD, 8.0)
    c.drawString(MARGIN_X, y_cursor - 6, kicker[:52])
    y_cursor -= 15.0

    # Action title (auto-scaled)
    raw_title = _safe_text(slide.action_title, mode, llm_prov) + title_suffix
    title_max_w = CONTENT_W - right_reserve
    t_size = _fit_font_size(raw_title, FONT_BOLD, title_max_w * 1.0, 20.5, 15.5)
    t_style = _pstyle("slide_title", size=t_size, leading=t_size * 1.18, color_hex=pal["ink_hex"], bold=True)
    th = _draw_para(c, escape(raw_title), t_style, MARGIN_X, y_cursor, title_max_w, max_h=44.0)
    y_cursor -= max(22.0, th) + 3.0

    # Optional subtitle
    if slide.subtitle:
        sub_txt = _safe_text(slide.subtitle, mode, llm_prov)
        sub_style = _pstyle("slide_sub", size=9.2, leading=11.8, color_hex=pal["muted_hex"])
        sh = _draw_para(c, escape(sub_txt), sub_style, MARGIN_X, y_cursor, CONTENT_W, max_h=16.0)
        y_cursor -= sh + 4.0

    # Header hairline divider
    c.saveState()
    c.setStrokeColor(_rl(pal["border_hex"]))
    c.setLineWidth(0.75)
    c.line(MARGIN_X, y_cursor - 1, PAGE_W - MARGIN_X, y_cursor - 1)
    c.setStrokeColor(_rl(pal["accent_hex"]))
    c.setLineWidth(2.0)
    c.line(MARGIN_X, y_cursor - 1, MARGIN_X + 58, y_cursor - 1)
    c.restoreState()
    body_top = y_cursor - 14.0

    # Footer bar
    footer_h = 26.0
    c.saveState()
    c.setStrokeColor(_rl(pal["border_hex"]))
    c.setLineWidth(0.6)
    c.line(MARGIN_X, footer_h, PAGE_W - MARGIN_X, footer_h)
    c.restoreState()

    src_note = _clean_source_note(slide.source_note, mode, llm_prov)
    brand_tag = (deck.brief.brand_name or deck.title or "Executive Briefing")[:46]
    ftr_left = f"{src_note}" if src_note else f"{brand_tag}"
    c.setFillColor(_rl(pal["muted_hex"]))
    c.setFont(FONT_REG, 7.2)
    c.drawString(MARGIN_X, 9.5, ftr_left[:110])

    # Confidential marker
    if mode == "internal":
        c.setFillColor(_rl(pal["warn_hex"]))
        c.setFont(FONT_BOLD, 6.8)
        c.drawCentredString(PAGE_W / 2.0, 9.5, "INTERNAL EDITION · INCLUDES PRESENTER CUES & FACT-CHECK")
    else:
        c.setFillColor(_rl(pal["muted_hex"]))
        c.setFont(FONT_REG, 7.0)
        c.drawCentredString(PAGE_W / 2.0, 9.5, brand_tag[:52])

    c.setFillColor(_rl(pal["ink_hex"]))
    c.setFont(FONT_BOLD, 8.0)
    c.drawRightString(PAGE_W - MARGIN_X, 9.5, f"{page_num:02d} / {total_pages:02d}")

    body_bottom = footer_h + 10.0

    # Internal mode presenter cue strip
    if mode == "internal" and slide.speaker_notes:
        cue_h = 18.0
        cue_text = "CUE: " + re.sub(r"\s+", " ", slide.speaker_notes.strip())[:160]
        _draw_round_card(
            c, MARGIN_X, body_bottom + cue_h, CONTENT_W, cue_h,
            fill_hex="#FFFBEB" if not pal["dark_mode"] else "#292014",
            border_hex="#FDE68A" if not pal["dark_mode"] else "#78350F",
            radius=4.0,
        )
        c.setFillColor(_rl("#92400E" if not pal["dark_mode"] else "#FCD34D"))
        c.setFont(FONT_ITALIC, 6.9)
        c.drawString(MARGIN_X + 8, body_bottom + 5.6, cue_text)
        body_bottom += cue_h + 6.0

    # Bottom "So-What / Executive Takeaway" strip
    if slide.takeaway_callout:
        tk_txt = _rich_markup(slide.takeaway_callout, mode, llm_prov, bold_color=pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"])
        tk_h = 34.0
        _draw_round_card(
            c, MARGIN_X, body_bottom + tk_h, CONTENT_W, tk_h,
            fill_hex=pal["accent_soft_hex"],
            border_hex=pal["border_hex"],
            radius=6.0,
            left_accent_hex=pal["accent_hex"],
        )
        c.setFillColor(_rl(pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"]))
        c.setFont(FONT_BOLD, 7.2)
        c.drawString(MARGIN_X + 14, body_bottom + tk_h - 13, "SO WHAT:")
        tk_style = _pstyle("tk_style", size=8.6, leading=11.0, color_hex=pal["ink_hex"])
        _draw_para(c, tk_txt, tk_style, MARGIN_X + 64, body_bottom + tk_h - 6.5, CONTENT_W - 76, max_h=24.0)
        body_bottom += tk_h + 10.0

    return body_top, body_bottom


# ---------------------------------------------------------------------------
# Layout Renderers (All 13 Layouts)
# ---------------------------------------------------------------------------

def _render_cover(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    deck: DeckProjectRecord,
    pal: dict[str, Any],
    logo: tuple[bytes, int, int] | None,
    mode: str,
) -> None:
    c.saveState()
    hero_raw = _resolve_hero_visual_raw(slide, pal, allow_fallback=False)
    scrimmed = _build_scrimmed_cover_png(hero_raw, _hex_to_rgb(pal["cover_bg_hex"], (15, 23, 42))) if hero_raw else None
    if scrimmed:
        try:
            c.drawImage(ImageReader(io.BytesIO(scrimmed)), 0, 0, width=PAGE_W, height=PAGE_H, preserveAspectRatio=False)
        except Exception:
            scrimmed = None
    if not scrimmed:
        c.setFillColor(_rl(pal["cover_bg_hex"]))
        c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)

        # Subtle geometric executive accent overlays
        c.setFillColor(_rl(_rgb_to_hex(_mix_rgb(_hex_to_rgb(pal["cover_bg_hex"]), pal["accent_rgb"], 0.22))))
        p = c.beginPath()
        p.moveTo(PAGE_W * 0.66, 0)
        p.lineTo(PAGE_W, 0)
        p.lineTo(PAGE_W, PAGE_H)
        p.lineTo(PAGE_W * 0.80, PAGE_H)
        p.close()
        c.drawPath(p, stroke=0, fill=1)

        c.setStrokeColor(_rl(pal["accent_hex"]))
        c.setLineWidth(1.0)
        c.setStrokeAlpha(0.32)
        c.circle(PAGE_W * 0.90, PAGE_H * 0.72, 165, stroke=1, fill=0)
        c.circle(PAGE_W * 0.90, PAGE_H * 0.72, 118, stroke=1, fill=0)
    c.restoreState()

    # Left vertical accent rail
    c.setFillColor(_rl(pal["accent_hex"]))
    c.rect(0, 0, 10, PAGE_H, stroke=0, fill=1)

    llm_prov = deck.llm_provider_used or ""
    pad_x = 0.82 * inch

    # Top row: logo / brand name + mode chip
    if logo:
        _draw_logo_box(c, logo, pad_x, PAGE_H - 42, 175, 44, align_right=False)
    else:
        brand_lbl = (deck.brief.brand_name or "DECKARCHITECT").upper()
        c.setFillColor(_rl("#FFFFFF"))
        c.setFont(FONT_BOLD, 12.5)
        c.drawString(pad_x, PAGE_H - 64, brand_lbl[:38])

    if mode == "internal":
        _draw_pill(c, "INTERNAL REVIEW COPY", PAGE_W - pad_x - 138, PAGE_H - 60, "#F59E0B", "#1C1917", font_size=7.4, h=18)

    # Customer / Audience Pill
    cust = deck.brief.customer_name or deck.brief.audience or "EXECUTIVE BRIEFING"
    pill_y = PAGE_H - 148
    _draw_pill(
        c,
        f"PREPARED FOR  ·  {cust.upper()[:42]}",
        pad_x,
        pill_y,
        _rgb_to_hex(_mix_rgb(pal["accent_rgb"], _hex_to_rgb(pal["cover_bg_hex"]), 0.55)),
        "#FFFFFF",
        border_hex=pal["accent_hex"],
        font_size=8.0,
        pad_x=11,
        h=21,
    )

    # Hero Title
    title_txt = _safe_text(slide.action_title or deck.title, mode, llm_prov)
    t_size = _fit_font_size(title_txt, FONT_BOLD, PAGE_W * 0.72, 34.0, 22.0)
    t_style = _pstyle("cov_title", size=t_size, leading=t_size * 1.15, color_hex="#FFFFFF", bold=True)
    th = _draw_para(c, escape(title_txt), t_style, pad_x, PAGE_H - 178, PAGE_W * 0.70, max_h=128)

    # Accent Rule
    rule_y = PAGE_H - 188 - th
    c.setFillColor(_rl(pal["accent_hex"]))
    c.roundRect(pad_x, rule_y, 92, 4.2, 2.1, stroke=0, fill=1)

    # Subtitle / Core Thesis
    sub_txt = _safe_text(slide.subtitle or deck.brief.core_thesis or deck.brief.goal, mode, llm_prov)
    if sub_txt:
        sub_style = _pstyle("cov_sub", size=13.5, leading=18.2, color_hex="#CBD5E1")
        _draw_para(c, escape(sub_txt), sub_style, pad_x, rule_y - 16, PAGE_W * 0.66, max_h=68)

    # Optional 3-KPI hero strip
    kpis = slide.kpi_cards[:4] if slide.kpi_cards else []
    if kpis:
        strip_y_top = 152.0
        gap = 14.0
        card_w = min(210.0, (PAGE_W - 2 * pad_x - gap * (len(kpis) - 1)) / len(kpis))
        for i, kc in enumerate(kpis):
            kx = pad_x + i * (card_w + gap)
            _draw_round_card(
                c, kx, strip_y_top, card_w, 72.0,
                fill_hex=_rgb_to_hex(_mix_rgb(_hex_to_rgb(pal["cover_bg_hex"]), (255, 255, 255), 0.08)),
                border_hex=_rgb_to_hex(_mix_rgb(_hex_to_rgb(pal["cover_bg_hex"]), (255, 255, 255), 0.22)),
                radius=7.0,
                top_accent_hex=pal["accent_hex"],
            )
            c.setFillColor(_rl("#94A3B8"))
            c.setFont(FONT_BOLD, 7.2)
            c.drawString(kx + 13, strip_y_top - 22, str(kc.get("label", ""))[:26].upper())
            c.setFillColor(_rl("#FFFFFF"))
            c.setFont(FONT_BOLD, 19.0)
            c.drawString(kx + 13, strip_y_top - 47, str(kc.get("value", ""))[:16])
            delta = str(kc.get("delta", "")).strip()
            if delta:
                c.setFillColor(_rl(pal["accent_light_hex"]))
                c.setFont(FONT_REG, 7.6)
                c.drawString(kx + 13, strip_y_top - 62, delta[:24])

    # Bottom Metadata Bar
    c.saveState()
    c.setStrokeColor(_rl("#334155"))
    c.setLineWidth(0.7)
    c.line(pad_x, 54, PAGE_W - pad_x, 54)
    c.restoreState()

    today_str = dt.date.today().strftime("%d %B %Y")
    meta_items = [
        ("PRESENTER", deck.brief.brand_name or "Executive Strategy Team"),
        ("AUDIENCE", deck.brief.audience or "Leadership"),
        ("DATE", today_str),
        ("SCOPE", f"{len(deck.slides)} Slides · {deck.brief.currency}"),
    ]
    mx = pad_x
    step = (PAGE_W - 2 * pad_x) / len(meta_items)
    for k, v in meta_items:
        c.setFillColor(_rl("#94A3B8"))
        c.setFont(FONT_BOLD, 6.8)
        c.drawString(mx, 36, k)
        c.setFillColor(_rl("#F1F5F9"))
        c.setFont(FONT_REG, 9.0)
        c.drawString(mx, 23, str(v)[:30])
        mx += step


def _render_section_divider(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    deck: DeckProjectRecord,
    pal: dict[str, Any],
    logo: tuple[bytes, int, int] | None,
    page_num: int,
    total_pages: int,
    mode: str,
) -> None:
    c.saveState()
    hero_raw = _resolve_hero_visual_raw(slide, pal, allow_fallback=False)
    scrimmed = _build_scrimmed_cover_png(hero_raw, _hex_to_rgb(pal["cover_bg_hex"], (15, 23, 42))) if hero_raw else None
    if scrimmed:
        try:
            c.drawImage(ImageReader(io.BytesIO(scrimmed)), 0, 0, width=PAGE_W, height=PAGE_H, preserveAspectRatio=False)
        except Exception:
            scrimmed = None
    if not scrimmed:
        c.setFillColor(_rl(pal["cover_bg_hex"]))
        c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
    c.setFillColor(_rl(pal["accent_hex"]))
    c.rect(0, 0, PAGE_W, 5.5, stroke=0, fill=1)
    # Oversized section numeral watermark
    idx_txt = f"{slide.slide_number:02d}"
    c.setFillColor(_rl(_rgb_to_hex(_mix_rgb(_hex_to_rgb(pal["cover_bg_hex"]), pal["accent_rgb"], 0.28))))
    if scrimmed:
        c.setFillAlpha(0.32)
    c.setFont(FONT_BOLD, 190)
    c.drawRightString(PAGE_W - 58, PAGE_H * 0.22, idx_txt)
    c.restoreState()

    if logo:
        _draw_logo_box(c, logo, 0.85 * inch, PAGE_H - 36, 130, 32, align_right=False)

    llm_prov = deck.llm_provider_used or ""
    px = 0.85 * inch
    kicker = _safe_text(slide.kicker or f"SECTION {slide.slide_number:02d}", mode, llm_prov).upper()
    c.setFillColor(_rl(pal["accent_light_hex"]))
    c.setFont(FONT_BOLD, 9.5)
    c.drawString(px, PAGE_H * 0.62, kicker[:42])

    c.setFillColor(_rl(pal["accent_hex"]))
    c.roundRect(px, PAGE_H * 0.585, 68, 4.0, 2.0, stroke=0, fill=1)

    t_style = _pstyle("sec_title", size=34.0, leading=39.0, color_hex="#FFFFFF", bold=True)
    th = _draw_para(c, escape(_safe_text(slide.action_title, mode, llm_prov)), t_style, px, PAGE_H * 0.56, PAGE_W * 0.65, max_h=120)

    if slide.subtitle:
        sub_style = _pstyle("sec_sub", size=13.0, leading=17.5, color_hex="#CBD5E1")
        _draw_para(c, escape(_safe_text(slide.subtitle, mode, llm_prov)), sub_style, px, PAGE_H * 0.56 - th - 14, PAGE_W * 0.60, max_h=65)

    # Preview chips from bullets
    if slide.bullets:
        bx = px
        by = 112
        for b in slide.bullets[:3]:
            clean = re.sub(r"\*\*", "", _safe_text(b, mode, llm_prov))[:34]
            bw = _draw_pill(c, clean, bx, by, "#1E293B", "#E2E8F0", border_hex=pal["accent_hex"], font_size=8.0, pad_x=11, h=22, bold=False)
            bx += bw + 10

    c.setFillColor(_rl("#94A3B8"))
    c.setFont(FONT_BOLD, 8.2)
    c.drawRightString(PAGE_W - 0.85 * inch, 22, f"{page_num:02d} / {total_pages:02d}")


def _render_kpi_grid(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    kpis = slide.kpi_cards[:4] or [{"label": slide.key_metric_label or "Headline Metric", "value": slide.key_metric_value or "—", "delta": ""}]
    n = len(kpis)
    gap = 14.0
    card_w = (CONTENT_W - gap * (n - 1)) / n
    avail_h = top_y - bot_y
    kpi_h = min(132.0, avail_h * 0.44)

    for i, kc in enumerate(kpis):
        kx = MARGIN_X + i * (card_w + gap)
        _draw_round_card(
            c, kx, top_y, card_w, kpi_h,
            fill_hex=pal["surface_hex"], border_hex=pal["border_hex"],
            radius=9.0, top_accent_hex=pal["accent_hex"] if i == 0 else pal["series_colors"][i % len(pal["series_colors"])],
        )
        lbl = _safe_text(kc.get("label", ""), mode, llm_prov).upper()
        c.setFillColor(_rl(pal["muted_hex"]))
        c.setFont(FONT_BOLD, 8.0)
        c.drawString(kx + 16, top_y - 26, lbl[:28])

        val = _safe_text(kc.get("value", "—"), mode, llm_prov)
        v_size = _fit_font_size(val, FONT_BOLD, card_w - 32, 28.0, 16.0)
        c.setFillColor(_rl(pal["ink_hex"]))
        c.setFont(FONT_BOLD, v_size)
        c.drawString(kx + 16, top_y - 66, val[:18])

        delta = _safe_text(kc.get("delta", ""), mode, llm_prov)
        if delta:
            is_neg = delta.startswith("-") or "down" in delta.lower() or "drop" in delta.lower()
            is_pos = delta.startswith("+") or "up" in delta.lower() or "growth" in delta.lower()
            d_bg = ("#FEE2E2" if is_neg else "#DCFCE7" if is_pos else pal["surface_alt_hex"]) if not pal["dark_mode"] else ("#3F1D1D" if is_neg else "#064E3B" if is_pos else pal["surface_alt_hex"])
            d_fg = (pal["neg_hex"] if is_neg else pal["pos_hex"] if is_pos else pal["muted_hex"])
            _draw_pill(c, delta[:26], kx + 16, top_y - kpi_h + 22, d_bg, d_fg, font_size=7.8, pad_x=8, h=17)

    # Bullets panel underneath
    bullets = slide.bullets[:6]
    if bullets:
        panel_top = top_y - kpi_h - 18.0
        panel_h = max(60.0, panel_top - bot_y)
        _draw_round_card(
            c, MARGIN_X, panel_top, CONTENT_W, panel_h,
            fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=9.0,
        )
        c.setFillColor(_rl(pal["accent_hex"]))
        c.setFont(FONT_BOLD, 8.0)
        c.drawString(MARGIN_X + 18, panel_top - 19, "KEY DRIVERS & EXECUTIVE SYNTHESIS")

        cols = 2 if len(bullets) >= 4 else 1
        col_gap = 28.0
        col_w = (CONTENT_W - 36 - col_gap * (cols - 1)) / cols
        b_style = _pstyle("kpi_bul", size=9.6, leading=13.5, color_hex=pal["ink_hex"])
        per_col = math.ceil(len(bullets) / cols)
        for ci in range(cols):
            bx = MARGIN_X + 18 + ci * (col_w + col_gap)
            by = panel_top - 36
            for b in bullets[ci * per_col:(ci + 1) * per_col]:
                c.setFillColor(_rl(pal["accent_hex"]))
                c.circle(bx + 4, by - 5.5, 2.8, stroke=0, fill=1)
                bh = _draw_para(c, _rich_markup(b, mode, llm_prov, bold_color=pal["ink_hex"]), b_style, bx + 13, by, col_w - 14, max_h=60)
                by -= max(24.0, bh + 10.0)


def _render_chart_insight(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    avail_h = top_y - bot_y
    gap = 18.0
    left_w = CONTENT_W * 0.60
    right_w = CONTENT_W - left_w - gap
    rx = MARGIN_X + left_w + gap

    # Left chart card
    _draw_round_card(c, MARGIN_X, top_y, left_w, avail_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=9.0)
    chart_title = _safe_text(slide.chart_title or slide.action_title, mode, llm_prov)
    c.setFillColor(_rl(pal["ink_hex"]))
    c.setFont(FONT_BOLD, 10.0)
    c.drawString(MARGIN_X + 16, top_y - 21, chart_title[:56])
    if slide.chart_unit:
        c.setFillColor(_rl(pal["muted_hex"]))
        c.setFont(FONT_REG, 7.6)
        c.drawRightString(MARGIN_X + left_w - 16, top_y - 20, _safe_text(slide.chart_unit, mode, llm_prov)[:24])

    chart_top = top_y - 34.0
    chart_h = avail_h - 46.0
    png_bytes = _try_render_consulting_chart_png(slide, pal)
    if png_bytes:
        try:
            c.drawImage(
                ImageReader(io.BytesIO(png_bytes)),
                MARGIN_X + 10, chart_top - chart_h,
                width=left_w - 20, height=chart_h,
                preserveAspectRatio=True, mask="auto",
            )
        except Exception:
            _draw_vector_chart(c, slide, pal, MARGIN_X + 10, chart_top, left_w - 20, chart_h)
    else:
        _draw_vector_chart(c, slide, pal, MARGIN_X + 10, chart_top, left_w - 20, chart_h)

    # Right panel: optional Hero KPI + wrapped bold-lead bullets
    ry = top_y
    if slide.key_metric_value:
        kh = 82.0
        _draw_round_card(
            c, rx, ry, right_w, kh,
            fill_hex=pal["accent_soft_hex"], border_hex=pal["accent_hex"],
            radius=9.0, left_accent_hex=pal["accent_hex"], line_width=0.9,
        )
        c.setFillColor(_rl(pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"]))
        c.setFont(FONT_BOLD, 7.8)
        c.drawString(rx + 18, ry - 21, _safe_text(slide.key_metric_label or "HEADLINE METRIC", mode, llm_prov).upper()[:30])
        mv = _safe_text(slide.key_metric_value, mode, llm_prov)
        mv_sz = _fit_font_size(mv, FONT_BOLD, right_w - 34, 27.0, 16.0)
        c.setFillColor(_rl(pal["ink_hex"]))
        c.setFont(FONT_BOLD, mv_sz)
        c.drawString(rx + 18, ry - 58, mv[:18])
        ry -= kh + 14.0

    bullets_h = max(80.0, ry - bot_y)
    _draw_round_card(c, rx, ry, right_w, bullets_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=9.0)
    c.setFillColor(_rl(pal["accent_hex"]))
    c.setFont(FONT_BOLD, 8.0)
    c.drawString(rx + 16, ry - 20, "ANALYTICAL INSIGHTS")

    by = ry - 36.0
    b_style = _pstyle("ci_bul", size=9.4, leading=13.2, color_hex=pal["ink_hex"])
    for b in slide.bullets[:6]:
        if by < bot_y + 20:
            break
        c.setFillColor(_rl(pal["accent_hex"]))
        c.circle(rx + 20, by - 5.2, 2.7, stroke=0, fill=1)
        bh = _draw_para(c, _rich_markup(b, mode, llm_prov, bold_color=pal["ink_hex"]), b_style, rx + 30, by, right_w - 44, max_h=68)
        by -= max(22.0, bh + 11.0)


def _render_comparison_split(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    avail_h = top_y - bot_y
    gap = 34.0
    col_w = (CONTENT_W - gap) / 2.0
    left = slide.left_column or {"title": "Current State", "items": slide.bullets[:3]}
    right = slide.right_column or {"title": "Target State", "items": slide.bullets[3:6]}

    right_text = (str(right.get("title", "")) + " " + str(right.get("badge", ""))).lower()
    left_text = (str(left.get("title", "")) + " " + str(left.get("badge", ""))).lower()
    rec_right = any(k in right_text for k in ("recommend", "target", "proposed", "future", "optimal", "new")) or not any(k in left_text for k in ("recommend", "target", "proposed"))

    for idx, col in enumerate((left, right)):
        cx = MARGIN_X + idx * (col_w + gap)
        is_rec = (idx == 1 and rec_right) or (idx == 0 and not rec_right)
        hdr_bg = pal["accent_hex"] if is_rec else (pal["surface_alt_hex"] if pal["dark_mode"] else "#334155")
        border = pal["accent_hex"] if is_rec else pal["border_hex"]
        _draw_round_card(
            c, cx, top_y, col_w, avail_h,
            fill_hex=pal["surface_hex"], border_hex=border, radius=10.0,
            line_width=1.4 if is_rec else 0.75,
        )
        # Header band
        c.saveState()
        c.setFillColor(_rl(hdr_bg))
        c.roundRect(cx, top_y - 44, col_w, 44, 10.0, stroke=0, fill=1)
        c.rect(cx, top_y - 44, col_w, 16, stroke=0, fill=1)
        c.restoreState()

        title_lbl = _safe_text(col.get("title", "Option A" if idx == 0 else "Option B"), mode, llm_prov)
        c.setFillColor(_rl("#FFFFFF"))
        c.setFont(FONT_BOLD, 12.2)
        c.drawString(cx + 18, top_y - 27, title_lbl[:34])

        badge_txt = _safe_text(col.get("badge", "RECOMMENDED" if is_rec else ""), mode, llm_prov).upper()
        if badge_txt:
            _draw_pill(c, badge_txt[:16], cx + col_w - 118, top_y - 22, "#FFFFFF", pal["accent_dark_hex"] if is_rec else "#334155", font_size=6.8, pad_x=7, h=15.5)

        items = col.get("items") or []
        by = top_y - 64
        it_style = _pstyle("cmp_it", size=9.8, leading=14.0, color_hex=pal["ink_hex"])
        for item in items[:6]:
            if by < bot_y + 38:
                break
            c.setFillColor(_rl(pal["accent_hex"] if is_rec else pal["muted_hex"]))
            c.circle(cx + 22, by - 6, 3.2, stroke=0, fill=1)
            ih = _draw_para(c, _rich_markup(item, mode, llm_prov, bold_color=pal["ink_hex"]), it_style, cx + 33, by, col_w - 49, max_h=65)
            by -= max(28.0, ih + 14.0)

        # Optional footer summary metric
        metric = _safe_text(col.get("metric", ""), mode, llm_prov)
        if metric:
            _draw_round_card(c, cx + 16, bot_y + 42, col_w - 32, 28, fill_hex=pal["accent_soft_hex"] if is_rec else pal["surface_alt_hex"], radius=6.0)
            c.setFillColor(_rl(pal["ink_hex"]))
            c.setFont(FONT_BOLD, 9.0)
            c.drawString(cx + 26, bot_y + 24, metric[:40])

    # Center VS badge
    vx = PAGE_W / 2.0
    vy = top_y - avail_h * 0.50
    c.saveState()
    c.setFillColor(_rl(pal["primary_hex"] if not pal["dark_mode"] else pal["accent_hex"]))
    c.setStrokeColor(_rl(pal["bg_hex"]))
    c.setLineWidth(3.0)
    c.circle(vx, vy, 19.0, stroke=1, fill=1)
    c.setFillColor(_rl("#FFFFFF"))
    c.setFont(FONT_BOLD, 9.5)
    c.drawCentredString(vx, vy - 3.3, "VS")
    c.restoreState()


def _compute_col_widths(headers: list[str], rows: list[list[str]], total_w: float) -> list[float]:
    n = max(1, len(headers))
    weights = []
    for ci in range(n):
        max_len = len(str(headers[ci]))
        for r in rows[:20]:
            if ci < len(r):
                max_len = max(max_len, len(str(r[ci])))
        weights.append(max(8.0, min(46.0, float(max_len))))
    s = sum(weights) or 1.0
    return [(w / s) * total_w for w in weights]


def _render_data_table_page(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    rows_slice: list[list[str]],
    mode: str,
    llm_prov: str,
) -> None:
    headers = [_safe_text(h, mode, llm_prov) for h in (slide.table_headers or [])]
    if not headers and rows_slice:
        headers = [f"Column {i + 1}" for i in range(len(rows_slice[0]))]
    if not headers:
        _draw_para(c, "No tabular data provided.", _pstyle("no_tbl", 10, color_hex=pal["muted_hex"]), MARGIN_X, top_y - 30, CONTENT_W)
        return

    cur_top = top_y
    # Optional KPI highlight strip for commercial_pricing or slides with kpi_cards
    if slide.kpi_cards and slide.layout == "commercial_pricing":
        kpis = slide.kpi_cards[:4]
        kgap = 12.0
        kw = (CONTENT_W - kgap * (len(kpis) - 1)) / len(kpis)
        kh = 54.0
        for i, kc in enumerate(kpis):
            kx = MARGIN_X + i * (kw + kgap)
            _draw_round_card(c, kx, cur_top, kw, kh, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=7.0, top_accent_hex=pal["accent_hex"])
            c.setFillColor(_rl(pal["muted_hex"]))
            c.setFont(FONT_BOLD, 6.8)
            c.drawString(kx + 12, cur_top - 18, _safe_text(kc.get("label", ""), mode, llm_prov).upper()[:24])
            c.setFillColor(_rl(pal["ink_hex"]))
            c.setFont(FONT_BOLD, 14.5)
            c.drawString(kx + 12, cur_top - 41, _safe_text(kc.get("value", ""), mode, llm_prov)[:18])
        cur_top -= kh + 14.0

    # Detect numeric columns for right alignment
    col_is_num = []
    for ci in range(len(headers)):
        sample_vals = [str(r[ci]) for r in rows_slice if ci < len(r) and str(r[ci]).strip()]
        num_hits = sum(1 for v in sample_vals if _is_numeric_cell(v))
        hdr_num = bool(re.search(r"amount|price|cost|total|revenue|idr|usd|rp|qty|%|margin|growth|value|mrc|otc", headers[ci], re.I))
        col_is_num.append(hdr_num or (sample_vals and num_hits / len(sample_vals) >= 0.6))

    col_widths = _compute_col_widths(headers, rows_slice, CONTENT_W)

    hdr_styles = [
        _pstyle(f"th_{ci}", size=8.4, leading=10.5, color_hex="#FFFFFF", bold=True, align=TA_RIGHT if col_is_num[ci] else TA_LEFT)
        for ci in range(len(headers))
    ]
    data: list[list[Any]] = [[Paragraph(escape(h), hdr_styles[ci]) for ci, h in enumerate(headers)]]

    total_row_indices: list[int] = []
    for ri, raw_row in enumerate(rows_slice):
        padded = [raw_row[ci] if ci < len(raw_row) else "" for ci in range(len(headers))]
        joined_first = str(padded[0]).strip().lower()
        is_total = bool(re.match(r"^(?:grand\s+total|sub\s*-?\s*total|total|jumlah|nett\s+total|total\s+tco)", joined_first))
        if is_total:
            total_row_indices.append(ri + 1)
        row_cells = []
        for ci, cell_val in enumerate(padded):
            clean = _safe_text(cell_val, mode, llm_prov)
            align = TA_RIGHT if col_is_num[ci] else TA_LEFT
            st = _pstyle(
                f"td_{ri}_{ci}",
                size=8.4 if is_total else 8.2,
                leading=10.8,
                color_hex=pal["ink_hex"],
                bold=is_total or ci == 0,
                align=align,
            )
            row_cells.append(Paragraph(escape(clean), st))
        data.append(row_cells)

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    style_cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), _rl(pal["table_hdr_hex"])),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, 0), 9),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 9),
        ("TOPPADDING", (0, 1), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, _rl(pal["accent_hex"])),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, _rl(pal["border_hex"])),
        ("BACKGROUND", (0, 1), (-1, -1), _rl(pal["surface_hex"])),
    ]
    for r_idx in range(2, len(data), 2):
        style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), _rl(pal["surface_alt_hex"])))
    for tr in total_row_indices:
        style_cmds.extend([
            ("BACKGROUND", (0, tr), (-1, tr), _rl(pal["accent_soft_hex"])),
            ("LINEABOVE", (0, tr), (-1, tr), 1.0, _rl(pal["accent_hex"])),
            ("LINEBELOW", (0, tr), (-1, tr), 1.3, _rl(pal["accent_hex"])),
        ])
    tbl.setStyle(TableStyle(style_cmds))

    avail_h = max(80.0, cur_top - bot_y)
    _, th = tbl.wrap(CONTENT_W, avail_h)
    tbl.drawOn(c, MARGIN_X, cur_top - th)

    # Optional bullets below table if space permits
    rem_top = cur_top - th - 14.0
    if slide.bullets and rem_top - bot_y > 46:
        b_style = _pstyle("tbl_bul", size=8.6, leading=11.6, color_hex=pal["muted_hex"])
        for b in slide.bullets[:2]:
            if rem_top < bot_y + 18:
                break
            c.setFillColor(_rl(pal["accent_hex"]))
            c.circle(MARGIN_X + 5, rem_top - 5, 2.3, stroke=0, fill=1)
            bh = _draw_para(c, _rich_markup(b, mode, llm_prov, bold_color=pal["ink_hex"]), b_style, MARGIN_X + 14, rem_top, CONTENT_W - 18, max_h=28)
            rem_top -= max(16.0, bh + 5.0)


def _render_process_chevron(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    steps = slide.process_steps or [
        {"step": f"{i + 1:02d}", "title": str(ti.get("phase", f"Step {i + 1}")), "detail": str(ti.get("milestone", "")), "owner": str(ti.get("owner", ""))}
        for i, ti in enumerate(slide.timeline_items)
    ]
    if not steps:
        steps = [
            {"step": f"{i + 1:02d}", "title": re.sub(r"\*\*", "", b).split(":", 1)[0][:26], "detail": b, "owner": ""}
            for i, b in enumerate(slide.bullets[:5])
        ]
    steps = steps[:6]
    n = max(1, len(steps))
    chev_h = 64.0
    tip = 16.0
    gap = 6.0
    step_w = (CONTENT_W - gap * (n - 1)) / n

    for i, st in enumerate(steps):
        sx = MARGIN_X + i * (step_w + gap)
        sy = top_y - chev_h
        col = pal["accent_hex"] if i % 2 == 0 else pal["primary_hex"]
        if pal["dark_mode"] and i % 2 == 1:
            col = pal["surface_alt_hex"]

        c.saveState()
        c.setFillColor(_rl(col))
        p = c.beginPath()
        p.moveTo(sx, sy)
        p.lineTo(sx + step_w - (tip if i < n - 1 else 0), sy)
        if i < n - 1:
            p.lineTo(sx + step_w, sy + chev_h / 2)
            p.lineTo(sx + step_w - tip, sy + chev_h)
        else:
            p.lineTo(sx + step_w, sy + chev_h)
        p.lineTo(sx, sy + chev_h)
        if i > 0:
            p.lineTo(sx + tip * 0.85, sy + chev_h / 2)
        p.close()
        c.drawPath(p, stroke=0, fill=1)

        # Number badge
        num_lbl = _safe_text(st.get("step", f"{i + 1:02d}"), mode, llm_prov)[:4]
        text_x = sx + (tip * 1.15 if i > 0 else 12)
        c.setFillColor(_rl("#FFFFFF"))
        c.setFont(FONT_BOLD, 8.2)
        c.drawString(text_x, top_y - 21, num_lbl)
        title_txt = _safe_text(st.get("title", f"Phase {i + 1}"), mode, llm_prov)
        t_sz = _fit_font_size(title_txt, FONT_BOLD, step_w - tip * 1.8 - 10, 10.6, 8.2)
        c.setFont(FONT_BOLD, t_sz)
        c.drawString(text_x, top_y - 42, title_txt[:28])
        c.restoreState()

        # Detail card underneath (balanced height, crisp readable copy)
        card_top = sy - 14.0
        card_h = min(225.0, max(110.0, card_top - bot_y))
        _draw_round_card(
            c, sx, card_top, step_w, card_h,
            fill_hex=pal["surface_hex"], border_hex=pal["border_hex"],
            radius=8.0, top_accent_hex=col,
        )
        owner = _safe_text(st.get("owner") or st.get("duration") or "", mode, llm_prov)
        dy = card_top - 22.0
        if owner:
            _draw_pill(c, owner[:20], sx + 13, dy - 4, pal["accent_soft_hex"], pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"], font_size=7.4, pad_x=8, h=16.5)
            dy -= 28.0
        detail = _safe_text(st.get("detail") or st.get("description") or st.get("milestone") or "", mode, llm_prov)
        d_style = _pstyle(f"chv_d_{i}", size=9.6, leading=14.0, color_hex=pal["ink_hex"])
        _draw_para(c, _rich_markup(detail, mode, llm_prov), d_style, sx + 13, dy, step_w - 26, max_h=card_h - 68)

        output = _safe_text(st.get("output") or st.get("kpi") or "", mode, llm_prov)
        if output:
            out_bot = card_top - card_h
            c.saveState()
            c.setStrokeColor(_rl(pal["border_hex"]))
            c.setLineWidth(0.5)
            c.line(sx + 13, out_bot + 36, sx + step_w - 13, out_bot + 36)
            c.restoreState()
            c.setFillColor(_rl(pal["muted_hex"]))
            c.setFont(FONT_BOLD, 6.8)
            c.drawString(sx + 13, out_bot + 24, "KEY OUTPUT")
            c.setFillColor(_rl(pal["ink_hex"]))
            c.setFont(FONT_BOLD, 8.2)
            c.drawString(sx + 13, out_bot + 11, output[:28])


def _render_architecture_diagram(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    avail_h = top_y - bot_y
    has_pillars = bool(slide.bullets or slide.process_steps or slide.kpi_cards)
    p_h = min(68.0, avail_h * 0.22) if has_pillars else 0.0
    diag_h = avail_h - (p_h + 12.0 if has_pillars else 0.0)

    _draw_round_card(c, MARGIN_X, top_y, CONTENT_W, diag_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=9.0)
    mermaid_code = (slide.mermaid_diagram or "").strip()
    png_bytes = _try_render_mermaid_png(mermaid_code, pal, title=slide.action_title) if mermaid_code else None
    if png_bytes:
        try:
            c.drawImage(
                ImageReader(io.BytesIO(png_bytes)),
                MARGIN_X + 10, top_y - diag_h + 8,
                width=CONTENT_W - 20, height=diag_h - 16,
                preserveAspectRatio=True, mask="auto",
            )
        except Exception:
            png_bytes = None
    if not png_bytes:
        # Clean layered architectural fallback card (never silent!)
        layers = slide.process_steps[:4] or [
            {"title": "Client / Channel Layer", "detail": "Web, Mobile, API Consumers"},
            {"title": "Platform & Logic Tier", "detail": "Core Services, Security, Orchestration"},
            {"title": "Data & Analytics Core", "detail": "Lakehouse, BI, Governance"},
        ]
        n = len(layers)
        gap = 18.0
        lw = (CONTENT_W - 44 - gap * (n - 1)) / max(1, n)
        ly = top_y - diag_h * 0.5 + 34
        for i, lyr in enumerate(layers):
            lx = MARGIN_X + 22 + i * (lw + gap)
            _draw_round_card(c, lx, ly, lw, 68, fill_hex=pal["accent_soft_hex"] if i % 2 == 0 else pal["surface_alt_hex"], border_hex=pal["accent_hex"], radius=7.0, top_accent_hex=pal["accent_hex"])
            c.setFillColor(_rl(pal["ink_hex"]))
            c.setFont(FONT_BOLD, 9.2)
            c.drawCentredString(lx + lw / 2, ly - 24, _safe_text(lyr.get("title", ""), mode, llm_prov)[:24])
            _draw_para(c, escape(_safe_text(lyr.get("detail", ""), mode, llm_prov)[:64]), _pstyle("arch_fb", 7.6, 10.0, pal["muted_hex"], align=TA_CENTER), lx + 8, ly - 36, lw - 16, max_h=26)
            if i < n - 1:
                c.setStrokeColor(_rl(pal["accent_hex"]))
                c.setLineWidth(2.0)
                ax0, ax1 = lx + lw + 2, lx + lw + gap - 2
                ay = ly - 34
                c.line(ax0, ay, ax1, ay)
                c.line(ax1 - 5, ay + 4, ax1, ay)
                c.line(ax1 - 5, ay - 4, ax1, ay)

    # Bottom architectural pillars strip
    if has_pillars:
        p_top = top_y - diag_h - 12.0
        items = slide.bullets[:3] if slide.bullets else [f"**{s.get('title','')}:** {s.get('detail','')}" for s in slide.process_steps[:3]]
        n = max(1, len(items))
        gap = 12.0
        pw = (CONTENT_W - gap * (n - 1)) / n
        st = _pstyle("arch_pil", size=8.9, leading=12.4, color_hex=pal["ink_hex"])
        for i, item in enumerate(items):
            px = MARGIN_X + i * (pw + gap)
            _draw_round_card(c, px, p_top, pw, p_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=7.0, left_accent_hex=pal["accent_hex"])
            _draw_para(c, _rich_markup(item, mode, llm_prov, bold_color=pal["ink_hex"]), st, px + 14, p_top - 14, pw - 24, max_h=p_h - 20)


def _render_timeline_roadmap(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    items = slide.timeline_items or [
        {"phase": f"Phase {i + 1}", "owner": "PMO", "milestone": b} for i, b in enumerate(slide.bullets[:4])
    ]
    items = items[:6]
    n = max(1, len(items))
    gap = 14.0
    col_w = (CONTENT_W - gap * (n - 1)) / n
    spine_y = top_y - 42.0

    # Horizontal milestone spine
    c.saveState()
    c.setStrokeColor(_rl(pal["accent_hex"]))
    c.setLineWidth(3.2)
    c.line(MARGIN_X + col_w * 0.5, spine_y, PAGE_W - MARGIN_X - col_w * 0.5, spine_y)
    c.restoreState()

    for i, it in enumerate(items):
        cx = MARGIN_X + i * (col_w + gap)
        node_x = cx + col_w * 0.5
        col_hex = pal["accent_hex"] if i % 2 == 0 else pal["secondary_hex"]
        c.saveState()
        c.setFillColor(_rl(col_hex))
        c.setStrokeColor(_rl(pal["bg_hex"]))
        c.setLineWidth(2.6)
        c.circle(node_x, spine_y, 17.0, stroke=1, fill=1)
        c.setFillColor(_rl("#FFFFFF"))
        c.setFont(FONT_BOLD, 9.5)
        c.drawCentredString(node_x, spine_y - 3.3, f"{i + 1:02d}")
        c.restoreState()

        # Phase label above spine
        phase_lbl = _safe_text(it.get("phase", f"Phase {i + 1}"), mode, llm_prov).upper()
        c.setFillColor(_rl(pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"]))
        c.setFont(FONT_BOLD, 8.2)
        c.drawCentredString(node_x, top_y - 14, phase_lbl[:24])

        # Card beneath spine (balanced height & readable text)
        card_top = spine_y - 30.0
        card_h = min(215.0, max(110.0, card_top - bot_y))
        _draw_round_card(c, cx, card_top, col_w, card_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=8.0, top_accent_hex=col_hex)

        owner = _safe_text(it.get("owner", ""), mode, llm_prov)
        dy = card_top - 20.0
        if owner:
            _draw_pill(c, owner[:22], cx + 13, dy - 4, pal["surface_alt_hex"], pal["ink_hex"], border_hex=pal["border_hex"], font_size=7.4, pad_x=8, h=16.5)
            dy -= 30.0
        milestone = _safe_text(it.get("milestone", ""), mode, llm_prov)
        m_style = _pstyle(f"tl_m_{i}", size=9.8, leading=14.4, color_hex=pal["ink_hex"])
        _draw_para(c, _rich_markup(milestone, mode, llm_prov, bold_color=pal["ink_hex"]), m_style, cx + 13, dy, col_w - 26, max_h=card_h - 70)

        timeline_tag = _safe_text(it.get("duration") or it.get("window") or "", mode, llm_prov)
        if timeline_tag:
            tl_bot = card_top - card_h
            c.saveState()
            c.setStrokeColor(_rl(pal["border_hex"]))
            c.setLineWidth(0.5)
            c.line(cx + 13, tl_bot + 30, cx + col_w - 13, tl_bot + 30)
            c.restoreState()
            c.setFillColor(_rl(pal["muted_hex"]))
            c.setFont(FONT_BOLD, 7.8)
            c.drawString(cx + 13, tl_bot + 13, timeline_tag[:24])


def _render_matrix_2x2(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    quads = slide.matrix_quadrants or [
        {"title": "Quick Wins", "tone": "positive", "items": slide.bullets[:2] or ["High impact, fast execution"]},
        {"title": "Strategic Bets", "tone": "accent", "items": slide.bullets[2:4] or ["Transformative multi-quarter initiatives"]},
        {"title": "Fill-Ins", "tone": "neutral", "items": ["Low effort incremental optimizations"]},
        {"title": "Deprioritize", "tone": "warn", "items": ["High complexity with lower near-term return"]},
    ]
    quads = (quads + [{"title": "", "items": []}] * 4)[:4]

    axis_pad_l = 24.0
    axis_pad_b = 20.0
    gx = MARGIN_X + axis_pad_l
    gw = CONTENT_W - axis_pad_l
    g_top = top_y - 4.0
    gh = max(140.0, g_top - bot_y - axis_pad_b)
    mid_x = gx + gw / 2.0
    mid_y = g_top - gh / 2.0
    gap = 12.0
    qw = (gw - gap) / 2.0
    qh = (gh - gap) / 2.0

    # Axis labels
    c.saveState()
    c.setFillColor(_rl(pal["muted_hex"]))
    c.setFont(FONT_BOLD, 7.6)
    c.translate(MARGIN_X + 10, g_top - gh / 2.0)
    c.rotate(90)
    c.drawCentredString(0, 0, "STRATEGIC IMPACT  →")
    c.restoreState()
    c.setFillColor(_rl(pal["muted_hex"]))
    c.setFont(FONT_BOLD, 7.6)
    c.drawCentredString(mid_x, bot_y + 4, "FEASIBILITY / EXECUTION READINESS  →")

    tone_map = {
        "positive": (pal["pos_hex"], "#ECFDF5" if not pal["dark_mode"] else "#064E3B"),
        "accent": (pal["accent_hex"], pal["accent_soft_hex"]),
        "warn": (pal["warn_hex"], "#FFFBEB" if not pal["dark_mode"] else "#422006"),
        "danger": (pal["neg_hex"], "#FEF2F2" if not pal["dark_mode"] else "#450A0A"),
        "neutral": (pal["muted_hex"], pal["surface_alt_hex"]),
    }
    coords = [
        (gx, g_top),
        (mid_x + gap / 2.0, g_top),
        (gx, mid_y - gap / 2.0),
        (mid_x + gap / 2.0, mid_y - gap / 2.0),
    ]
    for i, q in enumerate(quads):
        qx, qy_top = coords[i]
        tone = str(q.get("tone", ["positive", "accent", "neutral", "warn"][i])).lower()
        dot_hex, tint_hex = tone_map.get(tone, (pal["accent_hex"], pal["surface_hex"]))
        _draw_round_card(c, qx, qy_top, qw, qh, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=8.0, left_accent_hex=dot_hex)

        c.setFillColor(_rl(dot_hex))
        c.circle(qx + 19, qy_top - 19, 4.8, stroke=0, fill=1)
        qtitle = _safe_text(q.get("title", f"Quadrant {i + 1}"), mode, llm_prov)
        c.setFillColor(_rl(pal["ink_hex"]))
        c.setFont(FONT_BOLD, 10.6)
        c.drawString(qx + 30, qy_top - 22.5, qtitle[:32])

        sub_items = q.get("items") or []
        by = qy_top - 38.0
        st = _pstyle(f"mq_{i}", size=8.7, leading=12.0, color_hex=pal["ink_hex"])
        for it in sub_items[:4]:
            if by < qy_top - qh + 16:
                break
            c.setFillColor(_rl(dot_hex))
            c.circle(qx + 18, by - 4.8, 2.2, stroke=0, fill=1)
            ih = _draw_para(c, _rich_markup(it, mode, llm_prov, bold_color=pal["ink_hex"]), st, qx + 26, by, qw - 38, max_h=42)
            by -= max(18.0, ih + 7.0)

    # Crosshair guides
    c.saveState()
    c.setStrokeColor(_rl(pal["border_hex"]))
    c.setLineWidth(1.0)
    c.setDash(3, 3)
    c.line(mid_x, g_top, mid_x, g_top - gh)
    c.line(gx, mid_y, gx + gw, mid_y)
    c.restoreState()


def _render_executive_takeaways(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    decisions = slide.decision_items or []
    if decisions:
        items = decisions[:4]
        n = len(items)
        gap = 12.0
        avail_h = top_y - bot_y
        card_h = min(92.0, (avail_h - gap * (n - 1)) / max(1, n))
        total_h = n * card_h + (n - 1) * gap
        start_y = top_y - (avail_h - total_h) * 0.25

        for i, d in enumerate(items):
            cy_top = start_y - i * (card_h + gap)
            _draw_round_card(c, MARGIN_X, cy_top, CONTENT_W, card_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=9.0, left_accent_hex=pal["accent_hex"])
            # Number badge
            c.setFillColor(_rl(pal["accent_soft_hex"]))
            c.roundRect(MARGIN_X + 16, cy_top - card_h / 2 - 20, 42, 40, 8.0, stroke=0, fill=1)
            c.setFillColor(_rl(pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"]))
            c.setFont(FONT_BOLD, 16.0)
            c.drawCentredString(MARGIN_X + 37, cy_top - card_h / 2 - 6, f"{i + 1:02d}")

            headline = _safe_text(d.get("title") or d.get("action") or f"Decision {i + 1}", mode, llm_prov)
            detail = _safe_text(d.get("detail") or d.get("rationale") or "", mode, llm_prov)
            text_w = CONTENT_W - 290
            c.setFillColor(_rl(pal["ink_hex"]))
            c.setFont(FONT_BOLD, 11.0)
            c.drawString(MARGIN_X + 74, cy_top - 24, headline[:62])
            if detail:
                _draw_para(c, _rich_markup(detail, mode, llm_prov), _pstyle(f"dec_d_{i}", 8.9, 12.2, pal["muted_hex"]), MARGIN_X + 74, cy_top - 32, text_w, max_h=card_h - 40)

            # Right badges: Owner / Timeline / Impact
            rx = PAGE_W - MARGIN_X - 200
            owner = _safe_text(d.get("owner", ""), mode, llm_prov)
            timeline = _safe_text(d.get("timeline", ""), mode, llm_prov)
            impact = _safe_text(d.get("impact", ""), mode, llm_prov)
            by = cy_top - 21
            if owner:
                _draw_pill(c, f"OWNER: {owner[:18]}", rx, by, pal["surface_alt_hex"], pal["ink_hex"], border_hex=pal["border_hex"], font_size=6.8, pad_x=7, h=15)
                by -= 20
            if timeline:
                _draw_pill(c, f"WHEN: {timeline[:18]}", rx, by, pal["surface_alt_hex"], pal["muted_hex"], font_size=6.8, pad_x=7, h=15)
                by -= 20
            if impact:
                _draw_pill(c, f"IMPACT: {impact[:18]}", rx, by, pal["accent_soft_hex"], pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"], font_size=6.8, pad_x=7, h=15)
        return

    # Fallback: Optional Hero Metric Left Rail + Numbered 01/02/03 cards on right
    left_offset = 0.0
    if slide.key_metric_value:
        lw = 240.0
        _draw_round_card(c, MARGIN_X, top_y, lw, top_y - bot_y, fill_hex=pal["cover_bg_hex"], radius=10.0, top_accent_hex=pal["accent_hex"])
        c.setFillColor(_rl(pal["accent_light_hex"]))
        c.setFont(FONT_BOLD, 8.2)
        c.drawString(MARGIN_X + 20, top_y - 44, _safe_text(slide.key_metric_label or "HEADLINE OUTCOME", mode, llm_prov).upper()[:26])
        mv = _safe_text(slide.key_metric_value, mode, llm_prov)
        c.setFillColor(_rl("#FFFFFF"))
        c.setFont(FONT_BOLD, _fit_font_size(mv, FONT_BOLD, lw - 40, 38.0, 20.0))
        c.drawString(MARGIN_X + 20, top_y - 98, mv[:14])
        c.setFillColor(_rl(pal["accent_hex"]))
        c.roundRect(MARGIN_X + 20, top_y - 116, 48, 3.6, 1.8, stroke=0, fill=1)
        if slide.subtitle:
            _draw_para(c, escape(_safe_text(slide.subtitle, mode, llm_prov)), _pstyle("tk_lsub", 9.4, 13.5, "#CBD5E1"), MARGIN_X + 20, top_y - 134, lw - 40, max_h=120)
        left_offset = lw + 18.0

    bullets = slide.bullets[:5] or ["Summarize core executive recommendations and confirm next steps."]
    n = len(bullets)
    gap = 12.0
    card_h = min(84.0, (top_y - bot_y - gap * (n - 1)) / max(1, n))
    rx = MARGIN_X + left_offset
    rw = CONTENT_W - left_offset
    for i, b in enumerate(bullets):
        cy_top = top_y - i * (card_h + gap)
        _draw_round_card(c, rx, cy_top, rw, card_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=8.0, left_accent_hex=pal["accent_hex"])
        c.setFillColor(_rl(pal["accent_hex"]))
        c.setFont(FONT_BOLD, 16.0)
        c.drawString(rx + 18, cy_top - card_h / 2 - 5, f"{i + 1:02d}")
        _draw_para(c, _rich_markup(b, mode, llm_prov, bold_color=pal["ink_hex"]), _pstyle(f"et_{i}", 9.8, 13.5, pal["ink_hex"]), rx + 52, cy_top - 16, rw - 68, max_h=card_h - 24)


# ---------------------------------------------------------------------------
# v3.0 New Customer-Facing Layouts (17 Total!)
# ---------------------------------------------------------------------------

def _render_hero_visual_split(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    avail_h = top_y - bot_y
    gap = 24.0
    img_w = (CONTENT_W - gap) * 0.52
    tx = MARGIN_X + img_w + gap
    tw = CONTENT_W - img_w - gap

    # Left 52% crisp image frame
    _draw_round_card(c, MARGIN_X, top_y, img_w, avail_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=10.0)
    raw = _resolve_hero_visual_raw(slide, pal, allow_fallback=True)
    panel_jpg = _fit_panel_image_jpeg(raw, 1280, 960) if raw else None
    if panel_jpg:
        try:
            c.drawImage(
                ImageReader(io.BytesIO(panel_jpg)),
                MARGIN_X + 4, bot_y + 4,
                width=img_w - 8, height=avail_h - 8,
                preserveAspectRatio=False,
            )
        except Exception:
            pass
    c.setFillColor(_rl(pal["accent_hex"]))
    c.roundRect(MARGIN_X + 14, top_y - 10, 74, 3.8, 1.9, stroke=0, fill=1)

    cap = _safe_text(getattr(slide, "visual_caption", "") or "", mode, llm_prov).strip()
    if cap:
        _draw_pill(
            c, cap[:54],
            MARGIN_X + 16, bot_y + 24,
            pal["cover_bg_hex"], "#FFFFFF",
            border_hex=pal["accent_hex"], font_size=7.6, pad_x=10, h=20, bold=True,
        )

    # Right 48% narrative column
    cy = top_y - 6.0
    kicker = _safe_text(slide.kicker or "STRATEGIC SPOTLIGHT", mode, llm_prov).upper()
    c.setFillColor(_rl(pal["accent_hex"]))
    c.setFont(FONT_BOLD, 8.2)
    c.drawString(tx, cy - 8, kicker[:42])
    cy -= 24.0

    headline = _safe_text(slide.subtitle or slide.action_title, mode, llm_prov)
    h_style = _pstyle("hvs_hd", size=16.0 if len(headline) <= 72 else 13.5, leading=20.0, color_hex=pal["ink_hex"], bold=True)
    hh = _draw_para(c, escape(headline), h_style, tx, cy, tw, max_h=66)
    cy -= hh + 10.0

    c.setFillColor(_rl(pal["accent_hex"]))
    c.roundRect(tx, cy - 3, 62, 3.5, 1.75, stroke=0, fill=1)
    cy -= 18.0

    if slide.key_metric_value:
        kh = 58.0
        _draw_round_card(c, tx, cy, tw, kh, fill_hex=pal["accent_soft_hex"], border_hex=pal["accent_hex"], radius=8.0, left_accent_hex=pal["accent_hex"])
        c.setFillColor(_rl(pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"]))
        c.setFont(FONT_BOLD, 7.2)
        c.drawString(tx + 16, cy - 17, _safe_text(slide.key_metric_label or "HEADLINE IMPACT", mode, llm_prov).upper()[:30])
        mv = _safe_text(slide.key_metric_value, mode, llm_prov)
        c.setFillColor(_rl(pal["ink_hex"]))
        c.setFont(FONT_BOLD, _fit_font_size(mv, FONT_BOLD, tw - 30, 22.0, 14.0))
        c.drawString(tx + 16, cy - 42, mv[:22])
        cy -= kh + 14.0

    pillars = [_safe_text(b, mode, llm_prov) for b in (slide.bullets or []) if str(b).strip()][:3]
    if pillars:
        pgap = 10.0
        ph = min(66.0, max(40.0, (cy - bot_y - pgap * (len(pillars) - 1)) / len(pillars)))
        p_style = _pstyle("hvs_p", size=9.2, leading=12.6, color_hex=pal["ink_hex"])
        for i, p_txt in enumerate(pillars):
            py_top = cy - i * (ph + pgap)
            _draw_round_card(c, tx, py_top, tw, ph, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=7.0, left_accent_hex=pal["accent_hex"])
            _draw_para(c, _rich_markup(p_txt, mode, llm_prov, bold_color=pal["ink_hex"]), p_style, tx + 14, py_top - 12, tw - 24, max_h=ph - 18)


def _render_pricing_tiers(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    tiers = [t for t in (getattr(slide, "pricing_tiers", None) or []) if isinstance(t, dict)][:3]
    if not tiers:
        tiers = [
            {"name": "Starter", "price": "—", "period": "/ month", "features": slide.bullets[:2] or ["Core capabilities"], "ideal_for": "Pilot teams", "highlighted": False},
            {"name": "Growth", "price": "—", "period": "/ month", "features": slide.bullets[:3] or ["Full platform access"], "ideal_for": "Scaling teams", "highlighted": True},
            {"name": "Enterprise", "price": "Custom", "period": "annual", "features": ["Dedicated SLA & governance"], "ideal_for": "Large enterprises", "highlighted": False},
        ]
    n = len(tiers)
    gap = 18.0
    cw = (CONTENT_W - gap * (n - 1)) / n
    avail_h = top_y - bot_y

    for i, tier in enumerate(tiers):
        is_hl = bool(tier.get("highlighted") or tier.get("recommended"))
        y_drop = 0.0 if is_hl else 12.0
        ch = avail_h - y_drop
        ctop = top_y - y_drop
        cx = MARGIN_X + i * (cw + gap)

        _draw_round_card(
            c, cx, ctop, cw, ch,
            fill_hex=pal["surface_alt_hex"] if (is_hl and pal["dark_mode"]) else pal["surface_hex"],
            border_hex=pal["accent_hex"] if is_hl else pal["border_hex"],
            radius=10.0,
            top_accent_hex=pal["accent_hex"] if is_hl else pal["border_hex"],
            line_width=1.8 if is_hl else 0.75,
        )
        if is_hl:
            b_lbl = _safe_text(str(tier.get("badge") or "RECOMMENDED"), mode, llm_prov).upper()[:18]
            bw = pdfmetrics.stringWidth(b_lbl, FONT_BOLD, 7.2) + 18
            _draw_pill(c, b_lbl, cx + (cw - bw) / 2.0, ctop, pal["accent_hex"], "#FFFFFF", font_size=7.2, pad_x=9, h=18)

        t_name = _safe_text(tier.get("name") or tier.get("tier_name") or tier.get("title") or f"Tier {i + 1}", mode, llm_prov)
        t_price = _safe_text(tier.get("price") or "Custom", mode, llm_prov)
        t_period = _safe_text(tier.get("period") or tier.get("billing_period") or "", mode, llm_prov)
        t_ideal = _safe_text(tier.get("ideal_for") or tier.get("best_for") or "", mode, llm_prov)
        feats = [_safe_text(f, mode, llm_prov) for f in (tier.get("features") or tier.get("items") or tier.get("bullets") or []) if str(f).strip()][:7]

        c.setFillColor(_rl(pal["accent_dark_hex"] if (is_hl and not pal["dark_mode"]) else (pal["accent_light_hex"] if is_hl else pal["ink_hex"])))
        c.setFont(FONT_BOLD, 13.0)
        c.drawString(cx + 18, ctop - 32, t_name[:26])

        p_sz = _fit_font_size(t_price, FONT_BOLD, cw - 36, 26.0, 16.0)
        c.setFillColor(_rl(pal["ink_hex"]))
        c.setFont(FONT_BOLD, p_sz)
        c.drawString(cx + 18, ctop - 68, t_price[:18])

        div_y = ctop - 88
        if t_period:
            c.setFillColor(_rl(pal["muted_hex"]))
            c.setFont(FONT_REG, 8.6)
            c.drawString(cx + 18, ctop - 83, t_period[:28])
            div_y = ctop - 96

        c.saveState()
        c.setStrokeColor(_rl(pal["border_hex"]))
        c.setLineWidth(0.6)
        c.line(cx + 18, div_y, cx + cw - 18, div_y)
        c.restoreState()

        fy = div_y - 16
        f_style = _pstyle(f"pt_f_{i}", size=9.0, leading=12.4, color_hex=pal["ink_hex"])
        footer_reserve = 46 if t_ideal else 16
        for feat in feats:
            if fy < (ctop - ch + footer_reserve):
                break
            c.setFillColor(_rl(pal["accent_hex"]))
            c.setFont(FONT_BOLD, 10.0)
            c.drawString(cx + 18, fy - 9, "✓")
            fh = _draw_para(c, escape(feat.replace("**", "")[:72]), f_style, cx + 32, fy, cw - 48, max_h=30)
            fy -= max(19.0, fh + 7.0)

        if t_ideal:
            box_y_top = ctop - ch + 38
            _draw_round_card(c, cx + 14, box_y_top, cw - 28, 26, fill_hex=pal["accent_soft_hex"] if is_hl else pal["surface_alt_hex"], radius=5.0)
            c.setFillColor(_rl(pal["accent_dark_hex"] if (is_hl and not pal["dark_mode"]) else pal["muted_hex"]))
            c.setFont(FONT_BOLD, 7.6)
            c.drawCentredString(cx + cw / 2.0, box_y_top - 16, f"Ideal for: {t_ideal}"[:48])


def _render_case_study_spotlight(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    cs = slide.case_study if isinstance(getattr(slide, "case_study", None), dict) else {}
    client = _safe_text(cs.get("client") or cs.get("client_name") or "Enterprise Client", mode, llm_prov)
    industry = _safe_text(cs.get("industry") or "", mode, llm_prov)
    challenge = _safe_text(cs.get("challenge") or (slide.bullets[0] if slide.bullets else ""), mode, llm_prov)
    solution = _safe_text(cs.get("solution") or (slide.bullets[1] if len(slide.bullets) > 1 else ""), mode, llm_prov)
    metrics = [m for m in (cs.get("metrics") or slide.kpi_cards or []) if isinstance(m, dict)][:3]
    quote = _safe_text(cs.get("quote") or "", mode, llm_prov)
    q_author = _safe_text(cs.get("quote_author") or cs.get("author") or cs.get("attribution") or "", mode, llm_prov)

    cy = top_y
    hdr_h = 38.0
    _draw_round_card(c, MARGIN_X, cy, CONTENT_W, hdr_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=7.0, left_accent_hex=pal["accent_hex"])
    c.setFillColor(_rl(pal["ink_hex"]))
    c.setFont(FONT_BOLD, 12.2)
    c.drawString(MARGIN_X + 18, cy - 23, f"CLIENT SPOTLIGHT  ·  {client[:52]}")
    if industry:
        iw = pdfmetrics.stringWidth(industry.upper()[:28], FONT_BOLD, 7.6) + 20
        _draw_pill(c, industry.upper()[:28], PAGE_W - MARGIN_X - iw - 12, cy - 19, pal["accent_soft_hex"], pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"], border_hex=pal["accent_hex"], font_size=7.6, pad_x=10, h=19)
    cy -= hdr_h + 12.0

    quote_h = 52.0 if quote else 0.0
    strip_h = 84.0 if metrics else 0.0
    rem_h = max(90.0, cy - bot_y - strip_h - quote_h - (12.0 if metrics else 0.0) - (10.0 if quote else 0.0))

    gap = 18.0
    col_w = (CONTENT_W - gap) / 2.0
    for idx, (lbl, body, acc) in enumerate((("THE CHALLENGE", challenge, pal["warn_hex"]), ("OUR SOLUTION", solution, pal["accent_hex"]))):
        px = MARGIN_X + idx * (col_w + gap)
        _draw_round_card(c, px, cy, col_w, rem_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=8.0, top_accent_hex=acc)
        c.setFillColor(_rl(acc))
        c.setFont(FONT_BOLD, 8.2)
        c.drawString(px + 16, cy - 22, lbl)
        b_style = _pstyle(f"cs_p_{idx}", size=9.8, leading=14.2, color_hex=pal["ink_hex"])
        _draw_para(c, _rich_markup(body or "—", mode, llm_prov), b_style, px + 16, cy - 34, col_w - 32, max_h=rem_h - 46)
    cy -= rem_h + 12.0

    if metrics:
        mgap = 16.0
        mw = (CONTENT_W - mgap * (len(metrics) - 1)) / len(metrics)
        for i, m in enumerate(metrics):
            mx = MARGIN_X + i * (mw + mgap)
            _draw_round_card(c, mx, cy, mw, strip_h, fill_hex=pal["cover_bg_hex"] if not pal["dark_mode"] else pal["surface_alt_hex"], border_hex=pal["accent_hex"] if i == 0 else pal["border_hex"], radius=8.0, top_accent_hex=pal["accent_hex"])
            c.setFillColor(_rl("#CBD5E1"))
            c.setFont(FONT_BOLD, 7.6)
            c.drawString(mx + 16, cy - 22, _safe_text(m.get("label") or f"Impact {i + 1}", mode, llm_prov).upper()[:28])
            mv = _safe_text(m.get("value") or "—", mode, llm_prov)
            c.setFillColor(_rl(pal["accent_light_hex"] if i == 0 else "#FFFFFF"))
            c.setFont(FONT_BOLD, _fit_font_size(mv, FONT_BOLD, mw - 32, 24.0, 15.0))
            c.drawString(mx + 16, cy - 52, mv[:18])
            md = _safe_text(m.get("delta") or "", mode, llm_prov)
            if md:
                c.setFillColor(_rl("#94A3B8"))
                c.setFont(FONT_REG, 7.8)
                c.drawString(mx + 16, cy - 69, md[:28])
        cy -= strip_h + 10.0

    if quote:
        _draw_round_card(c, MARGIN_X, cy, CONTENT_W, quote_h, fill_hex=pal["accent_soft_hex"], border_hex=pal["border_hex"], radius=7.0, left_accent_hex=pal["accent_hex"])
        q_w = CONTENT_W - (210 if q_author else 36)
        _draw_para(c, escape(f"“{quote[:220]}”"), _pstyle("cs_q", size=9.6, leading=13.0, color_hex=pal["ink_hex"], italic=True), MARGIN_X + 18, cy - 11, q_w, max_h=quote_h - 16)
        if q_author:
            c.setFillColor(_rl(pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"]))
            c.setFont(FONT_BOLD, 8.2)
            c.drawRightString(PAGE_W - MARGIN_X - 18, cy - quote_h / 2 - 3, f"— {q_author[:34]}")


def _render_agenda_navigator(
    c: rl_canvas.Canvas,
    slide: DeckSlide,
    pal: dict[str, Any],
    top_y: float,
    bot_y: float,
    mode: str,
    llm_prov: str,
) -> None:
    items = [a for a in (getattr(slide, "agenda_items", None) or []) if isinstance(a, dict)][:6]
    if not items and slide.bullets:
        items = [{"number": f"{i + 1:02d}", "title": re.sub(r"\*\*", "", b).split(":", 1)[0][:36], "subtitle": b, "duration": ""} for i, b in enumerate(slide.bullets[:6])]
    if not items:
        items = [{"number": "01", "title": "Executive Overview", "subtitle": slide.subtitle or "Key strategic priorities", "duration": "10 min"}]

    n = len(items)
    cols = 3 if n >= 5 else 2
    rows = math.ceil(n / cols)
    gx = 16.0
    gy = 16.0
    cw = (CONTENT_W - gx * (cols - 1)) / cols
    ch = ((top_y - bot_y) - gy * (rows - 1)) / rows

    for idx, item in enumerate(items):
        ci = idx % cols
        ri = idx // cols
        x = MARGIN_X + ci * (cw + gx)
        y_top = top_y - ri * (ch + gy)

        num = _safe_text(item.get("number") or f"{idx + 1:02d}", mode, llm_prov)[:4]
        if len(num) == 1 and num.isdigit():
            num = f"0{num}"
        a_title = _safe_text(item.get("title") or item.get("chapter") or item.get("topic") or f"Section {idx + 1}", mode, llm_prov)
        a_sub = _safe_text(item.get("subtitle") or item.get("description") or item.get("detail") or "", mode, llm_prov)
        a_dur = _safe_text(item.get("duration") or item.get("time") or "", mode, llm_prov)

        _draw_round_card(c, x, y_top, cw, ch, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=9.0, top_accent_hex=pal["accent_hex"] if idx == 0 else pal["border_hex"])
        c.setFillColor(_rl(pal["accent_hex"]))
        c.setFont(FONT_BOLD, 24.0)
        c.drawString(x + 18, y_top - 34, num)

        if a_dur:
            dw = pdfmetrics.stringWidth(a_dur[:14], FONT_BOLD, 7.6) + 16
            _draw_pill(c, a_dur[:14], x + cw - dw - 14, y_top - 26, pal["accent_soft_hex"], pal["accent_dark_hex"] if not pal["dark_mode"] else pal["accent_light_hex"], font_size=7.6, pad_x=8, h=17)

        t_style = _pstyle(f"ag_t_{idx}", size=12.4, leading=15.0, color_hex=pal["ink_hex"], bold=True)
        th = _draw_para(c, escape(a_title[:52]), t_style, x + 18, y_top - 52, cw - 36, max_h=34)
        if a_sub:
            s_style = _pstyle(f"ag_s_{idx}", size=9.2, leading=13.0, color_hex=pal["muted_hex"])
            _draw_para(c, escape(a_sub[:140]), s_style, x + 18, y_top - 58 - th, cw - 36, max_h=max(24, ch - 68 - th))


# ---------------------------------------------------------------------------
# Internal Fact-Check & Presenter Notes Appendix (mode="internal" ONLY)
# ---------------------------------------------------------------------------

def _render_internal_appendix(
    c: rl_canvas.Canvas,
    deck: DeckProjectRecord,
    pal: dict[str, Any],
    logo: tuple[bytes, int, int] | None,
    start_page: int,
    total_pages: int,
) -> int:
    slides = deck.slides or []
    per_page = 5
    chunks = [slides[i:i + per_page] for i in range(0, len(slides), per_page)] or [[]]
    pages_drawn = 0
    for ci, chunk in enumerate(chunks):
        c.showPage()
        pages_drawn += 1
        pnum = start_page + ci
        dummy = DeckSlide(
            slide_number=pnum,
            layout="data_table",
            action_title=f"Internal Fact-Check & Presenter Notes Appendix ({ci + 1}/{len(chunks)})",
            kicker="INTERNAL ONLY · DO NOT DISTRIBUTE EXTERNALLY",
            subtitle=f"Quality Score: {deck.quality_score if deck.quality_score is not None else 'N/A'}/100  ·  Engine: {deck.llm_provider_used or 'deterministic-python'}",
        )
        top_y, bot_y = _draw_slide_chrome(c, dummy, deck, pal, logo, pnum, total_pages, mode="internal")

        if ci == 0 and deck.critique_notes:
            note_h = 34.0
            _draw_round_card(c, MARGIN_X, top_y, CONTENT_W, note_h, fill_hex="#FFFBEB", border_hex="#FDE68A", radius=6.0, left_accent_hex="#D97706")
            cn_txt = " · ".join(str(x) for x in deck.critique_notes[:4])[:220]
            _draw_para(c, f"<b>Critique Notes:</b> {escape(cn_txt)}", _pstyle("crit", 8.0, 10.6, "#78350F"), MARGIN_X + 14, top_y - 8, CONTENT_W - 26, max_h=24)
            top_y -= note_h + 10.0

        y = top_y
        gap = 8.0
        card_h = min(78.0, (top_y - bot_y - gap * max(0, len(chunk) - 1)) / max(1, len(chunk)))
        for sl in chunk:
            _draw_round_card(c, MARGIN_X, y, CONTENT_W, card_h, fill_hex=pal["surface_hex"], border_hex=pal["border_hex"], radius=6.0)
            b_lbl, b_bg, b_fg = _badge_meta(sl.verification_badge)
            c.setFillColor(_rl(pal["ink_hex"]))
            c.setFont(FONT_BOLD, 8.6)
            c.drawString(MARGIN_X + 12, y - 16, f"S{sl.slide_number:02d}  [{sl.layout}]  {sl.action_title[:68]}")
            _draw_pill(c, b_lbl, PAGE_W - MARGIN_X - 110, y - 13, b_bg, b_fg, font_size=6.5, pad_x=6, h=13.5)

            details_parts = []
            if sl.speaker_notes:
                details_parts.append(f"<b>Notes:</b> {escape(sl.speaker_notes[:220])}")
            if sl.sql_provenance:
                details_parts.append(f"<b>SQL:</b> <font name='Courier'>{escape(sl.sql_provenance[:180])}</font>")
            if not details_parts:
                details_parts.append("<i>No speaker notes or SQL provenance attached.</i>")
            _draw_para(c, "<br/>".join(details_parts), _pstyle("app_det", 7.4, 9.8, pal["muted_hex"]), MARGIN_X + 12, y - 24, CONTENT_W - 24, max_h=card_h - 28)
            y -= card_h + gap
    return pages_drawn


# ---------------------------------------------------------------------------
# Public Entrypoint
# ---------------------------------------------------------------------------

def export_deck_to_pdf(
    deck: DeckProjectRecord,
    mode: Literal["client", "internal"] = "client",
) -> bytes:
    """Export a DeckProjectRecord to a true 16:9 widescreen executive PDF."""
    _ensure_fonts()
    safe_mode = "internal" if mode == "internal" else "client"
    pal = _resolve_theme_palette(deck)
    logo = _decode_logo_image(deck.brief.brand_logo_data_url or "")

    # Pre-expand slides that paginate (tables > MAX_TABLE_ROWS_PER_PAGE) so page count is exact!
    render_jobs: list[tuple[DeckSlide, list[list[str]] | None, str]] = []
    for s in deck.slides or []:
        if s.layout in {"data_table", "commercial_pricing"} and len(s.table_rows or []) > MAX_TABLE_ROWS_PER_PAGE:
            rows = s.table_rows or []
            chunks = [rows[i:i + MAX_TABLE_ROWS_PER_PAGE] for i in range(0, len(rows), MAX_TABLE_ROWS_PER_PAGE)]
            for ci, ch in enumerate(chunks):
                suffix = f" ({ci + 1}/{len(chunks)})"
                render_jobs.append((s, ch, suffix))
        else:
            render_jobs.append((s, s.table_rows if s.layout in {"data_table", "commercial_pricing"} else None, ""))

    if not render_jobs:
        fallback_slide = DeckSlide(
            slide_number=1,
            layout="cover",
            action_title=deck.title or "Executive Deck",
            subtitle=deck.brief.core_thesis or "",
        )
        render_jobs.append((fallback_slide, None, ""))

    appendix_pages = math.ceil(max(1, len(deck.slides)) / 5.0) if safe_mode == "internal" else 0
    total_pages = len(render_jobs) + appendix_pages

    buf = io.BytesIO()
    meta_title = _sanitize_client_text(deck.title or "Executive Deck", deck.llm_provider_used) if safe_mode == "client" else (deck.title or "Executive Deck")
    c = rl_canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H))
    c.setTitle(meta_title)
    c.setAuthor(deck.brief.brand_name or "DeckArchitect")
    c.setSubject(deck.brief.goal or "Executive Presentation")
    c.setCreator("DeckArchitect")

    llm_prov = deck.llm_provider_used or ""
    for idx, (slide, tbl_slice, t_suffix) in enumerate(render_jobs, start=1):
        if idx > 1:
            c.showPage()
        lay = slide.layout
        if lay == "cover":
            _render_cover(c, slide, deck, pal, logo, safe_mode)
        elif lay == "section_divider":
            _render_section_divider(c, slide, deck, pal, logo, idx, total_pages, safe_mode)
        else:
            top_y, bot_y = _draw_slide_chrome(c, slide, deck, pal, logo, idx, total_pages, safe_mode, title_suffix=t_suffix)
            if lay == "kpi_grid":
                _render_kpi_grid(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "chart_insight":
                _render_chart_insight(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "comparison_split":
                _render_comparison_split(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay in {"data_table", "commercial_pricing"}:
                _render_data_table_page(c, slide, pal, top_y, bot_y, tbl_slice or [], safe_mode, llm_prov)
            elif lay == "process_chevron":
                _render_process_chevron(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "architecture_diagram":
                _render_architecture_diagram(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "process_architecture":
                if (slide.mermaid_diagram or "").strip():
                    _render_architecture_diagram(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
                else:
                    _render_process_chevron(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "timeline_roadmap":
                _render_timeline_roadmap(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "matrix_2x2":
                _render_matrix_2x2(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "hero_visual_split":
                _render_hero_visual_split(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "pricing_tiers":
                _render_pricing_tiers(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "case_study_spotlight":
                _render_case_study_spotlight(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            elif lay == "agenda_navigator":
                _render_agenda_navigator(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)
            else:
                _render_executive_takeaways(c, slide, pal, top_y, bot_y, safe_mode, llm_prov)

    if safe_mode == "internal":
        _render_internal_appendix(c, deck, pal, logo, len(render_jobs) + 1, total_pages)

    c.save()
    return buf.getvalue()
