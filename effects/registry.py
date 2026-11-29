"""Registro central de efectos y combinación de etiquetas ASS."""

from __future__ import annotations

import re

from core.models import Segment
from effects.base import Effect, NoneEffect
from effects.fade import FadeEffect
from effects.karaoke import KaraokeEffect
from effects.pop import PopEffect
from effects.slide import SlideEffect
from effects.typewriter import TypewriterEffect

_FAD_RE = re.compile(r"\\fad\((\d+),(\d+)\)")


class EffectRegistry:
    """Contenedor de efectos registrados accesibles por nombre."""

    def __init__(self, effects: list[Effect] | None = None) -> None:
        self._effects: dict[str, Effect] = {}
        for eff in effects or []:
            self.register(eff)

    def register(self, effect: Effect) -> None:
        """Registra una instancia de Effect por su atributo name."""
        self._effects[effect.name] = effect

    def get(self, name: str) -> Effect:
        """Obtiene un efecto registrado; si no existe, devuelve NoneEffect."""
        return self._effects.get(name, NoneEffect())

    def names(self) -> list[str]:
        """Lista los nombres de todos los efectos disponibles."""
        return list(self._effects.keys())


def get_effect_registry() -> EffectRegistry:
    """Crea y devuelve el registro estándar con todos los efectos del sistema."""
    return EffectRegistry(
        [
            NoneEffect(),
            FadeEffect(),
            PopEffect(),
            SlideEffect(),
            TypewriterEffect(),
            KaraokeEffect(),
        ]
    )


def _strip_braces(tags: str) -> str:
    """Extrae el contenido interno de bloques {...}."""
    stripped = tags.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped[1:-1]
    return stripped.replace("{", "").replace("}", "")


def combine_effect_tags(segment: Segment, registry: EffectRegistry | None = None) -> str:
    """Combina etiquetas ASS de effect_in y effect_out en un bloque único sin anularse."""
    reg = registry or get_effect_registry()
    eff_in = reg.get(segment.effect_in.name)
    eff_out = reg.get(segment.effect_out.name)

    raw_in = eff_in.ass_tags(segment.effect_in, segment, "in")
    raw_out = eff_out.ass_tags(segment.effect_out, segment, "out")

    inner_in = _strip_braces(raw_in)
    inner_out = _strip_braces(raw_out)

    # Si ambos son fade, combinar \fad(in,0) y \fad(0,out) en un único \fad(in,out)
    match_in = _FAD_RE.search(inner_in)
    match_out = _FAD_RE.search(inner_out)
    if match_in and match_out:
        fad_in = match_in.group(1)
        fad_out = match_out.group(2)
        inner_in = _FAD_RE.sub("", inner_in)
        inner_out = _FAD_RE.sub("", inner_out)
        combined = rf"\fad({fad_in},{fad_out}){inner_in}{inner_out}"
    else:
        combined = f"{inner_in}{inner_out}"

    return f"{{{combined}}}" if combined else ""
