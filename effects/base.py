"""Interfaz base para efectos de entrada y salida en subtítulos ASS."""

from abc import ABC, abstractmethod
from typing import Literal

from core.models import EffectRef, Segment


class Effect(ABC):
    """Clase base abstracta que todo efecto ASS debe implementar."""

    name: str

    @abstractmethod
    def ass_tags(self, ref: EffectRef, segment: Segment, phase: Literal["in", "out"]) -> str:
        """Devuelve las etiquetas ASS (por ejemplo r'{\\fad(200,0)}') para esa fase."""


class NoneEffect(Effect):
    """Efecto nulo que no añade etiquetas ASS."""

    name: str = "none"

    def ass_tags(self, ref: EffectRef, segment: Segment, phase: Literal["in", "out"]) -> str:
        """Devuelve cadena vacía."""
        return ""
