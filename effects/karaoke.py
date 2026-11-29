"""Efecto karaoke (\\k / \\kf) con duraciones en centésimas de segundo."""

from typing import Literal

from core.models import EffectRef, Segment
from effects.base import Effect


class KaraokeEffect(Effect):
    """Resalta palabras secuencialmente usando etiquetas ASS \\kf."""

    name: str = "karaoke"

    def ass_tags(self, ref: EffectRef, segment: Segment, phase: Literal["in", "out"]) -> str:
        """Devuelve etiqueta base de karaoke en centésimas para la fase."""
        dur_cs = max(1, int(round(max(1, ref.duration_ms) / 10)))
        if phase == "in":
            return rf"{{\kf{dur_cs}}}"
        return ""

    def format_words(self, segment: Segment, uppercase: bool = False) -> str:
        """Construye el texto ASS con etiquetas \\kf en centésimas por cada palabra."""
        if not segment.words:
            dur_cs = max(1, int(round(max(1, segment.end_ms - segment.start_ms) / 10)))
            texto = segment.text.upper() if uppercase else segment.text
            return rf"{{\kf{dur_cs}}}{texto}"

        partes: list[str] = []
        for idx, word in enumerate(segment.words):
            dur_ms = max(10, word.end_ms - word.start_ms)
            dur_cs = max(1, int(round(dur_ms / 10)))
            texto_w = word.text.upper() if uppercase else word.text
            sufijo = " " if idx < len(segment.words) - 1 else ""
            partes.append(rf"{{\kf{dur_cs}}}{texto_w}{sufijo}")
        return "".join(partes)
