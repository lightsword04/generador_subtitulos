# ⚡ Guía Rápida de Uso

Esta guía resume en pocos minutos cómo pasar de un video crudo a subtítulos listos en **DaVinci Resolve Free**.

---

## 1. Cargar y transcribir tu video
1. Abre la aplicación con `.venv\Scripts\python.exe main.py`.
2. Haz clic en **📂 Cargar Video/Audio**. El video aparecerá inmediatamente en el reproductor en su proporción real (horizontal o vertical).
3. Selecciona el **Modelo** de Whisper:
   - `tiny`: muy rápido, ideal para pruebas.
   - `small`: mejor equilibrio entre velocidad y precisión en español (recomendado).
   - `medium` / `large-v3`: máxima precisión (requiere más RAM/tiempo).
4. Haz clic en **✨ Transcribir**.
   - La primera vez que uses un modelo se descargará automáticamente a tu caché local (verás el estado en la barra inferior).
   - Puedes pulsar **Cancelar** en cualquier momento.

---

## 2. Controlar largo de letras, palabras y líneas
Debajo del reproductor, en **Gestión y Edición de Subtítulos**:
- **Máx. letras/línea (`5–84`):** controla exactamente cuántos caracteres caben por línea.
  - *Recomendado para Reels / Shorts / TikTok:* `14–20 letras` y `1 lín.`
  - *Recomendado para YouTube horizontal:* `32–42 letras` y `2 lín.`
- **Líneas (`1` o `2`):** elige si cada bloque ocupa 1 sola línea o hasta 2.
- **Máx. palabras (`Auto` o `1–20`):** limita cuántas palabras máximas salen por pantalla.
- **↻ Re-agrupar:** aplica la nueva longitud al instante usando los timestamps por palabra ya transcritos (**no vuelve a ejecutar Whisper**).

Debajo del cuadro de texto verás siempre el contador en vivo:
> `Bloques: 65 | Letras: 18 · Palabras: 3 · Líneas: 1`

---

## 3. Editar en vivo y mover la posición sobre el video
- **Reproducir / Pausar:** botón **▶ Reproducir** o atajo **`Ctrl + Espacio`**.
- **Edición instantánea:** haz clic en cualquier fila de la tabla (o deja que la reproducción la siga) y escribe en el cuadro de texto debajo del video. El cambio se refleja **al instante** encima de la imagen.
- **Mover el subtítulo:** haz clic y arrastra el texto directamente sobre el video.
  - El **recuadro blanco** marca los límites completos del video.
  - Usa el botón **⬜ Márgenes** para mostrarlo u ocultarlo, y el selector **Auto / 16:9 Panorámico / 9:16 Vertical** si quieres forzar una proporción.

---

## 4. Estilos, efectos y presets guardables
En la pestaña derecha **🎨 Estilo y Efectos**:
1. Personaliza **Fuente**, **Tamaño**, **Negrita**, **Mayúsculas**, **Colores** (relleno, contorno, sombra), **Grosor de contorno**, **Sombra**, **Alineación** y **Posición vertical**.
2. Elige un **Efecto de Entrada** y un **Efecto de Salida** independientes (`none`, `fade`, `pop`, `slide`, `typewriter`, `karaoke`) y su duración en milisegundos (por defecto **`1000 ms`** = 1 segundo).
   - Con **Aplicar a todos los subtítulos** marcado, el efecto se aplica a todo el proyecto de una vez.
   - Desmárcalo si solo quieres cambiar un subtítulo puntual.
3. **Guardar tu estilo completo:** pulsa **💾 Guardar** junto a *Preset*, escribe un nombre (por ejemplo `youtube_amarillo`) y quedará guardado con todos sus colores, posición y efectos para futuros videos.

---

## 5. Exportar para DaVinci Resolve Free

En la pestaña **🚀 Exportar y Render**, ajusta el **FPS del timeline** (por defecto `30.00`) y el **Desfase (offset)** si tu video no empieza en `00:00:00` dentro de Resolve:

| Formato | Qué incluye | Cuándo usarlo en DaVinci Resolve Free |
| --- | --- | --- |
| **SRT (`.srt`)** | Texto limpio + tiempos exactos al frame | Cuando quieres subtítulos editables en una pista de subtítulos estándar de Resolve. |
| **FCPXML (`.fcpxml`)** | Clips `<title>` individuales con fuente, tamaño y color básicos | Cuando quieres títulos en la pista de video de Resolve (puedes diseñar un **Text+** y usar **Paste Attributes** como Plan B). |
| **ASS (`.ass`)** | Todos los estilos, colores BGR, contorno, sombra y efectos | Para reproductores compatibles (`VLC` / `libass`) o como base para renderizado. |
| **Overlay Alpha (`.mov`)** | Video transparente **ProRes 4444** con el 100% de estilos y efectos | **Mejor opción visual en Resolve Free:** arrástralo a una pista de video arriba de tu clip y tendrás exactamente tu diseño animado. |
| **Video Quemado (`.mp4`)** | Video final con subtítulos incrustados y audio original intacto | Cuando ya terminaste tu edición y quieres el archivo listo para subir a redes. |
