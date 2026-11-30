"""Reproductor de video con overlay de subtítulos en tiempo real y vista previa libass."""

from __future__ import annotations

import tempfile
from bisect import bisect_right
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QThread, QUrl, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (
    QComboBox,
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.errors import SubtitulosError
from core.models import Project, Segment, Style
from exporters.ass import AssExporter
from renderers.overlay_alpha import render_preview_frame


def _format_mm_ss(ms: int) -> str:
    """Formatea milisegundos como MM:SS para la barra del reproductor."""
    total_sec = max(0, int(ms // 1000))
    mins, secs = divmod(total_sec, 60)
    return f"{mins:02d}:{secs:02d}"


def compute_safe_rect(scene_rect: QRectF, mode: str = "auto") -> QRectF:
    """Devuelve el recuadro completo del video (tocando todos los bordes) para 16:9 y 9:16."""
    w = scene_rect.width()
    h = scene_rect.height()
    # 1 px de resguardo para que el trazo blanco de 2 px sea visible en los 4 bordes
    inset = min(1.5, w * 0.005, h * 0.005)
    return QRectF(
        scene_rect.left() + inset,
        scene_rect.top() + inset,
        max(10.0, w - 2.0 * inset),
        max(10.0, h - 2.0 * inset),
    )


class SafeAreaItem(QGraphicsItem):
    """Recuadro blanco discontinuo que muestra los límites máximos seguros para subtítulos."""

    def __init__(self, scene_rect: QRectF) -> None:
        super().__init__()
        self._scene_rect = QRectF(scene_rect)
        self._mode: str = "auto"
        self.setZValue(5.0)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def set_scene_rect(self, rect: QRectF) -> None:
        """Actualiza el área del video para recalcular el recuadro de márgenes."""
        self.prepareGeometryChange()
        self._scene_rect = QRectF(rect)
        self.update()

    def set_mode(self, mode: str) -> None:
        """Fija el modo de márgenes ('auto', '16:9', '9:16')."""
        self._mode = mode
        self.update()

    def boundingRect(self) -> QRectF:
        """Devuelve el rectángulo delimitador del área segura."""
        return self._scene_rect

    def paint(self, painter: QPainter, _option, _widget=None) -> None:
        """Dibuja el recuadro blanco con lápices cosméticos nítidos en cualquier resolución."""
        safe = compute_safe_rect(self._scene_rect, mode=self._mode)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Trazo oscuro de contraste debajo del blanco para que destaque sobre cualquier escena
        pen_bg = QPen(QColor(0, 0, 0, 160), 3.5, Qt.PenStyle.DashLine)
        pen_bg.setCosmetic(True)
        painter.setPen(pen_bg)
        painter.drawRect(safe)

        pen_dash = QPen(QColor(255, 255, 255, 240), 2.0, Qt.PenStyle.DashLine)
        pen_dash.setCosmetic(True)
        painter.setPen(pen_dash)
        painter.drawRect(safe)

        # Esquinas blancas sólidas para mayor claridad visual
        pen_corner = QPen(QColor(255, 255, 255, 255), 3.0, Qt.PenStyle.SolidLine)
        pen_corner.setCosmetic(True)
        painter.setPen(pen_corner)
        c = min(32.0, safe.width() * 0.08, safe.height() * 0.08)
        l, t, r, b = safe.left(), safe.top(), safe.right(), safe.bottom()
        painter.drawLine(int(l), int(t), int(l + c), int(t))
        painter.drawLine(int(l), int(t), int(l), int(t + c))
        painter.drawLine(int(r), int(t), int(r - c), int(t))
        painter.drawLine(int(r), int(t), int(r), int(t + c))
        painter.drawLine(int(l), int(b), int(l + c), int(b))
        painter.drawLine(int(l), int(b), int(l), int(b - c))
        painter.drawLine(int(r), int(b), int(r - c), int(b))
        painter.drawLine(int(r), int(b), int(r), int(b - c))

        is_vert = (self._mode == "9:16") or (self._mode == "auto" and self._scene_rect.height() > self._scene_rect.width())
        label = "Márgenes 9:16 Vertical" if is_vert else "Márgenes 16:9 Panorámico"
        font_px = max(12, int(round(self._scene_rect.height() * 0.025)))
        font = QFont("Segoe UI")
        font.setPixelSize(font_px)
        font.setBold(True)
        painter.setFont(font)
        pad_x = max(8.0, self._scene_rect.width() * 0.01)
        pad_y = font_px + max(6.0, self._scene_rect.height() * 0.008)
        painter.setPen(QColor(0, 0, 0, 200))
        painter.drawText(int(l + pad_x + 1), int(t + pad_y + 1), label)
        painter.setPen(QColor(255, 255, 255, 240))
        painter.drawText(int(l + pad_x), int(t + pad_y), label)

        painter.restore()


class SubtitleOverlayItem(QGraphicsItem):
    """Elemento vectorial arrastrable que dibuja el subtítulo activo sobre el video."""

    def __init__(
        self,
        scene_rect: QRectF,
        on_position_changed: Callable[[int, int], None] | None = None,
    ) -> None:
        super().__init__()
        self._rect = QRectF(scene_rect)
        self._text: str = ""
        self._style: Style = Style(id="default")
        self._ref_height: int = 1080
        self._segment: Segment | None = None
        self._current_ms: int = 0
        self._margin_mode: str = "auto"
        self._on_position_changed = on_position_changed
        self._dragging = False
        self.setZValue(10.0)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def set_margin_mode(self, mode: str) -> None:
        """Establece el modo de márgenes ('auto', '16:9', '9:16')."""
        self._margin_mode = mode
        self.update()

    def set_scene_rect(self, rect: QRectF) -> None:
        """Actualiza el área de dibujo del overlay."""
        self.prepareGeometryChange()
        self._rect = QRectF(rect)
        self.update()

    def set_subtitle(
        self,
        text: str,
        style: Style,
        ref_height: int = 1080,
        segment: Segment | None = None,
        current_ms: int = 0,
    ) -> None:
        """Actualiza el texto, estilo y estado temporal del subtítulo mostrado sobre el video."""
        self._text = text
        self._style = style.model_copy(deep=True)
        self._ref_height = max(1, ref_height)
        self._segment = segment
        self._current_ms = current_ms
        self.update()

    def compute_animation_state(self) -> tuple[float, float, float, float]:
        """Calcula (opacidad, escala, desplazamiento_y_ref, ratio_typewriter) para el instante actual."""
        seg = self._segment
        if seg is None:
            return 1.0, 1.0, 0.0, 1.0

        elapsed = max(0, self._current_ms - seg.start_ms)
        remaining = max(0, seg.end_ms - self._current_ms)
        opacity = 1.0
        scale_fx = 1.0
        offset_y_ref = 0.0
        reveal_ratio = 1.0

        # Efecto de entrada
        fx_in = seg.effect_in.name
        dur_in = max(1, seg.effect_in.duration_ms)
        if fx_in != "none" and elapsed < dur_in:
            t_in = max(0.0, min(1.0, elapsed / float(dur_in)))
            if fx_in == "fade":
                opacity *= max(0.15, t_in) if elapsed == 0 else t_in
            elif fx_in == "pop":
                if t_in < 0.5:
                    scale_fx *= 0.8 + (0.35 * (t_in / 0.5))
                else:
                    scale_fx *= 1.15 - (0.15 * ((t_in - 0.5) / 0.5))
            elif fx_in == "slide":
                offset_y_ref += float(seg.effect_in.params.get("offset_y", 60)) * (1.0 - t_in)
            elif fx_in == "typewriter":
                reveal_ratio = max(0.1, t_in)

        # Efecto de salida
        fx_out = seg.effect_out.name
        dur_out = max(1, seg.effect_out.duration_ms)
        if fx_out != "none" and remaining < dur_out:
            t_out = max(0.0, min(1.0, remaining / float(dur_out)))
            if fx_out == "fade":
                opacity *= t_out
            elif fx_out == "pop":
                scale_fx *= 0.8 + 0.2 * t_out
            elif fx_out == "slide":
                offset_y_ref += float(seg.effect_out.params.get("offset_y", 60)) * (1.0 - t_out)
            elif fx_out == "typewriter":
                reveal_ratio = min(reveal_ratio, max(0.1, t_out))

        return opacity, scale_fx, offset_y_ref, reveal_ratio

    def current_text(self) -> str:
        """Devuelve el texto actualmente visible en el overlay."""
        if not self._text.strip():
            return ""
        return self._text.upper() if self._style.uppercase else self._text

    def boundingRect(self) -> QRectF:
        """Devuelve el rectángulo delimitador del overlay."""
        return self._rect

    def paint(self, painter: QPainter, _option, _widget=None) -> None:
        """Renderiza texto multilínea con sombra, contorno y efectos animados en vivo."""
        texto = self.current_text()
        if not texto:
            return

        opacity, scale_fx, offset_y_ref, reveal_ratio = self.compute_animation_state()
        if reveal_ratio < 1.0:
            chars = max(1, int(round(len(texto) * reveal_ratio)))
            texto = texto[:chars]

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setOpacity(max(0.0, min(1.0, opacity)))

        scale = self._rect.height() / float(self._ref_height)
        font_px = max(12, int(round(self._style.font_size * scale)))
        font = QFont(self._style.font_name)
        font.setPixelSize(font_px)
        font.setBold(self._style.bold)

        metrics = QFontMetrics(font)
        lineas = [line for line in texto.splitlines() if line.strip()]
        if not lineas:
            painter.restore()
            return

        safe = compute_safe_rect(self._rect, mode=self._margin_mode)
        line_height = metrics.lineSpacing()
        total_height = line_height * len(lineas)
        margin_v_scene = self._style.margin_v * scale

        # Limitar posición vertical estrictamente dentro del recuadro blanco seguro
        min_top = safe.top()
        max_top = max(min_top, safe.bottom() - total_height)
        desired_top = self._rect.bottom() - margin_v_scene - total_height
        clamped_top = max(min_top, min(max_top, desired_top)) + (offset_y_ref * scale)
        base_y = clamped_top + metrics.ascent()

        if abs(scale_fx - 1.0) > 1e-3:
            anchor_x = safe.center().x()
            anchor_y = clamped_top + total_height / 2.0
            painter.translate(anchor_x, anchor_y)
            painter.scale(scale_fx, scale_fx)
            painter.translate(-anchor_x, -anchor_y)

        alignment = self._style.alignment
        outline_px = max(0.0, self._style.outline_width * scale * 1.4)
        shadow_px = max(0.0, self._style.shadow_offset * scale)

        primary_color = QColor(self._style.primary_color)
        if (
            self._segment is not None
            and self._segment.effect_in.name == "karaoke"
            and self._style.highlight_color
        ):
            dur_seg = max(1, self._segment.end_ms - self._segment.start_ms)
            if self._current_ms >= self._segment.start_ms + dur_seg * 0.35:
                primary_color = QColor(self._style.highlight_color)
        outline_color = QColor(self._style.outline_color)
        shadow_color = QColor(self._style.shadow_color)
        shadow_color.setAlpha(180)

        for idx, linea in enumerate(lineas):
            line_w = metrics.horizontalAdvance(linea)
            if alignment in (1, 4, 7):
                x = safe.left()
            elif alignment in (3, 6, 9):
                x = max(safe.left(), safe.right() - line_w)
            else:
                x = safe.center().x() - (line_w / 2.0)
            x = max(safe.left(), min(max(safe.left(), safe.right() - line_w), x))
            y = base_y + idx * line_height

            path = QPainterPath()
            path.addText(x, y, font, linea)

            if shadow_px > 0:
                shadow_path = QPainterPath(path)
                shadow_path.translate(shadow_px, shadow_px)
                painter.fillPath(shadow_path, QBrush(shadow_color))

            if outline_px > 0:
                pen = QPen(outline_color, outline_px * 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                painter.strokePath(path, pen)

            painter.fillPath(path, QBrush(primary_color))

        painter.restore()

    def move_to_scene_point(self, x: float, y: float) -> tuple[int, int]:
        """Mueve el subtítulo al punto (x, y) clampeado al recuadro blanco y devuelve (alignment, margin_v)."""
        safe = compute_safe_rect(self._rect, mode=self._margin_mode)
        clamped_x = max(safe.left(), min(safe.right(), x))
        clamped_y = max(safe.top(), min(safe.bottom(), y))

        rel_x = (clamped_x - safe.left()) / max(1.0, safe.width())
        if rel_x < 0.33:
            alignment = 1
        elif rel_x > 0.67:
            alignment = 3
        else:
            alignment = 2

        scale = self._rect.height() / float(self._ref_height)
        dist_from_bottom_scene = max(0.0, self._rect.bottom() - clamped_y)
        min_margin_v = int(round((self._rect.bottom() - safe.bottom()) / scale))
        max_margin_v = int(round((self._rect.bottom() - safe.top()) / scale))
        margin_v = max(min_margin_v, min(max_margin_v, int(round(dist_from_bottom_scene / scale))))

        self._style.alignment = alignment
        self._style.margin_v = margin_v
        self.update()

        if self._on_position_changed is not None:
            self._on_position_changed(alignment, margin_v)
        return alignment, margin_v

    def mousePressEvent(self, event) -> None:
        """Inicia el arrastre del subtítulo con botón izquierdo."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            pos = event.pos()
            self.move_to_scene_point(pos.x(), pos.y())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """Actualiza la posición del subtítulo mientras se arrastra."""
        if self._dragging:
            pos = event.pos()
            self.move_to_scene_point(pos.x(), pos.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """Finaliza el arrastre del subtítulo."""
        if self._dragging:
            self._dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _PreviewWorker(QThread):
    """Renderiza un frame exacto con libass en segundo plano."""

    ready = Signal(str)
    failed = Signal(str)

    def __init__(self, project: Project, timestamp_ms: int, output_png: Path, parent=None) -> None:
        super().__init__(parent)
        self.project = project.model_copy(deep=True)
        self.timestamp_ms = timestamp_ms
        self.output_png = output_png

    def run(self) -> None:
        """Exporta el ASS temporal y renderiza el frame PNG."""
        try:
            ass_path = self.output_png.with_suffix(".ass")
            AssExporter().export(self.project, ass_path)
            video_path = Path(self.project.audio_path) if self.project.audio_path else None
            if video_path is not None and video_path.suffix.lower() not in (".mp4", ".mov", ".mkv", ".avi"):
                video_path = None
            render_preview_frame(
                project=self.project,
                ass_path=ass_path,
                output_png=self.output_png,
                timestamp_ms=self.timestamp_ms,
                video_path=video_path,
            )
            self.ready.emit(str(self.output_png))
        except SubtitulosError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Error al generar vista previa: {exc}")


class PreviewWidget(QWidget):
    """Reproductor de video con subtítulos en vivo encima y controles de transporte."""

    playback_position_changed = Signal(int)
    video_resolution_detected = Signal(int, int)
    subtitle_position_changed = Signal(int, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="sub_preview_")
        self._worker: _PreviewWorker | None = None
        self._project: Project | None = None
        self._segment_starts: list[int] = []
        self._current_ms: int = 0
        self._duration_ms: int = 0
        self._slider_pressed: bool = False
        self._pending_first_frame: bool = False

        self._scene_rect = QRectF(0, 0, 640, 360)
        self._setup_ui()
        self._setup_player()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # Escena de video + overlay vectorial de subtítulos
        self.scene = QGraphicsScene(self._scene_rect, self)
        self.scene.setBackgroundBrush(QBrush(QColor("#0F1115")))

        self.video_item = QGraphicsVideoItem()
        self.video_item.setSize(self._scene_rect.size())
        self.scene.addItem(self.video_item)

        self.safe_area_item = SafeAreaItem(self._scene_rect)
        self.scene.addItem(self.safe_area_item)

        self.overlay_item = SubtitleOverlayItem(
            self._scene_rect,
            on_position_changed=self.subtitle_position_changed.emit,
        )
        self.scene.addItem(self.overlay_item)

        self.graphics_view = QGraphicsView(self.scene, self)
        self.graphics_view.setMinimumSize(420, 240)
        self.graphics_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.graphics_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.graphics_view.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.graphics_view.setStyleSheet("border: 1px solid #2E333D; border-radius: 6px; background: #0F1115;")
        layout.addWidget(self.graphics_view, stretch=1)

        # Label oculto usado para compatibilidad con render_sync (libass PNG)
        self.lbl_image = QLabel(self)
        self.lbl_image.hide()

        # Barra de controles de reproducción
        controls = QHBoxLayout()
        controls.setSpacing(8)

        self.btn_play_pause = QPushButton("▶ Reproducir")
        self.btn_play_pause.setFixedWidth(112)
        self.btn_stop = QPushButton("⏹")
        self.btn_stop.setFixedWidth(36)
        self.btn_stop.setToolTip("Detener reproducción")

        self.slider_position = QSlider(Qt.Orientation.Horizontal)
        self.slider_position.setRange(0, 0)

        self.lbl_time = QLabel("00:00 / 00:00")
        self.lbl_time.setMinimumWidth(92)
        self.lbl_time.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.btn_mute = QPushButton("🔊")
        self.btn_mute.setFixedWidth(36)
        self.btn_mute.setToolTip("Silenciar / Activar audio")

        self.btn_toggle_margins = QPushButton("⬜ Márgenes")
        self.btn_toggle_margins.setCheckable(True)
        self.btn_toggle_margins.setChecked(True)
        self.btn_toggle_margins.setToolTip("Mostrar u ocultar el recuadro blanco de márgenes máximos")
        self.btn_toggle_margins.toggled.connect(self.safe_area_item.setVisible)

        self.combo_margin_format = QComboBox()
        self.combo_margin_format.addItem("Auto", "auto")
        self.combo_margin_format.addItem("16:9 Panorámico", "16:9")
        self.combo_margin_format.addItem("9:16 Vertical", "9:16")
        self.combo_margin_format.setToolTip("Formato del recuadro blanco de márgenes")
        self.combo_margin_format.currentIndexChanged.connect(self._on_margin_format_changed)

        controls.addWidget(self.btn_play_pause)
        controls.addWidget(self.btn_stop)
        controls.addWidget(self.slider_position, stretch=1)
        controls.addWidget(self.lbl_time)
        controls.addWidget(self.btn_mute)
        controls.addWidget(self.btn_toggle_margins)
        controls.addWidget(self.combo_margin_format)
        layout.addLayout(controls)

    def _setup_player(self) -> None:
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(0.85)

        self.media_player = QMediaPlayer(self)
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_item)

        self.media_player.positionChanged.connect(self._on_position_changed)
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.media_player.playbackStateChanged.connect(self._on_playback_state_changed)
        self.media_player.mediaStatusChanged.connect(self._on_media_status_changed)
        self.video_item.nativeSizeChanged.connect(self._on_native_size_changed)

        self.btn_play_pause.clicked.connect(self.toggle_play_pause)
        self.btn_stop.clicked.connect(self.stop_playback)
        self.btn_mute.clicked.connect(self._toggle_mute)
        self.slider_position.sliderPressed.connect(self._on_slider_pressed)
        self.slider_position.sliderReleased.connect(self._on_slider_released)
        self.slider_position.sliderMoved.connect(self._on_slider_moved)

    def resizeEvent(self, event) -> None:
        """Ajusta la escena manteniendo la relación de aspecto al redimensionar."""
        super().resizeEvent(event)
        self.graphics_view.fitInView(self._scene_rect, Qt.AspectRatioMode.KeepAspectRatio)

    def set_media(self, path: Path | None) -> None:
        """Carga un archivo de video o audio en el reproductor y muestra el primer frame."""
        self.media_player.stop()
        self._current_ms = 0
        if path is not None and path.exists():
            self._pending_first_frame = True
            self.media_player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        else:
            self._pending_first_frame = False
            self.media_player.setSource(QUrl())
        self.refresh_overlay()

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        """Al terminar de cargar el archivo, pausa en el frame 0 para mostrar imagen inmediata."""
        if self._pending_first_frame and status in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
        ):
            self._pending_first_frame = False
            self.media_player.pause()
            self.media_player.setPosition(0)

    def _on_native_size_changed(self, size) -> None:
        """Ajusta automáticamente la relación de aspecto (ej. 9:16 vertical o 16:9 horizontal)."""
        w = int(round(size.width()))
        h = int(round(size.height()))
        if w <= 0 or h <= 0:
            return
        self._scene_rect = QRectF(0, 0, float(w), float(h))
        self.scene.setSceneRect(self._scene_rect)
        self.video_item.setSize(self._scene_rect.size())
        self.safe_area_item.set_scene_rect(self._scene_rect)
        self.overlay_item.set_scene_rect(self._scene_rect)
        self.graphics_view.fitInView(self._scene_rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.video_resolution_detected.emit(w, h)
        self.refresh_overlay()

    def _on_margin_format_changed(self, _index: int) -> None:
        mode = str(self.combo_margin_format.currentData() or "auto")
        self.safe_area_item.set_mode(mode)
        self.overlay_item.set_margin_mode(mode)
        if mode == "16:9":
            self._apply_scene_dimensions(1920, 1080)
        elif mode == "9:16":
            self._apply_scene_dimensions(1080, 1920)
        elif self._project is not None and self._project.width > 0 and self._project.height > 0:
            self._apply_scene_dimensions(self._project.width, self._project.height)

    def _apply_scene_dimensions(self, w: int, h: int) -> None:
        """Actualiza el rectángulo de la escena para que el recuadro blanco cubra todo el lienzo."""
        if w <= 0 or h <= 0:
            return
        self._scene_rect = QRectF(0, 0, float(w), float(h))
        self.scene.setSceneRect(self._scene_rect)
        self.video_item.setSize(self._scene_rect.size())
        self.safe_area_item.set_scene_rect(self._scene_rect)
        self.overlay_item.set_scene_rect(self._scene_rect)
        self.graphics_view.fitInView(self._scene_rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.refresh_overlay()

    def set_project(self, project: Project) -> None:
        """Asocia el proyecto actual para sincronizar subtítulos y estilos en tiempo real."""
        self._project = project
        self._segment_starts = [seg.start_ms for seg in project.segments]
        if project.width > 0 and project.height > 0:
            aspect = project.width / float(project.height)
            scene_h = 360.0
            scene_w = round(scene_h * aspect)
            self._scene_rect = QRectF(0, 0, scene_w, scene_h)
            self.scene.setSceneRect(self._scene_rect)
            self.video_item.setSize(self._scene_rect.size())
            self.safe_area_item.set_scene_rect(self._scene_rect)
            self.overlay_item.set_scene_rect(self._scene_rect)
            self.graphics_view.fitInView(self._scene_rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.refresh_overlay()

    def toggle_play_pause(self) -> None:
        """Alterna entre reproducir y pausar el video."""
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
        else:
            self.media_player.play()

    def stop_playback(self) -> None:
        """Detiene la reproducción y vuelve al inicio."""
        self.media_player.stop()
        self._current_ms = 0
        self.slider_position.setValue(0)
        self._update_time_label()
        self.refresh_overlay()

    def seek_to_ms(self, ms: int) -> None:
        """Salta el reproductor al milisegundo indicado y actualiza el subtítulo visible."""
        target = max(0, int(ms))
        self._current_ms = target
        if self.media_player.source().isValid():
            self.media_player.setPosition(target)
        if not self._slider_pressed and self.slider_position.maximum() >= target:
            self.slider_position.setValue(target)
        self._update_time_label()
        self.refresh_overlay()

    def active_subtitle_text(self) -> str:
        """Devuelve el texto del subtítulo visible actualmente sobre el video."""
        return self.overlay_item.current_text()

    def refresh_overlay(self) -> None:
        """Busca el segmento activo para el tiempo actual y lo pinta encima del video."""
        if self._project is None:
            self.overlay_item.set_subtitle("", Style(id="default"))
            return

        seg = self._find_segment_at(self._current_ms)
        if seg is None:
            self.overlay_item.set_subtitle("", Style(id="default"), ref_height=self._project.height)
            return

        style = self._project.styles.get(seg.style_id) or self._project.styles.get("default") or Style(id="default")
        self.overlay_item.set_subtitle(
            seg.text,
            style,
            ref_height=self._project.height,
            segment=seg,
            current_ms=self._current_ms,
        )

    def _find_segment_at(self, ms: int) -> Segment | None:
        if self._project is None or not self._project.segments:
            return None
        if len(self._segment_starts) != len(self._project.segments):
            self._segment_starts = [seg.start_ms for seg in self._project.segments]
        idx = bisect_right(self._segment_starts, ms) - 1
        if idx >= 0:
            seg = self._project.segments[idx]
            if seg.start_ms <= ms <= seg.end_ms:
                return seg
        return None

    def _on_position_changed(self, position_ms: int) -> None:
        self._current_ms = int(position_ms)
        if not self._slider_pressed:
            self.slider_position.setValue(self._current_ms)
        self._update_time_label()
        self.refresh_overlay()
        self.playback_position_changed.emit(self._current_ms)

    def _on_duration_changed(self, duration_ms: int) -> None:
        self._duration_ms = max(0, int(duration_ms))
        self.slider_position.setRange(0, self._duration_ms)
        self._update_time_label()

    def _on_playback_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.btn_play_pause.setText("⏸ Pausar")
        else:
            self.btn_play_pause.setText("▶ Reproducir")

    def _on_slider_pressed(self) -> None:
        self._slider_pressed = True

    def _on_slider_released(self) -> None:
        self._slider_pressed = False
        self.seek_to_ms(self.slider_position.value())

    def _on_slider_moved(self, value: int) -> None:
        self._current_ms = int(value)
        self._update_time_label()
        self.refresh_overlay()

    def _toggle_mute(self) -> None:
        muted = not self.audio_output.isMuted()
        self.audio_output.setMuted(muted)
        self.btn_mute.setText("🔇" if muted else "🔊")

    def _update_time_label(self) -> None:
        self.lbl_time.setText(f"{_format_mm_ss(self._current_ms)} / {_format_mm_ss(self._duration_ms)}")

    def render_sync(self, project: Project, timestamp_ms: int = 0) -> Path:
        """Renderiza un frame PNG exacto con libass y actualiza el pixmap interno."""
        self.set_project(project)
        self._current_ms = max(0, int(timestamp_ms))
        self.refresh_overlay()

        png_path = Path(self._tmp_dir.name) / "preview.png"
        ass_path = Path(self._tmp_dir.name) / "preview.ass"
        AssExporter().export(project, ass_path)
        video_path = Path(project.audio_path) if project.audio_path else None
        if video_path is not None and video_path.suffix.lower() not in (".mp4", ".mov", ".mkv", ".avi"):
            video_path = None
        render_preview_frame(
            project=project,
            ass_path=ass_path,
            output_png=png_path,
            timestamp_ms=timestamp_ms,
            video_path=video_path,
        )
        self._apply_pixmap(str(png_path))
        return png_path

    def update_preview(self, project: Project, timestamp_ms: int = 0) -> None:
        """Actualiza el overlay en tiempo real sobre el reproductor de video."""
        self._project = project
        self._current_ms = max(0, int(timestamp_ms))
        self.refresh_overlay()

    def _apply_pixmap(self, png_path: str) -> None:
        pixmap = QPixmap(png_path)
        if not pixmap.isNull():
            self.lbl_image.setPixmap(pixmap)

    def closeEvent(self, event) -> None:
        """Detiene el reproductor, espera hilos activos y limpia temporales al cerrar."""
        self.media_player.stop()
        self.media_player.setVideoOutput(None)
        self.media_player.setAudioOutput(None)
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(5000)
        self._tmp_dir.cleanup()
        super().closeEvent(event)
