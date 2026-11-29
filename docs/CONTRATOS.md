# Contratos de Datos e Interfaces

> **Regla de congelación:** Estos contratos quedan congelados después del Hito 1 (`T01`). Cualquier modificación posterior requiere aprobación explícita del usuario y registro en `docs/DECISIONES.md`.

## Modelos de datos (`core/models.py`)

```python
from pydantic import BaseModel, Field
from typing import Literal


class Word(BaseModel):
    text: str
    start_ms: int
    end_ms: int
    confidence: float | None = None


class EffectRef(BaseModel):
    name: str                      # 'fade', 'pop', 'slide', 'none'...
    duration_ms: int = 200
    params: dict = Field(default_factory=dict)


class Style(BaseModel):
    id: str
    font_name: str = 'Montserrat ExtraBold'
    font_size: int = 72
    primary_color: str = '#FFFFFF'     # relleno
    outline_color: str = '#000000'     # trazo
    outline_width: float = 6.0
    shadow_color: str = '#000000'
    shadow_offset: float = 3.0
    bold: bool = True
    uppercase: bool = True
    highlight_color: str | None = '#FFE000'   # palabra activa
    alignment: int = 2                 # numpad ASS (2 = abajo centro)
    margin_v: int = 120


class Segment(BaseModel):
    id: int
    start_ms: int
    end_ms: int
    text: str
    words: list[Word] = Field(default_factory=list)
    style_id: str = 'default'
    effect_in: EffectRef = EffectRef(name='none')
    effect_out: EffectRef = EffectRef(name='none')   # independiente de la entrada


class Project(BaseModel):
    version: int = 1
    audio_path: str
    language: str | None = None
    fps: float = 30.0
    width: int = 1920
    height: int = 1080
    offset_ms: int = 0                 # desfase respecto al inicio del timeline
    segments: list[Segment] = Field(default_factory=list)
    styles: dict[str, Style] = Field(default_factory=dict)
```

## Interfaces

### Exportador (`exporters/base.py`)

```python
from abc import ABC, abstractmethod
from pathlib import Path
from core.models import Project


class Exporter(ABC):
    extension: str

    @abstractmethod
    def export(self, project: Project, output: Path) -> Path: ...
```

### Efecto (`effects/base.py`)

```python
from abc import ABC, abstractmethod
from typing import Literal
from core.models import EffectRef, Segment


class Effect(ABC):
    name: str

    @abstractmethod
    def ass_tags(self, ref: EffectRef, segment: Segment, phase: Literal['in', 'out']) -> str:
        """Devuelve las etiquetas ASS (por ejemplo r'{\\fad(200,0)}') para esa fase."""
```
