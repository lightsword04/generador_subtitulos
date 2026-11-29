"""Efecto de rebote/escala (pop) en entrada o salida ASS."""

from typing import Literal

from core.models import EffectRef, Segment
from effects.base import Effect


class PopEffect(Effect):
    """Anima la escala \\fscx y \\fscy mediante \\t."""

    name: str = "pop"

    def ass_tags(self, ref: EffectRef, segment: Segment, phase: Literal["in", "out"]) -> str:
        """Genera etiquetas ASS \\fscx/\\fscy con \\t para entrada o salida."""
        dur = max(1, int(ref.duration_ms))
        peak = int(round(float(ref.params.get("scale", 1.1)) * 100))
        if phase == "in":
            half = max(1, dur // 2)
            return rf"{{\fscx80\fscy80\t(0,{half},\fscx{peak}\fscy{peak})\t({half},{dur},\fscx100\fscy100)}}"

        total = max(dur, segment.end_ms - segment.start_ms)
        t_start = max(0, total - dur)
        return rf"{{\t({t_start},{total},\fscx80\fscy80)}}"
