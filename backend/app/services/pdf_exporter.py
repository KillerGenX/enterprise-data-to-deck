"""Executive Handout PDF Exporter for DeckArchitect (ReportLab Landscape 16:9 / A4)."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.deck import DeckProjectRecord


def _safe(val: object) -> str:
    return escape(str(val or ""))


def export_deck_to_pdf_bytes(deck: DeckProjectRecord) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=deck.title,
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0B192C")
    emerald = colors.HexColor(deck.brief.brand_color if len(deck.brief.brand_color or "") == 7 else "#10B981")
    slate = colors.HexColor("#475569")
    light_bg = colors.HexColor("#F8FAFC")
    border_c = colors.HexColor("#CBD5E1")

    kicker_style = ParagraphStyle("Kicker", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8.5, textColor=emerald, spaceAfter=4)
    title_style = ParagraphStyle("SlideTitle", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=18, leading=23, textColor=navy, spaceAfter=10)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontName="Helvetica", fontSize=10.5, leading=15, textColor=slate, spaceAfter=10)
    bullet_style = ParagraphStyle("Bullet", parent=styles["Normal"], fontName="Helvetica", fontSize=10.5, leading=15, leftIndent=12, spaceAfter=6, textColor=colors.HexColor("#0F172A"))
    note_style = ParagraphStyle("Note", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=8.5, leading=12, textColor=slate, spaceBefore=10)

    story = []
    total = max(1, len(deck.slides))

    for idx, s in enumerate(deck.slides):
        if idx > 0:
            story.append(PageBreak())

        story.append(Paragraph(_safe(f"{s.kicker or f'SLIDE {s.slide_number}'}  ·  ({s.slide_number}/{total})"), kicker_style))
        story.append(Paragraph(_safe(s.action_title), title_style))
        if s.subtitle:
            story.append(Paragraph(_safe(s.subtitle), sub_style))

        # KPI Cards row
        if s.kpi_cards:
            kpi_data = [
                [Paragraph(f"<b>{_safe(k.get('label'))}</b><br/><font size='14'>{_safe(k.get('value'))}</font><br/><font size='8' color='#059669'>{_safe(k.get('delta'))}</font>", styles["Normal"]) for k in s.kpi_cards[:4]]
            ]
            t = Table(kpi_data, colWidths=[64 * mm] * len(s.kpi_cards[:4]))
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), light_bg),
                        ("BOX", (0, 0), (-1, -1), 0.7, border_c),
                        ("INNERGRID", (0, 0), (-1, -1), 0.7, border_c),
                        ("TOPPADDING", (0, 0), (-1, -1), 8),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            story.append(t)
            story.append(Spacer(1, 6 * mm))

        # Chart data table summary
        if s.chart_series:
            headers = ["Category", s.chart_unit or "Value"]
            has_sec = any(p.get("secondary_value") is not None for p in s.chart_series)
            if has_sec:
                headers.append("Benchmark / Target")
            rows = [headers]
            for p in s.chart_series[:10]:
                r = [str(p.get("label", "")), f"{float(p.get('value', 0) or 0):,.2f}"]
                if has_sec:
                    r.append(f"{float(p.get('secondary_value', 0) or 0):,.2f}")
                rows.append(r)
            ct = Table(rows, repeatRows=1)
            ct.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), navy),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light_bg]),
                        ("GRID", (0, 0), (-1, -1), 0.5, border_c),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(ct)
            story.append(Spacer(1, 5 * mm))

        # Comparison split
        if s.layout == "comparison_split" and (s.left_column or s.right_column):
            lc = s.left_column or {}
            rc = s.right_column or {}
            left_html = f"<b>{_safe(lc.get('title', 'Current State'))}</b><br/>" + "<br/>".join(f"• {_safe(x)}" for x in (lc.get("items") or []))
            right_html = f"<b>{_safe(rc.get('title', 'Target State'))}</b><br/>" + "<br/>".join(f"• {_safe(x)}" for x in (rc.get("items") or []))
            comp_tbl = Table([[Paragraph(left_html, styles["Normal"]), Paragraph(right_html, styles["Normal"])]], colWidths=[126 * mm, 126 * mm])
            comp_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), light_bg),
                        ("BOX", (0, 0), (-1, -1), 0.7, border_c),
                        ("INNERGRID", (0, 0), (-1, -1), 0.7, border_c),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 9),
                    ]
                )
            )
            story.append(comp_tbl)
            story.append(Spacer(1, 5 * mm))

        # Data Table
        if s.table_headers and s.table_rows:
            tdata = [s.table_headers[:6]] + [r[:6] for r in s.table_rows[:8]]
            dt = Table(tdata, repeatRows=1)
            dt.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), navy),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light_bg]),
                        ("GRID", (0, 0), (-1, -1), 0.5, border_c),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(dt)
            story.append(Spacer(1, 5 * mm))

        # Timeline items
        if s.timeline_items:
            t_row = [
                Paragraph(f"<b>{_safe(it.get('phase'))}</b><br/><font size='8' color='#475569'>PIC: {_safe(it.get('owner'))}</font><br/><br/>{_safe(it.get('milestone'))}", styles["Normal"])
                for it in s.timeline_items[:4]
            ]
            tl = Table([t_row])
            tl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), light_bg),
                        ("BOX", (0, 0), (-1, -1), 0.7, border_c),
                        ("INNERGRID", (0, 0), (-1, -1), 0.7, border_c),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            story.append(tl)
            story.append(Spacer(1, 5 * mm))

        # Bullets
        for b in s.bullets[:5]:
            story.append(Paragraph(f"▪  {_safe(b)}", bullet_style))

        # Speaker notes
        if s.speaker_notes:
            story.append(Paragraph(f"Speaker Notes: {_safe(s.speaker_notes)}", note_style))

    doc.build(story)
    buf.seek(0)
    return buf.read()
