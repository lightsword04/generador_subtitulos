# 🎬 Generador de Subtítulos para DaVinci Resolve Free

Aplicación de escritorio para **Windows** construida con **Python**, **PySide6**, **faster-whisper** y **FFmpeg (`libass`)** que convierte cualquier audio o video en **subtítulos con tiempos exactos al frame**, listos para editar en vivo y exportar directamente a **DaVinci Resolve Free**.

> **Audio o video entra → Subtítulos precisos, estilizados y sincronizados salen.**  
> 100% local, sin nube, sin cuentas y sin suscripciones.

---

## ✨ Funcionalidades principales

- **🎙️ Transcripción precisa palabra por palabra (`faster-whisper`):**
  - Extracción automática de audio a WAV mono 16 kHz con FFmpeg.
  - Timestamps por palabra (`word_timestamps=True`) y filtro de voz (`vad_filter=True`).
  - Detección automática de GPU NVIDIA (`float16`) con respaldo automático a CPU (`int8`) si falta `cublas64_12.dll`.
  - Progreso en tiempo real (incluyendo fase de descarga/carga del modelo) y cancelación limpia.
- **✂️ Control total de letras, palabras y líneas:**
  - Define exactamente **máximo de letras por línea** (`5–84`), **líneas por pantalla** (`1` o `2`) y **máximo de palabras** (`Auto` o `1–20`).
  - Botón **↻ Re-agrupar** para cambiar el ritmo de los subtítulos al instante sin volver a transcribir.
  - Contador en vivo de bloques totales, letras, palabras y líneas del subtítulo seleccionado.
- **▶️ Reproductor de video con edición en vivo:**
  - Reproduce tu video dentro de la app (`Ctrl+Espacio` para Play/Pausa) con los subtítulos dibujados encima en tiempo real.
  - Edita cualquier texto y míralo cambiar **al instante** sobre el video, optimizado incluso para videos largos de 30+ minutos (miles de bloques sin congelamientos).
- **📐 Posicionamiento libre con recuadro de márgenes (16:9 y 9:16):**
  - Arrastra el subtítulo con el ratón directamente sobre la imagen dentro de un recuadro blanco guía que cubre todo el borde del video.
  - Selector de formato **Auto**, **16:9 Panorámico** o **9:16 Vertical**.
- **🎨 Estilos, efectos independientes y presets guardables:**
  - Fuente, tamaño, negrita, mayúsculas, colores de relleno/contorno/sombra, grosor de contorno y desplazamiento de sombra.
  - Efectos de **entrada y salida independientes** (`none`, `fade`, `pop`, `slide`, `typewriter`, `karaoke`) animados en vivo sobre el video, aplicables a todo el proyecto o por bloque individual.
  - **Presets completos guardables:** guarda tu estilo + efectos en un clic (`styles/presets/*.json`) para reutilizarlos en otros proyectos.
- **🚀 Exportación profesional lista para DaVinci Resolve Free:**
  - **SRT (`.srt`)**: texto limpio con tiempos ajustados al frame del timeline.
  - **ASS (`.ass`)**: conserva tipografía, colores, contorno, sombra y efectos avanzados.
  - **FCPXML (`.fcpxml`)**: un clip `<title>` por subtítulo para editar dentro del timeline de Resolve.
  - **Overlay Alpha (`.mov` ProRes 4444)**: video con fondo transparente (`yuva444p10le`/`yuva444p12le`) para arrastrar directamente sobre tu pista en Resolve Free conservando el 100% de estilos y animaciones.
  - **Video Quemado (`.mp4`)**: subtítulos renderizados sobre el video original conservando el audio sin recodificar.

---

## 🔄 Flujo de trabajo

```mermaid
flowchart TD
    A["Video o Audio de entrada"] --> B["FFmpeg: extraer WAV mono 16 kHz"]
    B --> C["faster-whisper: transcripción palabra por palabra"]
    C --> D["Ajuste de largo (letras / líneas / palabras) y edición en vivo"]
    D --> E["Estilos, efectos (in/out) y posición sobre el video"]
    E --> F["SRT (.srt)"]
    E --> G["FCPXML (.fcpxml)"]
    E --> H["ASS (.ass)"]
    H --> I["Overlay Alpha ProRes 4444 (.mov)"]
    H --> J["Video Quemado (.mp4)"]
```

---

## 🛠️ Requisitos e instalación (Windows)

### 1. Requisitos previos
- **Windows 10 / 11**
- **Python 3.11+** (probado hasta Python 3.14)
- **FFmpeg compilado con `libass`** (y `prores_ks` para overlay alpha)

### 2. Clonar y crear entorno virtual
```powershell
git clone https://github.com/lightsword04/generador_subtitulos.git
cd generador_subtitulos
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

### 3. Colocar FFmpeg en el proyecto
Descarga una compilación completa de FFmpeg para Windows con `libass` (por ejemplo, `ffmpeg-release-full` de `gyan.dev`) y coloca los ejecutables en:
```text
bin/ffmpeg/bin/ffmpeg.exe
bin/ffmpeg/bin/ffprobe.exe
```
*(La aplicación también detecta `bin/ffmpeg/ffmpeg.exe` o FFmpeg instalado en el `PATH` del sistema).*

---

## ▶️ Uso rápido

Ejecuta la aplicación desde la raíz del proyecto:
```powershell
.venv\Scripts\python.exe main.py
```

1. Pulsa **📂 Cargar Video/Audio** para abrir tu archivo.
2. Elige el modelo de Whisper (`tiny` para pruebas rápidas, `small` o `medium` para mayor precisión) y haz clic en **✨ Transcribir**.
3. Ajusta **Máx. letras/línea**, **Líneas** y **Máx. palabras** y pulsa **↻ Re-agrupar** si deseas bloques más cortos o largos.
4. Edita textos, arrastra el subtítulo sobre el video, configura **Estilo y Efectos** y guarda tu preset si lo deseas.
5. Ve a la pestaña **🚀 Exportar y Render**, verifica **FPS** y **Offset**, y genera tu `.srt`, `.fcpxml`, `.ass`, **Overlay Alpha `.mov`** o **Video Quemado `.mp4`**.

👉 Para ver todos los trucos y comparativa de formatos para DaVinci Resolve, consulta la **[Guía Rápida](docs/GUIA_RAPIDA.md)**.

---

## 🗂️ Estructura del proyecto

```text
Generador_Subtitulos/
├── main.py                 # Punto de entrada de la interfaz gráfica
├── pyproject.toml          # Dependencias y configuración de pytest
├── bin/ffmpeg/             # Binarios locales de FFmpeg/ffprobe (ignorados en Git)
├── core/                   # Modelos Pydantic, JSON I/O, errores, timing y transcripción
├── styles/                 # Motor de estilos ASS y presets JSON guardables
├── effects/                # Sistema extensible de efectos (fade, pop, slide, typewriter, karaoke)
├── exporters/              # Exportadores SRT, ASS y FCPXML
├── renderers/              # Renderizado FFmpeg + libass (overlay alpha ProRes 4444 y quemado)
├── ui/                     # Interfaz PySide6 (reproductor, editor en vivo, paneles)
├── docs/                   # Arquitectura, contratos, decisiones y guía rápida
└── tests/                  # Suite de pruebas automatizadas con pytest
```

---

## 🧪 Pruebas automatizadas

Para ejecutar toda la suite de pruebas:
```powershell
.venv\Scripts\pytest.exe -v
```
Incluye pruebas unitarias y de integración real con audio en `tests/fixtures/`, FFmpeg/`ffprobe`, exportadores y pruebas headless de la interfaz PySide6.
