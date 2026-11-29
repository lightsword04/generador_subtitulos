"""Efecto máquina de escribir (typewriter) en ASS."""

from typing import Literal

from core.models import EffectRef, Segment
from effects.base import Effect


class TypewriterEffect(Effect):
    """Revela progresivamente el texto mediante \\alpha y \\t."""

    name: str = "typewriter"

    def ass_tags(self, ref: EffectRef, segment: Segment, phase: Literal["in", "out"]) -> str:
        """Genera etiquetas ASS para aparición/desaparición progresiva."""
        dur = max(1, int(ref.duration_ms))
        if phase == "in":
            return rf"{{\alpha&HFF&\t(0,{dur},\alpha&H00&)}}"

        total = max(dur, segment.end_ms - segment.start_ms)
        t_start = max(0, total - dur)
        return rf"{{\t({t_start},{total},\alpha&HFF&)}}"

    def format_words(self, segment: Segment, text: str) -> str:
        """Si el segmento tiene words, revela palabra por palabra sincronizado en ms."""
        if not segment.words:
            return text
        partes: list[str] = []
        for word in segment.words:
            t_rel = max(0, word.start_ms - segment.start_ms)
            partes.append(rf"{{\alpha&HFF&\t({t_rel},{t_rel + 1},\alpha&H00&)}}{word.text}")
        return " ".join(partes)
