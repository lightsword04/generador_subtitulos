"""Modelos de datos del proyecto de subtítulos (contratos Pydantic v2)."""

from typing import Any

from pydantic import BaseModel, Field


class Word(BaseModel):
    """Representa una palabra transcrita con su rango temporal en milisegundos."""

    text: str
    start_ms: int
    end_ms: int
    confidence: float | None = None


class EffectRef(BaseModel):
    """Referencia a un efecto de entrada o salida aplicable a un segmento."""

    name: str
    duration_ms: int = 200
    params: dict[str, Any] = Field(default_factory=dict)


class Style(BaseModel):
    """Definición de estilo visual tipográfico para subtítulos ASS/preview."""

    id: str
    font_name: str = "Montserrat ExtraBold"
    font_size: int = 72
    primary_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_width: float = 6.0
    shadow_color: str = "#000000"
    shadow_offset: float = 3.0
    bold: bool = True
    uppercase: bool = True
    highlight_color: str | None = "#FFE000"
    alignment: int = 2
    margin_v: int = 120


class Segment(BaseModel):
    """Segmento de subtítulo con texto, palabras y efectos independientes."""

    id: int
    start_ms: int
    end_ms: int
    text: str
    words: list[Word] = Field(default_factory=list)
    style_id: str = "default"
    effect_in: EffectRef = Field(default_factory=lambda: EffectRef(name="none"))
    effect_out: EffectRef = Field(default_factory=lambda: EffectRef(name="none"))


class Project(BaseModel):
    """Proyecto completo con configuración de timeline, estilos y segmentos."""

    version: int = 1
    audio_path: str
    language: str | None = None
    fps: float = 30.0
    width: int = 1920
    height: int = 1080
    offset_ms: int = 0
    segments: list[Segment] = Field(default_factory=list)
    styles: dict[str, Style] = Field(default_factory=dict)
