"""Efecto de desvanecimiento (fade) en entrada o salida ASS."""

from typing import Literal

from core.models import EffectRef, Segment
from effects.base import Effect


class FadeEffect(Effect):
    """Aplica \\fad(in, 0) en entrada o \\fad(0, out) en salida."""

    name: str = "fade"

    def ass_tags(self, ref: EffectRef, segment: Segment, phase: Literal["in", "out"]) -> str:
        """Genera etiqueta ASS \\fad para la fase indicada."""
        dur = max(0, int(ref.duration_ms))
        if phase == "in":
            return rf"{{\fad({dur},0)}}"
        return rf"{{\fad(0,{dur})}}"
