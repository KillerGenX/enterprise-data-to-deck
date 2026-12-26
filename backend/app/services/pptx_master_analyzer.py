"""PPTX Slide Master & Theme XML Analyzer for DeckArchitect v3.0.

Inspects uploaded corporate `.pptx` templates safely via `zipfile` + `xml.etree.ElementTree`
and `python-pptx` to extract theme colors (`dk1`, `lt1`, `dk2`, `lt2`, `accent1`, `accent2`,
`accent3`), major/minor latin typefaces, aspect ratio, layout inventory, and safe header/footer
vertical bounds (`safe_top_in`, `safe_bottom_in`).
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

from pptx import Presentation

from app.schemas.deck import MasterTemplateProfile

_DRAWINGML_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS = {"a": _DRAWINGML_NS}
_THEME_COLOR_KEYS = ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3")
_EMU_PER_INCH = 914400.0
_MAX_THEME_XML_BYTES = 2 * 1024 * 1024  # 2 MB cap against malformed/bomb theme XML

# Fallback hex mapping for standard Office sysClr names if lastClr is absent
_SYS_CLR_FALLBACK: dict[str, str] = {
    "windowText": "#000000",
    "window": "#FFFFFF",
    "highlight": "#2563EB",
    "highlightText": "#FFFFFF",
    "btnFace": "#F1F5F9",
    "btnText": "#0F172A",
    "grayText": "#64748B",
}


def _normalize_hex_val(val: str) -> str:
    cleaned = (val or "").strip().lstrip("#").upper()
    if re.fullmatch(r"[0-9A-F]{6}", cleaned):
        return f"#{cleaned}"
    return ""


def _extract_color_hex(color_elem: ET.Element | None) -> str:
    """Extract #RRGGBB from DrawingML color element handling srgbClr and sysClr."""
    if color_elem is None:
        return ""
    srgb = color_elem.find("a:srgbClr", _NS)
    if srgb is not None:
        hex_val = _normalize_hex_val(srgb.attrib.get("val", ""))
        if hex_val:
            return hex_val
    sys_clr = color_elem.find("a:sysClr", _NS)
    if sys_clr is not None:
        last_clr = _normalize_hex_val(sys_clr.attrib.get("lastClr", ""))
        if last_clr:
            return last_clr
        sys_name = sys_clr.attrib.get("val", "")
        if sys_name in _SYS_CLR_FALLBACK:
            return _SYS_CLR_FALLBACK[sys_name]
    # Fallback: search child tags regardless of namespace prefix
    for child in color_elem:
        tag = child.tag.split("}")[-1]
        if tag == "srgbClr":
            h = _normalize_hex_val(child.attrib.get("val", ""))
            if h:
                return h
        elif tag == "sysClr":
            h = _normalize_hex_val(child.attrib.get("lastClr", ""))
            if h:
                return h
            sys_name = child.attrib.get("val", "")
            if sys_name in _SYS_CLR_FALLBACK:
                return _SYS_CLR_FALLBACK[sys_name]
    return ""


def _parse_theme_xml(xml_bytes: bytes) -> tuple[dict[str, str], str, str]:
    """Parse DrawingML theme1.xml for colors and major/minor Latin fonts."""
    colors: dict[str, str] = {}
    font_major = ""
    font_minor = ""
    if not xml_bytes or len(xml_bytes) > _MAX_THEME_XML_BYTES:
        return colors, font_major, font_minor

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return colors, font_major, font_minor

    clr_scheme = root.find(".//a:clrScheme", _NS)
    if clr_scheme is not None:
        for key in _THEME_COLOR_KEYS:
            elem = clr_scheme.find(f"a:{key}", _NS)
            hex_val = _extract_color_hex(elem)
            if hex_val:
                colors[key] = hex_val

    font_scheme = root.find(".//a:fontScheme", _NS)
    if font_scheme is not None:
        major_latin = font_scheme.find(".//a:majorFont/a:latin", _NS)
        if major_latin is not None:
            tf = (major_latin.attrib.get("typeface") or "").strip()
            if tf and not tf.startswith("+"):
                font_major = tf
        minor_latin = font_scheme.find(".//a:minorFont/a:latin", _NS)
        if minor_latin is not None:
            tf = (minor_latin.attrib.get("typeface") or "").strip()
            if tf and not tf.startswith("+"):
                font_minor = tf

    return colors, font_major, font_minor


def _detect_aspect_ratio(width_in: float, height_in: float) -> str:
    if height_in <= 0:
        return "16:9"
    ratio = width_in / height_in
    known = (
        ("16:9", 16.0 / 9.0),
        ("16:10", 16.0 / 10.0),
        ("4:3", 4.0 / 3.0),
        ("3:2", 3.0 / 2.0),
        ("21:9", 21.0 / 9.0),
        ("1:1", 1.0),
    )
    closest_label, closest_val = min(known, key=lambda item: abs(ratio - item[1]))
    if abs(ratio - closest_val) < 0.08:
        return closest_label
    return f"{width_in:.1f}:{height_in:.1f}"


def _is_placeholder_shape(shape: Any) -> bool:
    try:
        return bool(getattr(shape, "is_placeholder", False))
    except Exception:
        return False


def _estimate_safe_bounds(prs: Presentation, slide_w_in: float, slide_h_in: float) -> tuple[float, float]:
    """Estimate safe vertical content bounds from recurring non-placeholder header/footer chrome."""
    is_16_9 = abs((slide_w_in / max(0.1, slide_h_in)) - (16.0 / 9.0)) < 0.08
    default_top = 0.85 if is_16_9 else round(slide_h_in * 0.113, 2)
    default_bottom = 6.95 if is_16_9 else round(slide_h_in * 0.927, 2)

    header_bottoms: list[float] = []
    footer_tops: list[float] = []

    top_zone_limit = slide_h_in * 0.22
    bot_zone_limit = slide_h_in * 0.80

    # Inspect Slide Masters + first batch of Slide Layouts for recurring chrome shapes
    containers: list[Any] = []
    for master in prs.slide_masters:
        containers.append(master)
        for layout in master.slide_layouts:
            containers.append(layout)

    for container in containers[:24]:
        for shape in getattr(container, "shapes", ()):
            if _is_placeholder_shape(shape):
                continue
            try:
                top_in = float(shape.top) / _EMU_PER_INCH
                height_in = float(shape.height) / _EMU_PER_INCH
                width_in = float(shape.width) / _EMU_PER_INCH
                bottom_in = top_in + height_in
            except Exception:
                continue

            # Ignore tiny dots or full-bleed background rectangles covering most of the slide
            if height_in <= 0.01 or width_in <= 0.1:
                continue
            if height_in > slide_h_in * 0.40:
                continue

            # Top header bar / logo / accent strip
            if top_in < slide_h_in * 0.14 and bottom_in <= top_zone_limit:
                header_bottoms.append(bottom_in + 0.12)
            # Bottom footer bar / legal line / page-number strip
            elif bottom_in > slide_h_in * 0.88 and top_in >= bot_zone_limit:
                footer_tops.append(top_in - 0.10)

    safe_top = max(header_bottoms) if header_bottoms else default_top
    safe_bottom = min(footer_tops) if footer_tops else default_bottom

    if is_16_9:
        safe_top = max(0.45, min(1.35, safe_top))
        safe_bottom = max(6.40, min(7.25, safe_bottom))
    else:
        safe_top = max(slide_h_in * 0.06, min(slide_h_in * 0.20, safe_top))
        safe_bottom = max(slide_h_in * 0.84, min(slide_h_in * 0.97, safe_bottom))

    return round(safe_top, 2), round(safe_bottom, 2)


def analyze_pptx_master(raw_bytes: bytes, filename: str = "template.pptx") -> MasterTemplateProfile:
    """Analyze a `.pptx` corporate template and return its `MasterTemplateProfile`.

    Gracefully returns clean defaults if the uploaded bytes are empty or malformed.
    """
    safe_name = (filename or "template.pptx").strip()[:160] or "template.pptx"
    defaults = MasterTemplateProfile(
        filename=safe_name,
        font_major="",
        font_minor="",
        theme_colors={},
        layout_count=0,
        layout_names=[],
        safe_top_in=0.85,
        safe_bottom_in=6.95,
        aspect_ratio="16:9",
    )
    if not raw_bytes:
        return defaults

    theme_colors: dict[str, str] = {}
    font_major = ""
    font_minor = ""

    # 1. Inspect zip package directly for DrawingML theme1.xml
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            names = zf.namelist()
            theme_entry = ""
            if "ppt/theme/theme1.xml" in names:
                theme_entry = "ppt/theme/theme1.xml"
            else:
                theme_candidates = sorted(n for n in names if n.startswith("ppt/theme/theme") and n.endswith(".xml"))
                if theme_candidates:
                    theme_entry = theme_candidates[0]
            if theme_entry:
                info = zf.getinfo(theme_entry)
                if info.file_size <= _MAX_THEME_XML_BYTES:
                    xml_bytes = zf.read(theme_entry)
                    theme_colors, font_major, font_minor = _parse_theme_xml(xml_bytes)
    except Exception:
        # Continue with python-pptx inspection even if theme XML is absent/unusual
        pass

    # 2. Inspect Slide Master layouts, slide dimensions, and chrome bounds with python-pptx
    layout_names: list[str] = []
    aspect_ratio = "16:9"
    safe_top_in = 0.85
    safe_bottom_in = 6.95

    try:
        prs = Presentation(io.BytesIO(raw_bytes))
        slide_w_in = float(prs.slide_width) / _EMU_PER_INCH
        slide_h_in = float(prs.slide_height) / _EMU_PER_INCH
        aspect_ratio = _detect_aspect_ratio(slide_w_in, slide_h_in)

        seen_names: set[str] = set()
        for master in prs.slide_masters:
            for layout in master.slide_layouts:
                lname = str(getattr(layout, "name", "") or "").strip()
                if lname and lname not in seen_names:
                    seen_names.add(lname)
                    layout_names.append(lname)

        safe_top_in, safe_bottom_in = _estimate_safe_bounds(prs, slide_w_in, slide_h_in)
    except Exception:
        # Malformed .pptx: keep whatever theme info we parsed or safe defaults
        if not theme_colors and not font_major and not font_minor:
            return defaults

    return MasterTemplateProfile(
        filename=safe_name,
        font_major=font_major,
        font_minor=font_minor,
        theme_colors=theme_colors,
        layout_count=len(layout_names),
        layout_names=layout_names,
        safe_top_in=safe_top_in,
        safe_bottom_in=safe_bottom_in,
        aspect_ratio=aspect_ratio,
    )
