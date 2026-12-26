"""Chronicle/Apple-Grade Visual Asset & AI Illustration Engine for DeckArchitect v3.0.

Provides:
1. `build_cinematic_image_prompt` — executive prompt engineering for all 5 `VisualStyleType`s
   with zero text/watermark/AI-slop rules and brand accent harmony.
2. 18 curated high-res procedural cinematic artworks (6 categories × 3 unique compositions),
   supersampled with numpy + Pillow (smooth atmospheric gradients, dithering, radial blooms,
   isometric glass prisms, dashed orbital arcs, glowing constellations), cached in memory +
   `backend/asset_cache/` (100% offline & Rp 0!).
3. `generate_or_render_slide_visual` — tries live BYOK AI image generation when requested and
   configured, with seamless fallback to a brand-tinted bespoke 1280×720 procedural artwork.
4. Persistent per-user Asset Library backed by SQLite (`user_assets` table in
   `get_settings().storage_db_path`) + `backend/user_assets/` file store.
"""

from __future__ import annotations

import base64
import colorsys
import hashlib
import io
import json
import math
import re
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.core.config import get_settings
from app.core.llm_provider import LiveLLMClient

# Version bump invalidates disk cache when rendering aesthetics improve.
_ASSET_CACHE_VERSION = "v3_1"
_MEM_CACHE: dict[str, str] = {}
_CACHE_LOCK = threading.Lock()

# Curated editorial style guidance for live AI image models.
_STYLE_DIRECTIONS: dict[str, str] = {
    "cinematic_photo": (
        "ultra-clean architectural editorial photography, medium-format Leica look, "
        "dramatic directional natural light streaming across brushed steel, dark stone, "
        "and warm glass surfaces, shallow depth of field, calm negative space on the left "
        "third for clean headline overlay, restrained luxury color grading, subtle atmospheric haze"
    ),
    "editorial_3d": (
        "minimalist museum-grade 3D architectural render, translucent smoked glass monoliths, "
        "anodized aluminum edges, matte porcelain and brushed brass micro-accents, soft global "
        "illumination studio lighting, refined isometric composition, Apple Keynote industrial design aesthetic"
    ),
    "architectural_blueprint": (
        "refined executive architectural technical drawing, ultra-fine hairline elevation lines, "
        "precision drafting grid, subtle isometric cutaway planes, crisp geometric proportions, "
        "matte slate drafting surface with restrained accent callout lines, Swiss grid elegance"
    ),
    "abstract_silk": (
        "serene sculptural abstract glass-and-silk light ribbon composition, layered translucent "
        "folds catching soft rim light, refined fluid geometry, deep obsidian or ivory canvas, "
        "quiet depth, calm negative space suited for a McKinsey or Chronicle cover slide"
    ),
    "flat_vector": (
        "modern Swiss-editorial geometric illustration, crisp matte vector planes, balanced "
        "asymmetric composition, subtle layered paper shadows, minimal iconic architectural forms, "
        "strict two-tone neutral palette with a single restrained brand accent"
    ),
}

_NEGATIVE_RULES = (
    "Strictly NO embedded text, NO words, NO letters, NO numbers, NO watermarks, NO logos, "
    "NO gibberish signage, NO UI screenshots, NO handshakes or cheesy stock-photo people smiling at laptops, "
    "NO neon purple or magenta cyberpunk glow, NO lens flare clutter, NO distorted faces or hands."
)


@dataclass(frozen=True)
class _BuiltinAssetSpec:
    asset_id: str
    title: str
    category: str
    composition: str
    style: str
    accent_hex: str
    secondary_hex: str
    dark_mode: bool
    tags: tuple[str, ...]
    seed: int


BUILTIN_ASSET_SPECS: tuple[_BuiltinAssetSpec, ...] = (
    # 1. Cloud & AI Infrastructure
    _BuiltinAssetSpec(
        "cloud-isometric-monolith",
        "Isometric Server Monolith",
        "Cloud & AI Infrastructure",
        "isometric_monolith",
        "editorial_3d",
        "#10B981",
        "#38BDF8",
        True,
        ("cloud", "server", "datacenter", "infrastructure", "compute", "rack", "ai"),
        101,
    ),
    _BuiltinAssetSpec(
        "cloud-neural-lattice",
        "Neural Lattice Horizon",
        "Cloud & AI Infrastructure",
        "neural_lattice",
        "cinematic_photo",
        "#34D399",
        "#60A5FA",
        True,
        ("ai", "neural", "llm", "gpu", "model", "machine learning", "platform"),
        102,
    ),
    _BuiltinAssetSpec(
        "cloud-sovereign-vault",
        "Sovereign DC Vault",
        "Cloud & AI Infrastructure",
        "sovereign_vault",
        "architectural_blueprint",
        "#059669",
        "#CBD5E1",
        True,
        ("sovereign", "data center", "tier iv", "cloud", "storage", "compliance", "indonesia"),
        103,
    ),
    # 2. Executive Strategy & Boardroom
    _BuiltinAssetSpec(
        "exec-glass-atrium",
        "Architectural Glass Atrium",
        "Executive Strategy & Boardroom",
        "glass_atrium",
        "cinematic_photo",
        "#D4AF37",
        "#94A3B8",
        True,
        ("executive", "board", "strategy", "vision", "leadership", "headquarters", "architecture"),
        201,
    ),
    _BuiltinAssetSpec(
        "exec-horizon-bridge",
        "Horizon Bridge Geometry",
        "Executive Strategy & Boardroom",
        "horizon_bridge",
        "abstract_silk",
        "#C8A24A",
        "#E2E8F0",
        False,
        ("transformation", "roadmap", "bridge", "alignment", "future", "milestone", "strategy"),
        202,
    ),
    _BuiltinAssetSpec(
        "exec-decision-compass",
        "Decision Compass Light",
        "Executive Strategy & Boardroom",
        "decision_compass",
        "editorial_3d",
        "#C9A35B",
        "#38BDF8",
        True,
        ("decision", "governance", "priorities", "compass", "objective", "steering", "c-level"),
        203,
    ),
    # 3. Cybersecurity & Zero Trust
    _BuiltinAssetSpec(
        "cyber-concentric-shield",
        "Concentric Shield Rings",
        "Cybersecurity & Zero Trust",
        "concentric_shield",
        "editorial_3d",
        "#2DD4BF",
        "#60A5FA",
        True,
        ("security", "zero trust", "shield", "cyber", "defense", "soc", "firewall"),
        301,
    ),
    _BuiltinAssetSpec(
        "cyber-prism-barrier",
        "Encrypted Prism Barrier",
        "Cybersecurity & Zero Trust",
        "prism_barrier",
        "cinematic_photo",
        "#38BDF8",
        "#10B981",
        True,
        ("encryption", "privacy", "uu pdp", "compliance", "iam", "identity", "vault"),
        302,
    ),
    _BuiltinAssetSpec(
        "cyber-sentinel-radar",
        "Sentinel Radar Grid",
        "Cybersecurity & Zero Trust",
        "sentinel_radar",
        "architectural_blueprint",
        "#14B8A6",
        "#F59E0B",
        True,
        ("radar", "monitoring", "siem", "threat", "detection", "audit", "resilience"),
        303,
    ),
    # 4. Telecom & Connectivity Grid
    _BuiltinAssetSpec(
        "telco-archipelago-arcs",
        "Archipelago Fiber Arcs",
        "Telecom & Connectivity Grid",
        "archipelago_arcs",
        "cinematic_photo",
        "#3B82F6",
        "#10B981",
        True,
        ("telecom", "fiber", "network", "connectivity", "backbone", "archipelago", "indonesia"),
        401,
    ),
    _BuiltinAssetSpec(
        "telco-mesh-nodes",
        "Low-Latency Mesh Nodes",
        "Telecom & Connectivity Grid",
        "mesh_nodes",
        "editorial_3d",
        "#0EA5E9",
        "#34D399",
        True,
        ("sd-wan", "mesh", "latency", "edge", "5g", "mpls", "bandwidth", "routing"),
        402,
    ),
    _BuiltinAssetSpec(
        "telco-tower-dusk",
        "Tower Signal Dusk",
        "Telecom & Connectivity Grid",
        "tower_dusk",
        "abstract_silk",
        "#60A5FA",
        "#F59E0B",
        True,
        ("signal", "wireless", "tower", "spectrum", "coverage", "carrier", "telecom"),
        403,
    ),
    # 5. Financial Growth & Analytics
    _BuiltinAssetSpec(
        "fin-ascending-columns",
        "Ascending Glass Columns",
        "Financial Growth & Analytics",
        "ascending_columns",
        "editorial_3d",
        "#10B981",
        "#D4AF37",
        True,
        ("finance", "growth", "revenue", "ebitda", "margin", "profit", "roi", "chart"),
        501,
    ),
    _BuiltinAssetSpec(
        "fin-market-waves",
        "Precision Market Waves",
        "Financial Growth & Analytics",
        "market_waves",
        "abstract_silk",
        "#059669",
        "#0EA5E9",
        False,
        ("analytics", "forecast", "market", "trend", "data", "kpi", "performance"),
        502,
    ),
    _BuiltinAssetSpec(
        "fin-compounding-terraces",
        "Compounding Terraces",
        "Financial Growth & Analytics",
        "compounding_terraces",
        "flat_vector",
        "#C86446",
        "#D4AF37",
        False,
        ("compounding", "investment", "capital", "tco", "savings", "value", "banking"),
        503,
    ),
    # 6. Industrial & Smart Operations
    _BuiltinAssetSpec(
        "ind-automated-grid",
        "Automated Plant Grid",
        "Industrial & Smart Operations",
        "automated_grid",
        "architectural_blueprint",
        "#F59E0B",
        "#38BDF8",
        True,
        ("industrial", "factory", "automation", "manufacturing", "iot", "scada", "ot"),
        601,
    ),
    _BuiltinAssetSpec(
        "ind-digital-twin",
        "Digital Twin Isometric",
        "Industrial & Smart Operations",
        "digital_twin",
        "editorial_3d",
        "#38BDF8",
        "#10B981",
        True,
        ("digital twin", "energy", "smart city", "operations", "simulation", "mining", "oil"),
        602,
    ),
    _BuiltinAssetSpec(
        "ind-supply-orbit",
        "Supply Chain Orbit",
        "Industrial & Smart Operations",
        "supply_orbit",
        "abstract_silk",
        "#C97A40",
        "#14B8A6",
        True,
        ("supply chain", "logistics", "fleet", "distribution", "warehouse", "global", "orbit"),
        603,
    ),
)

_BUILTIN_BY_ID: dict[str, _BuiltinAssetSpec] = {spec.asset_id: spec for spec in BUILTIN_ASSET_SPECS}


# ==============================================================================
# COLOR & PATH HELPERS
# ==============================================================================
def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _asset_cache_dir() -> Path:
    d = get_settings().storage_db_path.parent / "asset_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _user_assets_dir() -> Path:
    d = get_settings().storage_db_path.parent / "user_assets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _normalize_hex(raw: str, fallback: str = "#059669") -> str:
    cleaned = (raw or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", cleaned):
        cleaned = "".join(ch * 2 for ch in cleaned)
    if re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        return f"#{cleaned.upper()}"
    return fallback.upper()


def _hex_to_rgb(hex_color: str, fallback: str = "#059669") -> tuple[int, int, int]:
    h = _normalize_hex(hex_color, fallback).lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{max(0, min(255, int(rgb[0]))):02X}{max(0, min(255, int(rgb[1]))):02X}{max(0, min(255, int(rgb[2]))):02X}"


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, float(t)))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def _rgba(rgb: tuple[int, int, int], alpha: float | int) -> tuple[int, int, int, int]:
    a = int(round(alpha * 255)) if isinstance(alpha, float) and 0.0 <= alpha <= 1.0 else int(alpha)
    return (int(rgb[0]), int(rgb[1]), int(rgb[2]), max(0, min(255, a)))


def _derive_harmony(brand_hex: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Derive a tasteful primary + secondary accent from brand_hex, avoiding neon magenta slop."""
    rgb = _hex_to_rgb(brand_hex)
    r, g, b = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    s_clean = min(0.76, max(0.28, s))
    v_clean = min(0.92, max(0.45, v))
    p_rgb = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h, s_clean, v_clean))

    # Analogous cool/warm shift (keep away from purple slop zone ~0.72..0.86)
    h2 = (h + 0.11) % 1.0
    if 0.72 <= h2 <= 0.86:
        h2 = (h - 0.12) % 1.0
    s2 = min(0.58, max(0.20, s_clean * 0.72))
    v2 = min(0.95, max(0.55, v_clean * 1.05))
    s_rgb = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h2, s2, v2))
    return p_rgb, s_rgb


def _describe_hex_mood(hex_color: str) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if s < 0.14:
        return "architectural graphite and warm silver monochrome"
    deg = h * 360.0
    if deg < 28 or deg >= 340:
        return "muted terracotta and warm bronze"
    if deg < 55:
        return "champagne gold and warm amber"
    if deg < 85:
        return "olive brass and architectural stone"
    if deg < 175:
        return "deep emerald and brushed sage"
    if deg < 210:
        return "mineral teal and glacier glass"
    if deg < 260:
        return "midnight cobalt and steel slate"
    return "muted graphite-indigo and cool silver"


# ==============================================================================
# PROMPT ENGINEERING
# ==============================================================================
def build_cinematic_image_prompt(
    topic: str,
    style: str = "cinematic_photo",
    customer_industry: str = "",
    brand_hex: str = "#059669",
) -> str:
    """Build an executive, zero-text, zero-slop prompt tailored for presentation hero imagery."""
    clean_topic = re.sub(r"\s+", " ", (topic or "enterprise strategic transformation").strip())[:240]
    clean_industry = re.sub(r"\s+", " ", (customer_industry or "").strip())[:80]
    style_key = style if style in _STYLE_DIRECTIONS else "cinematic_photo"
    style_dir = _STYLE_DIRECTIONS[style_key]
    palette_mood = _describe_hex_mood(_normalize_hex(brand_hex))

    context_clause = f" tailored subtly for the {clean_industry} sector" if clean_industry else ""
    return (
        f"Executive keynote hero visual representing: {clean_topic}{context_clause}. "
        f"Art direction: {style_dir}. "
        f"Color harmony: deep architectural neutrals (obsidian, slate, warm stone, or alabaster) "
        f"with restrained accents in {palette_mood} ({_normalize_hex(brand_hex)}). "
        f"Composition: balanced 16:9 widescreen framing, intentional depth of field, calm uncluttered "
        f"negative space for crisp typography overlay, museum-grade polish. "
        f"{_NEGATIVE_RULES}"
    )


# ==============================================================================
# HIGH-RES NUMPY + PILLOW CINEMATIC RENDERER
# ==============================================================================
def _make_base_canvas(
    width: int,
    height: int,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    dark_mode: bool,
    style: str,
    seed: int,
) -> Image.Image:
    """Generate a smooth, dithered, multi-stop atmospheric background with refined light blooms."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    u = xx / float(max(1, width - 1))
    v = yy / float(max(1, height - 1))

    if dark_mode:
        if style == "architectural_blueprint":
            c_top = np.array(_mix((8, 17, 29), accent, 0.08), dtype=np.float32)
            c_bot = np.array(_mix((5, 11, 20), secondary, 0.05), dtype=np.float32)
        elif style == "abstract_silk":
            c_top = np.array(_mix((10, 13, 19), accent, 0.06), dtype=np.float32)
            c_bot = np.array(_mix((5, 7, 11), secondary, 0.04), dtype=np.float32)
        else:
            c_top = np.array(_mix((9, 13, 22), accent, 0.07), dtype=np.float32)
            c_bot = np.array(_mix((6, 9, 15), (14, 19, 28), 0.55), dtype=np.float32)
    else:
        if style == "flat_vector":
            c_top = np.array(_mix((249, 247, 243), accent, 0.035), dtype=np.float32)
            c_bot = np.array(_mix((237, 234, 228), secondary, 0.04), dtype=np.float32)
        else:
            c_top = np.array(_mix((247, 246, 242), accent, 0.03), dtype=np.float32)
            c_bot = np.array(_mix((228, 232, 236), secondary, 0.06), dtype=np.float32)

    diag = np.clip(0.58 * u + 0.42 * v, 0.0, 1.0)[..., None]
    rgb = c_top * (1.0 - diag) + c_bot * diag

    # Primary key light bloom (off-center right/upper so left third stays calm for text)
    bx1 = float(rng.uniform(0.56, 0.84))
    by1 = float(rng.uniform(0.16, 0.48))
    d1 = ((u - bx1) / 0.52) ** 2 + ((v - by1) / 0.62) ** 2
    bloom1 = np.exp(-d1 * 1.95)[..., None]
    strength1 = 0.34 if dark_mode else 0.16
    rgb += (np.array(accent, dtype=np.float32) - (0.0 if dark_mode else 255.0)) * bloom1 * (strength1 if dark_mode else -0.09)
    if not dark_mode:
        rgb = rgb * (1.0 - bloom1 * 0.12) + np.array(accent, dtype=np.float32) * (bloom1 * 0.12)

    # Secondary cool/warm fill bloom
    bx2 = float(rng.uniform(0.14, 0.42))
    by2 = float(rng.uniform(0.62, 0.90))
    d2 = ((u - bx2) / 0.55) ** 2 + ((v - by2) / 0.55) ** 2
    bloom2 = np.exp(-d2 * 2.1)[..., None]
    if dark_mode:
        rgb += np.array(secondary, dtype=np.float32) * bloom2 * 0.16
    else:
        rgb = rgb * (1.0 - bloom2 * 0.08) + np.array(secondary, dtype=np.float32) * (bloom2 * 0.08)

    # Subtle diagonal architectural rim light shaft
    if style in ("cinematic_photo", "editorial_3d", "abstract_silk"):
        band = np.exp(-(((u * 0.82 - v * 0.48) - float(rng.uniform(0.16, 0.34))) / 0.11) ** 2)
        fade = np.clip(1.0 - v * 0.72, 0.0, 1.0)
        shaft = (band * fade)[..., None]
        if dark_mode:
            rgb += np.array(_mix(accent, (255, 255, 255), 0.55), dtype=np.float32) * shaft * 0.085
        else:
            rgb += np.array((255, 255, 255), dtype=np.float32) * shaft * 0.22

    # Gentle edge vignette
    vx = (u - 0.52) / 0.68
    vy = (v - 0.48) / 0.68
    vig = np.clip(1.0 - 0.28 * (vx * vx + vy * vy), 0.62, 1.0)[..., None] if dark_mode else np.clip(1.0 - 0.06 * (vx * vx + vy * vy), 0.90, 1.0)[..., None]
    rgb *= vig

    # Fine micro film-grain dithering (eliminates 8-bit gradient banding)
    noise = rng.normal(0.0, 1.15 if dark_mode else 0.7, size=(height, width, 1)).astype(np.float32)
    rgb = np.clip(rgb + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB").convert("RGBA")


def _draw_iso_prism(
    draw: ImageDraw.ImageDraw,
    cx: float,
    base_y: float,
    rx: float,
    ry: float,
    h: float,
    accent: tuple[int, int, int],
    dark_mode: bool,
    glass_alpha: float = 0.22,
    lit: bool = False,
) -> None:
    """Draw a sleek faceted isometric glass monolith with specular top rim."""
    top_y = base_y - h
    top = [(cx, top_y - ry), (cx + rx, top_y), (cx, top_y + ry), (cx - rx, top_y)]
    left = [(cx - rx, top_y), (cx, top_y + ry), (cx, base_y + ry), (cx - rx, base_y)]
    right = [(cx + rx, top_y), (cx, top_y + ry), (cx, base_y + ry), (cx + rx, base_y)]

    if dark_mode:
        c_top = _mix((28, 38, 52), accent, 0.48 if lit else 0.22)
        c_left = _mix((14, 21, 32), accent, 0.24 if lit else 0.10)
        c_right = _mix((9, 14, 22), accent, 0.12 if lit else 0.04)
        edge_top = _rgba(_mix(accent, (255, 255, 255), 0.58), 0.72 if lit else 0.36)
        edge_side = _rgba(_mix(accent, (255, 255, 255), 0.35), 0.28 if lit else 0.14)
        a_top = min(0.92, glass_alpha + (0.38 if lit else 0.22))
        a_left = min(0.88, glass_alpha + (0.32 if lit else 0.18))
        a_right = min(0.88, glass_alpha + (0.30 if lit else 0.18))
    else:
        c_top = _mix((252, 252, 253), accent, 0.26 if lit else 0.10)
        c_left = _mix((226, 232, 238), accent, 0.18 if lit else 0.06)
        c_right = _mix((202, 210, 220), accent, 0.10 if lit else 0.04)
        edge_top = _rgba((255, 255, 255), 0.85)
        edge_side = _rgba(_mix((100, 116, 139), accent, 0.4), 0.28 if lit else 0.18)
        a_top, a_left, a_right = 0.90, 0.86, 0.82

    draw.polygon(left, fill=_rgba(c_left, a_left), outline=edge_side)
    draw.polygon(right, fill=_rgba(c_right, a_right), outline=edge_side)
    draw.polygon(top, fill=_rgba(c_top, a_top), outline=edge_top)
    # Crisp inner specular line along front ridge
    draw.line([(cx, top_y + ry), (cx, base_y + ry)], fill=edge_top if lit else edge_side, width=2)


def _draw_glow_dot(
    glow_layer: Image.Image,
    x: float,
    y: float,
    r: float,
    color: tuple[int, int, int],
    intensity: float = 0.9,
) -> None:
    d = ImageDraw.Draw(glow_layer)
    d.ellipse([x - r * 3.2, y - r * 3.2, x + r * 3.2, y + r * 3.2], fill=_rgba(color, 0.16 * intensity))
    d.ellipse([x - r * 1.6, y - r * 1.6, x + r * 1.6, y + r * 1.6], fill=_rgba(color, 0.40 * intensity))
    core = _mix(color, (255, 255, 255), 0.72)
    d.ellipse([x - r * 0.7, y - r * 0.7, x + r * 0.7, y + r * 0.7], fill=_rgba(core, 0.95 * intensity))


def _draw_dashed_ellipse(
    draw: ImageDraw.ImageDraw,
    bbox: tuple[float, float, float, float],
    color: tuple[int, int, int, int],
    width: int = 2,
    dash_deg: float = 7.0,
    gap_deg: float = 6.0,
) -> None:
    angle = 0.0
    while angle < 360.0:
        draw.arc(bbox, start=angle, end=min(360.0, angle + dash_deg), fill=color, width=width)
        angle += dash_deg + gap_deg


def _draw_perspective_grid(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    horizon_y: float,
    color: tuple[int, int, int],
    dark_mode: bool,
    cols: int = 16,
    rows: int = 11,
) -> None:
    vp_x = w * 0.62
    alpha_max = 0.18 if dark_mode else 0.14
    for i in range(-cols // 2, cols // 2 + 1):
        bx = w * 0.5 + i * (w * 0.115)
        draw.line([(vp_x + (bx - vp_x) * 0.04, horizon_y), (bx, h + 10)], fill=_rgba(color, alpha_max * 0.72), width=1)
    for r in range(1, rows + 1):
        t = (r / float(rows)) ** 2.15
        y = horizon_y + (h - horizon_y) * t
        draw.line([(0, y), (w, y)], fill=_rgba(color, alpha_max * (0.28 + 0.72 * t)), width=1)


def _draw_blueprint_frame(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    accent: tuple[int, int, int],
    dark_mode: bool,
) -> None:
    grid_c = _mix((200, 220, 240), accent, 0.25) if dark_mode else _mix((71, 85, 105), accent, 0.2)
    step = 64
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=_rgba(grid_c, 0.055 if dark_mode else 0.06), width=1)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=_rgba(grid_c, 0.055 if dark_mode else 0.06), width=1)
    # Corner registration crosshairs
    pad = 42
    arm = 18
    cc = _rgba(_mix(accent, (255, 255, 255), 0.35), 0.42)
    for cx, cy in ((pad, pad), (w - pad, pad), (pad, h - pad), (w - pad, h - pad)):
        draw.line([(cx - arm, cy), (cx + arm, cy)], fill=cc, width=2)
        draw.line([(cx, cy - arm), (cx, cy + arm)], fill=cc, width=2)


def _draw_silk_waves(
    canvas: Image.Image,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    dark_mode: bool,
    seed: int,
    layers: int = 5,
    base_y_ratio: float = 0.60,
    amplitude: float = 85.0,
) -> None:
    w, h = canvas.size
    rng = np.random.default_rng(seed)
    xs = np.linspace(0, w, 160)
    for i in range(layers):
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        phase = float(rng.uniform(0.0, math.tau))
        freq = float(rng.uniform(1.15, 2.05))
        y_off = h * (base_y_ratio + (i - layers * 0.45) * 0.07)
        amp = amplitude * (0.72 + 0.14 * i)
        pts = [
            (float(x), float(y_off + math.sin((x / w) * math.tau * freq + phase) * amp + math.cos((x / w) * math.pi + i) * amp * 0.32))
            for x in xs
        ]
        tone = _mix(accent, secondary, i / float(max(1, layers - 1)))
        poly = pts + [(float(w), float(h)), (0.0, float(h))]
        fill_alpha = (0.08 + 0.025 * i) if dark_mode else (0.06 + 0.02 * i)
        d.polygon(poly, fill=_rgba(tone, fill_alpha))
        rim_c = _mix(tone, (255, 255, 255), 0.48 if dark_mode else 0.18)
        d.line(pts, fill=_rgba(rim_c, 0.36 if dark_mode else 0.28), width=2)
        canvas.alpha_composite(overlay)


def _draw_frosted_panel(
    canvas: Image.Image,
    rect: tuple[int, int, int, int],
    radius: int,
    accent: tuple[int, int, int],
    dark_mode: bool,
) -> None:
    x0, y0, x1, y1 = rect
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    fill = _rgba(_mix((22, 30, 44), accent, 0.06), 0.32) if dark_mode else _rgba((255, 255, 255), 0.56)
    border = _rgba(_mix(accent, (255, 255, 255), 0.55), 0.22) if dark_mode else _rgba((148, 163, 184), 0.30)
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=border, width=2)
    # Minimal subtle metric placeholder bars inside glass panel (no fake text!)
    bar_c = _rgba(_mix((255, 255, 255), accent, 0.5), 0.20 if dark_mode else 0.18)
    bw = x1 - x0
    d.rounded_rectangle([x0 + 26, y0 + 26, x0 + 26 + int(bw * 0.28), y0 + 34], radius=4, fill=_rgba(accent, 0.58))
    d.rounded_rectangle([x0 + 26, y0 + 48, x0 + 26 + int(bw * 0.62), y0 + 54], radius=3, fill=bar_c)
    d.rounded_rectangle([x0 + 26, y0 + 64, x0 + 26 + int(bw * 0.44), y0 + 70], radius=3, fill=bar_c)
    canvas.alpha_composite(overlay)


# ==============================================================================
# 18 UNIQUE EDITORIAL COMPOSITIONS
# ==============================================================================
def _render_composition(
    composition: str,
    width: int,
    height: int,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    dark_mode: bool,
    style: str,
    seed: int,
) -> Image.Image:
    rng = np.random.default_rng(seed)
    canvas = _make_base_canvas(width, height, accent, secondary, dark_mode, style, seed)
    fx = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(fx)
    line_base = (226, 232, 240) if dark_mode else (51, 65, 85)

    if style == "architectural_blueprint":
        _draw_blueprint_frame(draw, width, height, accent, dark_mode)

    if composition == "isometric_monolith":
        _draw_perspective_grid(draw, width, height, height * 0.54, line_base, dark_mode, 14, 9)
        base_cx, base_cy = width * 0.67, height * 0.72
        layout = [
            (-2.0, -1.0, 150, False), (-1.0, -1.0, 235, False), (0.0, -1.0, 310, True), (1.0, -1.0, 195, False),
            (-1.5, 0.0, 195, False), (-0.5, 0.0, 360, True), (0.5, 0.0, 265, False), (1.5, 0.0, 150, False),
            (-0.5, 1.0, 145, False), (0.5, 1.0, 225, True),
        ]
        rx, ry = width * 0.044, width * 0.025
        for gx, gy, hh, lit in sorted(layout, key=lambda t: t[1]):
            px = base_cx + (gx - gy * 0.15) * rx * 2.15
            py = base_cy + gy * ry * 2.15
            _draw_iso_prism(draw, px, py, rx, ry, hh * (height / 900.0), accent, dark_mode, 0.30, lit=lit)
            if lit:
                _draw_glow_dot(glow, px, py - hh * (height / 900.0), 8, accent, 0.85)
        _draw_frosted_panel(canvas, (int(width * 0.07), int(height * 0.66), int(width * 0.31), int(height * 0.81)), 18, accent, dark_mode)

    elif composition == "neural_lattice":
        nodes: list[tuple[float, float, float]] = []
        for _ in range(38):
            nx = float(rng.uniform(width * 0.28, width * 0.96))
            ny = float(rng.uniform(height * 0.10, height * 0.88))
            nr = float(rng.uniform(4.0, 11.0))
            nodes.append((nx, ny, nr))
        for i, (x1, y1, _) in enumerate(nodes):
            dists = sorted(
                ((math.hypot(x1 - x2, y1 - y2), j) for j, (x2, y2, _) in enumerate(nodes) if j != i),
                key=lambda t: t[0],
            )
            for dist, j in dists[:3]:
                if dist < width * 0.24:
                    x2, y2, _ = nodes[j]
                    alpha = (1.0 - dist / (width * 0.24)) * (0.42 if dark_mode else 0.30)
                    col = _mix(accent, secondary, (i + j) % 5 / 4.0)
                    draw.line([(x1, y1), (x2, y2)], fill=_rgba(col, alpha), width=2)
        for i, (nx, ny, nr) in enumerate(nodes):
            c = accent if i % 3 != 0 else secondary
            _draw_glow_dot(glow, nx, ny, nr, c, 0.95 if nr > 8 else 0.65)
        # Subtle sweeping horizon curve
        pts = [(x, height * 0.78 - math.sin(x / width * math.pi) * height * 0.16) for x in np.linspace(0, width, 120)]
        draw.line(pts, fill=_rgba(_mix(accent, (255, 255, 255), 0.4), 0.24), width=2)

    elif composition == "sovereign_vault":
        cx, cy = width * 0.66, height * 0.50
        for layer, (rad, alpha, dashed) in enumerate(((110, 0.65, False), (185, 0.45, True), (265, 0.35, False), (355, 0.22, True))):
            r_px = rad * (height / 900.0)
            bbox = (cx - r_px, cy - r_px, cx + r_px, cy + r_px)
            col = _rgba(accent if layer % 2 == 0 else secondary, alpha)
            if dashed:
                _draw_dashed_ellipse(draw, bbox, col, width=3, dash_deg=10, gap_deg=7)
            else:
                draw.ellipse(bbox, outline=col, width=2)
        # Inner hexagonal vault monolith
        hex_r = 76 * (height / 900.0)
        hex_pts = [(cx + math.cos(math.radians(60 * k - 30)) * hex_r, cy + math.sin(math.radians(60 * k - 30)) * hex_r) for k in range(6)]
        draw.polygon(hex_pts, fill=_rgba(_mix((18, 28, 40), accent, 0.26), 0.72), outline=_rgba(_mix(accent, (255, 255, 255), 0.5), 0.85), width=3)
        for k in range(6):
            ang = math.radians(60 * k - 30)
            px = cx + math.cos(ang) * 265 * (height / 900.0)
            py = cy + math.sin(ang) * 265 * (height / 900.0)
            draw.line([(cx + math.cos(ang) * hex_r, cy + math.sin(ang) * hex_r), (px, py)], fill=_rgba(accent, 0.28), width=2)
            _draw_glow_dot(glow, px, py, 7, accent, 0.85)
        _draw_glow_dot(glow, cx, cy, 12, accent, 1.0)

    elif composition == "glass_atrium":
        # Architectural perspective columns & warm skylight shafts
        for i in range(9):
            t = i / 8.0
            x_top = width * (0.30 + t * 0.68)
            x_bot = width * (0.20 + t * 0.86)
            col = _rgba(line_base, 0.14 if dark_mode else 0.16)
            draw.polygon(
                [(x_top - 4, height * 0.08), (x_top + 4, height * 0.08), (x_bot + 16, height * 0.96), (x_bot - 16, height * 0.96)],
                fill=_rgba(_mix((30, 41, 59), accent, 0.14 if i % 3 == 0 else 0.05), 0.34 if dark_mode else 0.12),
                outline=col,
            )
            if i % 2 == 0:
                beam = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                bd = ImageDraw.Draw(beam)
                bd.polygon(
                    [(x_top - 30, 0), (x_top + 48, 0), (x_bot - 60, height), (x_bot - 220, height)],
                    fill=_rgba(_mix(accent, (255, 248, 225), 0.55), 0.065),
                )
                canvas.alpha_composite(beam)
        # Diagonal glass transom louvers
        for j in range(5):
            y = height * (0.18 + j * 0.16)
            draw.line([(width * 0.26, y), (width, y - height * 0.08)], fill=_rgba(accent, 0.32 if j == 2 else 0.14), width=2)
        _draw_frosted_panel(canvas, (int(width * 0.56), int(height * 0.64), int(width * 0.88), int(height * 0.80)), 18, accent, dark_mode)

    elif composition == "horizon_bridge":
        _draw_silk_waves(canvas, accent, secondary, dark_mode, seed, layers=4, base_y_ratio=0.72, amplitude=55.0)
        # Sweeping parabolic suspension bridge arch
        arch_pts = []
        for k in range(120):
            t = k / 119.0
            x = width * (0.04 + 0.94 * t)
            y = height * 0.66 - math.sin(t * math.pi) * height * 0.44
            arch_pts.append((x, y))
        draw.line(arch_pts, fill=_rgba(accent, 0.82), width=5)
        draw.line([(width * 0.02, height * 0.64), (width * 0.98, height * 0.64)], fill=_rgba(line_base, 0.50), width=3)
        for k in range(8, 112, 6):
            x, y = arch_pts[k]
            draw.line([(x, y), (x, height * 0.64)], fill=_rgba(accent, 0.28), width=2)
            if k % 18 == 0:
                _draw_glow_dot(glow, x, y, 6, accent, 0.78)

    elif composition == "decision_compass":
        cx, cy = width * 0.66, height * 0.50
        for idx, r_val in enumerate((95, 165, 240, 320, 410)):
            r = r_val * (height / 900.0)
            bbox = (cx - r, cy - r, cx + r, cy + r)
            if idx % 2 == 1:
                _draw_dashed_ellipse(draw, bbox, _rgba(line_base, 0.22), width=2, dash_deg=6, gap_deg=6)
            else:
                draw.ellipse(bbox, outline=_rgba(accent if idx == 2 else line_base, 0.45 if idx == 2 else 0.16), width=2)
        # Cardinal hairlines
        for deg in range(0, 360, 45):
            ang = math.radians(deg)
            length = 390 if deg % 90 == 0 else 280
            len_px = length * (height / 900.0)
            draw.line([(cx, cy), (cx + math.cos(ang) * len_px, cy + math.sin(ang) * len_px)], fill=_rgba(line_base, 0.18 if deg % 90 == 0 else 0.10), width=2 if deg % 90 == 0 else 1)
        # Sculptural compass needle angled toward opportunity (NE)
        ang = math.radians(-38)
        tip = (cx + math.cos(ang) * 285 * (height / 900.0), cy + math.sin(ang) * 285 * (height / 900.0))
        tail = (cx - math.cos(ang) * 140 * (height / 900.0), cy - math.sin(ang) * 140 * (height / 900.0))
        perp_l = (cx + math.cos(ang + math.pi / 2) * 28 * (height / 900.0), cy + math.sin(ang + math.pi / 2) * 28 * (height / 900.0))
        perp_r = (cx + math.cos(ang - math.pi / 2) * 28 * (height / 900.0), cy + math.sin(ang - math.pi / 2) * 28 * (height / 900.0))
        draw.polygon([tip, perp_l, tail], fill=_rgba(accent, 0.85))
        draw.polygon([tip, perp_r, tail], fill=_rgba(_mix(accent, (255, 255, 255), 0.55), 0.72))
        _draw_glow_dot(glow, tip[0], tip[1], 10, accent, 1.0)
        _draw_glow_dot(glow, cx, cy, 8, (255, 255, 255), 0.9)

    elif composition == "concentric_shield":
        cx, cy = width * 0.65, height * 0.50
        for i in range(6, 0, -1):
            r = i * 64 * (height / 900.0)
            col = _mix(accent, secondary, (6 - i) / 5.0)
            fill_a = 0.05 + (6 - i) * 0.032
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(col, fill_a), outline=_rgba(col, 0.25 + (6 - i) * 0.08), width=2)
        # Segmented shield arc sweeps
        for start, span, rad in ((-40, 120, 225), (140, 110, 290), (20, 85, 345)):
            r = rad * (height / 900.0)
            draw.arc([cx - r, cy - r, cx + r, cy + r], start=start, end=start + span, fill=_rgba(accent, 0.78), width=5)
        # Center crystalline shield silhouette
        s = 86 * (height / 900.0)
        shield = [(cx, cy - s), (cx + s * 0.78, cy - s * 0.55), (cx + s * 0.64, cy + s * 0.35), (cx, cy + s * 0.98), (cx - s * 0.64, cy + s * 0.35), (cx - s * 0.78, cy - s * 0.55)]
        draw.polygon(shield, fill=_rgba(_mix((16, 26, 38), accent, 0.34), 0.80), outline=_rgba(_mix(accent, (255, 255, 255), 0.6), 0.90), width=3)
        _draw_glow_dot(glow, cx, cy - s * 0.1, 12, accent, 1.0)

    elif composition == "prism_barrier":
        # Parallel translucent glass security planes receding in depth
        for i in range(6):
            offset = i * 86 * (width / 1600.0)
            x0 = width * 0.36 + offset
            y0 = height * (0.20 + i * 0.025)
            pw = width * 0.12
            ph = height * 0.54
            tilt = height * 0.06
            poly = [(x0, y0 + tilt), (x0 + pw, y0), (x0 + pw, y0 + ph), (x0, y0 + ph + tilt)]
            col = _mix(accent, secondary, i / 5.0)
            draw.polygon(poly, fill=_rgba(col, 0.13 + i * 0.018), outline=_rgba(_mix(col, (255, 255, 255), 0.5), 0.45), width=2)
            if i in (1, 3, 5):
                _draw_glow_dot(glow, x0 + pw * 0.5, y0 + ph * 0.45, 7, col, 0.85)
        # Refracted laser beam passing through planes
        draw.line([(width * 0.12, height * 0.55), (width * 0.96, height * 0.42)], fill=_rgba(_mix(accent, (255, 255, 255), 0.65), 0.78), width=4)
        draw.line([(width * 0.12, height * 0.55), (width * 0.96, height * 0.42)], fill=_rgba(accent, 0.28), width=16)

    elif composition == "sentinel_radar":
        cx, cy = width * 0.64, height * 0.52
        for r_val in (90, 175, 260, 345, 430):
            r = r_val * (height / 900.0)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=_rgba(accent, 0.24), width=2)
        for deg in range(0, 360, 30):
            ang = math.radians(deg)
            r = 430 * (height / 900.0)
            draw.line([(cx, cy), (cx + math.cos(ang) * r, cy + math.sin(ang) * r)], fill=_rgba(accent, 0.12), width=1)
        # Soft radar sweep wedge
        for step in range(28):
            ang = -55 + step * 2.0
            a = (step / 28.0) * 0.22
            r = 425 * (height / 900.0)
            draw.pieslice([cx - r, cy - r, cx + r, cy + r], start=ang, end=ang + 2.5, fill=_rgba(accent, a))
        # Active telemetry blips
        for r_val, deg, col in ((175, -18, accent), (260, 24, secondary), (345, -42, accent), (220, 130, secondary), (310, -145, accent)):
            ang = math.radians(deg)
            px = cx + math.cos(ang) * r_val * (height / 900.0)
            py = cy + math.sin(ang) * r_val * (height / 900.0)
            _draw_glow_dot(glow, px, py, 8, col, 0.95)

    elif composition == "archipelago_arcs":
        _draw_perspective_grid(draw, width, height, height * 0.44, accent, dark_mode, 18, 10)
        # Stylized archipelago hub constellation spanning horizontally
        hubs = [
            (0.18, 0.56), (0.28, 0.61), (0.37, 0.58), (0.48, 0.54),
            (0.57, 0.60), (0.64, 0.50), (0.74, 0.56), (0.86, 0.58),
        ]
        pts = [(width * hx, height * hy) for hx, hy in hubs]
        # Graceful parabolic fiber arcs connecting hubs
        pairs = [(0, 2), (1, 3), (2, 4), (3, 5), (4, 6), (5, 7), (1, 5), (0, 3), (3, 6), (2, 7)]
        for i, (a, b) in enumerate(pairs):
            x1, y1 = pts[a]
            x2, y2 = pts[b]
            arc_h = height * (0.12 + 0.055 * (i % 3))
            curve = []
            for k in range(42):
                t = k / 41.0
                cx_t = x1 + (x2 - x1) * t
                cy_t = y1 + (y2 - y1) * t - math.sin(t * math.pi) * arc_h
                curve.append((cx_t, cy_t))
            c = accent if i % 2 == 0 else secondary
            draw.line(curve, fill=_rgba(c, 0.58), width=3)
            draw.line(curve, fill=_rgba(c, 0.16), width=9)
        for i, (px, py) in enumerate(pts):
            _draw_glow_dot(glow, px, py, 9 if i in (2, 3, 5) else 6, accent if i % 2 == 0 else secondary, 1.0)

    elif composition == "mesh_nodes":
        # Hexagonal isometric mesh plane with glowing active trunks
        cols, rows = 8, 5
        pts_grid: dict[tuple[int, int], tuple[float, float]] = {}
        for r in range(rows):
            for c in range(cols):
                px = width * (0.18 + c * 0.105 + (r % 2) * 0.052)
                py = height * (0.24 + r * 0.145) + math.sin(c * 0.9 + r) * height * 0.022
                pts_grid[(c, r)] = (px, py)
        for (c, r), (x1, y1) in pts_grid.items():
            for dc, dr in ((1, 0), (0, 1), (1 if r % 2 else -1, 1)):
                nb = (c + dc, r + dr)
                if nb in pts_grid:
                    x2, y2 = pts_grid[nb]
                    hot = (c + r) % 4 == 0
                    draw.line([(x1, y1), (x2, y2)], fill=_rgba(accent if hot else line_base, 0.55 if hot else 0.18), width=3 if hot else 1)
        for (c, r), (px, py) in pts_grid.items():
            hot = (c + r) % 3 == 0
            _draw_glow_dot(glow, px, py, 8 if hot else 4, accent if hot else secondary, 0.95 if hot else 0.55)

    elif composition == "tower_dusk":
        _draw_silk_waves(canvas, accent, secondary, dark_mode, seed, layers=4, base_y_ratio=0.74, amplitude=45.0)
        tx, ty = width * 0.68, height * 0.34
        # Minimalist geometric lattice tower silhouette
        draw.line([(tx, ty), (tx - 68 * (width / 1600.0), height * 0.92)], fill=_rgba(line_base, 0.55), width=4)
        draw.line([(tx, ty), (tx + 68 * (width / 1600.0), height * 0.92)], fill=_rgba(line_base, 0.55), width=4)
        for k in range(1, 7):
            t = k / 7.0
            hw = 68 * t * (width / 1600.0)
            y = ty + (height * 0.92 - ty) * t
            draw.line([(tx - hw, y), (tx + hw, y)], fill=_rgba(line_base, 0.35), width=2)
        # Expanding signal ripples
        for r_val in (55, 125, 210, 305, 410):
            r = r_val * (height / 900.0)
            draw.arc([tx - r, ty - r, tx + r, ty + r], start=130, end=410, fill=_rgba(accent if r_val < 250 else secondary, 0.45 - r_val / 1200.0), width=3)
        _draw_glow_dot(glow, tx, ty, 13, accent, 1.0)

    elif composition == "ascending_columns":
        base_y = height * 0.80
        heights = [110, 165, 225, 290, 375, 465, 560]
        start_x = width * 0.34
        step_x = width * 0.088
        rx = width * 0.032
        ry = width * 0.018
        for i, hh in enumerate(heights):
            px = start_x + i * step_x
            lit = i >= len(heights) - 2
            _draw_iso_prism(draw, px, base_y, rx, ry, hh * (height / 900.0), accent if i % 2 == 0 or lit else secondary, dark_mode, 0.36, lit=lit)
        # Smooth upward trend arc above bars
        trend_pts = [(start_x + i * step_x, base_y - (hh + 38) * (height / 900.0)) for i, hh in enumerate(heights)]
        draw.line(trend_pts, fill=_rgba(_mix(accent, (255, 255, 255), 0.45), 0.85), width=4)
        for px, py in trend_pts:
            _draw_glow_dot(glow, px, py, 6, accent, 0.85)
        _draw_frosted_panel(canvas, (int(width * 0.07), int(height * 0.62), int(width * 0.28), int(height * 0.78)), 16, accent, dark_mode)

    elif composition == "market_waves":
        _draw_silk_waves(canvas, accent, secondary, dark_mode, seed, layers=6, base_y_ratio=0.58, amplitude=96.0)
        # Fine precision vertical hairlines & peak markers
        xs = [width * (0.22 + i * 0.11) for i in range(7)]
        for i, x in enumerate(xs):
            draw.line([(x, height * 0.16), (x, height * 0.88)], fill=_rgba(line_base, 0.12), width=1)
            py = height * (0.64 - i * 0.055 + math.sin(i * 1.1) * 0.04)
            _draw_glow_dot(glow, x, py, 8 if i == 6 else 5, accent if i >= 4 else secondary, 0.90)

    elif composition == "compounding_terraces":
        # Clean Swiss architectural stepped terraces rising diagonally
        for i in range(7):
            x0 = width * (0.14 + i * 0.10)
            y0 = height * (0.76 - i * 0.088)
            col = _mix(accent, secondary, i / 6.0)
            draw.rounded_rectangle([x0, y0, width + 40, height + 40], radius=22, fill=_rgba(col, 0.14 + i * 0.085), outline=_rgba(_mix(col, (255, 255, 255), 0.35), 0.45), width=2)
        draw.line([(width * 0.12, height * 0.74), (width * 0.84, height * 0.19)], fill=_rgba(accent, 0.82), width=4)
        _draw_glow_dot(glow, width * 0.84, height * 0.19, 10, accent, 0.95)

    elif composition == "automated_grid":
        # Isometric factory bay matrix with conveyor pulses
        _draw_perspective_grid(draw, width, height, height * 0.36, accent, dark_mode, 16, 10)
        rx, ry = width * 0.036, width * 0.020
        for row in range(3):
            for col in range(5):
                px = width * (0.36 + col * 0.115 - row * 0.045)
                py = height * (0.50 + row * 0.135)
                hh = (72 + ((row * 3 + col) % 3) * 44) * (height / 900.0)
                lit = (row == 1 and col in (2, 3))
                _draw_iso_prism(draw, px, py, rx, ry, hh, accent if lit else secondary, dark_mode, 0.32, lit=lit)
                if lit:
                    _draw_glow_dot(glow, px, py - hh, 7, accent, 0.9)
        # Connected bus line
        draw.line([(width * 0.24, height * 0.635), (width * 0.90, height * 0.635)], fill=_rgba(accent, 0.72), width=3)

    elif composition == "digital_twin":
        # Side-by-side physical & translucent wireframe twin prisms
        rx, ry = width * 0.095, width * 0.052
        hh = 250 * (height / 900.0)
        lx, rx_pos, by = width * 0.46, width * 0.74, height * 0.72
        _draw_iso_prism(draw, lx, by, rx, ry, hh, secondary, dark_mode, 0.48, lit=True)
        # Wireframe twin on right
        top_y = by - hh
        top = [(rx_pos, top_y - ry), (rx_pos + rx, top_y), (rx_pos, top_y + ry), (rx_pos - rx, top_y)]
        bot = [(rx_pos, by - ry), (rx_pos + rx, by), (rx_pos, by + ry), (rx_pos - rx, by)]
        draw.polygon(top, fill=_rgba(accent, 0.10), outline=_rgba(accent, 0.85), width=3)
        draw.polygon(bot, outline=_rgba(accent, 0.50), width=2)
        for p1, p2 in zip(top, bot):
            draw.line([p1, p2], fill=_rgba(accent, 0.65), width=2)
        # Sync pulse beams linking the two twins
        for frac in (0.2, 0.45, 0.7, 0.92):
            yy = top_y + hh * frac
            draw.line([(lx + rx * 0.65, yy), (rx_pos - rx * 0.65, yy)], fill=_rgba(_mix(accent, (255, 255, 255), 0.5), 0.55), width=2)
            _draw_glow_dot(glow, (lx + rx_pos) * 0.5, yy, 5, accent, 0.85)

    elif composition == "supply_orbit":
        cx, cy = width * 0.62, height * 0.50
        for i, (rx_v, ry_v, tilt, col) in enumerate((
            (380, 145, -18, accent),
            (310, 115, 22, secondary),
            (225, 86, -8, accent),
        )):
            rx_p = rx_v * (width / 1600.0)
            ry_p = ry_v * (height / 900.0)
            orb_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            od = ImageDraw.Draw(orb_layer)
            _draw_dashed_ellipse(od, (cx - rx_p, cy - ry_p, cx + rx_p, cy + ry_p), _rgba(col, 0.52), width=3, dash_deg=14, gap_deg=8)
            rotated = orb_layer.rotate(tilt, center=(cx, cy), resample=Image.BICUBIC)
            canvas.alpha_composite(rotated)
            # Orbiting cargo/node marker
            ang = math.radians(40 + i * 115)
            ox = cx + math.cos(ang) * rx_p
            oy = cy + math.sin(ang) * ry_p
            rad_t = math.radians(-tilt)
            rx_rot = cx + (ox - cx) * math.cos(rad_t) - (oy - cy) * math.sin(rad_t)
            ry_rot = cy + (ox - cx) * math.sin(rad_t) + (oy - cy) * math.cos(rad_t)
            _draw_glow_dot(glow, rx_rot, ry_rot, 9, col, 1.0)
        # Central planet/hub sphere
        pr = 78 * (height / 900.0)
        draw.ellipse([cx - pr, cy - pr, cx + pr, cy + pr], fill=_rgba(_mix((16, 26, 38), accent, 0.25), 0.78), outline=_rgba(_mix(accent, (255, 255, 255), 0.45), 0.72), width=3)
        _draw_glow_dot(glow, cx, cy, 12, accent, 0.85)

    else:
        _draw_silk_waves(canvas, accent, secondary, dark_mode, seed, layers=5, base_y_ratio=0.60, amplitude=88.0)

    canvas.alpha_composite(fx)
    if dark_mode:
        # Soft blurred halo pass for genuine optical glow
        blurred = glow.filter(ImageFilter.GaussianBlur(radius=max(3, int(width * 0.008))))
        canvas.alpha_composite(blurred)
    canvas.alpha_composite(glow)
    return canvas.convert("RGB")


def _encode_image_data_url(img: Image.Image, target_w: int, target_h: int, fmt: str = "JPEG", quality: int = 88) -> str:
    if img.size != (target_w, target_h):
        img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    if fmt.upper() == "PNG":
        img.save(buf, format="PNG", optimize=True)
        mime = "image/png"
    else:
        img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True, subsampling=0)
        mime = "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"


def _render_builtin_data_url(spec: _BuiltinAssetSpec) -> str:
    cache_key = f"{_ASSET_CACHE_VERSION}:{spec.asset_id}"
    with _CACHE_LOCK:
        cached = _MEM_CACHE.get(cache_key)
        if cached:
            return cached

    cache_file = _asset_cache_dir() / f"{spec.asset_id}_{_ASSET_CACHE_VERSION}.jpg"
    if cache_file.exists():
        raw = cache_file.read_bytes()
        if raw:
            data_url = f"data:image/jpeg;base64,{base64.b64encode(raw).decode('ascii')}"
            with _CACHE_LOCK:
                _MEM_CACHE[cache_key] = data_url
            return data_url

    # Supersample at 1600×900 → crisp 960×540 gallery image
    accent = _hex_to_rgb(spec.accent_hex)
    secondary = _hex_to_rgb(spec.secondary_hex)
    img = _render_composition(
        spec.composition,
        1600,
        900,
        accent,
        secondary,
        spec.dark_mode,
        spec.style,
        spec.seed,
    )
    final_img = img.resize((960, 540), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    final_img.save(buf, format="JPEG", quality=88, optimize=True, subsampling=0)
    raw_bytes = buf.getvalue()
    cache_file.write_bytes(raw_bytes)
    data_url = f"data:image/jpeg;base64,{base64.b64encode(raw_bytes).decode('ascii')}"
    with _CACHE_LOCK:
        _MEM_CACHE[cache_key] = data_url
    return data_url


def _match_best_spec(prompt: str, style: str = "") -> _BuiltinAssetSpec:
    low = (prompt or "").lower()
    tokens = set(re.findall(r"[a-z0-9]+", low))
    best_spec = BUILTIN_ASSET_SPECS[0]
    best_score = -1.0
    for spec in BUILTIN_ASSET_SPECS:
        score = 0.0
        for tag in spec.tags:
            if " " in tag:
                if tag in low:
                    score += 4.0
            elif tag in tokens or tag in low:
                score += 2.2
        if any(w in low for w in spec.title.lower().split()):
            score += 1.5
        if spec.style == style:
            score += 0.6
        if score > best_score:
            best_score = score
            best_spec = spec
    if best_score <= 0.6:
        # Deterministic pick by prompt hash so varied topics get varied artwork
        idx = int(hashlib.sha256(low.encode("utf-8")).hexdigest()[:8], 16) % len(BUILTIN_ASSET_SPECS)
        return BUILTIN_ASSET_SPECS[idx]
    return best_spec


# ==============================================================================
# SMART GENERATOR (AI FIRST → PROCEDURAL HD FALLBACK)
# ==============================================================================
def generate_or_render_slide_visual(
    prompt: str,
    style: str = "cinematic_photo",
    brand_hex: str = "#059669",
    dark_mode: bool = True,
    user_creds: dict[str, str] | None = None,
    execution_mode: str = "free_python",
    use_ai_if_available: bool = True,
    customer_industry: str = "",
) -> tuple[str, str]:
    """Generate a bespoke 16:9 visual data URL via live AI image model or Studio Procedural HD engine.

    Returns `(data_url, source_label)`.
    """
    norm_hex = _normalize_hex(brand_hex)
    style_key = style if style in _STYLE_DIRECTIONS else "cinematic_photo"

    if execution_mode == "live_byok" and use_ai_if_available:
        llm = LiveLLMClient()
        if llm.is_live_ready(user_creds):
            full_prompt = build_cinematic_image_prompt(
                prompt or "Enterprise Transformation",
                style=style_key,
                customer_industry=customer_industry,
                brand_hex=norm_hex,
            )
            raw_bytes, mime, meta = llm.generate_image(
                full_prompt,
                style=style_key,
                aspect_ratio="16:9",
                user_creds=user_creds,
            )
            if raw_bytes:
                safe_mime = mime if mime in ("image/png", "image/jpeg", "image/webp") else "image/png"
                b64 = base64.b64encode(raw_bytes).decode("ascii")
                model_label = str(meta.get("model") or "live")
                return f"data:{safe_mime};base64,{b64}", f"AI Image ({model_label})"

    # Procedural Studio HD 1280×720 bespoke render tinted with brand_hex + style + dark_mode
    spec = _match_best_spec(f"{prompt} {customer_industry}", style=style_key)
    accent, secondary = _derive_harmony(norm_hex)
    seed_hash = int(hashlib.sha256(f"{prompt}|{style_key}|{norm_hex}|{dark_mode}".encode("utf-8")).hexdigest()[:8], 16)
    img = _render_composition(
        spec.composition,
        1920,
        1080,
        accent,
        secondary,
        bool(dark_mode),
        style_key,
        seed_hash % 100000,
    )
    data_url = _encode_image_data_url(img, 1280, 720, fmt="JPEG", quality=90)
    return data_url, "Studio Visual Engine (Procedural HD)"


# ==============================================================================
# PERSISTENT USER ASSET LIBRARY (SQLite + FILE STORE)
# ==============================================================================
def _connect() -> sqlite3.Connection:
    settings = get_settings()
    settings.storage_db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.storage_db_path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_assets (
            asset_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            style TEXT NOT NULL,
            tags_json TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            file_path TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_user_assets_user ON user_assets (user_id, created_at DESC)")
    conn.commit()
    return conn


def _safe_user_dir(user_id: str) -> Path:
    slug = re.sub(r"[^a-zA-Z0-9_-]", "_", (user_id or "default").strip())[:64] or "default"
    base = _user_assets_dir().resolve()
    target = (base / slug).resolve()
    if base not in target.parents and target != base:
        raise ValueError("Invalid user identifier.")
    target.mkdir(parents=True, exist_ok=True)
    return target


def _file_to_data_url(file_path: Path, mime_type: str) -> str:
    if not file_path.exists():
        return ""
    raw = file_path.read_bytes()
    if not raw:
        return ""
    return f"data:{mime_type};base64,{base64.b64encode(raw).decode('ascii')}"


def list_assets(user_id: str, category: str = "", include_builtin: bool = True) -> list[dict[str, Any]]:
    """List user-uploaded assets and optionally all 18 curated built-in cinematic artworks."""
    cat_filter = (category or "").strip().lower()
    items: list[dict[str, Any]] = []

    with _connect() as conn:
        rows = conn.execute(
            "SELECT asset_id, title, category, style, tags_json, mime_type, file_path, created_at "
            "FROM user_assets WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()

    for r in rows:
        if cat_filter and r["category"].strip().lower() != cat_filter:
            continue
        fp = Path(r["file_path"])
        if not fp.exists():
            continue
        try:
            tags = json.loads(r["tags_json"] or "[]")
        except Exception:
            tags = []
        items.append(
            {
                "asset_id": r["asset_id"],
                "title": r["title"],
                "category": r["category"],
                "style": r["style"],
                "tags": tags if isinstance(tags, list) else [],
                "data_url": _file_to_data_url(fp, r["mime_type"]),
                "is_builtin": False,
                "created_at": r["created_at"],
            }
        )

    if include_builtin:
        for spec in BUILTIN_ASSET_SPECS:
            if cat_filter and spec.category.strip().lower() != cat_filter:
                continue
            items.append(
                {
                    "asset_id": spec.asset_id,
                    "title": spec.title,
                    "category": spec.category,
                    "style": spec.style,
                    "tags": list(spec.tags),
                    "data_url": _render_builtin_data_url(spec),
                    "is_builtin": True,
                    "created_at": "2026-01-01T00:00:00+00:00",
                }
            )
    return items


def save_user_asset(
    user_id: str,
    title: str,
    category: str,
    raw_bytes: bytes,
    filename: str,
) -> dict[str, Any]:
    """Validate, resize (max width 1400px), persist, and return a user-uploaded visual asset."""
    if not raw_bytes:
        raise ValueError("Uploaded image file is empty.")
    if len(raw_bytes) > 15 * 1024 * 1024:
        raise ValueError("Image file exceeds 15 MB limit.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            if img_format not in ("PNG", "JPEG", "WEBP"):
                raise ValueError(f"Unsupported image format '{img_format or 'unknown'}'. Upload PNG, JPEG, or WEBP.")
            has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
            working = img.convert("RGBA" if has_alpha else "RGB")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc.__class__.__name__}") from exc

    # Cap max width to 1400px preserving aspect ratio
    if working.width > 1400:
        new_h = max(1, int(round(working.height * (1400.0 / working.width))))
        working = working.resize((1400, new_h), Image.Resampling.LANCZOS)

    out_buf = io.BytesIO()
    if img_format == "PNG" or has_alpha:
        working.save(out_buf, format="PNG", optimize=True)
        mime_type = "image/png"
        ext = ".png"
    elif img_format == "WEBP":
        working.save(out_buf, format="WEBP", quality=88, method=4)
        mime_type = "image/webp"
        ext = ".webp"
    else:
        working.convert("RGB").save(out_buf, format="JPEG", quality=88, optimize=True)
        mime_type = "image/jpeg"
        ext = ".jpg"

    clean_bytes = out_buf.getvalue()
    asset_id = f"ua-{uuid.uuid4().hex[:12]}"
    safe_dir = _safe_user_dir(user_id)
    file_path = safe_dir / f"{asset_id}{ext}"
    file_path.write_bytes(clean_bytes)

    clean_title = (title or Path(filename or "Uploaded Visual").stem).strip()[:120] or "Uploaded Visual"
    clean_category = (category or "Uploaded Brand Assets").strip()[:80] or "Uploaded Brand Assets"
    tags = [t for t in re.findall(r"[a-z0-9]+", f"{clean_title} {clean_category}".lower()) if len(t) >= 3][:8]
    created_at = _now_iso()

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO user_assets (asset_id, user_id, title, category, style, tags_json, mime_type, file_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (asset_id, user_id, clean_title, clean_category, "custom_upload", json.dumps(tags), mime_type, str(file_path), created_at),
        )
        conn.commit()

    return {
        "asset_id": asset_id,
        "title": clean_title,
        "category": clean_category,
        "style": "custom_upload",
        "tags": tags,
        "data_url": f"data:{mime_type};base64,{base64.b64encode(clean_bytes).decode('ascii')}",
        "is_builtin": False,
        "created_at": created_at,
    }


def delete_user_asset(user_id: str, asset_id: str) -> bool:
    """Delete a user-owned asset from SQLite and disk. Built-in assets cannot be deleted."""
    if not asset_id or asset_id in _BUILTIN_BY_ID:
        return False
    with _connect() as conn:
        row = conn.execute(
            "SELECT file_path FROM user_assets WHERE asset_id = ? AND user_id = ?",
            (asset_id, user_id),
        ).fetchone()
        if not row:
            return False
        fp = Path(row["file_path"])
        conn.execute("DELETE FROM user_assets WHERE asset_id = ? AND user_id = ?", (asset_id, user_id))
        conn.commit()
    try:
        if fp.exists():
            fp.unlink()
    except OSError:
        pass
    return True


def get_asset_data_url(asset_id: str, user_id: str = "demo-public") -> str:
    """Resolve an asset_id (built-in or user-owned) into its base64 image data URL."""
    if not asset_id:
        return ""
    spec = _BUILTIN_BY_ID.get(asset_id)
    if spec:
        return _render_builtin_data_url(spec)
    with _connect() as conn:
        row = conn.execute(
            "SELECT file_path, mime_type FROM user_assets WHERE asset_id = ? AND user_id = ?",
            (asset_id, user_id),
        ).fetchone()
    if not row:
        return ""
    return _file_to_data_url(Path(row["file_path"]), row["mime_type"])
