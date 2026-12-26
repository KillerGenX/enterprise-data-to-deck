"""Standalone Interactive 16:9 Boardroom HTML Deck Exporter for DeckArchitect v3.0.

Zero external CDN dependencies — runs 100% offline in any modern browser.

Features:
- All 10 curated executive themes (navy-emerald, clean-slate, editorial-ivory,
  corporate-dark, custom, obsidian-gold, midnight-cobalt, forest-editorial,
  terracotta-warm, nordic-mono) honoring deck.brief.brand_color across cover,
  headers, tables, badges & charts.
- Cinematic full-bleed hero visuals with dark linear-gradient scrim overlay on
  cover and section_divider slides when hero_image_data_url is set.
- Brand logo rendered on Cover + all content slides.
- Full 17-layout parity including hero_visual_split, pricing_tiers,
  case_study_spotlight, agenda_navigator, timeline_roadmap, SVG chevron process
  flows, 2x2 matrix, numbered decision cards, wrapped tables, and architecture
  diagrams via diagram_renderer.py.
- All 8 chart types: crisp interactive inline SVG for bar, horizontal_bar,
  stacked_bar, line, area, donut (true SVG arc donut + legend + % + center KPI),
  and high-DPI base64 PNG for combo/waterfall (with crisp inline SVG fallback).
- Minimal Boardroom Presenter HUD: Prev/Next, Slide Counter, Progress hairline,
  Overview Grid (G), Fullscreen (F), keyboard navigation, and exact 16:9 @media print.
- Strict dual-mode confidentiality:
  * mode="client": ZERO speaker notes, ZERO raw SQL, ZERO quality score,
    ZERO critique notes, ZERO LLM metadata, ZERO verification badges anywhere in source.
  * mode="internal": adds Presenter Notes Drawer (N), verification badges,
    SQL provenance, quality score & critique notes.
"""

from __future__ import annotations

import base64
import datetime as dt
import html
import io
import json
import math
import re
from typing import Any, Literal

from PIL import Image as PILImage
from PIL import ImageDraw as PILImageDraw

from app.schemas.deck import DeckProjectRecord, DeckSlide

# ---------------------------------------------------------------------------
# Color & Theme Palette Helpers (Matched 1:1 with pdf_exporter.py)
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
    t = max(0.0, min(1.0, ratio))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def _resolve_theme(deck: DeckProjectRecord) -> dict[str, Any]:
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
        accent = defaults[theme_id]
    else:
        accent = _valid_hex(raw_brand, defaults.get(theme_id, "#059669"))
    ar = _hex_to_rgb(accent)

    if theme_id == "obsidian-gold":
        bg, surf, surf_alt = "#111110", "#1C1B19", "#262420"
        cover_bg, cover_bg2 = "#0B0B0A", "#1C1B19"
        primary, ink, muted, border, grid, secondary = "#F7F5F0", "#F7F5F0", "#A8A092", "#36322C", "#2A2722", "#A8A092"
        dark_mode = True
    elif theme_id == "midnight-cobalt":
        bg, surf, surf_alt = "#F8FAFC", "#FFFFFF", "#EFF6FF"
        cover_bg, cover_bg2 = "#0B1220", "#172554"
        primary, ink, muted, border, grid, secondary = "#2563EB", "#0B1220", "#5E708A", "#DBE4F0", "#E2E8F0", "#0EA5E9"
        dark_mode = False
    elif theme_id == "forest-editorial":
        bg, surf, surf_alt = "#F8F7F2", "#FFFFFF", "#EEF2EC"
        cover_bg, cover_bg2 = "#10241D", "#1B4332"
        primary, ink, muted, border, grid, secondary = "#1B4332", "#14261F", "#647369", "#DADED3", "#E3E7DD", "#2D6A4F"
        dark_mode = False
    elif theme_id == "terracotta-warm":
        bg, surf, surf_alt = "#FAF6F2", "#FFFFFF", "#F3EAE2"
        cover_bg, cover_bg2 = "#231917", "#3B2823"
        primary, ink, muted, border, grid, secondary = "#1F1D1C", "#1F1D1C", "#7E726A", "#E6DAD0", "#ECE2DA", "#8C3E2A"
        dark_mode = False
    elif theme_id == "nordic-mono":
        bg, surf, surf_alt = "#FFFFFF", "#FAFAFA", "#F4F4F5"
        cover_bg, cover_bg2 = "#18181B", "#27272A"
        primary, ink, muted, border, grid, secondary = "#18181B", "#18181B", "#71717A", "#E4E4E7", "#ECECEE", "#52525B"
        dark_mode = False
    elif theme_id == "clean-slate":
        bg, surf, surf_alt = "#FFFFFF", "#F8FAFC", "#F1F5F9"
        cover_bg = _rgb_to_hex(_mix_rgb((15, 23, 42), ar, 0.14))
        cover_bg2 = _rgb_to_hex(_mix_rgb((30, 41, 59), ar, 0.24))
        primary, ink, muted, border, grid, secondary = "#0F172A", "#0F172A", "#64748B", "#CBD5E1", "#E2E8F0", "#334155"
        dark_mode = False
    elif theme_id == "editorial-ivory":
        bg, surf, surf_alt = "#FAF8F3", "#FFFFFF", "#F3EFE6"
        cover_bg = _rgb_to_hex(_mix_rgb((31, 36, 33), ar, 0.14))
        cover_bg2 = _rgb_to_hex(_mix_rgb((46, 52, 48), ar, 0.26))
        primary, ink, muted, border, grid, secondary = "#1C1917", "#1C1917", "#78716C", "#E5DFD3", "#EAE4D8", "#3F6258"
        dark_mode = False
    elif theme_id == "corporate-dark":
        bg, surf, surf_alt = "#0B1220", "#131D31", "#19253D"
        cover_bg = _rgb_to_hex(_mix_rgb((7, 12, 23), ar, 0.12))
        cover_bg2 = _rgb_to_hex(_mix_rgb((15, 23, 42), ar, 0.26))
        primary, ink, muted, border, grid, secondary = "#F1F5F9", "#F1F5F9", "#94A3B8", "#263552", "#1E2B45", "#60A5FA"
        dark_mode = True
    elif theme_id == "custom":
        bg = "#FFFFFF"
        surf = _rgb_to_hex(_mix_rgb(ar, (255, 255, 255), 0.96))
        surf_alt = _rgb_to_hex(_mix_rgb(ar, (255, 255, 255), 0.91))
        cover_bg = _rgb_to_hex(_mix_rgb(ar, (10, 16, 28), 0.62))
        cover_bg2 = _rgb_to_hex(_mix_rgb(ar, (15, 23, 42), 0.44))
        primary = _rgb_to_hex(_mix_rgb(ar, (15, 23, 42), 0.68))
        ink, muted = "#111827", "#64748B"
        border = _rgb_to_hex(_mix_rgb(ar, (226, 232, 240), 0.78))
        grid = "#E2E8F0"
        secondary = _rgb_to_hex(_mix_rgb(ar, (15, 23, 42), 0.42))
        dark_mode = False
    else:  # navy-emerald
        bg, surf, surf_alt = "#F8FAFC", "#FFFFFF", "#F1F5F9"
        cover_bg = _rgb_to_hex(_mix_rgb((15, 23, 42), ar, 0.12))
        cover_bg2 = _rgb_to_hex(_mix_rgb((30, 58, 95), ar, 0.24))
        primary, ink, muted, border, grid, secondary = "#0F172A", "#0F172A", "#64748B", "#E2E8F0", "#E2E8F0", "#1E3A5F"
        dark_mode = False

    accent_dark = _rgb_to_hex(_mix_rgb(ar, (0, 0, 0), 0.25))
    accent_light = _rgb_to_hex(_mix_rgb(ar, (255, 255, 255), 0.35))
    accent_soft = (
        _rgb_to_hex(_mix_rgb(ar, _hex_to_rgb(surf), 0.80))
        if dark_mode
        else _rgb_to_hex(_mix_rgb(ar, (255, 255, 255), 0.90))
    )
    table_hdr = _rgb_to_hex(
        _mix_rgb(_hex_to_rgb(primary if not dark_mode else accent_dark), ar, 0.32 if not dark_mode else 0.18)
    )
    series_colors = [
        accent,
        "#3B82F6" if dark_mode else secondary,
        "#F59E0B" if dark_mode else "#D97706",
        "#A78BFA" if dark_mode else "#6366F1",
        "#FB7185" if dark_mode else "#0D9488",
        "#94A3B8" if dark_mode else "#64748B",
    ]

    return {
        "theme_id": theme_id,
        "dark_mode": dark_mode,
        "bg": _hex_to_rgb(bg),
        "bg_hex": bg,
        "surface_hex": surf,
        "surface_alt_hex": surf_alt,
        "cover_bg_hex": cover_bg,
        "cover_bg2_hex": cover_bg2,
        "primary_hex": primary,
        "ink_hex": ink,
        "muted_hex": muted,
        "border_hex": border,
        "grid_hex": grid,
        "accent": accent,
        "accent_hex": accent,
        "accent_dark_hex": accent_dark,
        "accent_light_hex": accent_light,
        "accent_soft_hex": accent_soft,
        "secondary_hex": secondary,
        "table_hdr_hex": table_hdr,
        "series_colors": series_colors,
        "pos_hex": "#10B981" if dark_mode else "#059669",
        "neg_hex": "#F87171" if dark_mode else "#DC2626",
        "warn_hex": "#FBBF24" if dark_mode else "#D97706",
        "stage_bg": "#060B14" if dark_mode else "#1E293B",
    }


# ---------------------------------------------------------------------------
# Confidentiality, Escaping & Formatting Helpers
# ---------------------------------------------------------------------------

_SQL_RE = re.compile(
    r"\b(?:SELECT|FROM|WHERE|GROUP\s+BY|ORDER\s+BY|INNER\s+JOIN|LEFT\s+JOIN|HAVING|SUM\s*\(|COUNT\s*\(|AVG\s*\(|MAX\s*\(|MIN\s*\()\b",
    re.IGNORECASE,
)


def _sanitize_client_text(text: str, llm_provider: str = "") -> str:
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


def _esc(val: Any, mode: str = "client", llm_provider: str = "") -> str:
    s = str(val or "")
    if mode == "client":
        s = _sanitize_client_text(s, llm_provider)
    return html.escape(s, quote=True)


def _rich_html(val: Any, mode: str = "client", llm_provider: str = "") -> str:
    """Safely escape HTML and convert **Bold Lead:** or Lead: into <strong>."""
    s = str(val or "")
    if mode == "client":
        s = _sanitize_client_text(s, llm_provider)
    if not s:
        return ""
    escaped = html.escape(s, quote=True)
    escaped = re.sub(r"\*\*([^*]+?)\*\*", r"<strong>\1</strong>", escaped)
    if "<strong>" not in escaped and ":" in escaped:
        head, tail = escaped.split(":", 1)
        if 2 <= len(head.strip()) <= 44 and tail.strip() and not re.search(r"https?$", head.strip(), re.I):
            escaped = f"<strong>{head.strip()}:</strong> {tail.strip()}"
    return escaped.replace("\n", "<br>")


def _safe_logo_url(data_url: str) -> str:
    if not data_url or not isinstance(data_url, str):
        return ""
    raw = data_url.strip()
    if raw.lower().startswith("data:image/") and ";base64," in raw.lower():
        return raw
    return ""


def _css_safe_bg_url(data_url: str) -> str:
    """Validate base64 image data URL for safe CSS url(...) embedding."""
    url = _safe_logo_url(data_url)
    if not url:
        return ""
    # Strip characters that could break out of CSS url("...")
    if any(ch in url for ch in ('"', "'", "(", ")", "\n", "\r", "\\", "<", ">")):
        return ""
    return url


def _render_procedural_visual_data_url(pal: dict[str, Any], width_px: int = 960, height_px: int = 720) -> str:
    bg_t = _hex_to_rgb(pal["cover_bg_hex"], (15, 23, 42))
    br_t = _hex_to_rgb(pal["accent_hex"], (5, 150, 105))
    im = PILImage.new("RGB", (width_px, height_px), bg_t)
    draw = PILImageDraw.Draw(im)
    for step in range(0, width_px, 6):
        frac = step / max(1, width_px)
        col = _mix_rgb(bg_t, br_t, 0.28 * (frac ** 1.4))
        draw.line([(step, 0), (step, height_px)], fill=col, width=6)
    grid_col = tuple(min(255, v + 22) for v in bg_t)
    for gx in range(0, width_px, 64):
        draw.line([(gx, 0), (gx, height_px)], fill=grid_col, width=1)
    for gy in range(0, height_px, 64):
        draw.line([(0, gy), (width_px, gy)], fill=grid_col, width=1)
    cx, cy = int(width_px * 0.60), int(height_px * 0.45)
    for rad, w in ((270, 3), (195, 2), (128, 2), (68, 4)):
        col = br_t if rad in (195, 68) else _mix_rgb(bg_t, (255, 255, 255), 0.22)
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=col, width=w)
    bar_x0 = int(width_px * 0.14)
    for i, bh in enumerate((0.20, 0.30, 0.26, 0.40, 0.52)):
        bx = bar_x0 + i * 58
        by_top = int(height_px * (0.82 - bh))
        by_bot = int(height_px * 0.82)
        col = br_t if i == 4 else _mix_rgb(bg_t, (255, 255, 255), 0.18 + i * 0.05)
        draw.rounded_rectangle([bx, by_top, bx + 38, by_bot], radius=6, fill=col)
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=86, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def _resolve_hero_visual_url(slide: DeckSlide, pal: dict[str, Any], allow_fallback: bool = False) -> str:
    direct = _css_safe_bg_url(getattr(slide, "hero_image_data_url", "") or "")
    if direct:
        return direct
    if not allow_fallback:
        return ""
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
            if isinstance(res, str):
                u = _css_safe_bg_url(res)
                if u:
                    return u
            elif isinstance(res, dict):
                u = _css_safe_bg_url(str(res.get("data_url") or ""))
                if u:
                    return u
            elif isinstance(res, bytes) and len(res) > 200:
                return "data:image/png;base64," + base64.b64encode(res).decode("ascii")
    except Exception:
        pass
    return _render_procedural_visual_data_url(pal)


def _scrim_bg_style(hero_url: str, pal: dict[str, Any]) -> str:
    if not hero_url:
        return ""
    cr, cg, cb = _hex_to_rgb(pal["cover_bg_hex"], (11, 17, 32))
    grad = f"linear-gradient(110deg, rgba({cr},{cg},{cb},0.88) 0%, rgba({cr},{cg},{cb},0.68) 54%, rgba({cr},{cg},{cb},0.48) 100%)"
    return f' style="background-image:{grad}, url(\'{hero_url}\');background-size:cover;background-position:center;"'


def _safe_float(v: Any) -> float:
    try:
        return float(str(v).replace(",", "").strip())
    except Exception:
        return 0.0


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


def _is_non_blank_png(png_bytes: bytes, bg_rgb: tuple[int, int, int]) -> bool:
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


def _badge_label(badge: str) -> tuple[str, str]:
    b = (badge or "ai_synthesis").lower()
    if b == "sql_verified":
        return ("SQL Verified", "badge-sql")
    if b == "doc_grounded":
        return ("Doc Grounded", "badge-doc")
    if b == "catalog_grounded":
        return ("Catalog Grounded", "badge-cat")
    return ("AI Synthesis", "badge-ai")


# ---------------------------------------------------------------------------
# External Diagram & Chart PNG Integration
# ---------------------------------------------------------------------------

def _render_mermaid_b64(mermaid_code: str, pal: dict[str, Any], title: str = "") -> str | None:
    if not mermaid_code or not mermaid_code.strip():
        return None
    try:
        from app.services import diagram_renderer as dr
        if hasattr(dr, "render_mermaid_diagram_png"):
            try:
                data = dr.render_mermaid_diagram_png(
                    mermaid_code,
                    accent_hex=pal["accent_hex"],
                    bg_rgb=pal["bg"],
                    dark_mode=bool(pal["dark_mode"]),
                    width_px=1600,
                    height_px=760,
                )
                if data and len(data) > 2000:
                    return base64.b64encode(data).decode("ascii")
            except TypeError:
                pass
        if hasattr(dr, "render_architecture_diagram_png"):
            data = dr.render_architecture_diagram_png(
                mermaid_code,
                title=title or "Architecture Blueprint",
                brand_hex=pal["accent_hex"],
                width=1600,
                height=760,
            )
            if data and len(data) > 2000:
                return base64.b64encode(data).decode("ascii")
    except Exception:
        return None
    return None


def _render_chart_b64(slide: DeckSlide, pal: dict[str, Any]) -> str | None:
    try:
        from app.services.diagram_renderer import render_consulting_chart_png
        data = render_consulting_chart_png(slide, pal, width_px=1440, height_px=820)
        if data and _is_non_blank_png(data, pal["bg"]):
            return base64.b64encode(data).decode("ascii")
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Interactive Inline SVG Chart Engine (All 8 Chart Types)
# ---------------------------------------------------------------------------

def _build_chart_html(slide: DeckSlide, pal: dict[str, Any], mode: str, llm_prov: str) -> str:
    series = slide.chart_series or []
    ctype = (slide.chart_type or "bar").lower()
    if not series:
        return '<div class="chart-empty">No data series attached to this slide.</div>'

    # Prefer high-DPI base64 PNG from diagram_renderer for combo & waterfall
    if ctype in {"combo", "waterfall"}:
        b64 = _render_chart_b64(slide, pal)
        if b64:
            alt = _esc(slide.chart_title or slide.action_title, mode, llm_prov)
            return f'<img class="chart-img" src="data:image/png;base64,{b64}" alt="{alt}" />'

    labels = [str(d.get("label", "")) for d in series]
    v1 = [_safe_float(d.get("value", 0)) for d in series]
    has_v2 = any(d.get("secondary_value") is not None for d in series)
    v2 = [_safe_float(d.get("secondary_value", 0)) for d in series] if has_v2 else []
    fmt = slide.chart_number_format or ""
    s_names = slide.series_names or ["Primary", "Secondary"]
    c1 = pal["accent_hex"]
    c2 = pal["series_colors"][1]
    ink = pal["ink_hex"]
    muted = pal["muted_hex"]
    grid = pal["grid_hex"]
    surf = pal["surface_hex"]
    palette_seq = pal["series_colors"]
    hl = (slide.highlight_label or "").strip().lower()

    W, H = 680, 390
    parts: list[str] = []

    if ctype == "donut":
        total = sum(max(0.0, v) for v in v1) or 1.0
        cx, cy, r_out, r_in = 195, 195, 138, 80
        start_deg = -90.0
        slices_svg: list[str] = []
        legend_rows: list[str] = []
        for i, (lbl, val) in enumerate(zip(labels[:8], v1[:8])):
            frac = max(0.0, val) / total
            sweep = frac * 360.0
            col = palette_seq[i % len(palette_seq)]
            if sweep >= 359.5:
                slices_svg.append(
                    f'<circle cx="{cx}" cy="{cy}" r="{(r_out + r_in) / 2:.1f}" fill="none" stroke="{col}" stroke-width="{r_out - r_in:.1f}">'
                    f'<title>{html.escape(lbl)}: {_fmt_num(val, fmt)} ({frac * 100:.1f}%)</title></circle>'
                )
            elif sweep > 0.2:
                end_deg = start_deg + sweep
                large = 1 if sweep > 180.0 else 0
                a0, a1 = math.radians(start_deg), math.radians(end_deg)
                x0, y0 = cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)
                x1, y1 = cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)
                ix0, iy0 = cx + r_in * math.cos(a1), cy + r_in * math.sin(a1)
                ix1, iy1 = cx + r_in * math.cos(a0), cy + r_in * math.sin(a0)
                d_attr = (
                    f"M {x0:.2f} {y0:.2f} A {r_out} {r_out} 0 {large} 1 {x1:.2f} {y1:.2f} "
                    f"L {ix0:.2f} {iy0:.2f} A {r_in} {r_in} 0 {large} 0 {ix1:.2f} {iy1:.2f} Z"
                )
                slices_svg.append(
                    f'<path d="{d_attr}" fill="{col}" stroke="{surf}" stroke-width="2" class="svg-seg">'
                    f'<title>{html.escape(lbl)}: {_fmt_num(val, fmt)} ({frac * 100:.1f}%)</title></path>'
                )
                start_deg = end_deg
            safe_lbl = html.escape(_sanitize_client_text(lbl, llm_prov) if mode == "client" else lbl)
            legend_rows.append(
                f'<div class="donut-leg-item"><span class="donut-dot" style="background:{col}"></span>'
                f'<span class="donut-lbl">{safe_lbl}</span>'
                f'<span class="donut-val">{_fmt_num(val, fmt)} <em>({frac * 100:.1f}%)</em></span></div>'
            )
        unit_lbl = html.escape((slide.chart_unit or "TOTAL")[:18].upper())
        svg = (
            f'<svg viewBox="0 0 390 390" class="chart-svg donut-svg" role="img" aria-label="Donut Chart">'
            + "".join(slices_svg)
            + f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" fill="{ink}" font-size="26" font-weight="800">{_fmt_num(total, fmt)}</text>'
            + f'<text x="{cx}" y="{cy + 18}" text-anchor="middle" fill="{muted}" font-size="11" font-weight="700" letter-spacing="1.2">{unit_lbl}</text>'
            + "</svg>"
        )
        return f'<div class="donut-wrap">{svg}<div class="donut-legend">{"".join(legend_rows)}</div></div>'

    # Legend bar for multi-series
    legend_html = ""
    if has_v2 or ctype == "combo":
        n1 = html.escape(str(s_names[0] if len(s_names) > 0 else "Primary"))
        n2 = html.escape(str(s_names[1] if len(s_names) > 1 else "Comparison"))
        legend_html = (
            f'<div class="chart-legend">'
            f'<span><i style="background:{c1}"></i>{n1}</span>'
            f'<span><i style="background:{c2}"></i>{n2}</span>'
            f"</div>"
        )

    if ctype == "horizontal_bar":
        n = min(len(labels), 10)
        lbls, vals = labels[:n], v1[:n]
        max_v = max([abs(v) for v in vals] + [1.0]) * 1.18
        pad_l, pad_r, pad_t, pad_b = 152, 68, 20, 36
        pw, ph = W - pad_l - pad_r, H - pad_t - pad_b
        for g in range(5):
            gx = pad_l + pw * (g / 4.0)
            parts.append(f'<line x1="{gx:.1f}" y1="{pad_t}" x2="{gx:.1f}" y2="{pad_t + ph}" stroke="{grid}" stroke-width="1"/>')
            parts.append(f'<text x="{gx:.1f}" y="{pad_t + ph + 20}" text-anchor="middle" fill="{muted}" font-size="11">{_fmt_num(max_v * (g / 4.0), fmt)}</text>')
        row_h = ph / max(1, n)
        bh = min(28.0, row_h * 0.62)
        for i in range(n):
            ry = pad_t + (i + 0.5) * row_h
            bw = max(4.0, (max(0.0, vals[i]) / max_v) * pw)
            col = c1 if (i == 0 or lbls[i].strip().lower() == hl) else (c2 if i % 2 else pal["accent_light_hex"])
            sl = html.escape(lbls[i][:24])
            parts.append(
                f'<rect x="{pad_l}" y="{ry - bh / 2:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="4" fill="{col}" class="svg-seg">'
                f'<title>{sl}: {_fmt_num(vals[i], fmt)}</title></rect>'
                f'<text x="{pad_l - 10}" y="{ry + 4:.1f}" text-anchor="end" fill="{ink}" font-size="12" font-weight="600">{sl}</text>'
                f'<text x="{pad_l + bw + 8:.1f}" y="{ry + 4:.1f}" fill="{ink}" font-size="12" font-weight="700">{_fmt_num(vals[i], fmt)}</text>'
            )
        return legend_html + f'<svg viewBox="0 0 {W} {H}" class="chart-svg">{"".join(parts)}</svg>'

    if ctype == "waterfall":
        n = min(len(labels), 10)
        lbls, vals = labels[:n], v1[:n]
        cum, pts = 0.0, [0.0]
        is_tot: list[bool] = []
        for i, val in enumerate(vals):
            tot_flag = (i == 0) or (i == n - 1 and bool(re.search(r"total|net|end|final|jumlah", lbls[i], re.I)))
            is_tot.append(tot_flag)
            cum = val if tot_flag else (cum + val)
            pts.append(cum)
        lo, hi = min(pts + [0.0]), max(pts + [0.0])
        sp = max(1.0, hi - lo)
        lo -= sp * 0.08
        hi += sp * 0.16
        pad_l, pad_r, pad_t, pad_b = 64, 20, 26, 48
        pw, ph = W - pad_l - pad_r, H - pad_t - pad_b
        ym = lambda v: pad_t + ph - ((v - lo) / (hi - lo)) * ph
        for g in range(5):
            gv = lo + (hi - lo) * (g / 4.0)
            gy = ym(gv)
            parts.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l + pw}" y2="{gy:.1f}" stroke="{grid}" stroke-width="1"/>')
            parts.append(f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" text-anchor="end" fill="{muted}" font-size="11">{_fmt_num(gv, fmt)}</text>')
        step = pw / max(1, n)
        bw = min(56.0, step * 0.62)
        prev = 0.0
        for i in range(n):
            cx = pad_l + (i + 0.5) * step
            if is_tot[i]:
                y0, y1 = ym(0.0), ym(vals[i])
                col = pal["primary_hex"] if not pal["dark_mode"] else c1
                prev = vals[i]
                lbl_val = _fmt_num(vals[i], fmt)
            else:
                y0, y1 = ym(prev), ym(prev + vals[i])
                col = pal["pos_hex"] if vals[i] >= 0 else pal["neg_hex"]
                prev += vals[i]
                lbl_val = ("+" if vals[i] >= 0 else "") + _fmt_num(vals[i], fmt)
            top_y, bar_h = min(y0, y1), max(3.0, abs(y1 - y0))
            if i > 0 and not is_tot[i]:
                parts.append(f'<line x1="{cx - step + bw / 2:.1f}" y1="{y0:.1f}" x2="{cx - bw / 2:.1f}" y2="{y0:.1f}" stroke="{muted}" stroke-dasharray="3,3" stroke-width="1"/>')
            sl = html.escape(lbls[i][:13])
            parts.append(
                f'<rect x="{cx - bw / 2:.1f}" y="{top_y:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="4" fill="{col}" class="svg-seg">'
                f'<title>{sl}: {lbl_val}</title></rect>'
                f'<text x="{cx:.1f}" y="{top_y - 6:.1f}" text-anchor="middle" fill="{ink}" font-size="11" font-weight="700">{lbl_val}</text>'
                f'<text x="{cx:.1f}" y="{pad_t + ph + 20}" text-anchor="middle" fill="{muted}" font-size="11">{sl}</text>'
            )
        return legend_html + f'<svg viewBox="0 0 {W} {H}" class="chart-svg">{"".join(parts)}</svg>'

    # Vertical coordinate system: bar | stacked_bar | combo | line | area
    n = min(len(labels), 12)
    lbls, vals1 = labels[:n], v1[:n]
    vals2 = v2[:n] if has_v2 else []
    if ctype == "stacked_bar" and has_v2:
        max_v, min_v = max([a + b for a, b in zip(vals1, vals2)] + [1.0]) * 1.18, 0.0
    else:
        combined = vals1 + (vals2 if (has_v2 and ctype != "combo") else [])
        max_v = max(combined + [1.0]) * 1.18
        min_v = min(0.0, min(combined))
    span = max(1.0, max_v - min_v)
    pad_l, pad_r, pad_t, pad_b = 64, 24, 26, 48
    pw, ph = W - pad_l - pad_r, H - pad_t - pad_b
    y_of = lambda v: pad_t + ph - ((v - min_v) / span) * ph
    y_zero = y_of(0.0)

    for g in range(5):
        gv = min_v + span * (g / 4.0)
        gy = y_of(gv)
        parts.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l + pw}" y2="{gy:.1f}" stroke="{grid}" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" text-anchor="end" fill="{muted}" font-size="11">{_fmt_num(gv, fmt)}</text>')
    parts.append(f'<line x1="{pad_l}" y1="{y_zero:.1f}" x2="{pad_l + pw}" y2="{y_zero:.1f}" stroke="{pal["border_hex"]}" stroke-width="1.5"/>')

    step = pw / max(1, n)
    if ctype in {"line", "area"}:
        pts1 = [(pad_l + (i + 0.5) * step, y_of(vals1[i])) for i in range(n)]
        if ctype == "area" and n >= 2:
            poly = f"{pts1[0][0]:.1f},{y_zero:.1f} " + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts1) + f" {pts1[-1][0]:.1f},{y_zero:.1f}"
            parts.append(f'<polygon points="{poly}" fill="{pal["accent_soft_hex"]}" opacity="0.88"/>')
        d1 = " ".join(("M" if i == 0 else "L") + f" {x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts1))
        parts.append(f'<path d="{d1}" fill="none" stroke="{c1}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
        for i, (qx, qy) in enumerate(pts1):
            sl = html.escape(lbls[i])
            parts.append(
                f'<circle cx="{qx:.1f}" cy="{qy:.1f}" r="5" fill="{surf}" stroke="{c1}" stroke-width="2.5" class="svg-seg">'
                f'<title>{sl}: {_fmt_num(vals1[i], fmt)}</title></circle>'
                f'<text x="{qx:.1f}" y="{qy - 11:.1f}" text-anchor="middle" fill="{ink}" font-size="11" font-weight="700">{_fmt_num(vals1[i], fmt)}</text>'
            )
        if has_v2:
            pts2 = [(pad_l + (i + 0.5) * step, y_of(vals2[i])) for i in range(n)]
            d2 = " ".join(("M" if i == 0 else "L") + f" {x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts2))
            parts.append(f'<path d="{d2}" fill="none" stroke="{c2}" stroke-width="2.5" stroke-dasharray="6,4"/>')
            for i, (qx, qy) in enumerate(pts2):
                sl = html.escape(lbls[i])
                parts.append(f'<circle cx="{qx:.1f}" cy="{qy:.1f}" r="4" fill="{c2}"><title>{sl}: {_fmt_num(vals2[i], fmt)}</title></circle>')
    else:
        bw = min(56.0, step * (0.58 if not (has_v2 and ctype == "bar") else 0.34))
        for i in range(n):
            cx = pad_l + (i + 0.5) * step
            sl = html.escape(lbls[i])
            if ctype == "stacked_bar" and has_v2:
                y1, y2 = y_of(vals1[i]), y_of(vals1[i] + vals2[i])
                parts.append(
                    f'<rect x="{cx - bw / 2:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{max(1.0, y_zero - y1):.1f}" fill="{c1}" class="svg-seg"><title>{sl} ({html.escape(str(s_names[0]))}): {_fmt_num(vals1[i], fmt)}</title></rect>'
                    f'<rect x="{cx - bw / 2:.1f}" y="{y2:.1f}" width="{bw:.1f}" height="{max(1.0, y1 - y2):.1f}" rx="3" fill="{c2}" class="svg-seg"><title>{sl} ({html.escape(str(s_names[1] if len(s_names) > 1 else "S2"))}): {_fmt_num(vals2[i], fmt)}</title></rect>'
                    f'<text x="{cx:.1f}" y="{y2 - 7:.1f}" text-anchor="middle" fill="{ink}" font-size="11" font-weight="700">{_fmt_num(vals1[i] + vals2[i], fmt)}</text>'
                )
            elif ctype == "bar" and has_v2:
                y1, y2 = y_of(vals1[i]), y_of(vals2[i])
                parts.append(
                    f'<rect x="{cx - bw - 2:.1f}" y="{min(y_zero, y1):.1f}" width="{bw:.1f}" height="{max(2.0, abs(y_zero - y1)):.1f}" rx="3" fill="{c1}" class="svg-seg"><title>{sl} — {html.escape(str(s_names[0]))}: {_fmt_num(vals1[i], fmt)}</title></rect>'
                    f'<rect x="{cx + 2:.1f}" y="{min(y_zero, y2):.1f}" width="{bw:.1f}" height="{max(2.0, abs(y_zero - y2)):.1f}" rx="3" fill="{c2}" class="svg-seg"><title>{sl} — {html.escape(str(s_names[1] if len(s_names) > 1 else "S2"))}: {_fmt_num(vals2[i], fmt)}</title></rect>'
                    f'<text x="{cx - bw / 2 - 2:.1f}" y="{min(y_zero, y1) - 6:.1f}" text-anchor="middle" fill="{ink}" font-size="10" font-weight="700">{_fmt_num(vals1[i], fmt)}</text>'
                )
            else:
                y1 = y_of(vals1[i])
                is_hl = (hl and lbls[i].strip().lower() == hl) or (not hl and i == n - 1)
                col = c1 if is_hl else (pal["accent_light_hex"] if hl else c1)
                op = "1" if (is_hl or not hl) else "0.52"
                parts.append(
                    f'<rect x="{cx - bw / 2:.1f}" y="{min(y_zero, y1):.1f}" width="{bw:.1f}" height="{max(2.0, abs(y_zero - y1)):.1f}" rx="4" fill="{col}" opacity="{op}" class="svg-seg">'
                    f'<title>{sl}: {_fmt_num(vals1[i], fmt)}</title></rect>'
                    f'<text x="{cx:.1f}" y="{min(y_zero, y1) - 7:.1f}" text-anchor="middle" fill="{ink}" font-size="11" font-weight="700">{_fmt_num(vals1[i], fmt)}</text>'
                )
        if ctype == "combo" and has_v2:
            m2 = max(vals2 + [1.0]) * 1.18
            mn2 = min(0.0, min(vals2))
            sp2 = max(1.0, m2 - mn2)
            pts2 = [(pad_l + (i + 0.5) * step, pad_t + ph - ((vals2[i] - mn2) / sp2) * ph) for i in range(n)]
            d2 = " ".join(("M" if i == 0 else "L") + f" {x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts2))
            parts.append(f'<path d="{d2}" fill="none" stroke="{c2}" stroke-width="2.8" stroke-linecap="round"/>')
            for i, (qx, qy) in enumerate(pts2):
                parts.append(
                    f'<circle cx="{qx:.1f}" cy="{qy:.1f}" r="4.5" fill="{surf}" stroke="{c2}" stroke-width="2.2"><title>{html.escape(lbls[i])}: {_fmt_num(vals2[i], "")}</title></circle>'
                    f'<text x="{qx:.1f}" y="{qy - 10:.1f}" text-anchor="middle" fill="{c2}" font-size="10" font-weight="700">{_fmt_num(vals2[i], "")}</text>'
                )

    for i in range(n):
        cx = pad_l + (i + 0.5) * step
        parts.append(f'<text x="{cx:.1f}" y="{pad_t + ph + 20}" text-anchor="middle" fill="{muted}" font-size="11">{html.escape(lbls[i][:13])}</text>')

    return legend_html + f'<svg viewBox="0 0 {W} {H}" class="chart-svg">{"".join(parts)}</svg>'


# ---------------------------------------------------------------------------
# Slide HTML Builders (All 13 Layouts)
# ---------------------------------------------------------------------------

def _header_html(slide: DeckSlide, deck: DeckProjectRecord, logo_url: str, mode: str, llm_prov: str) -> str:
    kicker = _esc(slide.kicker or deck.brief.brand_name or slide.layout.replace("_", " "), mode, llm_prov)
    title = _esc(slide.action_title, mode, llm_prov)
    sub = f'<p class="slide-sub">{_esc(slide.subtitle, mode, llm_prov)}</p>' if slide.subtitle else ""
    badge_html = ""
    if mode == "internal":
        bl, bc = _badge_label(slide.verification_badge)
        badge_html = f'<span class="verify-badge {bc}">{html.escape(bl)}</span>'
    logo_html = f'<img class="hdr-logo" src="{html.escape(logo_url, quote=True)}" alt="Logo" />' if logo_url else ""
    return (
        '<header class="slide-hdr">'
        f'<div class="hdr-main"><div class="kicker">{kicker}</div><h2>{title}</h2>{sub}</div>'
        f'<div class="hdr-right">{badge_html}{logo_html}</div>'
        "</header>"
    )


def _footer_html(slide: DeckSlide, deck: DeckProjectRecord, idx: int, total: int, mode: str, llm_prov: str) -> str:
    takeaway = ""
    if slide.takeaway_callout:
        takeaway = (
            '<div class="so-what">'
            '<span class="so-what-tag">SO WHAT</span>'
            f'<div class="so-what-txt">{_rich_html(slide.takeaway_callout, mode, llm_prov)}</div>'
            "</div>"
        )
    src = _clean_source_note(slide.source_note, mode, llm_prov)
    brand_tag = _esc(deck.brief.brand_name or deck.title or "Executive Briefing", mode, llm_prov)
    left_txt = _esc(src, "internal") if (src and mode == "internal") else (html.escape(src) if src else brand_tag)
    mid = '<span class="ftr-internal">INTERNAL EDITION · PRESENTER COPY</span>' if mode == "internal" else f'<span>{brand_tag}</span>'
    return (
        takeaway
        + '<footer class="slide-ftr">'
        + f'<span class="ftr-src">{left_txt}</span>'
        + mid
        + f'<span class="ftr-num">{idx:02d} / {total:02d}</span>'
        + "</footer>"
    )


def _render_slide_body(slide: DeckSlide, deck: DeckProjectRecord, pal: dict[str, Any], logo_url: str, mode: str, llm_prov: str) -> str:
    lay = slide.layout

    if lay == "cover":
        cust = _esc(deck.brief.customer_name or deck.brief.audience or "EXECUTIVE BRIEFING", mode, llm_prov)
        title = _esc(slide.action_title or deck.title, mode, llm_prov)
        sub = _esc(slide.subtitle or deck.brief.core_thesis or deck.brief.goal, mode, llm_prov)
        logo_blk = (
            f'<img class="cover-logo" src="{html.escape(logo_url, quote=True)}" alt="Brand Logo" />'
            if logo_url
            else f'<div class="cover-brand">{_esc((deck.brief.brand_name or "DECKARCHITECT").upper(), mode, llm_prov)}</div>'
        )
        internal_pill = '<span class="cover-int-pill">INTERNAL REVIEW COPY</span>' if mode == "internal" else ""
        kpi_strip = ""
        if slide.kpi_cards:
            cards = "".join(
                f'<div class="cover-kpi"><div class="ck-lbl">{_esc(kc.get("label", ""), mode, llm_prov)}</div>'
                f'<div class="ck-val">{_esc(kc.get("value", ""), mode, llm_prov)}</div>'
                + (f'<div class="ck-delta">{_esc(kc.get("delta", ""), mode, llm_prov)}</div>' if kc.get("delta") else "")
                + "</div>"
                for kc in slide.kpi_cards[:4]
            )
            kpi_strip = f'<div class="cover-kpi-row">{cards}</div>'
        today = dt.date.today().strftime("%d %B %Y")
        hero_bg = _scrim_bg_style(_resolve_hero_visual_url(slide, pal, allow_fallback=False), pal)
        return (
            f'<div class="cover-wrap"{hero_bg}>'
            + ('' if hero_bg else '<div class="cover-geo"></div>')
            + f'<div class="cover-top">{logo_blk}{internal_pill}</div>'
            '<div class="cover-center">'
            f'<div class="cover-pill">PREPARED FOR &nbsp;·&nbsp; {cust}</div>'
            f'<h1 class="cover-title">{title}</h1>'
            '<div class="cover-rule"></div>'
            f'<p class="cover-sub">{sub}</p>'
            f"{kpi_strip}"
            "</div>"
            '<div class="cover-meta">'
            f'<div><small>PRESENTER</small><strong>{_esc(deck.brief.brand_name or "Executive Strategy Team", mode, llm_prov)}</strong></div>'
            f'<div><small>AUDIENCE</small><strong>{_esc(deck.brief.audience or "Leadership", mode, llm_prov)}</strong></div>'
            f'<div><small>DATE</small><strong>{today}</strong></div>'
            f'<div><small>SCOPE</small><strong>{len(deck.slides)} Slides · {html.escape(deck.brief.currency)}</strong></div>'
            "</div></div>"
        )

    if lay == "section_divider":
        kicker = _esc(slide.kicker or f"SECTION {slide.slide_number:02d}", mode, llm_prov)
        logo_blk = f'<img class="cover-logo" src="{html.escape(logo_url, quote=True)}" alt="Logo" />' if logo_url else ""
        chips = "".join(
            f'<span class="sec-chip">{_esc(re.sub(r"\\*\\*", "", b)[:40], mode, llm_prov)}</span>'
            for b in (slide.bullets or [])[:3]
        )
        sec_bg = _scrim_bg_style(_resolve_hero_visual_url(slide, pal, allow_fallback=False), pal)
        return (
            f'<div class="sec-wrap"{sec_bg}>'
            f'<div class="sec-watermark">{slide.slide_number:02d}</div>'
            f'<div class="cover-top">{logo_blk}</div>'
            '<div class="sec-center">'
            f'<div class="sec-kicker">{kicker}</div>'
            '<div class="cover-rule"></div>'
            f'<h1 class="sec-title">{_esc(slide.action_title, mode, llm_prov)}</h1>'
            + (f'<p class="cover-sub">{_esc(slide.subtitle, mode, llm_prov)}</p>' if slide.subtitle else "")
            + (f'<div class="sec-chips">{chips}</div>' if chips else "")
            + "</div></div>"
        )

    if lay == "kpi_grid":
        kpis = slide.kpi_cards[:4] or [{"label": slide.key_metric_label or "Metric", "value": slide.key_metric_value or "—", "delta": ""}]
        cards = []
        for i, kc in enumerate(kpis):
            delta = str(kc.get("delta", "") or "").strip()
            dc = "delta-neg" if (delta.startswith("-") or "drop" in delta.lower()) else ("delta-pos" if (delta.startswith("+") or "growth" in delta.lower()) else "delta-neu")
            d_html = f'<span class="kpi-delta {dc}">{_esc(delta, mode, llm_prov)}</span>' if delta else ""
            c_acc = pal["series_colors"][i % len(pal["series_colors"])]
            cards.append(
                f'<div class="kpi-card" style="border-top:4px solid {c_acc}">'
                f'<div class="kpi-lbl">{_esc(kc.get("label", ""), mode, llm_prov)}</div>'
                f'<div class="kpi-val">{_esc(kc.get("value", "—"), mode, llm_prov)}</div>'
                f"{d_html}</div>"
            )
        bullets_html = ""
        if slide.bullets:
            li = "".join(f"<li>{_rich_html(b, mode, llm_prov)}</li>" for b in slide.bullets[:6])
            cls = "bullet-grid-2" if len(slide.bullets) >= 4 else "bullet-list"
            bullets_html = f'<div class="panel kpi-bullets"><h4>Key Drivers &amp; Executive Synthesis</h4><ul class="{cls}">{li}</ul></div>'
        return f'<div class="kpi-grid-layout"><div class="kpi-row">{"".join(cards)}</div>{bullets_html}</div>'

    if lay == "chart_insight":
        ctitle = _esc(slide.chart_title or slide.action_title, mode, llm_prov)
        cunit = f'<span class="chart-unit">{_esc(slide.chart_unit, mode, llm_prov)}</span>' if slide.chart_unit else ""
        chart_inner = _build_chart_html(slide, pal, mode, llm_prov)
        hero = ""
        if slide.key_metric_value:
            hero = (
                '<div class="hero-kpi-card">'
                f'<div class="hk-lbl">{_esc(slide.key_metric_label or "HEADLINE METRIC", mode, llm_prov)}</div>'
                f'<div class="hk-val">{_esc(slide.key_metric_value, mode, llm_prov)}</div>'
                "</div>"
            )
        buls = "".join(f"<li>{_rich_html(b, mode, llm_prov)}</li>" for b in (slide.bullets or [])[:6])
        return (
            '<div class="chart-insight-grid">'
            f'<div class="panel chart-card"><div class="chart-card-hdr"><span>{ctitle}</span>{cunit}</div><div class="chart-body">{chart_inner}</div></div>'
            f'<div class="insight-col">{hero}<div class="panel insight-card"><h4>Analytical Insights</h4><ul class="bullet-list">{buls}</ul></div></div>'
            "</div>"
        )

    if lay == "comparison_split":
        left = slide.left_column or {"title": "Current State", "items": slide.bullets[:3]}
        right = slide.right_column or {"title": "Target State", "items": slide.bullets[3:6]}
        r_txt = (str(right.get("title", "")) + " " + str(right.get("badge", ""))).lower()
        l_txt = (str(left.get("title", "")) + " " + str(left.get("badge", ""))).lower()
        rec_r = any(k in r_txt for k in ("recommend", "target", "proposed", "future", "optimal", "new")) or not any(k in l_txt for k in ("recommend", "target", "proposed"))

        def _col_html(col: dict[str, Any], is_rec: bool, fallback_title: str) -> str:
            t = _esc(col.get("title", fallback_title), mode, llm_prov)
            b = _esc(col.get("badge", "RECOMMENDED" if is_rec else ""), mode, llm_prov)
            b_el = f'<span class="cmp-badge">{b}</span>' if b else ""
            its = "".join(f"<li>{_rich_html(it, mode, llm_prov)}</li>" for it in (col.get("items") or [])[:6])
            met = f'<div class="cmp-metric">{_esc(col.get("metric", ""), mode, llm_prov)}</div>' if col.get("metric") else ""
            cls = "cmp-card cmp-rec" if is_rec else "cmp-card"
            return f'<div class="{cls}"><div class="cmp-hdr"><span>{t}</span>{b_el}</div><ul class="bullet-list cmp-list">{its}</ul>{met}</div>'

        return f'<div class="cmp-grid">{_col_html(left, not rec_r, "Option A")}<div class="vs-badge">VS</div>{_col_html(right, rec_r, "Option B")}</div>'

    if lay in {"data_table", "commercial_pricing"}:
        headers = [_esc(h, mode, llm_prov) for h in (slide.table_headers or [])]
        rows = slide.table_rows or []
        if not headers and rows:
            headers = [f"Column {i + 1}" for i in range(len(rows[0]))]
        kpi_strip = ""
        if slide.kpi_cards and lay == "commercial_pricing":
            kpi_strip = '<div class="comm-kpi-strip">' + "".join(
                f'<div class="comm-kpi"><small>{_esc(kc.get("label", ""), mode, llm_prov)}</small><strong>{_esc(kc.get("value", ""), mode, llm_prov)}</strong></div>'
                for kc in slide.kpi_cards[:4]
            ) + "</div>"
        col_is_num: list[bool] = []
        raw_hdrs = slide.table_headers or headers
        for ci in range(len(headers)):
            samples = [str(r[ci]) for r in rows if ci < len(r) and str(r[ci]).strip()]
            hits = sum(1 for v in samples if _is_numeric_cell(v))
            hdr_num = bool(re.search(r"amount|price|cost|total|revenue|idr|usd|rp|qty|%|margin|growth|value|mrc|otc", str(raw_hdrs[ci]) if ci < len(raw_hdrs) else "", re.I))
            col_is_num.append(hdr_num or (bool(samples) and hits / len(samples) >= 0.6))
        ths = "".join(f'<th class="{"num" if col_is_num[i] else ""}">{h}</th>' for i, h in enumerate(headers))
        trs = []
        for r in rows[:14]:
            padded = [r[ci] if ci < len(r) else "" for ci in range(len(headers))]
            is_tot = bool(re.match(r"^(?:grand\s+total|sub\s*-?\s*total|total|jumlah|nett\s+total|total\s+tco)", str(padded[0]).strip().lower()))
            tds = "".join(f'<td class="{"num" if col_is_num[ci] else ""}">{_esc(v, mode, llm_prov)}</td>' for ci, v in enumerate(padded))
            trs.append(f'<tr class="{"row-total" if is_tot else ""}">{tds}</tr>')
        notes_blk = ""
        if slide.bullets:
            notes_blk = '<ul class="tbl-notes">' + "".join(f"<li>{_rich_html(b, mode, llm_prov)}</li>" for b in slide.bullets[:2]) + "</ul>"
        return f'{kpi_strip}<div class="tbl-wrap"><table class="deck-tbl"><thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>{notes_blk}'

    if lay == "process_chevron" or (lay == "process_architecture" and not (slide.mermaid_diagram or "").strip()):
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
        cols_html = []
        for i, st in enumerate(steps):
            alt_cls = "chev-alt" if i % 2 == 1 else "chev-main"
            first_cls = " chev-first" if i == 0 else ""
            last_cls = " chev-last" if i == len(steps) - 1 else ""
            num = _esc(st.get("step", f"{i + 1:02d}"), mode, llm_prov)
            title = _esc(st.get("title", f"Step {i + 1}"), mode, llm_prov)
            owner = st.get("owner") or st.get("duration") or ""
            detail = st.get("detail") or st.get("description") or st.get("milestone") or ""
            out = st.get("output") or st.get("kpi") or ""
            cols_html.append(
                '<div class="chev-col">'
                f'<div class="chev-head {alt_cls}{first_cls}{last_cls}"><span class="chev-num">{num}</span><span class="chev-title">{title}</span></div>'
                '<div class="panel chev-card">'
                + (f'<span class="step-pill">{_esc(owner, mode, llm_prov)}</span>' if owner else "")
                + f'<p>{_rich_html(detail, mode, llm_prov)}</p>'
                + (f'<div class="chev-out"><small>OUTPUT</small><span>{_esc(out, mode, llm_prov)}</span></div>' if out else "")
                + "</div></div>"
            )
        return f'<div class="chev-grid">{"".join(cols_html)}</div>'

    if lay in {"architecture_diagram", "process_architecture"}:
        b64 = _render_mermaid_b64(slide.mermaid_diagram or "", pal, title=slide.action_title)
        if b64:
            diag = f'<div class="panel arch-canvas"><img src="data:image/png;base64,{b64}" alt="Architecture Diagram" /></div>'
        else:
            layers = slide.process_steps[:4] or [
                {"title": "Channel & Access", "detail": "Web, Mobile, API Gateways"},
                {"title": "Core Platform Tier", "detail": "Services, Security, Orchestration"},
                {"title": "Data & Analytics Core", "detail": "Lakehouse, BI, Governance"},
            ]
            diag = '<div class="panel arch-fallback">' + '<div class="arch-arrow">→</div>'.join(
                f'<div class="arch-node"><strong>{_esc(l.get("title", ""), mode, llm_prov)}</strong><span>{_esc(l.get("detail", ""), mode, llm_prov)}</span></div>'
                for l in layers
            ) + "</div>"
        pillars = ""
        p_items = slide.bullets[:3] if slide.bullets else [f"**{s.get('title', '')}:** {s.get('detail', '')}" for s in slide.process_steps[:3]]
        if p_items:
            pillars = '<div class="arch-pillars">' + "".join(
                f'<div class="panel pillar-card">{_rich_html(it, mode, llm_prov)}</div>' for it in p_items
            ) + "</div>"
        return f'<div class="arch-layout">{diag}{pillars}</div>'

    if lay == "timeline_roadmap":
        items = (slide.timeline_items or [
            {"phase": f"Phase {i + 1}", "owner": "PMO", "milestone": b} for i, b in enumerate(slide.bullets[:4])
        ])[:6]
        cards = []
        for i, it in enumerate(items):
            owner = it.get("owner", "")
            dur = it.get("duration") or it.get("window") or ""
            dot_cls = "tl-dot-alt" if i % 2 == 1 else "tl-dot"
            cards.append(
                '<div class="tl-item">'
                f'<div class="tl-phase">{_esc(it.get("phase", f"Phase {i + 1}"), mode, llm_prov)}</div>'
                f'<div class="{dot_cls}">{i + 1:02d}</div>'
                '<div class="panel tl-card">'
                + (f'<span class="step-pill">{_esc(owner, mode, llm_prov)}</span>' if owner else "")
                + f'<p>{_rich_html(it.get("milestone", ""), mode, llm_prov)}</p>'
                + (f'<div class="tl-dur">{_esc(dur, mode, llm_prov)}</div>' if dur else "")
                + "</div></div>"
            )
        return f'<div class="tl-wrap"><div class="tl-spine"></div><div class="tl-grid">{"".join(cards)}</div></div>'

    if lay == "matrix_2x2":
        quads = (slide.matrix_quadrants or [
            {"title": "Quick Wins", "tone": "positive", "items": slide.bullets[:2] or ["High impact, rapid execution"]},
            {"title": "Strategic Bets", "tone": "accent", "items": slide.bullets[2:4] or ["Transformative multi-quarter bets"]},
            {"title": "Fill-Ins", "tone": "neutral", "items": ["Incremental efficiency improvements"]},
            {"title": "Deprioritize", "tone": "warn", "items": ["High complexity, lower near-term return"]},
        ] + [{"title": "", "items": []}] * 4)[:4]
        tone_colors = {
            "positive": pal["pos_hex"],
            "accent": pal["accent_hex"],
            "warn": pal["warn_hex"],
            "danger": pal["neg_hex"],
            "neutral": pal["muted_hex"],
        }
        q_html = []
        for i, q in enumerate(quads):
            t_col = tone_colors.get(str(q.get("tone", ["positive", "accent", "neutral", "warn"][i])).lower(), pal["accent_hex"])
            lis = "".join(f"<li>{_rich_html(it, mode, llm_prov)}</li>" for it in (q.get("items") or [])[:4])
            q_html.append(
                f'<div class="panel mq-card" style="border-left:4px solid {t_col}">'
                f'<div class="mq-hdr"><span class="mq-dot" style="background:{t_col}"></span><h4>{_esc(q.get("title", f"Quadrant {i + 1}"), mode, llm_prov)}</h4></div>'
                f'<ul class="bullet-list">{lis}</ul></div>'
            )
        return (
            '<div class="mq-outer">'
            '<div class="mq-y-axis">STRATEGIC IMPACT →</div>'
            f'<div class="mq-grid">{"".join(q_html)}</div>'
            '<div class="mq-x-axis">FEASIBILITY / EXECUTION READINESS →</div>'
            "</div>"
        )

    if lay == "hero_visual_split":
        vis_url = _resolve_hero_visual_url(slide, pal, allow_fallback=True)
        cap = (getattr(slide, "visual_caption", "") or "").strip()
        cap_html = f'<div class="hvs-cap">{_esc(cap, mode, llm_prov)}</div>' if cap else ""
        kicker = _esc(slide.kicker or "STRATEGIC SPOTLIGHT", mode, llm_prov)
        headline = _esc(slide.subtitle or slide.action_title, mode, llm_prov)
        hero_metric = ""
        if slide.key_metric_value:
            hero_metric = (
                '<div class="hvs-kpi">'
                f'<small>{_esc(slide.key_metric_label or "HEADLINE IMPACT", mode, llm_prov)}</small>'
                f'<strong>{_esc(slide.key_metric_value, mode, llm_prov)}</strong>'
                "</div>"
            )
        pillars = "".join(
            f'<div class="hvs-pillar">{_rich_html(b, mode, llm_prov)}</div>'
            for b in (slide.bullets or [])[:3]
        )
        img_tag = f'<img src="{vis_url}" alt="{_esc(slide.action_title, mode, llm_prov)}" />' if vis_url else ""
        return (
            '<div class="hvs-grid">'
            f'<div class="hvs-media">{img_tag}{cap_html}</div>'
            f'<div class="hvs-copy"><div class="hvs-kicker">{kicker}</div>'
            f'<h3 class="hvs-headline">{headline}</h3>'
            '<div class="cover-rule hvs-rule"></div>'
            f'{hero_metric}<div class="hvs-pillars">{pillars}</div></div></div>'
        )

    if lay == "pricing_tiers":
        tiers = [t for t in (getattr(slide, "pricing_tiers", None) or []) if isinstance(t, dict)][:3]
        if not tiers:
            tiers = [
                {"name": "Starter", "price": "—", "period": "/ month", "features": slide.bullets[:2] or ["Core capabilities"], "ideal_for": "Pilot teams", "highlighted": False},
                {"name": "Growth", "price": "—", "period": "/ month", "features": slide.bullets[:3] or ["Full platform access"], "ideal_for": "Scaling teams", "highlighted": True},
                {"name": "Enterprise", "price": "Custom", "period": "annual", "features": ["Dedicated SLA & governance"], "ideal_for": "Large enterprises", "highlighted": False},
            ]
        cards = []
        for i, tier in enumerate(tiers):
            is_hl = bool(tier.get("highlighted") or tier.get("recommended"))
            b_lbl = _esc(str(tier.get("badge") or "Recommended"), mode, llm_prov)
            badge_el = f'<span class="pt-badge">{b_lbl}</span>' if is_hl else ""
            t_name = _esc(tier.get("name") or tier.get("tier_name") or tier.get("title") or f"Tier {i + 1}", mode, llm_prov)
            t_price = _esc(tier.get("price") or "Custom", mode, llm_prov)
            t_period = _esc(tier.get("period") or tier.get("billing_period") or "", mode, llm_prov)
            t_ideal = _esc(tier.get("ideal_for") or tier.get("best_for") or "", mode, llm_prov)
            feats = "".join(
                f'<li><span class="pt-chk">✓</span>{_esc(str(f).replace("**", ""), mode, llm_prov)}</li>'
                for f in (tier.get("features") or tier.get("items") or tier.get("bullets") or [])[:7]
                if str(f).strip()
            )
            ideal_el = f'<div class="pt-ideal">Ideal for: {t_ideal}</div>' if t_ideal else ""
            period_el = f'<div class="pt-period">{t_period}</div>' if t_period else ""
            cards.append(
                f'<div class="panel pt-card{" pt-hl" if is_hl else ""}">'
                f'{badge_el}<div class="pt-name">{t_name}</div>'
                f'<div class="pt-price">{t_price}</div>{period_el}'
                f'<ul class="pt-feats">{feats}</ul>{ideal_el}</div>'
            )
        return f'<div class="pt-grid">{"".join(cards)}</div>'

    if lay == "case_study_spotlight":
        cs = slide.case_study if isinstance(getattr(slide, "case_study", None), dict) else {}
        client = _esc(cs.get("client") or cs.get("client_name") or "Enterprise Client", mode, llm_prov)
        industry = _esc(cs.get("industry") or "", mode, llm_prov)
        challenge = _rich_html(cs.get("challenge") or (slide.bullets[0] if slide.bullets else "—"), mode, llm_prov)
        solution = _rich_html(cs.get("solution") or (slide.bullets[1] if len(slide.bullets) > 1 else "—"), mode, llm_prov)
        metrics = [m for m in (cs.get("metrics") or slide.kpi_cards or []) if isinstance(m, dict)][:3]
        quote = _esc(cs.get("quote") or "", mode, llm_prov)
        q_author = _esc(cs.get("quote_author") or cs.get("author") or cs.get("attribution") or "", mode, llm_prov)
        ind_pill = f'<span class="cs-ind">{industry}</span>' if industry else ""
        kpi_strip = ""
        if metrics:
            kpi_strip = '<div class="cs-metrics">' + "".join(
                f'<div class="cs-m-card{" cs-m-hl" if i == 0 else ""}">'
                f'<small>{_esc(m.get("label") or f"Impact {i + 1}", mode, llm_prov)}</small>'
                f'<strong>{_esc(m.get("value") or "—", mode, llm_prov)}</strong>'
                + (f'<span>{_esc(m.get("delta"), mode, llm_prov)}</span>' if m.get("delta") else "")
                + "</div>"
                for i, m in enumerate(metrics)
            ) + "</div>"
        quote_blk = ""
        if quote:
            auth = f'<cite>— {q_author}</cite>' if q_author else ""
            quote_blk = f'<blockquote class="cs-quote"><span>“{quote}”</span>{auth}</blockquote>'
        return (
            '<div class="cs-layout">'
            f'<div class="panel cs-top"><div><small>CLIENT SPOTLIGHT</small><strong>{client}</strong></div>{ind_pill}</div>'
            '<div class="cs-split">'
            f'<div class="panel cs-box cs-chal"><h4>THE CHALLENGE</h4><p>{challenge}</p></div>'
            f'<div class="panel cs-box cs-sol"><h4>OUR SOLUTION</h4><p>{solution}</p></div>'
            "</div>"
            f"{kpi_strip}{quote_blk}</div>"
        )

    if lay == "agenda_navigator":
        items = [a for a in (getattr(slide, "agenda_items", None) or []) if isinstance(a, dict)][:6]
        if not items and slide.bullets:
            items = [{"number": f"{i + 1:02d}", "title": re.sub(r"\*\*", "", b).split(":", 1)[0][:36], "subtitle": b, "duration": ""} for i, b in enumerate(slide.bullets[:6])]
        if not items:
            items = [{"number": "01", "title": "Executive Overview", "subtitle": slide.subtitle or "Key objectives & priorities", "duration": "10 min"}]
        cols_cls = "ag-grid-3" if len(items) >= 5 else "ag-grid-2"
        cards = []
        for idx, item in enumerate(items):
            num_raw = _esc(item.get("number") or f"{idx + 1:02d}", mode, llm_prov)
            if len(num_raw) == 1 and num_raw.isdigit():
                num_raw = f"0{num_raw}"
            a_title = _esc(item.get("title") or item.get("chapter") or item.get("topic") or f"Section {idx + 1}", mode, llm_prov)
            a_sub = _esc(item.get("subtitle") or item.get("description") or item.get("detail") or "", mode, llm_prov)
            a_dur = _esc(item.get("duration") or item.get("time") or "", mode, llm_prov)
            dur_el = f'<span class="ag-dur">{a_dur}</span>' if a_dur else ""
            sub_el = f'<p>{a_sub}</p>' if a_sub else ""
            cards.append(
                f'<div class="panel ag-card{" ag-first" if idx == 0 else ""}">'
                f'<div class="ag-top"><span class="ag-num">{num_raw}</span>{dur_el}</div>'
                f'<h4>{a_title}</h4>{sub_el}</div>'
            )
        return f'<div class="ag-grid {cols_cls}">{"".join(cards)}</div>'

    # executive_takeaways (default)
    if slide.decision_items:
        rows_html = []
        for i, d in enumerate(slide.decision_items[:4]):
            badges = []
            if d.get("owner"):
                badges.append(f'<span class="dec-b"><b>OWNER:</b> {_esc(d["owner"], mode, llm_prov)}</span>')
            if d.get("timeline"):
                badges.append(f'<span class="dec-b"><b>WHEN:</b> {_esc(d["timeline"], mode, llm_prov)}</span>')
            if d.get("impact"):
                badges.append(f'<span class="dec-b dec-b-acc"><b>IMPACT:</b> {_esc(d["impact"], mode, llm_prov)}</span>')
            rows_html.append(
                '<div class="panel dec-card">'
                f'<div class="dec-num">{i + 1:02d}</div>'
                f'<div class="dec-body"><h4>{_esc(d.get("title") or d.get("action") or f"Action {i + 1}", mode, llm_prov)}</h4>'
                f'<p>{_rich_html(d.get("detail") or d.get("rationale") or "", mode, llm_prov)}</p></div>'
                f'<div class="dec-badges">{"".join(badges)}</div></div>'
            )
        return f'<div class="dec-stack">{"".join(rows_html)}</div>'

    hero_rail = ""
    if slide.key_metric_value:
        hero_rail = (
            '<div class="tk-hero">'
            f'<div class="tk-hero-lbl">{_esc(slide.key_metric_label or "HEADLINE OUTCOME", mode, llm_prov)}</div>'
            f'<div class="tk-hero-val">{_esc(slide.key_metric_value, mode, llm_prov)}</div>'
            '<div class="cover-rule"></div>'
            + (f'<p>{_esc(slide.subtitle, mode, llm_prov)}</p>' if slide.subtitle else "")
            + "</div>"
        )
    buls = slide.bullets[:5] or ["Confirm strategic recommendations, owners, and immediate next steps."]
    cards_html = "".join(
        f'<div class="panel tk-card"><span class="dec-num">{i + 1:02d}</span><div class="tk-txt">{_rich_html(b, mode, llm_prov)}</div></div>'
        for i, b in enumerate(buls)
    )
    cls = "tk-with-hero" if hero_rail else "tk-full"
    return f'<div class="{cls}">{hero_rail}<div class="tk-stack">{cards_html}</div></div>'


# ---------------------------------------------------------------------------
# Public Entrypoint
# ---------------------------------------------------------------------------

def export_deck_to_html(
    deck: DeckProjectRecord,
    mode: Literal["client", "internal"] = "client",
) -> str:
    """Export a DeckProjectRecord to a standalone, offline, interactive 16:9 HTML deck."""
    safe_mode = "internal" if mode == "internal" else "client"
    pal = _resolve_theme(deck)
    logo_url = _safe_logo_url(deck.brief.brand_logo_data_url or "")
    llm_prov = deck.llm_provider_used or ""
    slides = deck.slides or [
        DeckSlide(slide_number=1, layout="cover", action_title=deck.title or "Executive Deck", subtitle=deck.brief.core_thesis or "")
    ]
    total = len(slides)

    slides_html: list[str] = []
    overview_html: list[str] = []
    internal_notes_data: list[dict[str, Any]] = []

    for idx, slide in enumerate(slides, start=1):
        is_fullbleed = slide.layout in {"cover", "section_divider"}
        body = _render_slide_body(slide, deck, pal, logo_url, safe_mode, llm_prov)
        if is_fullbleed:
            inner = body
        else:
            inner = _header_html(slide, deck, logo_url, safe_mode, llm_prov) + f'<main class="slide-body">{body}</main>' + _footer_html(slide, deck, idx, total, safe_mode, llm_prov)

        active_cls = " active" if idx == 1 else ""
        fb_cls = " fullbleed" if is_fullbleed else ""
        slides_html.append(
            f'<section class="slide{fb_cls}{active_cls}" data-index="{idx}" data-layout="{html.escape(slide.layout)}">{inner}</section>'
        )
        overview_html.append(
            f'<button class="ov-card{" active" if idx == 1 else ""}" data-goto="{idx}">'
            f'<span class="ov-num">{idx:02d}</span>'
            f'<span class="ov-lay">{html.escape(slide.layout.replace("_", " "))}</span>'
            f'<strong class="ov-title">{_esc(slide.action_title, safe_mode, llm_prov)[:68]}</strong>'
            "</button>"
        )
        if safe_mode == "internal":
            bl, bc = _badge_label(slide.verification_badge)
            internal_notes_data.append({
                "idx": idx,
                "title": slide.action_title,
                "layout": slide.layout,
                "badge": bl,
                "badgeCls": bc,
                "notes": slide.speaker_notes or "",
                "sql": slide.sql_provenance or "",
            })

    # STRICT CLIENT MODE: Do NOT emit ANY internal metadata, notes drawer, SQL, or JS payload!
    internal_css = ""
    internal_hud_btn = ""
    internal_drawer = ""
    internal_js = ""
    if safe_mode == "internal":
        q_score = f"{deck.quality_score}/100" if deck.quality_score is not None else "N/A"
        crit_html = "".join(f"<li>{html.escape(str(n))}</li>" for n in (deck.critique_notes or [])[:5])
        internal_css = """
        .notes-drawer{position:fixed;top:0;right:0;width:390px;max-width:92vw;height:100vh;background:#0F172A;color:#F1F5F9;border-left:1px solid #334155;transform:translateX(100%);transition:transform .24s ease;z-index:60;display:flex;flex-direction:column;box-shadow:-12px 0 36px rgba(0,0,0,.45);}
        .notes-drawer.open{transform:translateX(0);}
        .nd-hdr{padding:16px 18px;border-bottom:1px solid #24324D;display:flex;justify-content:space-between;align-items:center;}
        .nd-hdr h3{margin:0;font-size:14px;letter-spacing:.4px;color:#FCD34D;}
        .nd-body{padding:16px 18px;overflow:auto;flex:1;font-size:13px;line-height:1.55;}
        .nd-meta{background:#172238;border:1px solid #24324D;border-radius:8px;padding:10px 12px;margin-bottom:14px;font-size:12px;}
        .nd-meta ul{margin:6px 0 0;padding-left:16px;color:#CBD5E1;}
        .nd-sql{background:#020617;border:1px solid #1E293B;border-radius:8px;padding:10px 12px;font-family:Consolas,monospace;font-size:11.5px;color:#7DD3FC;white-space:pre-wrap;word-break:break-word;margin-top:10px;}
        .nd-close{background:transparent;border:1px solid #334155;color:#CBD5E1;border-radius:6px;padding:4px 9px;cursor:pointer;}
        .verify-badge{font-size:10px;font-weight:800;letter-spacing:.5px;padding:3px 9px;border-radius:999px;text-transform:uppercase;}
        .badge-sql{background:#ECFDF5;color:#047857;}
        .badge-doc{background:#EFF6FF;color:#1D4ED8;}
        .badge-cat{background:#FFFBEB;color:#B45309;}
        .badge-ai{background:#F1F5F9;color:#475569;}
        .ftr-internal{color:#D97706;font-weight:700;font-size:10px;letter-spacing:.5px;}
        """
        internal_hud_btn = '<button class="hud-btn" id="btnNotes" title="Presenter Notes (N)">Notes (N)</button>'
        internal_drawer = (
            '<aside class="notes-drawer" id="notesDrawer" aria-hidden="true">'
            '<div class="nd-hdr"><h3>Presenter Notes &amp; Fact-Check</h3><button class="nd-close" id="btnCloseNotes">✕</button></div>'
            '<div class="nd-body">'
            f'<div class="nd-meta"><div><strong>Quality Score:</strong> {html.escape(q_score)} &nbsp;·&nbsp; <strong>Engine:</strong> {html.escape(llm_prov or "deterministic-python")}</div>'
            + (f"<ul>{crit_html}</ul>" if crit_html else "")
            + '</div>'
            '<div id="ndSlideInfo"></div>'
            '</div></aside>'
        )
        notes_json = json.dumps(internal_notes_data, ensure_ascii=False).replace("</", "<\\/")
        internal_js = f"""
        const INTERNAL_NOTES = {notes_json};
        const notesDrawer = document.getElementById('notesDrawer');
        const ndSlideInfo = document.getElementById('ndSlideInfo');
        function renderNotes(idx){{
          const d = INTERNAL_NOTES[idx - 1];
          if(!d || !ndSlideInfo) return;
          const esc = s => String(s||'').replace(/[&<>]/g, m => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[m]));
          let h = `<div style="margin-bottom:8px;"><span class="verify-badge ${{esc(d.badgeCls)}}">${{esc(d.badge)}}</span> <span style="color:#94A3B8;font-size:11px;margin-left:6px;">Slide ${{d.idx}} · ${{esc(d.layout)}}</span></div>`;
          h += `<div style="font-weight:700;margin-bottom:8px;color:#fff;">${{esc(d.title)}}</div>`;
          h += `<div style="white-space:pre-wrap;color:#E2E8F0;">${{d.notes ? esc(d.notes) : '<em style="color:#64748B;">No presenter notes for this slide.</em>'}}</div>`;
          if(d.sql){{ h += `<div style="margin-top:14px;font-size:11px;color:#94A3B8;font-weight:700;text-transform:uppercase;">SQL Provenance</div><div class="nd-sql">${{esc(d.sql)}}</div>`; }}
          ndSlideInfo.innerHTML = h;
        }}
        function closeNotes(){{
          if(notesDrawer) notesDrawer.classList.remove('open');
        }}
        function toggleNotes(){{
          if(!notesDrawer) return;
          const open = notesDrawer.classList.toggle('open');
          notesDrawer.setAttribute('aria-hidden', open ? 'false' : 'true');
          if(open) renderNotes(current);
        }}
        document.getElementById('btnNotes')?.addEventListener('click', toggleNotes);
        document.getElementById('btnCloseNotes')?.addEventListener('click', toggleNotes);
        """

    internal_print_hide = ".notes-drawer, " if safe_mode == "internal" else ""
    doc_title = _esc(deck.title or "Executive Deck", safe_mode, llm_prov)
    css = f"""
:root {{
  --bg: {pal["bg_hex"]};
  --surface: {pal["surface_hex"]};
  --surface-alt: {pal["surface_alt_hex"]};
  --cover-bg: {pal["cover_bg_hex"]};
  --cover-bg2: {pal["cover_bg2_hex"]};
  --primary: {pal["primary_hex"]};
  --ink: {pal["ink_hex"]};
  --muted: {pal["muted_hex"]};
  --border: {pal["border_hex"]};
  --accent: {pal["accent_hex"]};
  --accent-dark: {pal["accent_dark_hex"]};
  --accent-light: {pal["accent_light_hex"]};
  --accent-soft: {pal["accent_soft_hex"]};
  --secondary: {pal["secondary_hex"]};
  --table-hdr: {pal["table_hdr_hex"]};
  --pos: {pal["pos_hex"]};
  --neg: {pal["neg_hex"]};
  --stage-bg: {pal["stage_bg"]};
  --font: 'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif;
}}
*{{box-sizing:border-box;}}
html,body{{margin:0;padding:0;height:100%;background:var(--stage-bg);font-family:var(--font);color:var(--ink);overflow:hidden;}}
.stage{{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;padding:18px 18px 62px;}}
.deck-frame{{position:relative;width:1280px;height:720px;transform-origin:center center;box-shadow:0 28px 80px rgba(0,0,0,.55);border-radius:10px;overflow:hidden;background:var(--bg);}}
.slide{{position:absolute;inset:0;display:none;flex-direction:column;padding:28px 46px 20px;background:var(--bg);border-top:5px solid var(--accent);overflow:hidden;}}
.slide.active{{display:flex;}}
.slide.fullbleed{{padding:0;border-top:none;background:linear-gradient(135deg, var(--cover-bg) 0%, var(--cover-bg2) 100%);color:#fff;}}

/* Header / Footer */
.slide-hdr{{display:flex;justify-content:space-between;align-items:flex-start;gap:18px;padding-bottom:12px;border-bottom:1px solid var(--border);position:relative;margin-bottom:18px;flex-shrink:0;}}
.slide-hdr::after{{content:'';position:absolute;left:0;bottom:-1.5px;width:68px;height:3px;background:var(--accent);border-radius:2px;}}
.hdr-main{{min-width:0;flex:1;}}
.kicker{{font-size:11px;font-weight:800;letter-spacing:1.2px;color:var(--accent);text-transform:uppercase;margin-bottom:4px;}}
.slide-hdr h2{{margin:0;font-size:26px;line-height:1.18;font-weight:800;color:var(--ink);letter-spacing:-0.3px;}}
.slide-sub{{margin:5px 0 0;font-size:13px;color:var(--muted);}}
.hdr-right{{display:flex;align-items:center;gap:10px;flex-shrink:0;}}
.hdr-logo{{max-height:34px;max-width:130px;object-fit:contain;}}
.slide-body{{flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden;}}
.so-what{{display:flex;align-items:center;gap:12px;background:var(--accent-soft);border:1px solid var(--border);border-left:4px solid var(--accent);border-radius:8px;padding:9px 14px;margin-top:12px;flex-shrink:0;}}
.so-what-tag{{font-size:10px;font-weight:800;letter-spacing:.9px;color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};white-space:nowrap;}}
.so-what-txt{{font-size:12.5px;line-height:1.35;color:var(--ink);}}
.slide-ftr{{display:flex;justify-content:space-between;align-items:center;border-top:1px solid var(--border);padding-top:8px;margin-top:10px;font-size:10.5px;color:var(--muted);flex-shrink:0;}}
.ftr-src{{max-width:52%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}}
.ftr-num{{font-weight:800;color:var(--ink);font-size:11.5px;}}
.panel{{background:var(--surface);border:1px solid var(--border);border-radius:11px;padding:16px 18px;}}
.bullet-list{{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:10px;}}
.bullet-list li,.bullet-grid-2 li{{position:relative;padding-left:16px;font-size:13.5px;line-height:1.45;color:var(--ink);}}
.bullet-list li::before,.bullet-grid-2 li::before{{content:'';position:absolute;left:0;top:7px;width:6px;height:6px;border-radius:50%;background:var(--accent);}}
.bullet-grid-2{{margin:0;padding:0;list-style:none;display:grid;grid-template-columns:1fr 1fr;gap:12px 28px;}}

/* Cover & Section Divider */
.cover-wrap,.sec-wrap{{position:relative;width:100%;height:100%;display:flex;flex-direction:column;justify-content:space-between;padding:48px 72px 38px;border-left:10px solid var(--accent);overflow:hidden;}}
.cover-geo{{position:absolute;right:-80px;top:-80px;width:540px;height:540px;border-radius:50%;border:2px solid rgba(255,255,255,.10);box-shadow:inset 0 0 0 70px rgba(255,255,255,.03);pointer-events:none;}}
.cover-top{{display:flex;justify-content:space-between;align-items:center;position:relative;z-index:2;}}
.cover-logo{{max-height:48px;max-width:200px;object-fit:contain;}}
.cover-brand{{font-size:16px;font-weight:800;letter-spacing:2px;color:#fff;}}
.cover-int-pill{{background:#F59E0B;color:#1C1917;font-size:11px;font-weight:800;padding:5px 12px;border-radius:999px;letter-spacing:.6px;}}
.cover-center,.sec-center{{position:relative;z-index:2;max-width:860px;}}
.cover-pill{{display:inline-block;padding:6px 14px;border-radius:999px;border:1px solid var(--accent);background:rgba(255,255,255,.08);font-size:11.5px;font-weight:700;letter-spacing:1px;color:#fff;margin-bottom:20px;}}
.cover-title{{margin:0;font-size:48px;line-height:1.12;font-weight:800;color:#fff;letter-spacing:-.6px;}}
.cover-rule{{width:92px;height:5px;background:var(--accent);border-radius:3px;margin:20px 0;}}
.cover-sub{{margin:0;font-size:18px;line-height:1.5;color:#CBD5E1;max-width:740px;}}
.cover-kpi-row{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:16px;margin-top:34px;max-width:820px;}}
.cover-kpi{{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.16);border-top:3px solid var(--accent);border-radius:10px;padding:14px 16px;}}
.ck-lbl{{font-size:10.5px;font-weight:700;color:#94A3B8;text-transform:uppercase;letter-spacing:.7px;}}
.ck-val{{font-size:26px;font-weight:800;color:#fff;margin-top:4px;}}
.ck-delta{{font-size:11.5px;color:var(--accent-light);margin-top:3px;}}
.cover-meta{{position:relative;z-index:2;display:grid;grid-template-columns:repeat(4,1fr);gap:18px;border-top:1px solid rgba(255,255,255,.18);padding-top:16px;}}
.cover-meta small{{display:block;font-size:10px;letter-spacing:1px;color:#94A3B8;font-weight:700;}}
.cover-meta strong{{font-size:13.5px;color:#F8FAFC;font-weight:600;}}
.sec-watermark{{position:absolute;right:64px;bottom:48px;font-size:240px;font-weight:900;color:rgba(255,255,255,.07);line-height:1;pointer-events:none;}}
.sec-kicker{{font-size:13px;font-weight:800;letter-spacing:2px;color:var(--accent-light);text-transform:uppercase;}}
.sec-title{{margin:0;font-size:46px;line-height:1.12;font-weight:800;color:#fff;}}
.sec-chips{{display:flex;flex-wrap:wrap;gap:10px;margin-top:26px;}}
.sec-chip{{background:rgba(255,255,255,.09);border:1px solid var(--accent);color:#E2E8F0;padding:7px 14px;border-radius:999px;font-size:12.5px;}}

/* KPI Grid */
.kpi-grid-layout{{display:flex;flex-direction:column;gap:20px;flex:1;min-height:0;}}
.kpi-row{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:18px;}}
.kpi-card{{background:var(--surface);border:1px solid var(--border);border-radius:11px;padding:22px 22px 20px;display:flex;flex-direction:column;gap:10px;}}
.kpi-lbl{{font-size:11.5px;font-weight:800;letter-spacing:.7px;color:var(--muted);text-transform:uppercase;}}
.kpi-val{{font-size:36px;font-weight:800;color:var(--ink);line-height:1.08;}}
.kpi-delta{{display:inline-block;align-self:flex-start;padding:4px 10px;border-radius:999px;font-size:11.5px;font-weight:700;}}
.delta-pos{{background:{"#064E3B" if pal["dark_mode"] else "#DCFCE7"};color:var(--pos);}}
.delta-neg{{background:{"#450A0A" if pal["dark_mode"] else "#FEE2E2"};color:var(--neg);}}
.delta-neu{{background:var(--surface-alt);color:var(--muted);}}
.kpi-bullets{{flex:1;min-height:0;overflow:auto;}}
.kpi-bullets h4,.insight-card h4{{margin:0 0 12px;font-size:11px;letter-spacing:1px;text-transform:uppercase;color:var(--accent);font-weight:800;}}

/* Chart + Insight */
.chart-insight-grid{{display:grid;grid-template-columns:1.52fr 1fr;gap:20px;flex:1;min-height:0;}}
.chart-card{{display:flex;flex-direction:column;min-height:0;}}
.chart-card-hdr{{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:8px;font-size:14px;font-weight:800;color:var(--ink);}}
.chart-unit{{font-size:11px;color:var(--muted);font-weight:600;}}
.chart-body{{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;}}
.chart-svg{{width:100%;height:100%;max-height:385px;}}
.chart-img{{width:100%;height:100%;object-fit:contain;max-height:400px;}}
.chart-legend{{display:flex;gap:16px;font-size:11.5px;font-weight:700;color:var(--ink);margin-bottom:6px;}}
.chart-legend i{{display:inline-block;width:11px;height:8px;border-radius:2px;margin-right:6px;}}
.svg-seg{{transition:opacity .15s;}}
.svg-seg:hover{{opacity:.82;}}
.donut-wrap{{display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:16px;height:100%;}}
.donut-svg{{max-height:320px;}}
.donut-legend{{display:flex;flex-direction:column;gap:10px;}}
.donut-leg-item{{display:flex;align-items:center;gap:8px;font-size:12.5px;}}
.donut-dot{{width:10px;height:10px;border-radius:3px;flex-shrink:0;}}
.donut-lbl{{flex:1;font-weight:700;color:var(--ink);}}
.donut-val{{color:var(--muted);font-size:12px;}}
.donut-val em{{font-style:normal;font-weight:700;color:var(--ink);}}
.insight-col{{display:flex;flex-direction:column;gap:14px;min-height:0;}}
.hero-kpi-card{{background:var(--accent-soft);border:1.5px solid var(--accent);border-left:5px solid var(--accent);border-radius:11px;padding:16px 20px;}}
.hk-lbl{{font-size:10.5px;font-weight:800;letter-spacing:.9px;color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};text-transform:uppercase;}}
.hk-val{{font-size:34px;font-weight:800;color:var(--ink);margin-top:4px;}}
.insight-card{{flex:1;min-height:0;overflow:auto;}}

/* Comparison Split */
.cmp-grid{{display:grid;grid-template-columns:1fr auto 1fr;gap:18px;align-items:stretch;flex:1;min-height:0;}}
.cmp-card{{background:var(--surface);border:1px solid var(--border);border-radius:12px;overflow:hidden;display:flex;flex-direction:column;}}
.cmp-rec{{border:2px solid var(--accent);}}
.cmp-hdr{{padding:16px 20px;background:{"var(--surface-alt)" if pal["dark_mode"] else "#334155"};color:#fff;font-size:16px;font-weight:800;display:flex;justify-content:space-between;align-items:center;gap:10px;}}
.cmp-rec .cmp-hdr{{background:var(--accent);}}
.cmp-badge{{font-size:10px;background:#fff;color:var(--accent-dark);padding:3px 9px;border-radius:999px;font-weight:800;letter-spacing:.5px;}}
.cmp-list{{padding:22px 22px 16px;flex:1;gap:14px;}}
.cmp-metric{{margin:0 20px 18px;padding:10px 14px;border-radius:8px;background:var(--accent-soft);font-weight:800;font-size:13px;color:var(--ink);}}
.vs-badge{{align-self:center;width:46px;height:46px;border-radius:50%;background:var(--primary);color:{"#0B1220" if pal["dark_mode"] else "#FFFFFF"};font-weight:900;font-size:13px;display:flex;align-items:center;justify-content:center;border:3px solid var(--bg);box-shadow:0 4px 12px rgba(0,0,0,.15);}}

/* Data Table & Commercial Pricing */
.comm-kpi-strip{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:14px;}}
.comm-kpi{{background:var(--surface);border:1px solid var(--border);border-top:3px solid var(--accent);border-radius:8px;padding:10px 14px;}}
.comm-kpi small{{display:block;font-size:10px;font-weight:800;color:var(--muted);text-transform:uppercase;letter-spacing:.6px;}}
.comm-kpi strong{{font-size:20px;font-weight:800;color:var(--ink);}}
.tbl-wrap{{flex:1;min-height:0;overflow:auto;border:1px solid var(--border);border-radius:10px;background:var(--surface);}}
.deck-tbl{{width:100%;border-collapse:collapse;font-size:12.8px;}}
.deck-tbl thead th{{position:sticky;top:0;background:var(--table-hdr);color:#fff;padding:12px 14px;text-align:left;font-weight:700;border-bottom:2px solid var(--accent);}}
.deck-tbl td{{padding:10px 14px;border-bottom:1px solid var(--border);color:var(--ink);vertical-align:middle;}}
.deck-tbl tbody tr:nth-child(even){{background:var(--surface-alt);}}
.deck-tbl th.num,.deck-tbl td.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}}
.deck-tbl tr.row-total td{{background:var(--accent-soft);font-weight:800;border-top:1.5px solid var(--accent);border-bottom:2px solid var(--accent);}}
.tbl-notes{{margin:10px 0 0;padding-left:18px;font-size:12px;color:var(--muted);}}

/* Process Chevron */
.chev-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;flex:1;min-height:0;align-items:stretch;}}
.chev-col{{display:flex;flex-direction:column;gap:14px;min-height:0;}}
.chev-head{{height:76px;padding:10px 22px 10px 28px;color:#fff;display:flex;flex-direction:column;justify-content:center;clip-path:polygon(0 0, calc(100% - 18px) 0, 100% 50%, calc(100% - 18px) 100%, 0 100%, 16px 50%);border-radius:4px;}}
.chev-head.chev-first{{clip-path:polygon(0 0, calc(100% - 18px) 0, 100% 50%, calc(100% - 18px) 100%, 0 100%);padding-left:18px;}}
.chev-head.chev-last{{clip-path:polygon(0 0, 100% 0, 100% 100%, 0 100%, 16px 50%);}}
.chev-main{{background:var(--accent);}}
.chev-alt{{background:{"var(--surface-alt)" if pal["dark_mode"] else "var(--primary)"};}}
.chev-num{{font-size:11px;font-weight:800;opacity:.82;letter-spacing:.8px;}}
.chev-title{{font-size:14px;font-weight:800;line-height:1.2;}}
.chev-card{{flex:1;display:flex;flex-direction:column;gap:10px;border-top:3px solid var(--accent);overflow:auto;}}
.chev-card p{{margin:0;font-size:12.8px;line-height:1.45;color:var(--ink);flex:1;}}
.step-pill{{display:inline-block;align-self:flex-start;background:var(--accent-soft);color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};padding:3px 9px;border-radius:999px;font-size:10.5px;font-weight:800;}}
.chev-out{{border-top:1px solid var(--border);padding-top:8px;}}
.chev-out small{{display:block;font-size:9.5px;font-weight:800;color:var(--muted);letter-spacing:.7px;}}
.chev-out span{{font-size:12px;font-weight:700;color:var(--ink);}}

/* Architecture Diagram */
.arch-layout{{display:flex;flex-direction:column;gap:14px;flex:1;min-height:0;}}
.arch-canvas{{flex:1;min-height:0;display:flex;align-items:center;justify-content:center;padding:12px;}}
.arch-canvas img{{max-width:100%;max-height:100%;object-fit:contain;}}
.arch-fallback{{flex:1;display:flex;align-items:center;justify-content:center;gap:16px;flex-wrap:wrap;}}
.arch-node{{background:var(--accent-soft);border:1.5px solid var(--accent);border-radius:10px;padding:22px 24px;min-width:210px;text-align:center;}}
.arch-node strong{{display:block;font-size:15px;color:var(--ink);margin-bottom:6px;}}
.arch-node span{{font-size:12.5px;color:var(--muted);}}
.arch-arrow{{font-size:26px;font-weight:900;color:var(--accent);}}
.arch-pillars{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;}}
.pillar-card{{border-left:4px solid var(--accent);font-size:12.5px;line-height:1.4;padding:12px 14px;}}

/* Timeline Roadmap — FIXED 4-CARD WRAP BUG via repeat(auto-fit, minmax(210px, 1fr)) */
.tl-wrap{{position:relative;flex:1;display:flex;flex-direction:column;justify-content:center;min-height:0;}}
.tl-spine{{position:absolute;left:6%;right:6%;top:58px;height:4px;background:var(--accent);border-radius:2px;z-index:0;}}
.tl-grid{{display:grid;grid-template-columns:repeat(auto-fit, minmax(210px, 1fr));gap:16px;position:relative;z-index:1;align-items:stretch;}}
.tl-item{{display:flex;flex-direction:column;align-items:center;gap:12px;}}
.tl-phase{{font-size:11.5px;font-weight:800;letter-spacing:.7px;color:var(--accent);text-transform:uppercase;text-align:center;height:20px;}}
.tl-dot,.tl-dot-alt{{width:42px;height:42px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:14px;color:#fff;border:4px solid var(--bg);box-shadow:0 4px 12px rgba(0,0,0,.14);}}
.tl-dot{{background:var(--accent);}}
.tl-dot-alt{{background:var(--secondary);}}
.tl-card{{width:100%;flex:1;display:flex;flex-direction:column;gap:10px;border-top:3px solid var(--accent);}}
.tl-card p{{margin:0;font-size:13px;line-height:1.45;color:var(--ink);flex:1;}}
.tl-dur{{font-size:11px;font-weight:800;color:var(--muted);border-top:1px solid var(--border);padding-top:8px;}}

/* 2x2 Matrix */
.mq-outer{{position:relative;flex:1;min-height:0;display:flex;flex-direction:column;padding-left:28px;padding-bottom:24px;}}
.mq-y-axis{{position:absolute;left:-68px;top:50%;transform:rotate(-90deg) translateY(-50%);font-size:10.5px;font-weight:800;letter-spacing:1.2px;color:var(--muted);white-space:nowrap;}}
.mq-x-axis{{position:absolute;left:28px;right:0;bottom:0;text-align:center;font-size:10.5px;font-weight:800;letter-spacing:1.2px;color:var(--muted);}}
.mq-grid{{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:14px;flex:1;min-height:0;}}
.mq-card{{display:flex;flex-direction:column;overflow:auto;}}
.mq-hdr{{display:flex;align-items:center;gap:9px;margin-bottom:10px;}}
.mq-dot{{width:11px;height:11px;border-radius:50%;flex-shrink:0;}}
.mq-hdr h4{{margin:0;font-size:15px;font-weight:800;color:var(--ink);}}

/* Executive Takeaways / Decisions */
.dec-stack,.tk-stack{{display:flex;flex-direction:column;gap:13px;flex:1;justify-content:center;min-height:0;}}
.dec-card{{display:grid;grid-template-columns:56px 1fr auto;gap:18px;align-items:center;border-left:5px solid var(--accent);}}
.dec-num{{width:48px;height:48px;border-radius:10px;background:var(--accent-soft);color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};font-size:20px;font-weight:900;display:flex;align-items:center;justify-content:center;flex-shrink:0;}}
.dec-body h4{{margin:0 0 4px;font-size:15.5px;font-weight:800;color:var(--ink);}}
.dec-body p{{margin:0;font-size:13px;color:var(--muted);line-height:1.4;}}
.dec-badges{{display:flex;flex-direction:column;gap:5px;align-items:flex-end;}}
.dec-b{{background:var(--surface-alt);border:1px solid var(--border);padding:3px 9px;border-radius:999px;font-size:10.5px;color:var(--ink);white-space:nowrap;}}
.dec-b-acc{{background:var(--accent-soft);border-color:var(--accent);color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};}}
.tk-with-hero{{display:grid;grid-template-columns:300px 1fr;gap:22px;flex:1;min-height:0;}}
.tk-full{{display:flex;flex:1;min-height:0;}}
.tk-hero{{background:linear-gradient(155deg, var(--cover-bg), var(--cover-bg2));color:#fff;border-radius:12px;padding:34px 26px;border-top:5px solid var(--accent);display:flex;flex-direction:column;justify-content:center;}}
.tk-hero-lbl{{font-size:11px;font-weight:800;letter-spacing:1.2px;color:var(--accent-light);text-transform:uppercase;}}
.tk-hero-val{{font-size:48px;font-weight:900;margin-top:8px;}}
.tk-hero p{{color:#CBD5E1;font-size:13.5px;line-height:1.5;margin:0;}}
.tk-card{{display:flex;align-items:center;gap:18px;border-left:4px solid var(--accent);}}
.tk-txt{{font-size:14.5px;line-height:1.45;color:var(--ink);}}

/* v3.0 Layouts: Hero Visual Split, Pricing Tiers, Case Study Spotlight, Agenda Navigator */
.hvs-grid{{display:grid;grid-template-columns:1.08fr 1fr;gap:28px;flex:1;min-height:0;align-items:stretch;}}
.hvs-media{{position:relative;border-radius:12px;overflow:hidden;border:1px solid var(--border);background:var(--surface);border-top:4px solid var(--accent);}}
.hvs-media img{{width:100%;height:100%;object-fit:cover;display:block;}}
.hvs-cap{{position:absolute;left:16px;bottom:16px;max-width:calc(100% - 32px);background:rgba(11,17,32,.84);backdrop-filter:blur(6px);color:#F8FAFC;border:1px solid var(--accent);border-radius:999px;padding:6px 14px;font-size:11.5px;font-weight:700;}}
.hvs-copy{{display:flex;flex-direction:column;justify-content:center;gap:12px;min-height:0;}}
.hvs-kicker{{font-size:11px;font-weight:800;letter-spacing:1.3px;color:var(--accent);text-transform:uppercase;}}
.hvs-headline{{margin:0;font-size:24px;line-height:1.22;font-weight:800;color:var(--ink);}}
.hvs-rule{{margin:4px 0 6px;width:68px;height:4px;}}
.hvs-kpi{{background:var(--accent-soft);border:1px solid var(--accent);border-left:5px solid var(--accent);border-radius:10px;padding:12px 18px;}}
.hvs-kpi small{{display:block;font-size:10px;font-weight:800;letter-spacing:.9px;color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};text-transform:uppercase;}}
.hvs-kpi strong{{font-size:30px;font-weight:900;color:var(--ink);font-variant-numeric:tabular-nums;}}
.hvs-pillars{{display:flex;flex-direction:column;gap:10px;}}
.hvs-pillar{{background:var(--surface);border:1px solid var(--border);border-left:4px solid var(--accent);border-radius:9px;padding:12px 15px;font-size:13px;line-height:1.42;color:var(--ink);}}

.pt-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;flex:1;min-height:0;align-items:stretch;padding-top:10px;}}
.pt-card{{position:relative;display:flex;flex-direction:column;border-top:4px solid var(--border);padding:24px 22px 18px;margin-top:12px;}}
.pt-hl{{border:2px solid var(--accent);border-top:5px solid var(--accent);margin-top:0;background:{"var(--surface-alt)" if pal["dark_mode"] else "var(--surface)"};box-shadow:0 12px 30px rgba(0,0,0,.10);}}
.pt-badge{{position:absolute;top:-13px;left:50%;transform:translateX(-50%);background:var(--accent);color:#fff;font-size:10px;font-weight:800;letter-spacing:.8px;text-transform:uppercase;padding:4px 14px;border-radius:999px;white-space:nowrap;}}
.pt-name{{font-size:17px;font-weight:800;color:var(--ink);margin-top:4px;}}
.pt-hl .pt-name{{color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};}}
.pt-price{{font-size:34px;font-weight:900;color:var(--ink);margin-top:8px;font-variant-numeric:tabular-nums;letter-spacing:-.5px;}}
.pt-period{{font-size:12px;color:var(--muted);font-weight:600;margin-top:2px;}}
.pt-feats{{margin:16px 0;padding:14px 0 0;border-top:1px solid var(--border);list-style:none;display:flex;flex-direction:column;gap:9px;flex:1;font-size:12.6px;line-height:1.38;color:var(--ink);}}
.pt-feats li{{display:flex;align-items:flex-start;gap:8px;}}
.pt-chk{{color:var(--accent);font-weight:900;flex-shrink:0;}}
.pt-ideal{{background:var(--surface-alt);border-radius:7px;padding:8px 10px;font-size:11px;font-weight:700;color:var(--muted);text-align:center;}}
.pt-hl .pt-ideal{{background:var(--accent-soft);color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};}}

.cs-layout{{display:flex;flex-direction:column;gap:14px;flex:1;min-height:0;}}
.cs-top{{display:flex;justify-content:space-between;align-items:center;border-left:5px solid var(--accent);padding:12px 18px;}}
.cs-top small{{display:block;font-size:9.5px;font-weight:800;letter-spacing:1px;color:var(--accent);}}
.cs-top strong{{font-size:18px;font-weight:800;color:var(--ink);}}
.cs-ind{{background:var(--accent-soft);border:1px solid var(--accent);color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};font-size:11px;font-weight:800;padding:5px 13px;border-radius:999px;text-transform:uppercase;letter-spacing:.6px;}}
.cs-split{{display:grid;grid-template-columns:1fr 1fr;gap:16px;flex:1;min-height:0;}}
.cs-box{{display:flex;flex-direction:column;overflow:auto;}}
.cs-chal{{border-top:4px solid #D97706;}}
.cs-sol{{border-top:4px solid var(--accent);}}
.cs-box h4{{margin:0 0 8px;font-size:11px;font-weight:800;letter-spacing:1px;text-transform:uppercase;color:var(--muted);}}
.cs-sol h4{{color:var(--accent);}}
.cs-box p{{margin:0;font-size:13.5px;line-height:1.5;color:var(--ink);}}
.cs-metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px;}}
.cs-m-card{{background:linear-gradient(150deg, var(--cover-bg), var(--cover-bg2));color:#fff;border-radius:10px;border-top:4px solid var(--accent);padding:14px 18px;}}
.cs-m-card small{{display:block;font-size:10px;font-weight:800;letter-spacing:.8px;color:#CBD5E1;text-transform:uppercase;}}
.cs-m-card strong{{display:block;font-size:28px;font-weight:900;margin-top:4px;font-variant-numeric:tabular-nums;color:#fff;}}
.cs-m-hl strong{{color:var(--accent-light);}}
.cs-m-card span{{font-size:11.5px;color:#94A3B8;}}
.cs-quote{{margin:0;background:var(--accent-soft);border:1px solid var(--border);border-left:5px solid var(--accent);border-radius:9px;padding:12px 18px;display:flex;justify-content:space-between;align-items:center;gap:18px;font-style:italic;font-size:13px;color:var(--ink);}}
.cs-quote cite{{font-style:normal;font-weight:800;font-size:11.5px;color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};white-space:nowrap;}}

.ag-grid{{display:grid;gap:18px;flex:1;min-height:0;align-items:stretch;}}
.ag-grid-2{{grid-template-columns:repeat(2,1fr);}}
.ag-grid-3{{grid-template-columns:repeat(3,1fr);}}
.ag-card{{display:flex;flex-direction:column;border-top:4px solid var(--border);padding:20px 22px;}}
.ag-first{{border-top-color:var(--accent);}}
.ag-top{{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;}}
.ag-num{{font-size:32px;font-weight:900;color:var(--accent);line-height:1;font-variant-numeric:tabular-nums;}}
.ag-dur{{background:var(--accent-soft);color:{"var(--accent-light)" if pal["dark_mode"] else "var(--accent-dark)"};padding:4px 11px;border-radius:999px;font-size:11px;font-weight:800;}}
.ag-card h4{{margin:0 0 8px;font-size:17px;font-weight:800;color:var(--ink);line-height:1.25;}}
.ag-card p{{margin:0;font-size:13px;line-height:1.45;color:var(--muted);}}

/* Presenter HUD */
.hud{{position:fixed;left:0;right:0;bottom:0;height:50px;background:rgba(9,14,26,.92);backdrop-filter:blur(8px);border-top:1px solid rgba(255,255,255,.10);display:flex;align-items:center;justify-content:space-between;padding:0 22px;z-index:40;color:#E2E8F0;}}
.progress-bar{{position:fixed;left:0;bottom:50px;height:3px;background:var(--accent);transition:width .24s ease;z-index:41;}}
.hud-group{{display:flex;align-items:center;gap:8px;}}
.hud-btn{{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);color:#F1F5F9;border-radius:7px;padding:6px 12px;font-size:12px;font-weight:600;cursor:pointer;transition:background .15s;}}
.hud-btn:hover{{background:rgba(255,255,255,.18);}}
.hud-btn:disabled{{opacity:.38;cursor:default;}}
.hud-counter{{font-size:13px;font-weight:800;letter-spacing:.8px;min-width:66px;text-align:center;color:#fff;}}

/* Overview Modal */
.ov-modal{{position:fixed;inset:0;background:rgba(5,10,20,.92);z-index:55;display:none;flex-direction:column;padding:28px 36px;overflow:auto;}}
.ov-modal.open{{display:flex;}}
.ov-hdr{{display:flex;justify-content:space-between;align-items:center;margin-bottom:20px;color:#fff;}}
.ov-hdr h3{{margin:0;font-size:18px;}}
.ov-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px;}}
.ov-card{{text-align:left;background:#131D31;border:1px solid #24324D;border-top:3px solid var(--accent);border-radius:9px;padding:14px 16px;color:#F1F5F9;cursor:pointer;display:flex;flex-direction:column;gap:6px;transition:transform .14s,border-color .14s;}}
.ov-card:hover{{transform:translateY(-2px);border-color:var(--accent);}}
.ov-card.active{{background:#1B2B46;border-color:var(--accent);box-shadow:0 0 0 2px var(--accent);}}
.ov-num{{font-size:18px;font-weight:900;color:var(--accent-light);}}
.ov-lay{{font-size:10px;text-transform:uppercase;letter-spacing:.8px;color:#94A3B8;}}
.ov-title{{font-size:13px;line-height:1.35;color:#F8FAFC;}}
{internal_css}

/* Exact 16:9 Print Stylesheet */
@media print {{
  @page {{ size: 13.333in 7.5in; margin: 0; }}
  html, body {{ width: 13.333in; height: auto; overflow: visible !important; background: var(--bg) !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .hud, .progress-bar, {internal_print_hide}.ov-modal {{ display: none !important; }}
  .stage {{ position: static; display: block; padding: 0; }}
  .deck-frame {{ transform: none !important; width: 13.333in !important; height: auto !important; box-shadow: none; border-radius: 0; overflow: visible; }}
  .slide {{ display: flex !important; position: relative !important; width: 13.333in; height: 7.5in; page-break-after: always; break-after: page; }}
  .slide:last-child {{ page-break-after: auto; break-after: auto; }}
}}
"""

    js = f"""
(function(){{
  const slides = Array.from(document.querySelectorAll('.slide'));
  const total = slides.length;
  let current = 1;
  const frame = document.getElementById('deckFrame');
  const counter = document.getElementById('hudCounter');
  const progress = document.getElementById('progressBar');
  const ovModal = document.getElementById('ovModal');
  const btnPrev = document.getElementById('btnPrev');
  const btnNext = document.getElementById('btnNext');

  function fitFrame(){{
    const vw = window.innerWidth - 36;
    const vh = window.innerHeight - 82;
    const scale = Math.min(vw / 1280, vh / 720, 1.35);
    frame.style.transform = `scale(${{Math.max(0.32, scale)}})`;
  }}
  window.addEventListener('resize', fitFrame);
  fitFrame();

  function showSlide(n){{
    current = Math.max(1, Math.min(total, n));
    slides.forEach((el, i) => el.classList.toggle('active', i + 1 === current));
    document.querySelectorAll('.ov-card').forEach((el, i) => el.classList.toggle('active', i + 1 === current));
    counter.textContent = `${{String(current).padStart(2,'0')}} / ${{String(total).padStart(2,'0')}}`;
    progress.style.width = `${{(current / Math.max(1,total)) * 100}}%`;
    btnPrev.disabled = current <= 1;
    btnNext.disabled = current >= total;
    if(typeof renderNotes === 'function') renderNotes(current);
  }}

  function toggleOverview(force){{
    const open = typeof force === 'boolean' ? force : !ovModal.classList.contains('open');
    ovModal.classList.toggle('open', open);
  }}

  function toggleFullscreen(){{
    if(!document.fullscreenElement) document.documentElement.requestFullscreen?.();
    else document.exitFullscreen?.();
  }}

  btnPrev.addEventListener('click', () => showSlide(current - 1));
  btnNext.addEventListener('click', () => showSlide(current + 1));
  document.getElementById('btnGrid').addEventListener('click', () => toggleOverview());
  document.getElementById('btnCloseOv').addEventListener('click', () => toggleOverview(false));
  document.getElementById('btnFull').addEventListener('click', toggleFullscreen);
  document.querySelectorAll('.ov-card').forEach(btn => {{
    btn.addEventListener('click', () => {{
      showSlide(parseInt(btn.getAttribute('data-goto'), 10));
      toggleOverview(false);
    }});
  }});

  document.addEventListener('keydown', e => {{
    if(e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown'){{ e.preventDefault(); showSlide(current + 1); }}
    else if(e.key === 'ArrowLeft' || e.key === 'PageUp'){{ e.preventDefault(); showSlide(current - 1); }}
    else if(e.key === 'Home'){{ e.preventDefault(); showSlide(1); }}
    else if(e.key === 'End'){{ e.preventDefault(); showSlide(total); }}
    else if(e.key.toLowerCase() === 'g'){{ toggleOverview(); }}
    else if(e.key.toLowerCase() === 'f'){{ toggleFullscreen(); }}
    else if(e.key.toLowerCase() === 'n' && typeof toggleNotes === 'function'){{ toggleNotes(); }}
    else if(e.key === 'Escape'){{
      toggleOverview(false);
      if(typeof closeNotes === 'function') closeNotes();
    }}
  }});

  {internal_js}
  showSlide(1);
}})();
"""

    return (
        "<!DOCTYPE html>"
        f'<html lang="{html.escape(deck.brief.output_language or "en")}">'
        "<head>"
        '<meta charset="utf-8" />'
        '<meta name="viewport" content="width=device-width,initial-scale=1" />'
        f"<title>{doc_title}</title>"
        f"<style>{css}</style>"
        "</head>"
        "<body>"
        f'<div class="stage"><div class="deck-frame" id="deckFrame">{"".join(slides_html)}</div></div>'
        '<div class="progress-bar" id="progressBar"></div>'
        '<nav class="hud" aria-label="Slide Navigation">'
        '<div class="hud-group">'
        '<button class="hud-btn" id="btnPrev" title="Previous (←)">← Prev</button>'
        f'<span class="hud-counter" id="hudCounter">01 / {total:02d}</span>'
        '<button class="hud-btn" id="btnNext" title="Next (→)">Next →</button>'
        "</div>"
        '<div class="hud-group">'
        '<button class="hud-btn" id="btnGrid" title="Overview Grid (G)">Grid (G)</button>'
        f"{internal_hud_btn}"
        '<button class="hud-btn" id="btnFull" title="Fullscreen (F)">Fullscreen (F)</button>'
        "</div>"
        "</nav>"
        '<div class="ov-modal" id="ovModal">'
        '<div class="ov-hdr"><h3>Slide Overview</h3><button class="hud-btn" id="btnCloseOv">Close (Esc)</button></div>'
        f'<div class="ov-grid">{"".join(overview_html)}</div>'
        "</div>"
        f"{internal_drawer}"
        f"<script>{js}</script>"
        "</body></html>"
    )
