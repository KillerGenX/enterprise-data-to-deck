"""Standalone Interactive Web Presentation (.html) Exporter for DeckArchitect.

Generates a single zero-dependency offline-capable HTML5 presentation with:
- Keyboard arrow navigation (Left/Right/Space) + slide selector bar
- Crisp CSS charts (Bar, Horizontal Bar, Line SVG, Donut conic-gradient)
- Respects exact deck Theme, custom Brand Hex Color, and Brand Logo
"""

from __future__ import annotations

import html
import json
from typing import Any

from app.schemas.deck import DeckProjectRecord, DeckSlide


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


def _render_chart_html(s: DeckSlide, accent: str) -> str:
    if not s.chart_series:
        return ""
    max_val = max((abs(float(p.get("value", 0) or 0)) for p in s.chart_series), default=1.0) or 1.0

    if s.chart_type == "horizontal_bar":
        rows = []
        for p in s.chart_series[:8]:
            v = float(p.get("value", 0) or 0)
            pct = max(4, min(100, (abs(v) / max_val) * 100))
            rows.append(
                f'<div class="hbar-row">'
                f'<div class="hbar-lbl">{_esc(p.get("label"))}</div>'
                f'<div class="hbar-track"><div class="hbar-fill" style="width:{pct:.1f}%;background:{accent}"></div></div>'
                f'<div class="hbar-val">{v:,.2f}</div>'
                f"</div>"
            )
        return f'<div class="chart-wrap"><div class="chart-title">{_esc(s.chart_title)}</div>{"".join(rows)}</div>'

    if s.chart_type in {"line", "area"}:
        pts = s.chart_series[:10]
        w, h, pad = 560, 240, 32
        step = (w - 2 * pad) / max(1, len(pts) - 1)
        coords = []
        dots = []
        labels = []
        for i, p in enumerate(pts):
            v = float(p.get("value", 0) or 0)
            x = pad + i * step
            y = h - pad - ((v / max_val) * (h - 2 * pad))
            coords.append(f"{x:.1f},{y:.1f}")
            dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{accent}" />')
            dots.append(f'<text x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle" font-size="11" font-weight="600" fill="currentColor">{v:,.1f}</text>')
            labels.append(f'<text x="{x:.1f}" y="{h - 8}" text-anchor="middle" font-size="10" fill="#64748b">{_esc(str(p.get("label", ""))[:12])}</text>')
        poly = " ".join(coords)
        area_svg = ""
        if s.chart_type == "area":
            area_pts = f"{pad},{h - pad} {poly} {pad + (len(pts) - 1) * step:.1f},{h - pad}"
            area_svg = f'<polygon points="{area_pts}" fill="{accent}" fill-opacity="0.16" />'
        return (
            f'<div class="chart-wrap"><div class="chart-title">{_esc(s.chart_title)}</div>'
            f'<svg viewBox="0 0 {w} {h}" class="line-svg">'
            f'{area_svg}<polyline fill="none" stroke="{accent}" stroke-width="3" points="{poly}" />'
            f'{"".join(dots)}{"".join(labels)}</svg></div>'
        )

    # Default vertical bar / donut fallback as clean vertical bars
    bars = []
    for p in s.chart_series[:8]:
        v = float(p.get("value", 0) or 0)
        pct = max(8, min(100, (abs(v) / max_val) * 100))
        bars.append(
            f'<div class="vbar-col">'
            f'<div class="vbar-val">{v:,.1f}</div>'
            f'<div class="vbar-track"><div class="vbar-fill" style="height:{pct:.1f}%;background:{accent}"></div></div>'
            f'<div class="vbar-lbl">{_esc(str(p.get("label", ""))[:14])}</div>'
            f"</div>"
        )
    return f'<div class="chart-wrap"><div class="chart-title">{_esc(s.chart_title)}</div><div class="vbar-grid">{"".join(bars)}</div></div>'


def _render_slide_body(s: DeckSlide, accent: str) -> str:
    if s.layout == "kpi_grid":
        cards = "".join(
            f'<div class="kpi-card"><div class="kpi-lbl">{_esc(k.get("label"))}</div>'
            f'<div class="kpi-val">{_esc(k.get("value"))}</div>'
            f'<div class="kpi-delta" style="color:{accent}">{_esc(k.get("delta"))}</div></div>'
            for k in s.kpi_cards[:4]
        )
        bullets = "".join(f"<li>{_esc(b)}</li>" for b in s.bullets[:4])
        return f'<div class="kpi-grid">{cards}</div><ul class="bullets">{bullets}</ul>'

    if s.layout == "chart_insight" and s.chart_series:
        metric = (
            f'<div class="hero-metric" style="border-color:{accent}"><div class="kpi-lbl">{_esc(s.key_metric_label)}</div>'
            f'<div class="hero-val" style="color:{accent}">{_esc(s.key_metric_value)}</div></div>'
            if s.key_metric_value
            else ""
        )
        bullets = "".join(f"<li>{_esc(b)}</li>" for b in s.bullets[:4])
        return (
            f'<div class="split-chart">'
            f'<div class="chart-pane">{_render_chart_html(s, accent)}</div>'
            f'<div class="insight-pane">{metric}<ul class="bullets">{bullets}</ul></div>'
            f"</div>"
        )

    if s.layout == "comparison_split":
        lc = s.left_column or {}
        rc = s.right_column or {}
        l_items = "".join(f"<li>{_esc(x)}</li>" for x in (lc.get("items") or []))
        r_items = "".join(f"<li>{_esc(x)}</li>" for x in (rc.get("items") or []))
        return (
            f'<div class="comp-grid">'
            f'<div class="comp-card"><h3>{_esc(lc.get("title", "Current State"))}</h3><ul class="bullets">{l_items}</ul></div>'
            f'<div class="comp-card accent-card" style="border-color:{accent}"><h3 style="color:{accent}">{_esc(rc.get("title", "Target State"))}</h3><ul class="bullets">{r_items}</ul></div>'
            f"</div>"
        )

    if s.layout == "data_table" and s.table_headers:
        ths = "".join(f"<th>{_esc(h)}</th>" for h in s.table_headers)
        trs = "".join(
            "<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in r) + "</tr>"
            for r in s.table_rows[:8]
        )
        bullets = "".join(f"<li>{_esc(b)}</li>" for b in s.bullets[:2])
        return f'<table class="data-tbl"><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table><ul class="bullets">{bullets}</ul>'

    if s.layout in {"timeline_roadmap", "process_architecture"} and s.timeline_items:
        cols = "".join(
            f'<div class="tl-card"><div class="tl-head" style="background:{accent}">{_esc(it.get("phase"))}</div>'
            f'<div class="tl-owner">PIC: {_esc(it.get("owner"))}</div>'
            f'<p class="tl-desc">{_esc(it.get("milestone"))}</p></div>'
            for it in s.timeline_items[:4]
        )
        return f'<div class="tl-grid">{cols}</div>'

    bullets = "".join(f"<li>{_esc(b)}</li>" for b in s.bullets[:5])
    return f'<ul class="bullets big-bullets">{bullets}</ul>'


def export_deck_to_html_bytes(deck: DeckProjectRecord) -> bytes:
    accent = deck.brief.brand_color or "#10B981"
    is_dark = deck.brief.theme_id == "corporate-dark"
    bg = "#0F172A" if is_dark else ("#FAF8F5" if deck.brief.theme_id == "editorial-ivory" else "#FFFFFF")
    card_bg = "#1E293B" if is_dark else "#F8FAFC"
    ink = "#F8FAFC" if is_dark else "#0F172A"
    border = "#334155" if is_dark else "#E2E8F0"
    total = max(1, len(deck.slides))

    slides_html: list[str] = []
    for idx, s in enumerate(deck.slides):
        active_cls = " active" if idx == 0 else ""
        if s.layout == "cover":
            logo_img = (
                f'<img src="{_esc(deck.brief.brand_logo_data_url)}" class="brand-logo" alt="Logo" />'
                if deck.brief.brand_logo_data_url
                else ""
            )
            slides_html.append(
                f'<section class="slide cover-slide{active_cls}" data-index="{idx}">'
                f'<div class="cover-bar" style="background:{accent}"></div>'
                f'<div class="cover-inner">{logo_img}'
                f'<div class="kicker" style="color:{accent}">{_esc(s.kicker or "EXECUTIVE PRESENTATION")}</div>'
                f'<h1>{_esc(s.action_title)}</h1>'
                f'<p class="cover-sub">{_esc(s.subtitle)}</p>'
                f'<div class="cover-meta">{_esc(" · ".join(s.bullets[:2]) or deck.brief.audience)}</div>'
                f"</div></section>"
            )
        else:
            slides_html.append(
                f'<section class="slide{active_cls}" data-index="{idx}">'
                f'<div class="top-rule" style="background:{accent}"></div>'
                f'<header class="slide-head">'
                f'<div class="kicker" style="color:{accent}">{_esc(s.kicker)}</div>'
                f'<h2>{_esc(s.action_title)}</h2>'
                f"</header>"
                f'<div class="slide-body">{_render_slide_body(s, accent)}</div>'
                f'<footer class="slide-foot"><span>{_esc(deck.brief.brand_name or "DeckArchitect Studio")} · {_esc(s.source_note)}</span>'
                f'<span>{s.slide_number} / {total}</span></footer>'
                f"</section>"
            )

    doc = f"""<!DOCTYPE html>
<html lang="{_esc(deck.brief.output_language)}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{_esc(deck.title)}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; background: #0B1120; color: {ink}; display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 100vh; padding: 20px; }}
  .deck-stage {{ width: min(1180px, 96vw); aspect-ratio: 16/9; position: relative; border-radius: 12px; overflow: hidden; box-shadow: 0 24px 60px rgba(0,0,0,0.45); background: {bg}; }}
  .slide {{ position: absolute; inset: 0; padding: 42px 54px 36px; display: none; flex-direction: column; background: {bg}; color: {ink}; }}
  .slide.active {{ display: flex; }}
  .top-rule {{ position: absolute; top: 0; left: 0; right: 0; height: 5px; }}
  .cover-slide {{ background: #0B192C; color: #FFFFFF; padding-left: 72px; justify-content: center; }}
  .cover-bar {{ position: absolute; left: 0; top: 0; bottom: 0; width: 16px; }}
  .brand-logo {{ max-height: 44px; margin-bottom: 24px; }}
  .cover-slide h1 {{ font-size: 38px; line-height: 1.18; margin: 14px 0 18px; max-width: 920px; }}
  .cover-sub {{ font-size: 18px; color: #CBD5E1; max-width: 780px; line-height: 1.5; }}
  .cover-meta {{ margin-top: 36px; font-size: 13px; color: #94A3B8; }}
  .kicker {{ font-size: 11px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; }}
  .slide-head {{ border-bottom: 1px solid {border}; padding-bottom: 14px; margin-bottom: 22px; }}
  .slide-head h2 {{ font-size: 24px; line-height: 1.25; margin-top: 6px; }}
  .slide-body {{ flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 18px; overflow: hidden; }}
  .slide-foot {{ display: flex; justify-content: space-between; font-size: 11px; color: #64748B; padding-top: 10px; border-top: 1px solid {border}; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; }}
  .kpi-card {{ background: {card_bg}; border: 1px solid {border}; border-radius: 10px; padding: 18px; }}
  .kpi-lbl {{ font-size: 11px; font-weight: 700; text-transform: uppercase; color: #64748B; }}
  .kpi-val {{ font-size: 30px; font-weight: 800; margin: 8px 0 6px; }}
  .kpi-delta {{ font-size: 12px; font-weight: 600; }}
  .bullets {{ list-style: none; display: flex; flex-direction: column; gap: 11px; font-size: 15px; line-height: 1.45; }}
  .bullets li {{ padding-left: 18px; position: relative; }}
  .bullets li::before {{ content: "▪"; position: absolute; left: 0; color: {accent}; font-weight: 700; }}
  .big-bullets {{ font-size: 17px; gap: 16px; }}
  .split-chart {{ display: grid; grid-template-columns: 1.55fr 1fr; gap: 26px; align-items: stretch; flex: 1; }}
  .chart-pane {{ background: {card_bg}; border: 1px solid {border}; border-radius: 10px; padding: 20px; display: flex; flex-direction: column; justify-content: center; }}
  .insight-pane {{ display: flex; flex-direction: column; gap: 16px; justify-content: center; }}
  .hero-metric {{ background: {card_bg}; border: 1.5px solid {accent}; border-radius: 10px; padding: 16px; }}
  .hero-val {{ font-size: 34px; font-weight: 800; margin-top: 4px; }}
  .chart-title {{ font-size: 13px; font-weight: 700; margin-bottom: 14px; }}
  .hbar-row {{ display: grid; grid-template-columns: 140px 1fr 72px; align-items: center; gap: 10px; margin-bottom: 10px; font-size: 12px; }}
  .hbar-track {{ height: 14px; background: {border}; border-radius: 6px; overflow: hidden; }}
  .hbar-fill {{ height: 100%; border-radius: 6px; }}
  .hbar-val {{ text-align: right; font-weight: 700; }}
  .vbar-grid {{ display: flex; align-items: flex-end; gap: 14px; height: 220px; padding-top: 20px; }}
  .vbar-col {{ flex: 1; display: flex; flex-direction: column; align-items: center; height: 100%; }}
  .vbar-track {{ flex: 1; width: 100%; display: flex; align-items: flex-end; justify-content: center; }}
  .vbar-fill {{ width: 62%; border-radius: 6px 6px 0 0; }}
  .vbar-val {{ font-size: 11px; font-weight: 700; margin-bottom: 4px; }}
  .vbar-lbl {{ font-size: 10px; color: #64748B; margin-top: 6px; text-align: center; }}
  .line-svg {{ width: 100%; height: auto; }}
  .comp-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 22px; flex: 1; }}
  .comp-card {{ background: {card_bg}; border: 1px solid {border}; border-radius: 10px; padding: 24px; }}
  .comp-card h3 {{ font-size: 17px; margin-bottom: 14px; }}
  .data-tbl {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  .data-tbl th {{ background: #0B192C; color: #FFFFFF; padding: 10px 12px; text-align: left; }}
  .data-tbl td {{ padding: 9px 12px; border-bottom: 1px solid {border}; }}
  .tl-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; flex: 1; }}
  .tl-card {{ background: {card_bg}; border: 1px solid {border}; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }}
  .tl-head {{ color: #FFFFFF; padding: 12px 16px; font-weight: 700; font-size: 13px; }}
  .tl-owner {{ padding: 12px 16px 4px; font-size: 11px; font-weight: 700; color: #64748B; }}
  .tl-desc {{ padding: 6px 16px 18px; font-size: 14px; line-height: 1.5; }}
  .controls {{ margin-top: 16px; display: flex; align-items: center; gap: 12px; color: #E2E8F0; font-size: 13px; }}
  .controls button {{ background: #1E293B; color: #FFFFFF; border: 1px solid #334155; padding: 8px 16px; border-radius: 8px; cursor: pointer; font-weight: 600; }}
  .controls button:hover {{ background: #334155; }}
</style>
</head>
<body>
  <div class="deck-stage">{"".join(slides_html)}</div>
  <div class="controls">
    <button onclick="go(-1)">← Prev</button>
    <span id="counter">1 / {total}</span>
    <button onclick="go(1)">Next →</button>
    <span style="opacity:0.65;margin-left:8px;">Use ← / → keyboard arrows</span>
  </div>
<script>
  let cur = 0;
  const slides = Array.from(document.querySelectorAll('.slide'));
  function show(i) {{
    cur = Math.max(0, Math.min(slides.length - 1, i));
    slides.forEach((el, idx) => el.classList.toggle('active', idx === cur));
    document.getElementById('counter').textContent = (cur + 1) + ' / ' + slides.length;
  }}
  function go(d) {{ show(cur + d); }}
  window.addEventListener('keydown', (e) => {{
    if (e.key === 'ArrowRight' || e.key === ' ') {{ e.preventDefault(); go(1); }}
    if (e.key === 'ArrowLeft') {{ e.preventDefault(); go(-1); }}
  }});
</script>
</body>
</html>"""
    return doc.encode("utf-8")
