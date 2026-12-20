"""Native 16:9 Consulting PowerPoint (.pptx) Exporter for DeckArchitect.

Key enterprise capabilities:
- 100% Native Editable PowerPoint Objects: text frames, tables, KPI cards, AND real native
  PowerPoint Charts (`CategoryChartData`: Column, Bar, Line, Area, Doughnut — editable in Excel inside PPT!).
- 4 Built-in Consulting Themes (`navy-emerald`, `clean-slate`, `editorial-ivory`, `corporate-dark`)
  plus custom Brand Hex Color and Base64 PNG/JPEG Brand Logo embedding.
- Optional Custom Corporate `.pptx` Master Template upload (reuses the company's slide master/layouts).
"""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from app.core.config import get_settings
from app.schemas.deck import DeckProjectRecord, DeckSlide


def _hex_to_rgb(hex_color: str, fallback: tuple[int, int, int] = (16, 185, 129)) -> RGBColor:
    cleaned = (hex_color or "").strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return RGBColor(int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
        except ValueError:
            pass
    return RGBColor(*fallback)


def _theme_palette(theme_id: str, custom_accent: str) -> dict[str, RGBColor]:
    accent = _hex_to_rgb(custom_accent, (16, 185, 129))
    if theme_id == "clean-slate":
        return {
            "cover_bg": RGBColor(15, 23, 42),
            "cover_fg": RGBColor(255, 255, 255),
            "bg": RGBColor(255, 255, 255),
            "card_bg": RGBColor(248, 250, 252),
            "border": RGBColor(226, 232, 240),
            "ink": RGBColor(15, 23, 42),
            "muted": RGBColor(100, 116, 139),
            "accent": RGBColor(37, 99, 235),
            "secondary": RGBColor(16, 185, 129),
        }
    if theme_id == "editorial-ivory":
        return {
            "cover_bg": RGBColor(28, 25, 23),
            "cover_fg": RGBColor(250, 248, 245),
            "bg": RGBColor(250, 248, 245),
            "card_bg": RGBColor(255, 255, 255),
            "border": RGBColor(231, 229, 228),
            "ink": RGBColor(28, 25, 23),
            "muted": RGBColor(120, 113, 108),
            "accent": RGBColor(180, 83, 9),
            "secondary": RGBColor(15, 118, 110),
        }
    if theme_id == "corporate-dark":
        return {
            "cover_bg": RGBColor(9, 13, 22),
            "cover_fg": RGBColor(248, 250, 252),
            "bg": RGBColor(15, 23, 42),
            "card_bg": RGBColor(30, 41, 59),
            "border": RGBColor(51, 65, 85),
            "ink": RGBColor(248, 250, 252),
            "muted": RGBColor(148, 163, 184),
            "accent": accent,
            "secondary": RGBColor(56, 189, 248),
        }
    # Default: navy-emerald or custom
    return {
        "cover_bg": RGBColor(11, 25, 44),
        "cover_fg": RGBColor(255, 255, 255),
        "bg": RGBColor(255, 255, 255),
        "card_bg": RGBColor(248, 250, 252),
        "border": RGBColor(226, 232, 240),
        "ink": RGBColor(15, 23, 42),
        "muted": RGBColor(100, 116, 139),
        "accent": accent,
        "secondary": RGBColor(37, 99, 235),
    }


def _decode_logo_bytes(data_url: str) -> io.BytesIO | None:
    if not data_url or "base64," not in data_url:
        return None
    try:
        raw = base64.b64decode(data_url.split("base64,", 1)[1])
        if len(raw) > 32:
            return io.BytesIO(raw)
    except Exception:
        return None
    return None


def _set_bg(slide: Any, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    border_color: RGBColor | None = None,
    rounded: bool = False,
) -> Any:
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shp.line.color.rgb = border_color
        shp.line.width = Pt(0.75)
    else:
        shp.line.fill.background()
    return shp


def _add_textbox(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    *,
    font_size: int = 12,
    bold: bool = False,
    color: RGBColor = RGBColor(15, 23, 42),
    align: PP_ALIGN = PP_ALIGN.LEFT,
    font_name: str = "Segoe UI",
) -> Any:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text or ""
    run.font.name = font_name
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color
    return tb


def _add_bullets(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    bullets: list[str],
    *,
    font_size: int = 12,
    color: RGBColor = RGBColor(15, 23, 42),
    accent: RGBColor = RGBColor(16, 185, 129),
) -> None:
    if not bullets:
        return
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, bullet in enumerate(bullets[:5]):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(10)
        p.line_spacing = 1.25
        r_mark = p.add_run()
        r_mark.text = "▪  "
        r_mark.font.name = "Segoe UI"
        r_mark.font.size = Pt(font_size)
        r_mark.font.bold = True
        r_mark.font.color.rgb = accent

        r_txt = p.add_run()
        r_txt.text = str(bullet)[:200]
        r_txt.font.name = "Segoe UI"
        r_txt.font.size = Pt(font_size)
        r_txt.font.color.rgb = color


def _add_header_and_footer(
    slide: Any,
    s: DeckSlide,
    deck: DeckProjectRecord,
    pal: dict[str, RGBColor],
    total_slides: int,
    logo_data_url: str,
) -> None:
    # Subtle top accent rule
    _add_rect(slide, 0.0, 0.0, 13.333, 0.07, pal["accent"])

    # Kicker
    _add_textbox(
        slide,
        0.6,
        0.24,
        10.5,
        0.28,
        (s.kicker or f"SLIDE {s.slide_number:02d}").upper(),
        font_size=9,
        bold=True,
        color=pal["accent"],
    )

    # Action Title
    _add_textbox(
        slide,
        0.6,
        0.52,
        11.2,
        0.82,
        s.action_title,
        font_size=21,
        bold=True,
        color=pal["ink"],
    )

    # Optional Brand Logo top-right
    logo_stream = _decode_logo_bytes(logo_data_url)
    if logo_stream:
        try:
            slide.shapes.add_picture(logo_stream, Inches(11.95), Inches(0.28), height=Inches(0.45))
        except Exception:
            pass

    # Divider line under header
    _add_rect(slide, 0.6, 1.38, 12.13, 0.015, pal["border"])

    # Clean footer
    brand_label = deck.brief.brand_name or "DeckArchitect Studio"
    footer_left = f"{brand_label}  ·  {s.source_note or 'Verified Data Synthesis'}"
    _add_textbox(slide, 0.6, 7.06, 9.8, 0.28, footer_left, font_size=8.5, color=pal["muted"])
    _add_textbox(
        slide,
        11.5,
        7.06,
        1.23,
        0.28,
        f"{s.slide_number} / {total_slides}",
        font_size=8.5,
        bold=True,
        color=pal["muted"],
        align=PP_ALIGN.RIGHT,
    )


def _add_native_chart(
    slide: Any,
    s: DeckSlide,
    left: float,
    top: float,
    width: float,
    height: float,
    pal: dict[str, RGBColor],
) -> None:
    if not s.chart_series:
        return

    chart_data = CategoryChartData()
    categories = [str(pt.get("label", ""))[:26] for pt in s.chart_series[:10]]
    values_primary = [float(pt.get("value", 0) or 0) for pt in s.chart_series[:10]]
    has_secondary = any(pt.get("secondary_value") is not None for pt in s.chart_series[:10])

    chart_data.categories = categories
    chart_data.add_series(s.chart_unit or "Actual", values_primary)
    if has_secondary and s.chart_type != "donut":
        values_sec = [float(pt.get("secondary_value", 0) or 0) for pt in s.chart_series[:10]]
        chart_data.add_series("Benchmark / Target", values_sec)

    xl_type_map = {
        "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "horizontal_bar": XL_CHART_TYPE.BAR_CLUSTERED,
        "line": XL_CHART_TYPE.LINE_MARKERS,
        "area": XL_CHART_TYPE.AREA,
        "donut": XL_CHART_TYPE.DOUGHNUT,
    }
    xl_type = xl_type_map.get(s.chart_type, XL_CHART_TYPE.COLUMN_CLUSTERED)

    graphic_frame = slide.shapes.add_chart(xl_type, Inches(left), Inches(top), Inches(width), Inches(height), chart_data)
    chart = graphic_frame.chart
    chart.has_legend = has_secondary or s.chart_type == "donut"
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(9)

    try:
        plot = chart.plots[0]
        plot.has_data_labels = True
        plot.data_labels.font.size = Pt(8.5)
        plot.data_labels.font.color.rgb = pal["ink"]
    except Exception:
        pass

    try:
        s0 = chart.series[0]
        if s.chart_type == "line":
            s0.format.line.color.rgb = pal["accent"]
            s0.format.line.width = Pt(2.5)
        elif s.chart_type != "donut":
            s0.format.fill.solid()
            s0.format.fill.fore_color.rgb = pal["accent"]
        if len(chart.series) > 1:
            s1 = chart.series[1]
            if s.chart_type == "line":
                s1.format.line.color.rgb = pal["secondary"]
                s1.format.line.width = Pt(2.0)
            else:
                s1.format.fill.solid()
                s1.format.fill.fore_color.rgb = pal["secondary"]
    except Exception:
        pass


def export_deck_to_pptx_bytes(deck: DeckProjectRecord) -> bytes:
    """Render all slides into a 100% native editable 16:9 PowerPoint (.pptx) file."""
    settings = get_settings()
    custom_tpl_path: Path | None = None
    if deck.custom_template_filename:
        candidate = settings.template_dir / deck.custom_template_filename
        if candidate.exists():
            custom_tpl_path = candidate

    if custom_tpl_path:
        try:
            prs = Presentation(str(custom_tpl_path))
            # Clear existing template sample slides while keeping master layouts
            while len(prs.slides) > 0:
                r_id = prs.slides._sldIdLst[0].rId
                prs.part.drop_rel(r_id)
                del prs.slides._sldIdLst[0]
        except Exception:
            prs = Presentation()
    else:
        prs = Presentation()

    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    # Pick cleanest blank layout
    blank_layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[-1]

    pal = _theme_palette(deck.brief.theme_id, deck.brief.brand_color)
    total_slides = max(1, len(deck.slides))
    logo_data = deck.brief.brand_logo_data_url or ""

    for s in deck.slides:
        slide = prs.slides.add_slide(blank_layout)

        if s.layout == "cover":
            _set_bg(slide, pal["cover_bg"])
            _add_rect(slide, 0.0, 0.0, 0.24, 7.5, pal["accent"])
            logo_stream = _decode_logo_bytes(logo_data)
            if logo_stream:
                try:
                    slide.shapes.add_picture(logo_stream, Inches(0.85), Inches(0.65), height=Inches(0.55))
                except Exception:
                    pass
            _add_textbox(
                slide,
                0.85,
                1.55,
                10.8,
                0.4,
                (s.kicker or "EXECUTIVE PRESENTATION").upper(),
                font_size=11,
                bold=True,
                color=pal["accent"],
            )
            _add_textbox(
                slide,
                0.85,
                2.05,
                11.4,
                1.8,
                s.action_title,
                font_size=34,
                bold=True,
                color=pal["cover_fg"],
            )
            if s.subtitle:
                _add_textbox(
                    slide,
                    0.85,
                    4.0,
                    10.6,
                    0.9,
                    s.subtitle,
                    font_size=15,
                    color=RGBColor(203, 213, 225),
                )
            _add_rect(slide, 0.85, 5.25, 2.2, 0.06, pal["accent"])
            meta_line = "   ·   ".join(s.bullets[:2]) if s.bullets else (deck.brief.audience or "Executive Committee")
            _add_textbox(slide, 0.85, 5.55, 11.0, 0.6, meta_line, font_size=11, color=RGBColor(148, 163, 184))
            _add_textbox(
                slide,
                0.85,
                6.75,
                11.4,
                0.35,
                f"{deck.brief.brand_name or 'DeckArchitect Studio'}  |  {s.source_note or 'Data-Grounded Deck'}",
                font_size=9.5,
                color=RGBColor(100, 116, 139),
            )
        else:
            _set_bg(slide, pal["bg"])
            _add_header_and_footer(slide, s, deck, pal, total_slides, logo_data)

            if s.layout == "kpi_grid":
                cards = s.kpi_cards[:4] or [{"label": "Insight", "value": "-", "delta": ""}]
                card_w = (12.13 - 0.25 * (len(cards) - 1)) / max(1, len(cards))
                for idx, kc in enumerate(cards):
                    cx = 0.6 + idx * (card_w + 0.25)
                    _add_rect(slide, cx, 1.72, card_w, 2.25, pal["card_bg"], pal["border"], rounded=True)
                    _add_rect(slide, cx, 1.72, card_w, 0.07, pal["accent"])
                    _add_textbox(slide, cx + 0.18, 1.92, card_w - 0.36, 0.4, kc.get("label", "").upper(), font_size=9, bold=True, color=pal["muted"])
                    _add_textbox(slide, cx + 0.18, 2.38, card_w - 0.36, 0.72, kc.get("value", "-"), font_size=26, bold=True, color=pal["ink"])
                    _add_textbox(slide, cx + 0.18, 3.22, card_w - 0.36, 0.55, kc.get("delta", ""), font_size=10, color=pal["accent"])

                if s.subtitle:
                    _add_textbox(slide, 0.6, 4.28, 12.1, 0.45, s.subtitle, font_size=12, bold=True, color=pal["ink"])
                _add_bullets(slide, 0.6, 4.82, 12.1, 2.0, s.bullets, font_size=12.5, color=pal["ink"], accent=pal["accent"])

            elif s.layout == "chart_insight" and s.chart_series and s.chart_type != "none":
                # Left 7.4" native editable chart card
                _add_rect(slide, 0.6, 1.65, 7.45, 5.15, pal["card_bg"], pal["border"], rounded=True)
                if s.chart_title:
                    _add_textbox(slide, 0.8, 1.78, 7.0, 0.35, s.chart_title, font_size=11, bold=True, color=pal["ink"])
                _add_native_chart(slide, s, 0.75, 2.15, 7.15, 4.48, pal)

                # Right 4.45" hero callout + insight bullets
                rx = 8.3
                if s.key_metric_value:
                    _add_rect(slide, rx, 1.65, 4.43, 1.35, pal["card_bg"], pal["accent"], rounded=True)
                    _add_textbox(slide, rx + 0.2, 1.78, 4.0, 0.32, (s.key_metric_label or "KEY METRIC").upper(), font_size=9, bold=True, color=pal["muted"])
                    _add_textbox(slide, rx + 0.2, 2.12, 4.0, 0.72, s.key_metric_value, font_size=28, bold=True, color=pal["accent"])
                    _add_bullets(slide, rx, 3.25, 4.43, 3.55, s.bullets, font_size=11.5, color=pal["ink"], accent=pal["accent"])
                else:
                    _add_bullets(slide, rx, 1.75, 4.43, 5.0, s.bullets, font_size=12, color=pal["ink"], accent=pal["accent"])

            elif s.layout == "comparison_split":
                left_c = s.left_column or {"title": "Current State", "items": s.bullets[:2]}
                right_c = s.right_column or {"title": "Target State", "items": s.bullets[2:]}
                # Left Panel
                _add_rect(slide, 0.6, 1.7, 5.9, 5.0, pal["card_bg"], pal["border"], rounded=True)
                _add_rect(slide, 0.6, 1.7, 5.9, 0.08, pal["muted"])
                _add_textbox(slide, 0.85, 1.95, 5.4, 0.45, str(left_c.get("title", "Option A")), font_size=14, bold=True, color=pal["ink"])
                _add_bullets(slide, 0.85, 2.55, 5.4, 3.9, list(left_c.get("items") or []), font_size=12, color=pal["ink"], accent=pal["muted"])

                # Right Panel (accented)
                _add_rect(slide, 6.83, 1.7, 5.9, 5.0, pal["card_bg"], pal["accent"], rounded=True)
                _add_rect(slide, 6.83, 1.7, 5.9, 0.08, pal["accent"])
                _add_textbox(slide, 7.08, 1.95, 5.4, 0.45, str(right_c.get("title", "Option B")), font_size=14, bold=True, color=pal["accent"])
                _add_bullets(slide, 7.08, 2.55, 5.4, 3.9, list(right_c.get("items") or []), font_size=12, color=pal["ink"], accent=pal["accent"])

            elif s.layout == "data_table" and s.table_headers:
                cols = len(s.table_headers[:6])
                rows_data = s.table_rows[:7]
                tbl_shape = slide.shapes.add_table(len(rows_data) + 1, cols, Inches(0.6), Inches(1.7), Inches(12.13), Inches(3.85))
                table = tbl_shape.table
                for ci, h in enumerate(s.table_headers[:6]):
                    cell = table.cell(0, ci)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = pal["cover_bg"]
                    p = cell.text_frame.paragraphs[0]
                    r = p.add_run()
                    r.text = str(h)
                    r.font.name = "Segoe UI"
                    r.font.size = Pt(10.5)
                    r.font.bold = True
                    r.font.color.rgb = pal["cover_fg"]
                for ri, row_vals in enumerate(rows_data, start=1):
                    for ci in range(cols):
                        cell = table.cell(ri, ci)
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = pal["card_bg"] if ri % 2 == 1 else pal["bg"]
                        p = cell.text_frame.paragraphs[0]
                        r = p.add_run()
                        r.text = str(row_vals[ci]) if ci < len(row_vals) else ""
                        r.font.name = "Segoe UI"
                        r.font.size = Pt(10)
                        r.font.color.rgb = pal["ink"]
                _add_bullets(slide, 0.6, 5.75, 12.13, 1.15, s.bullets[:2], font_size=11.5, color=pal["ink"], accent=pal["accent"])

            elif s.layout in {"timeline_roadmap", "process_architecture"} and s.timeline_items:
                steps = s.timeline_items[:4]
                col_w = (12.13 - 0.28 * (len(steps) - 1)) / max(1, len(steps))
                for idx, st in enumerate(steps):
                    cx = 0.6 + idx * (col_w + 0.28)
                    _add_rect(slide, cx, 1.85, col_w, 4.75, pal["card_bg"], pal["border"], rounded=True)
                    _add_rect(slide, cx, 1.85, col_w, 0.56, pal["accent"])
                    _add_textbox(slide, cx + 0.16, 1.96, col_w - 0.32, 0.35, st.get("phase", f"Phase {idx + 1}"), font_size=11, bold=True, color=RGBColor(255, 255, 255))
                    _add_textbox(slide, cx + 0.16, 2.6, col_w - 0.32, 0.35, f"PIC: {st.get('owner', 'Team')}", font_size=9.5, bold=True, color=pal["muted"])
                    _add_textbox(slide, cx + 0.16, 3.05, col_w - 0.32, 3.3, st.get("milestone", ""), font_size=11.5, color=pal["ink"])

            else:
                # executive_takeaways or clean structured insight slide
                if s.key_metric_value:
                    _add_rect(slide, 0.6, 1.75, 3.55, 4.85, pal["cover_bg"], rounded=True)
                    _add_textbox(slide, 0.85, 2.15, 3.05, 0.4, (s.key_metric_label or "TARGET OUTCOME").upper(), font_size=10, bold=True, color=pal["accent"])
                    _add_textbox(slide, 0.85, 2.68, 3.05, 1.1, s.key_metric_value, font_size=34, bold=True, color=pal["cover_fg"])
                    _add_textbox(slide, 0.85, 4.1, 3.05, 2.1, s.subtitle or deck.brief.goal, font_size=11.5, color=RGBColor(203, 213, 225))
                    _add_bullets(slide, 4.5, 1.85, 8.2, 4.8, s.bullets, font_size=13.5, color=pal["ink"], accent=pal["accent"])
                else:
                    _add_bullets(slide, 0.6, 1.85, 12.1, 4.9, s.bullets, font_size=13.5, color=pal["ink"], accent=pal["accent"])

        # Add Speaker Notes
        if s.speaker_notes:
            try:
                notes_slide = slide.notes_slide
                notes_slide.notes_text_frame.text = s.speaker_notes
            except Exception:
                pass

    buf = io.BytesIO()
    prs.save(buf)
    buf.seek(0)
    return buf.read()
