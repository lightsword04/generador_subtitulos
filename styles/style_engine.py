"""Motor de estilos, conversión de colores ASS y carga de presets JSON."""

from __future__ import annotations

import json
from pathlib import Path

import pysubs2

from core.errors import ArchivoNoEncontradoError
from core.models import Style


def _presets_dir() -> Path:
    """Devuelve la ruta al directorio de presets JSON."""
    return Path(__file__).resolve().parent / "presets"


def parse_hex_rgba(hex_color: str, default_alpha: int = 0) -> tuple[int, int, int, int]:
    """Convierte '#RRGGBB' o '#AARRGGBB' en tupla (r, g, b, alpha_ass)."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 6:
        r = int(cleaned[0:2], 16)
        g = int(cleaned[2:4], 16)
        b = int(cleaned[4:6], 16)
        a = default_alpha
    elif len(cleaned) == 8:
        a = int(cleaned[0:2], 16)
        r = int(cleaned[2:4], 16)
        g = int(cleaned[4:6], 16)
        b = int(cleaned[6:8], 16)
    else:
        raise ValueError(f"Color hexadecimal inválido: '{hex_color}'")
    return r, g, b, a


def hex_to_ass_color(hex_color: str, alpha: int = 0) -> str:
    """Convierte color hexadecimal RGB a formato ASS &HAABBGGRR (orden BGR)."""
    if not (0 <= alpha <= 255):
        raise ValueError(f"Alpha debe estar entre 0 y 255, recibido: {alpha}")
    r, g, b, a = parse_hex_rgba(hex_color, default_alpha=alpha)
    return f"&H{a:02X}{b:02X}{g:02X}{r:02X}"


def hex_to_pysubs2_color(hex_color: str, alpha: int = 0) -> pysubs2.Color:
    """Convierte color hexadecimal RGB a pysubs2.Color."""
    r, g, b, a = parse_hex_rgba(hex_color, default_alpha=alpha)
    return pysubs2.Color(r=r, g=g, b=b, a=a)


def list_presets() -> list[str]:
    """Lista los nombres de presets disponibles en styles/presets/."""
    presets_path = _presets_dir()
    if not presets_path.exists():
        return []
    return sorted(p.stem for p in presets_path.glob("*.json"))


def load_preset(name: str) -> Style:
    """Carga un preset de estilo desde styles/presets/<name>.json."""
    preset_file = _presets_dir() / f"{name}.json"
    if not preset_file.exists():
        raise ArchivoNoEncontradoError(f"No se encontró el preset de estilo: {name}")
    data = json.loads(preset_file.read_text(encoding="utf-8"))
    return Style.model_validate(data)


def style_to_ssa_style(style: Style) -> pysubs2.SSAStyle:
    """Convierte un modelo Style interno en un pysubs2.SSAStyle completo."""
    secondary = style.highlight_color or style.primary_color
    return pysubs2.SSAStyle(
        fontname=style.font_name,
        fontsize=float(style.font_size),
        primarycolor=hex_to_pysubs2_color(style.primary_color, alpha=0),
        secondarycolor=hex_to_pysubs2_color(secondary, alpha=0),
        outlinecolor=hex_to_pysubs2_color(style.outline_color, alpha=0),
        backcolor=hex_to_pysubs2_color(style.shadow_color, alpha=0),
        bold=style.bold,
        outline=float(style.outline_width),
        shadow=float(style.shadow_offset),
        alignment=pysubs2.Alignment(style.alignment),
        marginv=int(style.margin_v),
        marginl=40,
        marginr=40,
    )
