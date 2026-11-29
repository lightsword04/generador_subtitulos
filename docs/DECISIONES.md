# Registro de Decisiones Técnicas

## Decisiones base (Hito 0 - T00)

| Tema | Decisión | Motivo / Alcance |
| --- | --- | --- |
| Lenguaje | Python 3.11+ | Tipado moderno, compatibilidad con Pydantic v2 y PySide6. |
| Transcripción | `faster-whisper` (`word_timestamps=True`, `vad_filter=True`) | Modelo `small` por defecto (`int8` en CPU, `float16` en GPU NVIDIA); soporta `medium` y `large-v3`. |
| Subtítulos | `pysubs2` para ASS/SRT | Manipulación fiable de estilos y eventos ASS/SRT. |
| Audio y video | FFmpeg con `libass` vía `subprocess` | Siempre mediante lista de argumentos, nunca `shell=True`. |
| Interfaz gráfica | `PySide6` | UI nativa en Windows, soporte de hilos (`QThread`) y diálogos estándar. |
| Modelos de datos | `Pydantic v2` | Validación estricta y serialización JSON directa del proyecto. |
| Tests | `pytest` | Suite automatizada obligatoria por tarea; tiempos validados con audios reales en `tests/fixtures/`. |
| Empaquetado | `PyInstaller` | Distribución standalone en Windows con FFmpeg y fuentes incluidas. |
| Unidad de tiempo interna | Milisegundos enteros (`int`) | Evita deriva de redondeo; conversión a frames solo al exportar. |
| FPS por defecto | `30.0` | Valor acordado con el usuario para el timeline de DaVinci Resolve. |
| Ubicación del código | Raíz de `Generador_Subtitulos/` | Estructura directa en la raíz del repositorio sin subcarpeta adicional. |

## Notas del entorno local (verificadas en T00)

- **Python detectado:** `3.14.7` en `C:\Users\yorda\AppData\Local\Python\bin\python.exe` (el comando genérico `python` del PATH apunta al alias de Microsoft Store; usar `.venv\Scripts\python.exe`). Al instalar `faster-whisper` y `PySide6` en tareas posteriores, verificar compatibilidad de wheels con Python 3.14.
- **FFmpeg:** se creó la carpeta `bin/ffmpeg/` (ignorada en Git salvo `.gitkeep`) para alojar `ffmpeg.exe` y `ffprobe.exe` localmente sin depender del `PATH` global. La resolución de FFmpeg buscará primero en `bin/ffmpeg/` y luego en el `PATH` del sistema. Es requisito colocar FFmpeg compilado con `libass` antes de ejecutar `T02`.
- **Fixtures:** el usuario preparará `tests/fixtures/audio_limpio.wav` y `tests/fixtures/audio_ruido.wav` antes de `T02`.
