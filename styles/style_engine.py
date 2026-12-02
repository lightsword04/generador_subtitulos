"""Motor de estilos, conversión de colores ASS y carga de presets JSON."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pysubs2

from core.errors import ArchivoNoEncontradoError
from core.models import EffectRef, Style


def _presets_dir() -> Path:
    """Devuelve la ruta al directorio de presets incluidos (soporta sys._MEIPASS)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "styles" / "presets"
    return Path(__file__).resolve().parent / "presets"


def _user_presets_dir() -> Path:
    """Devuelve la carpeta escribible de presets del usuario cuando corre empaquetado."""
    if getattr(sys, "frozen", False):
        return Path.home() / ".generador_subtitulos" / "presets"
    return _presets_dir()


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


_PRESET_SAFE_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def _sanitize_preset_name(name: str) -> str:
    """Convierte un nombre libre en un identificador seguro de archivo de preset."""
    slug = _PRESET_SAFE_RE.sub("_", name.strip()).strip("_").lower()
    if not slug:
        raise ValueError("El nombre del preset no puede estar vacío.")
    return slug


def list_presets(presets_dir: Path | None = None) -> list[str]:
    """Lista los nombres de presets disponibles (usuario + incluidos)."""
    if presets_dir is not None:
        return sorted(p.stem for p in presets_dir.glob("*.json")) if presets_dir.exists() else []

    names: set[str] = set()
    for folder in (_presets_dir(), _user_presets_dir()):
        if folder.exists():
            names.update(p.stem for p in folder.glob("*.json"))
    return sorted(names)


def load_preset_bundle(
    name: str,
    presets_dir: Path | None = None,
) -> tuple[Style, EffectRef, EffectRef]:
    """Carga un preset completo (Style + effect_in + effect_out) desde JSON."""
    if presets_dir is not None:
        preset_file = presets_dir / f"{name}.json"
    else:
        user_file = _user_presets_dir() / f"{name}.json"
        preset_file = user_file if user_file.exists() else (_presets_dir() / f"{name}.json")
    if not preset_file.exists():
        raise ArchivoNoEncontradoError(f"No se encontró el preset de estilo: {name}")
    data = json.loads(preset_file.read_text(encoding="utf-8"))
    style = Style.model_validate(data)
    raw_in = data.get("effect_in")
    raw_out = data.get("effect_out")
    effect_in = EffectRef.model_validate(raw_in) if isinstance(raw_in, dict) else EffectRef(name="none", duration_ms=1000)
    effect_out = EffectRef.model_validate(raw_out) if isinstance(raw_out, dict) else EffectRef(name="none", duration_ms=1000)
    return style, effect_in, effect_out


def load_preset(name: str, presets_dir: Path | None = None) -> Style:
    """Carga un preset de estilo desde styles/presets/<name>.json."""
    style, _eff_in, _eff_out = load_preset_bundle(name, presets_dir=presets_dir)
    return style


def save_preset(
    name: str,
    style: Style,
    effect_in: EffectRef | None = None,
    effect_out: EffectRef | None = None,
    presets_dir: Path | None = None,
) -> Path:
    """Guarda un preset completo (estilo + efectos de entrada/salida) en JSON."""
    slug = _sanitize_preset_name(name)
    base_dir = presets_dir or _user_presets_dir()
    base_dir.mkdir(parents=True, exist_ok=True)
    target_file = base_dir / f"{slug}.json"

    style_copy = style.model_copy(update={"id": slug})
    eff_in = effect_in.model_copy(deep=True) if effect_in is not None else EffectRef(name="none", duration_ms=1000)
    eff_out = effect_out.model_copy(deep=True) if effect_out is not None else EffectRef(name="none", duration_ms=1000)

    payload = style_copy.model_dump(mode="json")
    payload["effect_in"] = eff_in.model_dump(mode="json")
    payload["effect_out"] = eff_out.model_dump(mode="json")
    target_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target_file


def delete_preset(name: str, presets_dir: Path | None = None) -> None:
    """Elimina un preset JSON existente."""
    base_dir = presets_dir or _user_presets_dir()
    preset_file = base_dir / f"{name}.json"
    if not preset_file.exists():
        raise ArchivoNoEncontradoError(f"No se encontró el preset a eliminar: {name}")
    preset_file.unlink()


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
