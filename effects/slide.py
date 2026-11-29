"""Efecto de desplazamiento (slide) usando \\move en ASS."""

from typing import Literal

from core.models import EffectRef, Segment
from effects.base import Effect


class SlideEffect(Effect):
    """Desplaza el subtítulo mediante \\move en entrada o salida."""

    name: str = "slide"

    def ass_tags(self, ref: EffectRef, segment: Segment, phase: Literal["in", "out"]) -> str:
        """Genera etiqueta ASS \\move para la fase indicada."""
        dur = max(1, int(ref.duration_ms))
        cx = int(ref.params.get("x", 960))
        cy = int(ref.params.get("y", 960))
        offset_y = int(ref.params.get("offset_y", 60))

        if phase == "in":
            return rf"{{\move({cx},{cy + offset_y},{cx},{cy},0,{dur})}}"

        total = max(dur, segment.end_ms - segment.start_ms)
        t_start = max(0, total - dur)
        return rf"{{\move({cx},{cy},{cx},{cy + offset_y},{t_start},{total})}}"
