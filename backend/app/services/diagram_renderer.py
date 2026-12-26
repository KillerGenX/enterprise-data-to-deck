"""Pure Offline Pillow Architecture Diagram Renderer (v6.0).

Parses Mermaid flowchart/graph definitions (nodes, labels, edges, subgraphs)
and renders crisp, print-quality PNG diagrams using a Warm Boutique Executive
palette with zero external browser, Playwright, or CDN dependencies.
"""

from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable
from app.schemas.deck import DeckSlide

from PIL import Image, ImageDraw, ImageFont


# ---------------------------------------------------------------------------
# Color & Font Helpers
# ---------------------------------------------------------------------------

def parse_hex_rgb(hex_color: str, fallback: tuple[int, int, int] = (5, 150, 105)) -> tuple[int, int, int]:
    """Parse '#RRGGBB' or '#RGB' safely into an (R, G, B) tuple."""
    raw = (hex_color or "").strip().lstrip("#")
    if len(raw) == 3 and all(c in "0123456789abcdefABCDEF" for c in raw):
        raw = "".join(c * 2 for c in raw)
    if len(raw) == 6 and all(c in "0123456789abcdefABCDEF" for c in raw):
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
    return fallback


def tint_rgb(rgb: tuple[int, int, int], toward_white: float = 0.88) -> tuple[int, int, int]:
    """Lighten an RGB color toward white by `toward_white` (0..1)."""
    t = max(0.0, min(1.0, toward_white))
    return (
        int(rgb[0] + (255 - rgb[0]) * t),
        int(rgb[1] + (255 - rgb[1]) * t),
        int(rgb[2] + (255 - rgb[2]) * t),
    )


def darken_rgb(rgb: tuple[int, int, int], factor: float = 0.78) -> tuple[int, int, int]:
    f = max(0.0, min(1.0, factor))
    return (int(rgb[0] * f), int(rgb[1] * f), int(rgb[2] * f))


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates: list[str] = []
    if bold:
        candidates = [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/calibrib.ttf",
            "C:/Windows/Fonts/tahomabd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/calibri.ttf",
            "C:/Windows/Fonts/tahoma.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for path_str in candidates:
        if Path(path_str).exists():
            try:
                return ImageFont.truetype(path_str, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Mermaid Graph AST & Parser
# ---------------------------------------------------------------------------

@dataclass
class _Node:
    node_id: str
    label: str
    shape: str = "rect"  # rect | round | diamond | stadium | db
    subgraph: str | None = None
    layer: int = 0
    order: int = 0
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0


@dataclass
class _Edge:
    src: str
    dst: str
    label: str = ""
    dashed: bool = False


@dataclass
class _Subgraph:
    sg_id: str
    label: str
    node_ids: list[str] = field(default_factory=list)


_NODE_TOKEN_RE = re.compile(
    r"""^\s*([A-Za-z0-9_.-]+)\s*(?:
        \(\(\s*"?([^)"]*?)"?\s*\)\) |
        \(\[\s*"?([^\]"]*?)"?\s*\]\) |
        \[\(\s*"?([^)"]*?)"?\s*\)\] |
        \{\{\s*"?([^}"]*?)"?\s*\}\} |
        \[\s*"([^"]*)"\s*\] |
        \[\s*'([^']*)'\s*\] |
        \[\s*([^\]]+)\s*\] |
        \(\s*"([^"]*)"\s*\) |
        \(\s*'([^']*)'\s*\) |
        \(\s*([^)]+)\s*\) |
        \{\s*"([^"]*)"\s*\} |
        \{\s*([^}]+)\s*\}
    )?\s*$""",
    re.VERBOSE,
)

_EDGE_SPLIT_RE = re.compile(
    r"""\s*(?:
        (-->\|([^|]*)\|)|
        (-\.->\|([^|]*)\|)|
        (==>\|([^|]*)\|)|
        (--\s+([^-\n]+?)\s+-->)|
        (-\.\s+([^.\n]+?)\s+\.->)|
        (-->)|
        (-\.->)|
        (==>)|
        (---)|
        (->)
    )\s*""",
    re.VERBOSE,
)

_SUBGRAPH_RE = re.compile(
    r'^\s*subgraph\s+([A-Za-z0-9_.-]+)?\s*(?:\[\s*"?([^\]"]*)"?\s*\]|"([^"]+)"|(.+))?$',
    re.IGNORECASE,
)

_DIR_RE = re.compile(r"^\s*(?:flowchart|graph)\s+(LR|RL|TD|TB|BT)\b", re.IGNORECASE)


def _clean_label(raw: str) -> str:
    txt = (raw or "").strip().strip('"').strip("'")
    txt = re.sub(r"<br\s*/?>", "\n", txt, flags=re.IGNORECASE)
    txt = re.sub(r"</?[a-zA-Z][^>]*>", "", txt)
    txt = re.sub(r"[ \t]+", " ", txt)
    return txt.strip()


def _parse_node_token(token: str) -> tuple[str, str | None, str] | None:
    tok = token.strip().rstrip(";")
    if not tok:
        return None
    low = tok.lower()
    if low.startswith(("classdef ", "class ", "style ", "linkstyle ", "click ", "%%")):
        return None
    # Remove trailing :::className
    tok = re.sub(r":::[A-Za-z0-9_-]+$", "", tok).strip()
    m = _NODE_TOKEN_RE.match(tok)
    if not m:
        return None
    nid = m.group(1)
    if nid.lower() in {"end", "subgraph", "flowchart", "graph", "direction"}:
        return None
    groups = m.groups()
    # Map 0-based m.groups() index to shape (group 1 is node_id at index 0)
    shape_map = [
        (1, "circle"),
        (2, "stadium"),
        (3, "db"),
        (4, "hex"),
        (5, "rect"),
        (6, "rect"),
        (7, "rect"),
        (8, "round"),
        (9, "round"),
        (10, "round"),
        (11, "diamond"),
        (12, "diamond"),
    ]
    for idx, shp in shape_map:
        if groups[idx] is not None:
            return (nid, _clean_label(groups[idx]), shp)
    return (nid, None, "rect")


def _parse_mermaid(code: str) -> tuple[str, dict[str, _Node], list[_Edge], list[_Subgraph]]:
    direction = "LR"
    nodes: dict[str, _Node] = {}
    edges: list[_Edge] = []
    subgraphs: list[_Subgraph] = []
    sg_stack: list[_Subgraph] = []

    def upsert_node(nid: str, label: str | None, shape: str) -> _Node:
        existing = nodes.get(nid)
        if existing is None:
            existing = _Node(
                node_id=nid,
                label=label if label else nid.replace("_", " ").replace("-", " "),
                shape=shape,
                subgraph=sg_stack[-1].sg_id if sg_stack else None,
            )
            nodes[nid] = existing
            if sg_stack and nid not in sg_stack[-1].node_ids:
                sg_stack[-1].node_ids.append(nid)
        else:
            if label:
                existing.label = label
            if shape != "rect":
                existing.shape = shape
            if existing.subgraph is None and sg_stack:
                existing.subgraph = sg_stack[-1].sg_id
                if nid not in sg_stack[-1].node_ids:
                    sg_stack[-1].node_ids.append(nid)
        return existing

    # Normalize lines and handle inline semicolons
    raw_lines: list[str] = []
    for line in (code or "").splitlines():
        line = line.strip()
        if not line or line.startswith("%%"):
            continue
        # Remove inline fenced code markers if caller passed raw markdown
        if line.startswith("```"):
            continue
        for part in line.split(";"):
            p = part.strip()
            if p:
                raw_lines.append(p)

    for line in raw_lines:
        dm = _DIR_RE.match(line)
        if dm:
            direction = dm.group(1).upper()
            continue
        if re.match(r"^direction\s+(LR|RL|TD|TB|BT)$", line, flags=re.IGNORECASE):
            direction = line.split()[-1].upper()
            continue
        if line.lower() == "end":
            if sg_stack:
                sg_stack.pop()
            continue
        if re.match(r"^subgraph\b", line, flags=re.IGNORECASE):
            sm = _SUBGRAPH_RE.match(line)
            if sm:
                raw_id = (sm.group(1) or f"sg_{len(subgraphs)+1}").strip()
                raw_lbl = sm.group(2) or sm.group(3) or sm.group(4) or raw_id
                sg = _Subgraph(sg_id=raw_id, label=_clean_label(raw_lbl))
                subgraphs.append(sg)
                sg_stack.append(sg)
            continue
        if line.lower().startswith(("classdef ", "class ", "style ", "linkstyle ", "click ")):
            continue

        # Check for edges (supporting chained edges like A --> B -->|lbl| C)
        matches = list(_EDGE_SPLIT_RE.finditer(line))
        if matches:
            segments: list[str] = []
            edge_specs: list[tuple[str, bool]] = []
            pos = 0
            for m in matches:
                segments.append(line[pos : m.start()].strip())
                lbl = (
                    m.group(2)
                    or m.group(4)
                    or m.group(6)
                    or m.group(8)
                    or m.group(10)
                    or ""
                )
                dashed = bool(m.group(3) or m.group(9) or m.group(12))
                edge_specs.append((_clean_label(lbl), dashed))
                pos = m.end()
            segments.append(line[pos:].strip())

            # Support ampersand fan-out (A & B --> C)
            prev_ids: list[str] = []
            for seg_idx, seg in enumerate(segments):
                curr_ids: list[str] = []
                for sub_tok in seg.split("&"):
                    parsed = _parse_node_token(sub_tok)
                    if parsed:
                        nid, lbl, shp = parsed
                        upsert_node(nid, lbl, shp)
                        curr_ids.append(nid)
                if seg_idx > 0 and prev_ids and curr_ids:
                    elbl, dashed = edge_specs[seg_idx - 1]
                    for s_id in prev_ids:
                        for d_id in curr_ids:
                            if s_id != d_id:
                                edges.append(_Edge(src=s_id, dst=d_id, label=elbl, dashed=dashed))
                if curr_ids:
                    prev_ids = curr_ids
            continue

        # Standalone node declaration
        parsed = _parse_node_token(line)
        if parsed:
            nid, lbl, shp = parsed
            upsert_node(nid, lbl, shp)

    return direction, nodes, edges, subgraphs


def _build_default_enterprise_topology() -> tuple[str, dict[str, _Node], list[_Edge], list[_Subgraph]]:
    """Fallback 4-layer enterprise reference topology when Mermaid is empty/unparseable."""
    nodes = {
        "hq": _Node("hq", "Headquarters\n& Core Campus", "rect", "sg_sites"),
        "branch": _Node("branch", "Regional Branches\n& Field Sites", "rect", "sg_sites"),
        "remote": _Node("remote", "Remote Users\n& Mobile Ops", "round", "sg_sites"),
        "sdwan": _Node("sdwan", "Dual-Link SD-WAN\n& Backbone Fiber", "rect", "sg_conn"),
        "ngfw": _Node("ngfw", "NGFW / Zero Trust\n& Anti-DDoS", "rect", "sg_conn"),
        "dc": _Node("dc", "Sovereign Cloud\nTier-III Primary DC", "rect", "sg_cloud"),
        "dr": _Node("dr", "Active-Passive\nDisaster Recovery", "rect", "sg_cloud"),
        "noc": _Node("noc", "24x7 Managed NOC\n& Telemetry", "rect", "sg_ops"),
        "soc": _Node("soc", "24x7 Managed SOC\nSIEM & IR", "rect", "sg_ops"),
    }
    subgraphs = [
        _Subgraph("sg_sites", "CLIENT SITES", ["hq", "branch", "remote"]),
        _Subgraph("sg_conn", "CONNECTIVITY & SECURITY", ["sdwan", "ngfw"]),
        _Subgraph("sg_cloud", "SOVEREIGN CLOUD & DC", ["dc", "dr"]),
        _Subgraph("sg_ops", "MANAGED NOC / SOC", ["noc", "soc"]),
    ]
    edges = [
        _Edge("hq", "sdwan", "MPLS / Fiber"),
        _Edge("branch", "sdwan", "Dual-ISP"),
        _Edge("remote", "ngfw", "ZTNA"),
        _Edge("sdwan", "ngfw", "Encrypted"),
        _Edge("ngfw", "dc", "Inspect"),
        _Edge("dc", "dr", "Sync / RPO", dashed=True),
        _Edge("dc", "noc", "SNMP / Logs"),
        _Edge("ngfw", "soc", "SIEM Feed"),
    ]
    return "LR", nodes, edges, subgraphs


# ---------------------------------------------------------------------------
# Layout Engine
# ---------------------------------------------------------------------------

def _assign_layers(nodes: dict[str, _Node], edges: list[_Edge], subgraphs: list[_Subgraph]) -> list[list[_Node]]:
    if not nodes:
        return []
    incoming: dict[str, list[str]] = {nid: [] for nid in nodes}
    outgoing: dict[str, list[str]] = {nid: [] for nid in nodes}
    for e in edges:
        if e.src in nodes and e.dst in nodes:
            outgoing[e.src].append(e.dst)
            incoming[e.dst].append(e.src)

    # Cycle-safe longest-path layering
    in_deg = {nid: len(incoming[nid]) for nid in nodes}
    queue = [nid for nid, d in in_deg.items() if d == 0]
    if not queue:
        queue = [next(iter(nodes))]

    layer_map: dict[str, int] = {nid: 0 for nid in queue}
    visited_count: dict[str, int] = {nid: 0 for nid in nodes}
    order_seq: list[str] = []

    while queue:
        cur = queue.pop(0)
        if cur in order_seq:
            continue
        order_seq.append(cur)
        cur_l = layer_map.get(cur, 0)
        for nxt in outgoing[cur]:
            # Limit depth to prevent runaway cycles
            cand = min(cur_l + 1, len(nodes))
            if cand > layer_map.get(nxt, -1) and visited_count[nxt] < len(nodes):
                layer_map[nxt] = cand
            visited_count[nxt] += 1
            in_deg[nxt] -= 1
            if in_deg[nxt] <= 0 and nxt not in order_seq:
                queue.append(nxt)

    # Place any disconnected or cyclic nodes neatly
    max_l = max(layer_map.values(), default=0)
    for nid in nodes:
        if nid not in layer_map:
            layer_map[nid] = 0 if not incoming[nid] else min(max_l + 1, max(layer_map.get(p, 0) + 1 for p in incoming[nid]))

    # Keep subgraphs compact if nodes share a subgraph and have no edge separation
    buckets: dict[int, list[_Node]] = {}
    sg_order = {sg.sg_id: idx for idx, sg in enumerate(subgraphs)}
    for nid, node in nodes.items():
        node.layer = layer_map[nid]
        buckets.setdefault(node.layer, []).append(node)

    # Sort nodes inside each layer by subgraph order, then original declaration order
    decl_idx = {nid: i for i, nid in enumerate(nodes)}
    layers: list[list[_Node]] = []
    for l_idx in sorted(buckets):
        grp = sorted(
            buckets[l_idx],
            key=lambda n: (sg_order.get(n.subgraph or "", 999), decl_idx[n.node_id]),
        )
        for pos, n in enumerate(grp):
            n.order = pos
        layers.append(grp)
    return layers


# ---------------------------------------------------------------------------
# Text Wrapping & Vector Primitives
# ---------------------------------------------------------------------------

def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: float) -> list[str]:
    lines: list[str] = []
    for para in (text or "").splitlines() or [""]:
        words = para.split()
        if not words:
            continue
        cur = words[0]
        for w in words[1:]:
            test = f"{cur} {w}"
            bbox = draw.textbbox((0, 0), test, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                cur = test
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines[:4] if lines else [""]


def _draw_arrowhead(
    draw: ImageDraw.ImageDraw,
    tip: tuple[float, float],
    angle: float,
    size: float,
    color: tuple[int, int, int],
) -> None:
    tx, ty = tip
    spread = math.radians(26)
    p1 = (tx - size * math.cos(angle - spread), ty - size * math.sin(angle - spread))
    p2 = (tx - size * math.cos(angle + spread), ty - size * math.sin(angle + spread))
    draw.polygon([(tx, ty), p1, p2], fill=color)


def _cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 28,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _draw_polyline(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    color: tuple[int, int, int],
    width: int,
    dashed: bool = False,
) -> None:
    if len(pts) < 2:
        return
    if not dashed:
        draw.line(pts, fill=color, width=width, joint="curve")
        return
    for i in range(0, len(pts) - 1, 2):
        draw.line([pts[i], pts[i + 1]], fill=color, width=width)


def _draw_dashed_round_rect(
    draw: ImageDraw.ImageDraw,
    box: tuple[float, float, float, float],
    radius: float,
    fill: tuple[int, int, int],
    outline: tuple[int, int, int],
    width: int = 2,
) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def render_architecture_diagram_png(
    mermaid_code: str,
    title: str = "Solution Architecture",
    brand_hex: str = "#059669",
    width: int = 1600,
    height: int = 760,
    *,
    bg_rgb: tuple[int, int, int] | None = None,
    dark_mode: bool = False,
) -> bytes:
    """Render a Mermaid flowchart/graph into a crisp offline PNG byte buffer.

    Falls back to a 4-layer enterprise reference topology when `mermaid_code`
    is empty or contains fewer than 2 parseable nodes.
    """
    direction, nodes, edges, subgraphs = _parse_mermaid(mermaid_code or "")
    if len(nodes) < 2:
        direction, nodes, edges, subgraphs = _build_default_enterprise_topology()

    is_vertical = direction in {"TD", "TB", "BT"}
    is_reversed = direction in {"RL", "BT"}

    # Supersample 2x for print-quality antialiasing
    scale = 2
    cw = max(600, int(width)) * scale
    ch = max(360, int(height)) * scale

    c_brand = parse_hex_rgb(brand_hex, (5, 150, 105))
    if dark_mode:
        c_canvas = tuple(int(v) for v in (bg_rgb or (15, 23, 42)))  # type: ignore[assignment]
        c_grid = (
            min(255, c_canvas[0] + 22),
            min(255, c_canvas[1] + 26),
            min(255, c_canvas[2] + 34),
        )
        c_ink = (248, 250, 252)
        c_muted = (148, 163, 184)
        c_white = (24, 34, 53)
        c_border = (51, 65, 85)
        c_shadow = (8, 12, 22)
        c_sg_fill = (
            min(255, c_canvas[0] + 10),
            min(255, c_canvas[1] + 14),
            min(255, c_canvas[2] + 22),
        )
        c_sg_border = (58, 74, 98)
        c_brand_soft = (
            int(c_brand[0] * 0.22 + c_white[0] * 0.78),
            int(c_brand[1] * 0.22 + c_white[1] * 0.78),
            int(c_brand[2] * 0.22 + c_white[2] * 0.78),
        )
        c_brand_dark = tint_rgb(c_brand, 0.45)
    else:
        # Warm Boutique Executive Palette
        c_canvas = tuple(int(v) for v in (bg_rgb or (250, 249, 246)))  # type: ignore[assignment]
        c_grid = (229, 226, 219) if bg_rgb is None else (
            max(0, c_canvas[0] - 18),
            max(0, c_canvas[1] - 18),
            max(0, c_canvas[2] - 20),
        )
        c_ink = (24, 24, 27)            # #18181B
        c_muted = (113, 113, 122)       # #71717A
        c_white = (255, 255, 255)
        c_border = (214, 211, 205)      # #D6D3CD
        c_shadow = (232, 229, 222) if bg_rgb is None else (
            max(0, c_canvas[0] - 16),
            max(0, c_canvas[1] - 16),
            max(0, c_canvas[2] - 18),
        )
        c_sg_fill = (243, 241, 236) if bg_rgb is None else (
            max(0, c_canvas[0] - 8),
            max(0, c_canvas[1] - 8),
            max(0, c_canvas[2] - 10),
        )
        c_sg_border = (214, 209, 198)
        c_brand_soft = tint_rgb(c_brand, 0.89)
        c_brand_dark = darken_rgb(c_brand, 0.78)

    img = Image.new("RGB", (cw, ch), c_canvas)
    draw = ImageDraw.Draw(img)

    # Subtle architectural dot grid
    step = 32 * scale
    dot_r = max(1, int(1.2 * scale))
    for gx in range(step, cw, step):
        for gy in range(step, ch, step):
            draw.ellipse((gx - dot_r, gy - dot_r, gx + dot_r, gy + dot_r), fill=c_grid)

    # Top title strip (compact when title is blank for embedded slide use)
    pad_x = 46 * scale
    show_header = bool((title or "").strip())
    header_h = (74 * scale) if show_header else (14 * scale)
    footer_h = 34 * scale

    if show_header:
        # Left brand pill marker
        draw.rounded_rectangle(
            (pad_x, 22 * scale, pad_x + 8 * scale, 52 * scale),
            radius=4 * scale,
            fill=c_brand,
        )
        f_title = _load_font(24 * scale, bold=True)
        f_eyebrow = _load_font(11 * scale, bold=True)
        draw.text((pad_x + 20 * scale, 18 * scale), "REFERENCE ARCHITECTURE TOPOLOGY", font=f_eyebrow, fill=c_brand_dark)
        draw.text((pad_x + 20 * scale, 33 * scale), (title or "Solution Architecture")[:72], font=f_title, fill=c_ink)
        # Subtle rule line
        draw.line([(pad_x, header_h), (cw - pad_x, header_h)], fill=c_border, width=2 * scale // 2 or 1)

    # Layout region
    area_x0 = pad_x + 12 * scale
    area_y0 = header_h + 36 * scale
    area_x1 = cw - pad_x - 12 * scale
    area_y1 = ch - footer_h - 14 * scale
    area_w = max(200, area_x1 - area_x0)
    area_h = max(200, area_y1 - area_y0)

    layers = _assign_layers(nodes, edges, subgraphs)
    if is_reversed:
        layers.reverse()

    num_layers = max(1, len(layers))
    max_per_layer = max((len(l) for l in layers), default=1)

    if not is_vertical:
        # Left-to-Right columns
        col_gap = area_w * 0.08 if num_layers > 1 else 0
        box_w = min(240 * scale, (area_w - col_gap * max(0, num_layers - 1)) / num_layers)
        box_w = max(110 * scale, box_w)
        total_w = num_layers * box_w + max(0, num_layers - 1) * col_gap
        start_x = area_x0 + (area_w - total_w) / 2

        for li, grp in enumerate(layers):
            cnt = len(grp)
            row_gap = min(38 * scale, (area_h * 0.25) / max(1, cnt))
            box_h = min(116 * scale, (area_h - row_gap * max(0, cnt - 1) - 48 * scale) / cnt)
            box_h = max(62 * scale, box_h)
            total_h = cnt * box_h + max(0, cnt - 1) * row_gap
            start_y = area_y0 + 22 * scale + (area_h - 22 * scale - total_h) / 2
            cx = start_x + li * (box_w + col_gap)
            for ni, node in enumerate(grp):
                node.x = cx
                node.y = start_y + ni * (box_h + row_gap)
                node.w = box_w
                node.h = box_h
    else:
        # Top-to-Bottom rows
        row_gap = area_h * 0.11 if num_layers > 1 else 0
        box_h = min(104 * scale, (area_h - row_gap * max(0, num_layers - 1) - 24 * scale) / num_layers)
        box_h = max(56 * scale, box_h)
        total_h = num_layers * box_h + max(0, num_layers - 1) * row_gap
        start_y = area_y0 + 18 * scale + (area_h - 18 * scale - total_h) / 2

        for li, grp in enumerate(layers):
            cnt = len(grp)
            col_gap = min(46 * scale, (area_w * 0.18) / max(1, cnt))
            box_w = min(240 * scale, (area_w - col_gap * max(0, cnt - 1)) / cnt)
            box_w = max(110 * scale, box_w)
            total_w = cnt * box_w + max(0, cnt - 1) * col_gap
            start_x = area_x0 + (area_w - total_w) / 2
            cy = start_y + li * (box_h + row_gap)
            for ni, node in enumerate(grp):
                node.x = start_x + ni * (box_w + col_gap)
                node.y = cy
                node.w = box_w
                node.h = box_h

    # Draw subgraph enclosing zones behind connectors and nodes
    f_sg = _load_font(11 * scale, bold=True)
    for sg in subgraphs:
        members = [nodes[nid] for nid in sg.node_ids if nid in nodes]
        if not members:
            continue
        pad_sg = 16 * scale
        pad_top = 34 * scale
        sx0 = min(n.x for n in members) - pad_sg
        sy0 = min(n.y for n in members) - pad_top
        sx1 = max(n.x + n.w for n in members) + pad_sg
        sy1 = max(n.y + n.h for n in members) + pad_sg
        # Clamp safely inside canvas
        sx0 = max(pad_x * 0.6, sx0)
        sy0 = max(header_h + 10 * scale, sy0)
        sx1 = min(cw - pad_x * 0.6, sx1)
        sy1 = min(ch - footer_h - 4 * scale, sy1)
        _draw_dashed_round_rect(draw, (sx0, sy0, sx1, sy1), radius=14 * scale, fill=c_sg_fill, outline=c_sg_border, width=2 * scale // 2 or 1)
        lbl = sg.label.upper()[:34]
        tb = draw.textbbox((0, 0), lbl, font=f_sg)
        tw = tb[2] - tb[0]
        chip_x0 = sx0 + 14 * scale
        chip_y0 = sy0 + 8 * scale
        draw.rounded_rectangle(
            (chip_x0, chip_y0, chip_x0 + tw + 16 * scale, chip_y0 + 19 * scale),
            radius=6 * scale,
            fill=c_white,
            outline=c_sg_border,
            width=1 * scale,
        )
        draw.text((chip_x0 + 8 * scale, chip_y0 + 3 * scale), lbl, font=f_sg, fill=c_brand_dark)

    # Draw connectors (cubic bezier curves + arrowheads)
    edge_label_positions: list[tuple[float, float, str]] = []
    f_edge = _load_font(10 * scale, bold=False)

    for e in edges:
        s = nodes.get(e.src)
        d = nodes.get(e.dst)
        if not s or not d:
            continue
        scx, scy = s.x + s.w / 2, s.y + s.h / 2
        dcx, dcy = d.x + d.w / 2, d.y + d.h / 2

        if not is_vertical:
            if abs(scx - dcx) < 10 * scale:
                # Same column vertical link
                if scy < dcy:
                    p0 = (scx, s.y + s.h)
                    p3 = (dcx, d.y)
                    p1 = (scx, s.y + s.h + 26 * scale)
                    p2 = (dcx, d.y - 26 * scale)
                else:
                    p0 = (scx, s.y)
                    p3 = (dcx, d.y + d.h)
                    p1 = (scx, s.y - 26 * scale)
                    p2 = (dcx, d.y + d.h + 26 * scale)
            elif scx < dcx:
                p0 = (s.x + s.w, scy)
                p3 = (d.x, dcy)
                dx = max(44 * scale, (p3[0] - p0[0]) * 0.48)
                p1 = (p0[0] + dx, p0[1])
                p2 = (p3[0] - dx, p3[1])
            else:
                p0 = (s.x, scy)
                p3 = (d.x + d.w, dcy)
                dx = max(44 * scale, (p0[0] - p3[0]) * 0.48)
                p1 = (p0[0] - dx, p0[1])
                p2 = (p3[0] + dx, p3[1])
        else:
            if abs(scy - dcy) < 10 * scale:
                if scx < dcx:
                    p0 = (s.x + s.w, scy)
                    p3 = (d.x, dcy)
                    p1 = (s.x + s.w + 26 * scale, scy)
                    p2 = (d.x - 26 * scale, dcy)
                else:
                    p0 = (s.x, scy)
                    p3 = (d.x + d.w, dcy)
                    p1 = (s.x - 26 * scale, scy)
                    p2 = (d.x + d.w + 26 * scale, dcy)
            elif scy < dcy:
                p0 = (scx, s.y + s.h)
                p3 = (dcx, d.y)
                dy = max(36 * scale, (p3[1] - p0[1]) * 0.48)
                p1 = (p0[0], p0[1] + dy)
                p2 = (p3[0], p3[1] - dy)
            else:
                p0 = (scx, s.y)
                p3 = (dcx, d.y + d.h)
                dy = max(36 * scale, (p0[1] - p3[1]) * 0.48)
                p1 = (p0[0], p0[1] - dy)
                p2 = (p3[0], p3[1] + dy)

        pts = _cubic_bezier(p0, p1, p2, p3, steps=28)
        line_color = c_brand if not e.dashed else darken_rgb(c_muted, 0.92)
        _draw_polyline(draw, pts, color=line_color, width=int(2.2 * scale), dashed=e.dashed)
        # Arrowhead angle from penultimate point
        pa, pb = pts[-3], pts[-1]
        ang = math.atan2(pb[1] - pa[1], pb[0] - pa[0])
        _draw_arrowhead(draw, pb, ang, size=11 * scale, color=line_color)

        if e.label:
            mid = pts[len(pts) // 2]
            edge_label_positions.append((mid[0], mid[1], e.label[:24]))

    # Draw node cards on top of connectors
    for node in nodes.values():
        x0, y0, x1, y1 = node.x, node.y, node.x + node.w, node.y + node.h
        radius = 18 * scale if node.shape in {"round", "stadium", "circle"} else 12 * scale

        # Soft drop shadow
        draw.rounded_rectangle(
            (x0 + 3 * scale, y0 + 5 * scale, x1 + 3 * scale, y1 + 5 * scale),
            radius=radius,
            fill=c_shadow,
        )

        # Card body
        is_decision = node.shape == "diamond"
        fill_col = c_brand_soft if is_decision else c_white
        outline_col = c_brand if is_decision else c_border
        draw.rounded_rectangle(
            (x0, y0, x1, y1),
            radius=radius,
            fill=fill_col,
            outline=outline_col,
            width=int(1.6 * scale),
        )

        # Crisp brand top accent stripe inside card
        stripe_h = 5 * scale
        draw.rounded_rectangle(
            (x0 + 10 * scale, y0 + 1 * scale, x1 - 10 * scale, y0 + stripe_h + 1 * scale),
            radius=3 * scale,
            fill=c_brand,
        )

        # Auto-fit wrapped text
        max_tw = node.w - 22 * scale
        font_sz = 14 if max_per_layer <= 4 and num_layers <= 5 else 12
        f_node = _load_font(font_sz * scale, bold=True)
        lines = _wrap_text(draw, node.label, f_node, max_tw)
        line_h = int(font_sz * 1.32 * scale)
        while len(lines) * line_h > (node.h - 20 * scale) and font_sz > 9:
            font_sz -= 1
            f_node = _load_font(font_sz * scale, bold=True)
            lines = _wrap_text(draw, node.label, f_node, max_tw)
            line_h = int(font_sz * 1.28 * scale)

        total_th = len(lines) * line_h
        ty = y0 + (node.h - total_th) / 2 + 2 * scale
        for ln in lines:
            tb = draw.textbbox((0, 0), ln, font=f_node)
            lw = tb[2] - tb[0]
            tx = x0 + (node.w - lw) / 2
            draw.text((tx, ty), ln, font=f_node, fill=c_ink)
            ty += line_h

    # Draw edge label pills on top for crisp legibility
    for mx, my, elbl in edge_label_positions:
        tb = draw.textbbox((0, 0), elbl, font=f_edge)
        lw = tb[2] - tb[0]
        lh = tb[3] - tb[1]
        px = 7 * scale
        py = 3 * scale
        draw.rounded_rectangle(
            (mx - lw / 2 - px, my - lh / 2 - py, mx + lw / 2 + px, my + lh / 2 + py),
            radius=6 * scale,
            fill=c_white,
            outline=c_border,
            width=max(1, scale // 2),
        )
        draw.text((mx - lw / 2, my - lh / 2 - 1 * scale), elbl, font=f_edge, fill=c_brand_dark)

    # Bottom subtle legend strip
    f_foot = _load_font(10 * scale, bold=False)
    draw.line([(pad_x, ch - footer_h), (cw - pad_x, ch - footer_h)], fill=c_border, width=1)
    draw.text(
        (pad_x, ch - footer_h + 10 * scale),
        f"Nodes: {len(nodes)}   |   Connections: {len(edges)}   |   Orientation: {direction}   |   Solid: Primary Flow   ·   Dashed: Replication / Secondary",
        font=f_foot,
        fill=c_muted,
    )

    # Downsample to target resolution with LANCZOS for sharp typography & curves
    final_img = img.resize((max(600, int(width)), max(360, int(height))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    final_img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()

# ---------------------------------------------------------------------------
# DeckArchitect v2.0 — Mermaid Wrapper & 2x Supersampled Consulting Charts
# ---------------------------------------------------------------------------

def render_mermaid_diagram_png(
    mermaid_code: str,
    accent_hex: str = "#059669",
    bg_rgb: tuple[int, int, int] = (255, 255, 255),
    dark_mode: bool = False,
    width_px: int = 1600,
    height_px: int = 760,
) -> bytes:
    """Render a Mermaid diagram via the pure offline Pillow engine."""
    return render_architecture_diagram_png(
        mermaid_code,
        title="",
        brand_hex=accent_hex,
        width=width_px,
        height=height_px,
        bg_rgb=bg_rgb,
        dark_mode=dark_mode,
    )


def _norm_rgb(val: Any, fallback: tuple[int, int, int] = (15, 23, 42)) -> tuple[int, int, int]:
    """Normalize pptx RGBColor, (r, g, b) tuple/list, or '#RRGGBB' hex into (R, G, B)."""
    if val is None:
        return fallback
    if isinstance(val, str):
        return parse_hex_rgb(val, fallback)
    if hasattr(val, "rgb"):
        raw = val.rgb
        if isinstance(raw, (tuple, list)) and len(raw) >= 3:
            return (int(raw[0]), int(raw[1]), int(raw[2]))
        if isinstance(raw, (int,)):
            return ((raw >> 16) & 0xFF, (raw >> 8) & 0xFF, raw & 0xFF)
    # pptx.dml.color.RGBColor is a tuple subclass (r, g, b)
    if isinstance(val, (tuple, list)) and len(val) >= 3:
        try:
            return (
                max(0, min(255, int(val[0]))),
                max(0, min(255, int(val[1]))),
                max(0, min(255, int(val[2]))),
            )
        except Exception:
            return fallback
    return fallback


def _is_dark_rgb(rgb: tuple[int, int, int]) -> bool:
    lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return lum < 120.0


def _mix_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    f = max(0.0, min(1.0, t))
    return (
        int(a[0] * (1.0 - f) + b[0] * f),
        int(a[1] * (1.0 - f) + b[1] * f),
        int(a[2] * (1.0 - f) + b[2] * f),
    )


def _fmt_chart_num(val: float, unit: str = "", fmt: str = "", signed: bool = False) -> str:
    """Compact consulting-grade formatter (Rp Miliar/Juta/Ribu, %, USD, plain)."""
    try:
        v = float(val)
    except (ValueError, TypeError):
        return str(val)

    sign = ""
    if signed and v > 0:
        sign = "+"
    elif v < 0:
        sign = "-"
    av = abs(v)
    u = (unit or "").strip()
    ul = u.lower()
    fl = (fmt or "").lower()

    # Percentage
    if "%" in u or "%" in fl:
        if av >= 100:
            return f"{sign}{av:.0f}%"
        return f"{sign}{av:.1f}%"

    # Rupiah detection
    is_rp = ("rp" in ul or "idr" in ul or "rp" in fl) and ("miliar" not in ul and "juta" not in ul)
    is_rp_unit = any(tok in ul for tok in ("miliar", "juta", "ribu", "idr m", "rp m", "jt", "rb"))
    if is_rp:
        if av >= 1e12:
            return f"{sign}Rp {av / 1e12:.2f} T".replace(".", ",")
        if av >= 1e9:
            return f"{sign}Rp {av / 1e9:.1f} M".replace(".", ",")
        if av >= 1e6:
            return f"{sign}Rp {av / 1e6:.1f} jt".replace(".", ",")
        if av >= 1e3:
            return f"{sign}Rp {av / 1e3:,.0f} rb"
        return f"{sign}Rp {av:,.0f}"
    if is_rp_unit:
        num = f"{av:,.1f}" if av < 100 else f"{av:,.0f}"
        if "miliar" in ul or "rp m" in ul or "idr m" in ul:
            return f"{sign}Rp {num} M".replace(".", ",")
        if "juta" in ul or "jt" in ul:
            return f"{sign}Rp {num} jt".replace(".", ",")
        if "ribu" in ul or "rb" in ul:
            return f"{sign}Rp {num} rb".replace(".", ",")

    # USD detection
    if "$" in u or "usd" in ul or "$" in fl:
        if av >= 1e6:
            return f"{sign}${av / 1e6:.2f}M"
        if av >= 1e3:
            return f"{sign}${av / 1e3:.1f}K"
        return f"{sign}${av:,.1f}" if av < 100 else f"{sign}${av:,.0f}"

    # Compact general numbers
    if av >= 1e9:
        return f"{sign}{av / 1e9:.2f}B"
    if av >= 1e6:
        return f"{sign}{av / 1e6:.2f}M"
    if av >= 1e4:
        return f"{sign}{av / 1e3:.1f}K"
    if av >= 100:
        return f"{sign}{av:,.0f}"
    if abs(av - round(av)) < 1e-6:
        return f"{sign}{av:.0f}"
    return f"{sign}{av:.1f}"


def _wrap_words_exact(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: float,
    max_lines: int = 2,
) -> list[str]:
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned:
        return [""]
    words = cleaned.split(" ")
    lines: list[str] = []
    cur = ""
    i = 0
    while i < len(words):
        w = words[i]
        cand = w if not cur else f"{cur} {w}"
        if draw.textlength(cand, font=font) <= max_width:
            cur = cand
            i += 1
        else:
            if not cur:
                cur = w
                i += 1
            lines.append(cur)
            cur = ""
            if len(lines) == max_lines - 1:
                cur = " ".join(words[i:])
                break
    if cur:
        lines.append(cur)
    out: list[str] = []
    for ln in lines[:max_lines]:
        if draw.textlength(ln, font=font) <= max_width:
            out.append(ln)
        else:
            s = ln
            while len(s) > 2 and draw.textlength(s + "…", font=font) > max_width:
                s = s[:-1]
            out.append(s.rstrip() + "…")
    return out


def _nice_axis_bounds(vmin: float, vmax: float, ticks: int = 4) -> tuple[float, float, list[float]]:
    if abs(vmax - vmin) < 1e-9:
        if vmax == 0:
            return (0.0, 100.0, [0.0, 25.0, 50.0, 75.0, 100.0])
        pad = abs(vmax) * 0.2
        vmin = min(0.0, vmin - pad)
        vmax = max(0.0, vmax + pad)
    rng = vmax - vmin
    raw_step = rng / max(1, ticks)
    mag = 10.0 ** math.floor(math.log10(max(raw_step, 1e-12)))
    norm = raw_step / mag
    if norm <= 1.0:
        step = 1.0 * mag
    elif norm <= 2.0:
        step = 2.0 * mag
    elif norm <= 2.5:
        step = 2.5 * mag
    elif norm <= 5.0:
        step = 5.0 * mag
    else:
        step = 10.0 * mag
    lo = math.floor(vmin / step) * step
    hi = math.ceil(vmax / step) * step
    if vmin >= 0:
        lo = 0.0
    if vmax <= 0:
        hi = 0.0
    if hi <= lo:
        hi = lo + step
    vals: list[float] = []
    cur = lo
    while cur <= hi + step * 0.001 and len(vals) < 10:
        vals.append(round(cur, 6))
        cur += step
    return (lo, vals[-1] if vals else hi, vals)


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    color: tuple[int, int, int],
    width: int = 2,
    dash: int = 12,
    gap: int = 10,
) -> None:
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(dist, pos + dash)
        draw.line(
            [(x0 + ux * pos, y0 + uy * pos), (x0 + ux * end, y0 + uy * end)],
            fill=color,
            width=width,
        )
        pos += dash + gap


def _extract_chart_data(slide: DeckSlide) -> tuple[list[str], list[list[float]], list[bool], list[str]]:
    """Extract normalized labels, list-of-series arrays, is_total flags, and series names."""
    raw = [pt for pt in (slide.chart_series or []) if isinstance(pt, dict)]
    if not raw:
        return [], [], [], []

    labels: list[str] = []
    is_totals: list[bool] = []
    s1: list[float] = []
    s2: list[float] = []
    s3: list[float] = []
    has_s2 = False
    has_s3 = False
    dict_seg_keys: list[str] = []

    # Check if points carry a `segments` or `values` dict
    for pt in raw:
        segs = pt.get("segments") or pt.get("values")
        if isinstance(segs, dict):
            for k in segs.keys():
                if str(k) not in dict_seg_keys:
                    dict_seg_keys.append(str(k))

    def _to_f(x: Any) -> float:
        try:
            return float(x)
        except (ValueError, TypeError):
            return 0.0

    for pt in raw:
        lbl = str(pt.get("label") or pt.get("category") or pt.get("name") or "")[:44]
        labels.append(lbl)
        is_totals.append(bool(pt.get("is_total", False)))
        s1.append(_to_f(pt.get("value", 0.0)))
        sec = pt.get("secondary_value")
        if sec is None:
            sec = pt.get("value2")
        if sec is None:
            sec = pt.get("series2")
        if sec is None:
            sec = pt.get("target")
        if sec is not None:
            has_s2 = True
            s2.append(_to_f(sec))
        else:
            s2.append(0.0)
        ter = pt.get("tertiary_value")
        if ter is None:
            ter = pt.get("value3")
        if ter is not None:
            has_s3 = True
            s3.append(_to_f(ter))
        else:
            s3.append(0.0)

    if dict_seg_keys:
        series_list = [[_to_f((pt.get("segments") or pt.get("values") or {}).get(k, 0.0)) for pt in raw] for k in dict_seg_keys]
        names = [str(n) for n in (slide.series_names or [])]
        while len(names) < len(dict_seg_keys):
            names.append(dict_seg_keys[len(names)])
        return labels, series_list, is_totals, names

    series_list = [s1]
    if has_s2:
        series_list.append(s2)
    if has_s3:
        series_list.append(s3)

    names = [str(n) for n in (slide.series_names or [])]
    defaults = ["Primary", "Comparison", "Segment 3"]
    while len(names) < len(series_list):
        names.append(defaults[len(names)] if len(names) < len(defaults) else f"Series {len(names) + 1}")
    return labels, series_list, is_totals, names


def _build_series_palette(brand: tuple[int, int, int], dark: bool) -> list[tuple[int, int, int]]:
    if dark:
        return [
            brand,
            (96, 165, 250),   # sky-400
            (251, 191, 36),   # amber-400
            (167, 139, 250),  # violet-400
            (52, 211, 153),   # emerald-400
            (251, 113, 133),  # rose-400
            (148, 163, 184),  # slate-400
        ]
    return [
        brand,
        (30, 58, 138),    # deep navy
        (100, 116, 139),  # calm slate
        (217, 119, 6),    # amber-600
        (124, 58, 237),   # violet-600
        (225, 29, 72),    # rose-600
        (13, 148, 136),   # teal-600
    ]


def _is_highlight(label: str, highlight_label: str) -> bool:
    hl = (highlight_label or "").strip().lower()
    if not hl:
        return False
    lb = (label or "").strip().lower()
    return hl in lb or lb == hl


def render_consulting_chart_png(
    slide: DeckSlide,
    palette: dict[str, Any],
    width_px: int = 1440,
    height_px: int = 820,
) -> bytes:
    """Render a crisp 2x supersampled consulting-grade chart PNG for all 8 chart types."""
    tw = max(480, int(width_px))
    th = max(280, int(height_px))
    scale = 2
    W, H = tw * scale, th * scale

    bg = _norm_rgb(palette.get("card") or palette.get("bg") or palette.get("canvas"), (255, 255, 255))
    dark = _is_dark_rgb(bg)
    ink = _norm_rgb(palette.get("ink") or palette.get("text"), (248, 250, 252) if dark else (24, 24, 27))
    muted = _norm_rgb(palette.get("muted"), (148, 163, 184) if dark else (100, 116, 139))
    brand = _norm_rgb(palette.get("brand") or palette.get("accent"), (5, 150, 105))
    border = _norm_rgb(palette.get("border"), (51, 65, 85) if dark else (226, 232, 240))
    grid_col = _mix_rgb(bg, ink, 0.14 if dark else 0.09)
    calm_bar = (71, 85, 105) if dark else (186, 196, 210)
    emerald = (16, 185, 129) if dark else (5, 150, 105)
    rose = (244, 63, 94) if dark else (225, 29, 72)
    total_col = (203, 213, 225) if dark else (24, 24, 27)
    series_colors = _build_series_palette(brand, dark)
    if palette.get("series_colors") and isinstance(palette["series_colors"], list):
        custom = [_norm_rgb(c, brand) for c in palette["series_colors"]]
        if custom:
            series_colors = custom + series_colors

    img = Image.new("RGBA", (W, H), (*bg, 255))
    draw = ImageDraw.Draw(img)

    # Fonts
    f_title = _load_font(26 * scale, bold=True)
    f_sub = _load_font(15 * scale, bold=False)
    f_legend = _load_font(14 * scale, bold=True)
    f_axis = _load_font(14 * scale, bold=False)
    f_val = _load_font(14 * scale, bold=True)
    f_val_sm = _load_font(12 * scale, bold=True)
    f_hero = _load_font(38 * scale, bold=True)

    pad_l = 44 * scale
    pad_r = 44 * scale
    pad_t = 32 * scale
    pad_b = 34 * scale

    chart_title = (slide.chart_title or "").strip()
    chart_unit = (slide.chart_unit or "").strip()
    chart_fmt = (slide.chart_number_format or "").strip()
    hl_label = (slide.highlight_label or "").strip()
    ctype = (slide.chart_type or "bar").strip().lower()

    # Header (Chart Title + Unit)
    cursor_y = pad_t
    if chart_title:
        draw.text((pad_l, cursor_y), chart_title[:76], font=f_title, fill=ink)
        cursor_y += 36 * scale
    if chart_unit:
        draw.text((pad_l, cursor_y), chart_unit[:60], font=f_sub, fill=muted)
        cursor_y += 26 * scale
    elif chart_title:
        cursor_y += 10 * scale

    labels, series_list, is_totals, series_names = _extract_chart_data(slide)
    if not labels or not series_list:
        # Clean editorial placeholder graphic
        bx0, by0 = pad_l, cursor_y + 20 * scale
        bx1, by1 = W - pad_r, H - pad_b
        draw.rounded_rectangle((bx0, by0, bx1, by1), radius=16 * scale, fill=_mix_rgb(bg, ink, 0.04), outline=border, width=2 * scale)
        msg = "No chart series data"
        mw = draw.textlength(msg, font=f_title)
        draw.text(((bx0 + bx1 - mw) / 2, (by0 + by1) / 2 - 18 * scale), msg, font=f_title, fill=muted)
        final_img = img.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        final_img.save(buf, format="PNG", dpi=(144, 144), optimize=True)
        return buf.getvalue()

    def _draw_legend(names: list[str], colors: list[tuple[int, int, int]], y_top: float, markers: bool = False) -> float:
        x = pad_l
        for idx, nm in enumerate(names):
            col = colors[idx % len(colors)]
            lbl = nm[:28]
            tw_l = draw.textlength(lbl, font=f_legend)
            if markers:
                draw.line([(x, y_top + 10 * scale), (x + 26 * scale, y_top + 10 * scale)], fill=col, width=4 * scale)
                draw.ellipse((x + 8 * scale, y_top + 5 * scale, x + 18 * scale, y_top + 15 * scale), fill=bg, outline=col, width=3 * scale)
                x += 34 * scale
            else:
                draw.rounded_rectangle((x, y_top + 3 * scale, x + 18 * scale, y_top + 17 * scale), radius=4 * scale, fill=col)
                x += 26 * scale
            draw.text((x, y_top + 1 * scale), lbl, font=f_legend, fill=ink)
            x += tw_l + 30 * scale
        return y_top + 32 * scale

    # Legend when multi-series or waterfall
    if ctype == "waterfall":
        cursor_y = _draw_legend(
            ["Total / Baseline", "Increase (+)", "Decrease (-)"],
            [total_col, emerald, rose],
            cursor_y,
        )
        cursor_y += 10 * scale
    elif ctype in {"bar", "stacked_bar", "line", "area"} and len(series_list) > 1:
        cursor_y = _draw_legend(series_names[: len(series_list)], series_colors, cursor_y, markers=(ctype == "line"))
        cursor_y += 10 * scale
    elif ctype == "combo":
        c_names = [series_names[0], series_names[1] if len(series_names) > 1 else "Trend"]
        x = pad_l
        # Bar legend swatch
        draw.rounded_rectangle((x, cursor_y + 3 * scale, x + 18 * scale, cursor_y + 17 * scale), radius=4 * scale, fill=series_colors[0])
        x += 26 * scale
        draw.text((x, cursor_y + 1 * scale), c_names[0][:28], font=f_legend, fill=ink)
        x += draw.textlength(c_names[0][:28], font=f_legend) + 34 * scale
        # Line legend swatch
        line_c = series_colors[1]
        draw.line([(x, cursor_y + 10 * scale), (x + 28 * scale, cursor_y + 10 * scale)], fill=line_c, width=4 * scale)
        draw.ellipse((x + 9 * scale, cursor_y + 5 * scale, x + 19 * scale, cursor_y + 15 * scale), fill=bg, outline=line_c, width=3 * scale)
        x += 36 * scale
        draw.text((x, cursor_y + 1 * scale), c_names[1][:28], font=f_legend, fill=ink)
        cursor_y += 42 * scale
    else:
        cursor_y += 12 * scale

    n = len(labels)

    # -----------------------------------------------------------------------
    # 1. DONUT
    # -----------------------------------------------------------------------
    if ctype == "donut":
        vals = [max(0.0, v) for v in series_list[0]]
        total = sum(vals) or 1.0
        # Reserve right side for legend
        plot_top = cursor_y + 6 * scale
        plot_bot = H - pad_b - 6 * scale
        avail_h = plot_bot - plot_top
        ring_diam = min(avail_h * 0.90, (W - pad_l - pad_r) * 0.44)
        cx = pad_l + ring_diam * 0.56
        cy = (plot_top + plot_bot) / 2
        r_out = ring_diam / 2
        r_in = r_out * 0.59

        # Crisp slices starting at top (-90 deg)
        angle = -90.0
        for i, v in enumerate(vals):
            sweep = 360.0 * (v / total)
            if sweep <= 0.05:
                continue
            col = series_colors[i % len(series_colors)]
            if hl_label and not _is_highlight(labels[i], hl_label):
                col = _mix_rgb(col, calm_bar, 0.55)
            draw.pieslice(
                (cx - r_out, cy - r_out, cx + r_out, cy + r_out),
                start=angle,
                end=angle + sweep,
                fill=col,
                outline=bg,
                width=max(3, 3 * scale),
            )
            angle += sweep

        # Inner cutout hole
        draw.ellipse((cx - r_in, cy - r_in, cx + r_in, cy + r_in), fill=bg)

        # Center hero total / KPI
        hero_txt = (slide.key_metric_value or _fmt_chart_num(total, chart_unit, chart_fmt)).strip()
        hero_lbl = (slide.key_metric_label or chart_unit or "TOTAL").strip().upper()[:24]
        h_font = f_hero if len(hero_txt) <= 10 else _load_font(28 * scale, bold=True)
        hw = draw.textlength(hero_txt, font=h_font)
        draw.text((cx - hw / 2, cy - 28 * scale), hero_txt, font=h_font, fill=ink)
        lw = draw.textlength(hero_lbl, font=f_val_sm)
        draw.text((cx - lw / 2, cy + 18 * scale), hero_lbl, font=f_val_sm, fill=muted)

        # Right-side clean legend
        leg_x = cx + r_out + 62 * scale
        leg_w = W - pad_r - leg_x
        row_h = min(56 * scale, max(36 * scale, (avail_h * 0.92) / max(1, n)))
        leg_y = cy - (row_h * n) / 2
        for i in range(n):
            v = vals[i]
            pct = (v / total) * 100.0
            col = series_colors[i % len(series_colors)]
            if hl_label and not _is_highlight(labels[i], hl_label):
                col = _mix_rgb(col, calm_bar, 0.55)
            ry = leg_y + i * row_h
            draw.ellipse((leg_x, ry + 8 * scale, leg_x + 16 * scale, ry + 24 * scale), fill=col)
            lbl_lines = _wrap_words_exact(draw, labels[i], f_legend, leg_w - 175 * scale, max_lines=1)
            draw.text((leg_x + 26 * scale, ry + 6 * scale), lbl_lines[0], font=f_legend, fill=ink)
            val_s = f"{_fmt_chart_num(v, chart_unit, chart_fmt)}"
            pct_s = f"{pct:.1f}%"
            vw = draw.textlength(val_s, font=f_val)
            draw.text((W - pad_r - vw, ry + 2 * scale), val_s, font=f_val, fill=ink)
            pw = draw.textlength(pct_s, font=f_val_sm)
            draw.text((W - pad_r - pw, ry + 21 * scale), pct_s, font=f_val_sm, fill=muted)
            if i < n - 1:
                draw.line([(leg_x + 26 * scale, ry + row_h - 4 * scale), (W - pad_r, ry + row_h - 4 * scale)], fill=grid_col, width=max(1, scale))

    # -----------------------------------------------------------------------
    # 2. HORIZONTAL BAR
    # -----------------------------------------------------------------------
    elif ctype == "horizontal_bar":
        vals = series_list[0]
        # Sort descending unless it looks like a small ordered series with total
        pairs = list(zip(labels, vals))
        if not any(is_totals) and len(pairs) > 2:
            pairs.sort(key=lambda kv: kv[1], reverse=True)
        h_labels = [p[0] for p in pairs]
        h_vals = [p[1] for p in pairs]

        left_lbl_w = min(380 * scale, max(200 * scale, (W - pad_l - pad_r) * 0.28))
        right_val_w = 110 * scale
        px0 = pad_l + left_lbl_w
        px1 = W - pad_r - right_val_w
        py0 = cursor_y + 10 * scale
        py1 = H - pad_b - 36 * scale

        lo, hi, ticks = _nice_axis_bounds(min(0.0, min(h_vals)), max(0.0, max(h_vals)), ticks=4)
        span = max(hi - lo, 1e-9)

        # Vertical gridlines
        for t in ticks:
            tx = px0 + ((t - lo) / span) * (px1 - px0)
            _draw_dashed_line(draw, (tx, py0), (tx, py1), grid_col, width=max(1, scale), dash=8 * scale, gap=8 * scale)
            tl = _fmt_chart_num(t, chart_unit, chart_fmt)
            tw_t = draw.textlength(tl, font=f_axis)
            draw.text((tx - tw_t / 2, py1 + 10 * scale), tl, font=f_axis, fill=muted)

        zero_x = px0 + ((0.0 - lo) / span) * (px1 - px0)
        draw.line([(zero_x, py0), (zero_x, py1)], fill=border, width=2 * scale)

        slot_h = (py1 - py0) / max(1, n)
        bar_h = min(56 * scale, slot_h * 0.62)
        for i, (lbl, v) in enumerate(zip(h_labels, h_vals)):
            cy = py0 + (i + 0.5) * slot_h
            by0, by1 = cy - bar_h / 2, cy + bar_h / 2
            vx = px0 + ((v - lo) / span) * (px1 - px0)
            bx_a, bx_b = min(zero_x, vx), max(zero_x, vx)
            if hl_label:
                bar_col = brand if _is_highlight(lbl, hl_label) else calm_bar
            else:
                bar_col = brand if i == 0 and v >= 0 else (_mix_rgb(brand, calm_bar, 0.38 if i < 3 else 0.65) if v >= 0 else rose)
            if bx_b - bx_a > 2 * scale:
                draw.rounded_rectangle((bx_a, by0, bx_b, by1), radius=min(6 * scale, bar_h / 4), fill=bar_col)
            # Category label left
            llines = _wrap_words_exact(draw, lbl, f_axis, left_lbl_w - 20 * scale, max_lines=2)
            lh_total = len(llines) * 18 * scale
            ly = cy - lh_total / 2
            for ln in llines:
                lw = draw.textlength(ln, font=f_axis)
                draw.text((px0 - 16 * scale - lw, ly), ln, font=f_axis, fill=ink)
                ly += 18 * scale
            # Value label right of bar
            vs = _fmt_chart_num(v, chart_unit, chart_fmt)
            if v >= 0:
                draw.text((bx_b + 10 * scale, cy - 9 * scale), vs, font=f_val, fill=ink)
            else:
                vw = draw.textlength(vs, font=f_val)
                draw.text((bx_a - 10 * scale - vw, cy - 9 * scale), vs, font=f_val, fill=rose)

    # -----------------------------------------------------------------------
    # 3. BAR / STACKED BAR / COMBO / WATERFALL / LINE / AREA
    # -----------------------------------------------------------------------
    else:
        has_right_axis = ctype == "combo" and len(series_list) >= 2
        y_lbl_w = 108 * scale
        r_lbl_w = 96 * scale if has_right_axis else 12 * scale
        px0 = pad_l + y_lbl_w
        px1 = W - pad_r - r_lbl_w
        py0 = cursor_y + 22 * scale
        py1 = H - pad_b - 68 * scale
        plot_w = max(100, px1 - px0)
        plot_h = max(100, py1 - py0)

        # Compute primary Y bounds
        if ctype == "stacked_bar":
            pos_totals = [sum(max(0.0, s[i]) for s in series_list) for i in range(n)]
            neg_totals = [sum(min(0.0, s[i]) for s in series_list) for i in range(n)]
            vmin, vmax = min(0.0, min(neg_totals)), max(pos_totals) * 1.12
        elif ctype == "waterfall":
            wf_vals = series_list[0]
            wf_totals: list[bool] = []
            tot_kw = ("total", "baseline", "awal", "akhir", "target", "ending", "net", "saldo", "final", "opening", "closing")
            for i, (lb, flag) in enumerate(zip(labels, is_totals)):
                low = lb.lower()
                auto_tot = flag or (i in (0, n - 1) and any(k in low for k in tot_kw)) or (i == 0 and wf_vals[i] > 0)
                if i == n - 1 and any(k in low for k in tot_kw):
                    auto_tot = True
                wf_totals.append(auto_tot)
            # Compute floating intervals
            running = 0.0
            wf_boxes: list[tuple[float, float, float, bool]] = []  # (y_lo, y_hi, delta_or_val, is_total)
            extrema = [0.0]
            for i, v in enumerate(wf_vals):
                if wf_totals[i]:
                    wf_boxes.append((0.0, v, v, True))
                    running = v
                else:
                    nxt = running + v
                    wf_boxes.append((min(running, nxt), max(running, nxt), v, False))
                    running = nxt
                extrema.extend([wf_boxes[-1][0], wf_boxes[-1][1]])
            vmin, vmax = min(extrema), max(extrema) * 1.14
        elif ctype == "combo":
            vmin = min(0.0, min(series_list[0]))
            vmax = max(series_list[0]) * 1.16
        else:
            all_v = [v for s in series_list for v in s]
            vmin = min(0.0, min(all_v))
            vmax = max(all_v) * 1.14

        lo, hi, ticks = _nice_axis_bounds(vmin, vmax, ticks=4)
        span = max(hi - lo, 1e-9)

        def y_of(val: float) -> float:
            return py1 - ((val - lo) / span) * plot_h

        # Horizontal dashed gridlines & left Y ticks
        for t in ticks:
            ty = y_of(t)
            _draw_dashed_line(draw, (px0, ty), (px1, ty), grid_col, width=max(1, scale), dash=8 * scale, gap=8 * scale)
            tl = _fmt_chart_num(t, chart_unit, chart_fmt)
            tw_t = draw.textlength(tl, font=f_axis)
            draw.text((px0 - 14 * scale - tw_t, ty - 9 * scale), tl, font=f_axis, fill=muted)

        # Baseline
        zero_y = y_of(0.0)
        draw.line([(px0, zero_y), (px1, zero_y)], fill=border, width=2 * scale)

        slot_w = plot_w / max(1, n)

        # X-axis wrapped labels
        for i, lbl in enumerate(labels):
            cx = px0 + (i + 0.5) * slot_w
            xlines = _wrap_words_exact(draw, lbl, f_axis, slot_w * 0.92, max_lines=2)
            for li, xl in enumerate(xlines):
                xw = draw.textlength(xl, font=f_axis)
                draw.text((cx - xw / 2, py1 + 12 * scale + li * 19 * scale), xl, font=f_axis, fill=ink)

        # --- BAR (single or clustered multi-series) ---
        if ctype == "bar":
            m = len(series_list)
            group_w = min(slot_w * 0.70, (92 * m + 16) * scale)
            gap = 6 * scale if m > 1 else 0
            bw = max(14 * scale, (group_w - gap * (m - 1)) / m)
            val_font = f_val if n <= 8 and m == 1 else f_val_sm
            for i in range(n):
                cx = px0 + (i + 0.5) * slot_w
                gx0 = cx - group_w / 2
                for si, s in enumerate(series_list):
                    v = s[i]
                    bx0 = gx0 + si * (bw + gap)
                    bx1 = bx0 + bw
                    by_a = min(zero_y, y_of(v))
                    by_b = max(zero_y, y_of(v))
                    if m == 1 and hl_label:
                        col = brand if _is_highlight(labels[i], hl_label) else calm_bar
                    else:
                        col = series_colors[si % len(series_colors)]
                    if by_b - by_a > 1 * scale:
                        draw.rounded_rectangle((bx0, by_a, bx1, by_b), radius=min(6 * scale, bw / 5), fill=col)
                    vs = _fmt_chart_num(v, chart_unit, chart_fmt)
                    vw = draw.textlength(vs, font=val_font)
                    vy = by_a - 22 * scale if v >= 0 else by_b + 4 * scale
                    txt_col = ink if (m > 1 or not hl_label or _is_highlight(labels[i], hl_label)) else muted
                    draw.text((bx0 + (bw - vw) / 2, vy), vs, font=val_font, fill=txt_col)

        # --- STACKED BAR ---
        elif ctype == "stacked_bar":
            bw = min(slot_w * 0.58, 96 * scale)
            for i in range(n):
                cx = px0 + (i + 0.5) * slot_w
                bx0, bx1 = cx - bw / 2, cx + bw / 2
                acc_pos = 0.0
                acc_neg = 0.0
                for si, s in enumerate(series_list):
                    v = s[i]
                    col = series_colors[si % len(series_colors)]
                    if v >= 0:
                        y_bot = y_of(acc_pos)
                        acc_pos += v
                        y_top = y_of(acc_pos)
                        if y_bot - y_top > 1 * scale:
                            draw.rectangle((bx0, y_top, bx1, y_bot), fill=col)
                    else:
                        y_top = y_of(acc_neg)
                        acc_neg += v
                        y_bot = y_of(acc_neg)
                        if y_bot - y_top > 1 * scale:
                            draw.rectangle((bx0, y_top, bx1, y_bot), fill=col)
                # Total above stack
                tot_s = _fmt_chart_num(acc_pos, chart_unit, chart_fmt)
                tw_s = draw.textlength(tot_s, font=f_val)
                draw.text((cx - tw_s / 2, y_of(acc_pos) - 24 * scale), tot_s, font=f_val, fill=ink)

        # --- WATERFALL ---
        elif ctype == "waterfall":
            bw = min(slot_w * 0.60, 96 * scale)
            prev_end_y: float | None = None
            prev_bx1: float | None = None
            for i, (y_lo_v, y_hi_v, raw_v, is_tot) in enumerate(wf_boxes):
                cx = px0 + (i + 0.5) * slot_w
                bx0, bx1 = cx - bw / 2, cx + bw / 2
                by0, by1 = y_of(y_hi_v), y_of(y_lo_v)
                if is_tot:
                    col = total_col
                    lbl_s = _fmt_chart_num(raw_v, chart_unit, chart_fmt, signed=False)
                elif raw_v >= 0:
                    col = emerald
                    lbl_s = _fmt_chart_num(raw_v, chart_unit, chart_fmt, signed=True)
                else:
                    col = rose
                    lbl_s = _fmt_chart_num(raw_v, chart_unit, chart_fmt, signed=True)

                # Dashed connector from previous bar running level
                if prev_end_y is not None and prev_bx1 is not None:
                    _draw_dashed_line(draw, (prev_bx1, prev_end_y), (bx0, prev_end_y), muted, width=max(2, scale), dash=6 * scale, gap=6 * scale)

                if by1 - by0 < 4 * scale:
                    by0 = by1 - 4 * scale
                draw.rounded_rectangle((bx0, by0, bx1, by1), radius=min(5 * scale, bw / 6), fill=col)

                # Label positioning
                vw = draw.textlength(lbl_s, font=f_val_sm)
                if is_tot or raw_v >= 0:
                    draw.text((cx - vw / 2, by0 - 22 * scale), lbl_s, font=f_val_sm, fill=ink if is_tot else emerald)
                else:
                    draw.text((cx - vw / 2, by1 + 6 * scale), lbl_s, font=f_val_sm, fill=rose)

                # Next connector attaches to the ending running level
                if is_tot:
                    prev_end_y = y_of(raw_v)
                else:
                    prev_end_y = y_of(y_hi_v if raw_v >= 0 else y_lo_v)
                prev_bx1 = bx1

        # --- COMBO (bars + line on secondary right axis) ---
        elif ctype == "combo":
            bw = min(slot_w * 0.56, 88 * scale)
            s1 = series_list[0]
            for i, v in enumerate(s1):
                cx = px0 + (i + 0.5) * slot_w
                bx0, bx1 = cx - bw / 2, cx + bw / 2
                by_a, by_b = min(zero_y, y_of(v)), max(zero_y, y_of(v))
                bar_col = brand if (not hl_label or _is_highlight(labels[i], hl_label)) else calm_bar
                if by_b - by_a > 1 * scale:
                    draw.rounded_rectangle((bx0, by_a, bx1, by_b), radius=min(5 * scale, bw / 6), fill=bar_col)
                vs = _fmt_chart_num(v, chart_unit, chart_fmt)
                vw = draw.textlength(vs, font=f_val_sm)
                # Place bar value subtly inside/near top so it doesn't crowd line
                draw.text((cx - vw / 2, by_b - 22 * scale if (by_b - by_a) > 34 * scale else by_a - 22 * scale), vs, font=f_val_sm, fill=(255, 255, 255) if (by_b - by_a) > 34 * scale else ink)

            if len(series_list) >= 2:
                s2 = series_list[1]
                r_lo, r_hi, r_ticks = _nice_axis_bounds(min(s2) * 0.85 if min(s2) > 0 else min(s2), max(s2) * 1.18, ticks=4)
                r_span = max(r_hi - r_lo, 1e-9)
                line_c = series_colors[1]
                # Guess right-axis unit (% if values look like 0-120 percentages)
                sec_name_low = (series_names[1] if len(series_names) > 1 else "").lower()
                r_unit = "%" if ("%" in sec_name_low or "margin" in sec_name_low or "growth" in sec_name_low or "rate" in sec_name_low or "pct" in sec_name_low) else ""

                for rt in r_ticks:
                    ry = py1 - ((rt - r_lo) / r_span) * plot_h
                    rl = _fmt_chart_num(rt, r_unit)
                    draw.text((px1 + 12 * scale, ry - 9 * scale), rl, font=f_axis, fill=line_c)

                pts = [(px0 + (i + 0.5) * slot_w, py1 - ((s2[i] - r_lo) / r_span) * plot_h) for i in range(n)]
                if len(pts) >= 2:
                    draw.line(pts, fill=line_c, width=4 * scale, joint="curve")
                mr = 8 * scale
                for i, (mx, my) in enumerate(pts):
                    draw.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=bg, outline=line_c, width=4 * scale)
                    vs2 = _fmt_chart_num(s2[i], r_unit)
                    vw2 = draw.textlength(vs2, font=f_val_sm)
                    draw.text((mx - vw2 / 2, my - 26 * scale), vs2, font=f_val_sm, fill=line_c)

        # --- LINE / AREA ---
        else:
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            odraw = ImageDraw.Draw(overlay)
            xs = [px0 + (i + 0.5) * slot_w for i in range(n)]
            if n == 1:
                xs = [(px0 + px1) / 2]

            for si, s in enumerate(series_list):
                col = series_colors[si % len(series_colors)]
                pts = [(xs[i], y_of(s[i])) for i in range(n)]
                if ctype == "area" and len(pts) >= 2:
                    poly = [(pts[0][0], zero_y)] + pts + [(pts[-1][0], zero_y)]
                    alpha = 62 if si == 0 else 42
                    odraw.polygon(poly, fill=(col[0], col[1], col[2], alpha))
                if len(pts) >= 2:
                    odraw.line(pts, fill=(col[0], col[1], col[2], 255), width=4 * scale, joint="curve")
                mr = 7 * scale
                for i, (mx, my) in enumerate(pts):
                    odraw.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(*bg, 255), outline=(*col, 255), width=3 * scale)
                    if len(series_list) == 1 or i in (0, n - 1) or n <= 6:
                        vs = _fmt_chart_num(s[i], chart_unit, chart_fmt)
                        vw = draw.textlength(vs, font=f_val_sm)
                        y_off = -26 * scale if si % 2 == 0 else 12 * scale
                        odraw.text((mx - vw / 2, my + y_off), vs, font=f_val_sm, fill=(*col, 255) if len(series_list) > 1 else (*ink, 255))

            img = Image.alpha_composite(img, overlay)

    final_img = img.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    final_img.save(buf, format="PNG", dpi=(144, 144), optimize=True)
    return buf.getvalue()
