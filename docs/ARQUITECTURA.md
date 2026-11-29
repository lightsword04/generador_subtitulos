# Arquitectura del Generador de Subtítulos

## Visión general

Aplicación de escritorio para Windows (Python 3.11+) que recibe un archivo de audio o video, lo transcribe palabra por palabra con `faster-whisper`, estructura los subtítulos en un modelo interno propio en milisegundos enteros y exporta o renderiza resultados listos para **DaVinci Resolve Free** (SRT, ASS, FCPXML, overlay ProRes 4444 con canal alpha y video con subtítulos quemados).

Dado que SRT no soporta estilos ni efectos, toda la información tipográfica, temporal y de animación vive en el modelo interno (`Project`, `Segment`, `Word`, `Style`, `EffectRef`) y desde él se derivan todos los formatos de salida.

## Flujo de datos

```mermaid
flowchart TD
    A["Audio o Video de entrada"] --> B["FFmpeg: extraer WAV mono 16 kHz"]
    B --> C["core/transcriber.py (faster-whisper)"]
    C --> D["core/timing.py (segmentación clásico / TikTok, ms enteros)"]
    D --> E["Modelo interno Project (core/models.py)"]
    E --> F["exporters/srt.py (.srt)"]
    E --> G["styles/ + effects/ + exporters/ass.py (.ass)"]
    E --> H["exporters/fcpxml.py (.fcpxml para Resolve)"]
    G --> I["renderers/overlay_alpha.py (.mov ProRes 4444)"]
    G --> J["renderers/burn_in.py (video con subtítulos quemados)"]
    E <--> K["ui/ (PySide6, solo interactúa con core/)"]
```

## Capas y responsabilidades

- **`core/`**: Modelos de datos Pydantic v2 (`models.py`), errores propios (`errors.py`), lectura/escritura de proyectos JSON (`project_io.py`), extracción y transcripción (`transcriber.py`), y lógica de segmentación y tiempos (`timing.py`). No importa nada de `ui/`.
- **`styles/`**: Motor de estilos (`style_engine.py`) y presets (`presets/tiktok.json`, `presets/clasico.json`) con conversión de colores `#RRGGBB` a `&HAABBGGRR`.
- **`effects/`**: Interfaz `Effect` (`base.py`), registro (`registry.py`) e implementaciones independientes de entrada/salida (`fade.py`, `pop.py`, `slide.py`, `typewriter.py`, `karaoke.py`). Agregar un efecto equivale a crear un módulo nuevo que implemente `Effect` y registrarlo en `registry.py`.
- **`exporters/`**: Interfaz común `Exporter` (`base.py`) y exportadores concretos (`srt.py`, `ass.py`, `vtt.py`, `fcpxml.py`). La conversión de milisegundos enteros a frames (usando `fps` y `offset_ms`) ocurre únicamente aquí.
- **`renderers/`**: Ejecución de FFmpeg + `libass` mediante lista de argumentos (`subprocess`, nunca `shell=True`) para generar el overlay transparente (`overlay_alpha.py`) y el video quemado (`burn_in.py`).
- **`ui/`**: Interfaz PySide6 (`main_window.py`, `subtitle_list.py`, `style_panel.py`, `preview.py`). Nunca importa `faster_whisper` ni invoca `ffmpeg` directamente; delega todo a `core/` (y a los módulos de exportación/render a través de contratos claros).
