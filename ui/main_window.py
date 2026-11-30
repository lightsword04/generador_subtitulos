"""Ventana principal de la aplicación en PySide6 con reproductor y edición en vivo."""

from __future__ import annotations

import tempfile
import threading
from bisect import bisect_right
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.errors import SubtitulosError, TranscripcionCanceladaError
from core.models import EffectRef, Project, Segment, Style
from core.project_io import load_project, save_project
from core.timing import segment_by_max_chars
from core.transcriber import transcribe_audio
from exporters.ass import AssExporter
from exporters.fcpxml import FcpxmlExporter
from exporters.srt import SrtExporter
from renderers.burn_in import render_burn_in
from renderers.overlay_alpha import render_overlay_alpha
from ui.preview import PreviewWidget
from ui.style_panel import StylePanel
from ui.subtitle_list import SubtitleListWidget

DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #16181D;
    color: #E6E8EC;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}
QGroupBox {
    background-color: #1F2229;
    border: 1px solid #2E333D;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #9BA4B5;
}
QPushButton {
    background-color: #272B35;
    border: 1px solid #383E4C;
    border-radius: 6px;
    padding: 6px 12px;
    color: #E6E8EC;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #323846;
    border-color: #4C5568;
}
QPushButton:pressed {
    background-color: #1F232B;
}
QPushButton:disabled {
    background-color: #1D2027;
    color: #636B7A;
    border-color: #262A33;
}
QPushButton#primaryButton {
    background-color: #2F80ED;
    border: 1px solid #3B8CF5;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#primaryButton:hover {
    background-color: #3B8CF5;
}
QPushButton#exportButton {
    background-color: #1E6F4E;
    border: 1px solid #278B62;
    color: #FFFFFF;
    font-weight: 600;
    padding: 8px 14px;
}
QPushButton#exportButton:hover {
    background-color: #278B62;
}
QPushButton#dangerButton {
    background-color: #7A2A2A;
    border: 1px solid #963636;
    color: #FFFFFF;
}
QPushButton#dangerButton:hover {
    background-color: #963636;
}
QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTableWidget {
    background-color: #111317;
    border: 1px solid #2E333D;
    border-radius: 6px;
    padding: 4px 8px;
    color: #F0F2F5;
    selection-background-color: #2F80ED;
}
QTableWidget {
    gridline-color: #252932;
    alternate-background-color: #191C22;
}
QHeaderView::section {
    background-color: #1F2229;
    color: #AEB6C4;
    border: none;
    border-bottom: 1px solid #2E333D;
    padding: 6px;
    font-weight: 600;
}
QTabWidget::pane {
    border: 1px solid #2E333D;
    border-radius: 8px;
    background-color: #1A1D24;
    padding: 4px;
}
QTabBar::tab {
    background-color: #1F2229;
    color: #9BA4B5;
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #2E333D;
    border-bottom: none;
}
QTabBar::tab:selected {
    background-color: #2F80ED;
    color: #FFFFFF;
    font-weight: 600;
}
QProgressBar {
    background-color: #111317;
    border: 1px solid #2E333D;
    border-radius: 6px;
    text-align: center;
    color: #FFFFFF;
    min-height: 18px;
}
QProgressBar::chunk {
    background-color: #2F80ED;
    border-radius: 5px;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #2A2F3A;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #2F80ED;
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QScrollArea {
    border: none;
    background: transparent;
}
"""


class TranscriptionWorker(QThread):
    """Hilo en segundo plano para transcribir audio sin bloquear la interfaz."""

    progress = Signal(float)
    status_changed = Signal(str)
    finished_segments = Signal(list, list, object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        audio_path: Path,
        model_size: str,
        max_chars: int,
        max_lines: int,
        max_words: int | None = None,
        language: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.audio_path = audio_path
        self.model_size = model_size
        self.max_chars = max_chars
        self.max_lines = max_lines
        self.max_words = max_words
        self.language = language
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        """Solicita la cancelación limpia de la transcripción."""
        self.cancel_event.set()

    def run(self) -> None:
        """Ejecuta la transcripción y aplica la segmentación elegida."""
        try:
            raw_segments, detected_lang = transcribe_audio(
                audio_path=self.audio_path,
                model_size=self.model_size,
                language=self.language,
                progress_callback=self.progress.emit,
                cancel_event=self.cancel_event,
                status_callback=self.status_changed.emit,
            )
            segmented = segment_by_max_chars(
                raw_segments,
                max_chars=self.max_chars,
                max_lines=self.max_lines,
                max_words=self.max_words,
            )
            self.finished_segments.emit(segmented, raw_segments, detected_lang)
        except TranscripcionCanceladaError:
            self.cancelled.emit()
        except SubtitulosError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Error inesperado durante la transcripción: {exc}")


class RenderWorker(QThread):
    """Hilo en segundo plano para renderizar overlay alpha o video quemado."""

    progress = Signal(float)
    finished_render = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        kind: str,
        project: Project,
        output_path: Path,
        video_path: Path | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.kind = kind
        self.project = project.model_copy(deep=True)
        self.output_path = output_path
        self.video_path = video_path
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        """Solicita la cancelación del renderizado."""
        self.cancel_event.set()

    def run(self) -> None:
        """Exporta el ASS temporal y ejecuta el renderizador seleccionado."""
        try:
            with tempfile.TemporaryDirectory(prefix="sub_render_") as tmp_dir:
                ass_path = Path(tmp_dir) / "render.ass"
                AssExporter().export(self.project, ass_path)
                if self.kind == "overlay":
                    render_overlay_alpha(
                        project=self.project,
                        ass_path=ass_path,
                        output_mov=self.output_path,
                        progress_callback=self.progress.emit,
                        cancel_event=self.cancel_event,
                    )
                else:
                    assert self.video_path is not None
                    render_burn_in(
                        project=self.project,
                        video_path=self.video_path,
                        ass_path=ass_path,
                        output_video=self.output_path,
                        progress_callback=self.progress.emit,
                        cancel_event=self.cancel_event,
                    )
            self.finished_render.emit(str(self.output_path))
        except TranscripcionCanceladaError:
            self.cancelled.emit()
        except SubtitulosError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Error inesperado durante el renderizado: {exc}")


class MainWindow(QMainWindow):
    """Ventana principal del Generador de Subtítulos con vista previa en vivo."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Generador de Subtítulos — DaVinci Resolve")
        self.resize(1320, 820)
        self.setStyleSheet(DARK_STYLESHEET)

        self.project = Project(
            audio_path="",
            styles={"default": Style(id="default")},
        )
        self._worker: TranscriptionWorker | None = None
        self._render_worker: RenderWorker | None = None
        self._raw_segments: list[Segment] = []
        self._segment_starts: list[int] = []
        self._syncing_editor: bool = False
        self._syncing_playback: bool = False
        self._syncing_segmentation_ui: bool = False

        self._resegment_timer = QTimer(self)
        self._resegment_timer.setSingleShot(True)
        self._resegment_timer.setInterval(250)
        self._resegment_timer.timeout.connect(self.apply_segmentation)

        self._setup_ui()
        self.preview_widget.set_project(self.project)

    def _setup_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        self.root_layout = QVBoxLayout(central)
        self.root_layout.setContentsMargins(12, 10, 12, 10)
        self.root_layout.setSpacing(10)

        # 1. Barra superior (archivo, proyecto, transcripción)
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        self.btn_load_media = QPushButton("📂 Cargar Video/Audio")
        self.btn_open_project = QPushButton("Abrir JSON")
        self.btn_save_project = QPushButton("Guardar JSON")

        self.lbl_media = QLabel("Sin archivo cargado")
        self.lbl_media.setStyleSheet("color: #9BA4B5; padding: 0 6px;")

        self.combo_model = QComboBox()
        self.combo_model.addItems(["small", "medium", "large-v3", "tiny"])
        self.combo_model.setToolTip("Modelo Whisper (tiny es más rápido; small/medium más precisos)")

        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["clasico", "tiktok", "personalizado"])
        self.combo_mode.setToolTip("Preset rápido de largo o personalizado")

        self.spin_max_chars = QSpinBox()
        self.spin_max_chars.setRange(5, 84)
        self.spin_max_chars.setValue(42)
        self.spin_max_chars.setSuffix(" letras")
        self.spin_max_chars.setToolTip("Máximo de caracteres por línea en cada subtítulo")

        self.spin_max_lines = QSpinBox()
        self.spin_max_lines.setRange(1, 2)
        self.spin_max_lines.setValue(2)
        self.spin_max_lines.setSuffix(" lín.")
        self.spin_max_lines.setToolTip("Máximo de líneas por subtítulo (1 o 2)")

        self.spin_max_words = QSpinBox()
        self.spin_max_words.setRange(0, 20)
        self.spin_max_words.setValue(0)
        self.spin_max_words.setSpecialValueText("Auto")
        self.spin_max_words.setSuffix(" pal.")
        self.spin_max_words.setToolTip("Máximo de palabras por pantalla (Auto = según largo de letras)")

        self.btn_resegment = QPushButton("↻ Aplicar largo")
        self.btn_resegment.setToolTip("Re-divide los subtítulos existentes con el largo elegido sin volver a transcribir")

        self.btn_transcribe = QPushButton("✨ Transcribir")
        self.btn_transcribe.setObjectName("primaryButton")
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setObjectName("dangerButton")
        self.btn_cancel.setEnabled(False)

        top_bar.addWidget(self.btn_load_media)
        top_bar.addWidget(self.btn_open_project)
        top_bar.addWidget(self.btn_save_project)
        top_bar.addWidget(self.lbl_media, stretch=1)
        top_bar.addWidget(QLabel("Modelo:"))
        top_bar.addWidget(self.combo_model)
        top_bar.addWidget(QLabel("Modo:"))
        top_bar.addWidget(self.combo_mode)
        top_bar.addWidget(QLabel("Largo:"))
        top_bar.addWidget(self.spin_max_chars)
        top_bar.addWidget(self.spin_max_lines)
        top_bar.addWidget(self.spin_max_words)
        top_bar.addWidget(self.btn_resegment)
        top_bar.addWidget(self.btn_transcribe)
        top_bar.addWidget(self.btn_cancel)
        self.root_layout.addLayout(top_bar)

        # 2. Área principal dividida con QSplitter
        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setHandleWidth(6)

        # Columna izquierda: reproductor + editor rápido + lista de subtítulos
        left_panel = QWidget(self)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 6, 0)
        left_layout.setSpacing(8)

        self.preview_widget = PreviewWidget(self)
        left_layout.addWidget(self.preview_widget, stretch=3)

        # Editor en vivo del subtítulo seleccionado
        editor_group = QGroupBox("Editar subtítulo seleccionado (en vivo sobre el video)")
        editor_layout = QVBoxLayout(editor_group)
        editor_layout.setSpacing(6)
        self.live_text_edit = QPlainTextEdit()
        self.live_text_edit.setPlaceholderText("Selecciona un subtítulo abajo o transcribe un video para editar su texto aquí...")
        self.live_text_edit.setMaximumHeight(74)
        editor_layout.addWidget(self.live_text_edit)

        editor_actions = QHBoxLayout()
        self.btn_add_segment = QPushButton("+ Nuevo subtítulo")
        self.btn_delete_segment = QPushButton("Eliminar seleccionado")
        lbl_hint = QLabel("Atajo: Ctrl+Espacio para Reproducir/Pausar")
        lbl_hint.setStyleSheet("color: #7E8799; font-size: 12px;")
        editor_actions.addWidget(self.btn_add_segment)
        editor_actions.addWidget(self.btn_delete_segment)
        editor_actions.addStretch(1)
        editor_actions.addWidget(lbl_hint)
        editor_layout.addLayout(editor_actions)
        left_layout.addWidget(editor_group)

        self.subtitle_list = SubtitleListWidget(self)
        self.subtitle_list.setAlternatingRowColors(True)
        left_layout.addWidget(self.subtitle_list, stretch=2)

        splitter.addWidget(left_panel)

        # Columna derecha: pestañas ordenadas (Estilo/Efectos y Exportar/Render)
        self.right_tabs = QTabWidget(self)

        self.style_panel = StylePanel(self)
        style_scroll = QScrollArea()
        style_scroll.setWidgetResizable(True)
        style_scroll.setWidget(self.style_panel)
        self.right_tabs.addTab(style_scroll, "🎨 Estilo y Efectos")

        export_tab = QWidget()
        export_layout = QVBoxLayout(export_tab)
        export_layout.setSpacing(12)

        timeline_group = QGroupBox("Sincronización con DaVinci Resolve")
        timeline_form = QFormLayout(timeline_group)
        self.spin_fps = QDoubleSpinBox()
        self.spin_fps.setRange(1.0, 120.0)
        self.spin_fps.setDecimals(2)
        self.spin_fps.setValue(self.project.fps)

        self.spin_offset = QSpinBox()
        self.spin_offset.setRange(-600000, 600000)
        self.spin_offset.setSingleStep(100)
        self.spin_offset.setSuffix(" ms")
        self.spin_offset.setValue(self.project.offset_ms)

        timeline_form.addRow("FPS del timeline:", self.spin_fps)
        timeline_form.addRow("Desfase (offset):", self.spin_offset)
        export_layout.addWidget(timeline_group)

        files_group = QGroupBox("Exportar archivos de subtítulos")
        files_layout = QVBoxLayout(files_group)
        files_layout.setSpacing(8)
        self.btn_export_srt = QPushButton("Exportar SRT (pista de subtítulos)")
        self.btn_export_srt.setObjectName("exportButton")
        self.btn_export_ass = QPushButton("Exportar ASS (con estilos y efectos)")
        self.btn_export_ass.setObjectName("exportButton")
        self.btn_export_fcpxml = QPushButton("Exportar FCPXML (títulos para Resolve)")
        self.btn_export_fcpxml.setObjectName("exportButton")
        files_layout.addWidget(self.btn_export_srt)
        files_layout.addWidget(self.btn_export_ass)
        files_layout.addWidget(self.btn_export_fcpxml)
        export_layout.addWidget(files_group)

        render_group = QGroupBox("Renderizar video con FFmpeg + libass")
        render_layout = QVBoxLayout(render_group)
        render_layout.setSpacing(8)
        self.btn_render_overlay = QPushButton("🎬 Render Overlay Alpha (.mov ProRes 4444)")
        self.btn_render_overlay.setObjectName("primaryButton")
        self.btn_render_burn = QPushButton("🔥 Render Video con Subtítulos Quemados (.mp4)")
        self.btn_render_burn.setObjectName("primaryButton")
        render_layout.addWidget(self.btn_render_overlay)
        render_layout.addWidget(self.btn_render_burn)
        export_layout.addWidget(render_group)
        export_layout.addStretch(1)

        self.right_tabs.addTab(export_tab, "🚀 Exportar y Render")
        splitter.addWidget(self.right_tabs)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        self.root_layout.addWidget(splitter, stretch=1)

        # 3. Barra inferior de progreso y estado
        status_bar = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.lbl_status = QLabel("Listo")
        self.lbl_status.setMinimumWidth(260)
        status_bar.addWidget(self.progress_bar, stretch=1)
        status_bar.addWidget(self.lbl_status)
        self.root_layout.addLayout(status_bar)

        # Atajo de teclado para reproducir/pausar
        self._shortcut_play = QShortcut(QKeySequence("Ctrl+Space"), self)
        self._shortcut_play.activated.connect(self.preview_widget.toggle_play_pause)

        # Conexiones
        self.btn_load_media.clicked.connect(self._on_load_media_dialog)
        self.btn_open_project.clicked.connect(self._on_open_project_dialog)
        self.btn_save_project.clicked.connect(self._on_save_project_dialog)
        self.btn_transcribe.clicked.connect(self.start_transcription)
        self.btn_cancel.clicked.connect(self.cancel_transcription)
        self.combo_mode.currentTextChanged.connect(self._on_mode_preset_changed)
        self.spin_max_chars.valueChanged.connect(self._on_segmentation_control_changed)
        self.spin_max_lines.valueChanged.connect(self._on_segmentation_control_changed)
        self.spin_max_words.valueChanged.connect(self._on_segmentation_control_changed)
        self.btn_resegment.clicked.connect(self.apply_segmentation)

        self.subtitle_list.segments_changed.connect(self._on_segments_changed)
        self.subtitle_list.segment_selected.connect(self._on_segment_selected)
        self.live_text_edit.textChanged.connect(self._on_live_text_edited)
        self.btn_add_segment.clicked.connect(self._on_add_segment)
        self.btn_delete_segment.clicked.connect(self._on_delete_segment)
        self.preview_widget.playback_position_changed.connect(self._on_playback_position_changed)
        self.preview_widget.video_resolution_detected.connect(self._on_video_resolution_detected)
        self.preview_widget.subtitle_position_changed.connect(self._on_subtitle_position_changed)

        self.style_panel.style_changed.connect(self._on_style_changed)
        self.style_panel.effects_changed.connect(self._on_effects_changed)
        self.spin_fps.valueChanged.connect(self._on_timeline_settings_changed)
        self.spin_offset.valueChanged.connect(self._on_timeline_settings_changed)

        self.btn_export_srt.clicked.connect(lambda: self._on_export_dialog("srt"))
        self.btn_export_ass.clicked.connect(lambda: self._on_export_dialog("ass"))
        self.btn_export_fcpxml.clicked.connect(lambda: self._on_export_dialog("fcpxml"))
        self.btn_render_overlay.clicked.connect(self._on_render_overlay_dialog)
        self.btn_render_burn.clicked.connect(self._on_render_burn_dialog)

    def set_media_path(self, path: Path) -> None:
        """Establece la ruta del audio/video activo y lo carga en el reproductor."""
        self.project.audio_path = str(path)
        self.lbl_media.setText(path.name)
        self.preview_widget.set_media(path)
        self.preview_widget.set_project(self.project)

    def load_project_from_path(self, path: Path) -> None:
        """Carga un proyecto .json y actualiza la interfaz y reproductor."""
        self.project = load_project(path)
        self._raw_segments = [seg.model_copy(deep=True) for seg in self.project.segments]
        self._segment_starts = [seg.start_ms for seg in self.project.segments]
        media_path = Path(self.project.audio_path) if self.project.audio_path else None
        self.lbl_media.setText(media_path.name if media_path else "Sin archivo")
        self.spin_fps.setValue(self.project.fps)
        self.spin_offset.setValue(self.project.offset_ms)
        self.subtitle_list.set_segments(self.project.segments)
        self.preview_widget.set_media(media_path)
        self.preview_widget.set_project(self.project)
        if self.project.segments:
            self.subtitle_list.selectRow(0)
        self.lbl_status.setText(f"Proyecto cargado: {path.name}")

    def save_project_to_path(self, path: Path) -> Path:
        """Guarda el proyecto actual en disco."""
        saved = save_project(self.project, path)
        self.lbl_status.setText(f"Proyecto guardado: {saved.name}")
        return saved

    def start_transcription(self) -> None:
        """Inicia la transcripción en un QThread."""
        if not self.project.audio_path:
            QMessageBox.warning(self, "Aviso", "Carga primero un archivo de audio o video.")
            return

        if self._worker is not None and self._worker.isRunning():
            return

        self.progress_bar.setRange(0, 0)
        self.lbl_status.setText("Preparando transcripción...")
        self.btn_transcribe.setEnabled(False)
        self.btn_cancel.setEnabled(True)

        max_words_val = self.spin_max_words.value()
        self._worker = TranscriptionWorker(
            audio_path=Path(self.project.audio_path),
            model_size=self.combo_model.currentText(),
            max_chars=self.spin_max_chars.value(),
            max_lines=self.spin_max_lines.value(),
            max_words=max_words_val if max_words_val > 0 else None,
            language=self.project.language,
            parent=self,
        )
        self._worker.progress.connect(self._on_transcription_progress)
        self._worker.status_changed.connect(self.lbl_status.setText)
        self._worker.finished_segments.connect(self._on_transcription_finished)
        self._worker.failed.connect(self._on_transcription_failed)
        self._worker.cancelled.connect(self._on_transcription_cancelled)
        self._worker.start()

    def cancel_transcription(self) -> None:
        """Cancela la transcripción o renderización en curso si está activa."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.lbl_status.setText("Cancelando...")
        if self._render_worker is not None and self._render_worker.isRunning():
            self._render_worker.cancel()
            self.lbl_status.setText("Cancelando render...")

    def export_to(self, fmt: str, output_path: Path) -> Path:
        """Exporta el proyecto actual al formato indicado ('srt', 'ass', 'fcpxml')."""
        exporters = {
            "srt": SrtExporter(),
            "ass": AssExporter(),
            "fcpxml": FcpxmlExporter(),
        }
        exporter = exporters.get(fmt.lower())
        if exporter is None:
            raise ValueError(f"Formato de exportación no soportado: {fmt}")
        result = exporter.export(self.project, output_path)
        self.lbl_status.setText(f"Exportado: {result.name}")
        return result

    def _on_timeline_settings_changed(self, *_args) -> None:
        self.project.fps = float(self.spin_fps.value())
        self.project.offset_ms = int(self.spin_offset.value())

    def _on_export_dialog(self, fmt: str) -> None:
        filtros = {
            "srt": ("subtitulos.srt", "Subtítulos SRT (*.srt)"),
            "ass": ("subtitulos.ass", "Subtítulos ASS (*.ass)"),
            "fcpxml": ("subtitulos.fcpxml", "Final Cut Pro XML (*.fcpxml)"),
        }
        default_name, filtro = filtros[fmt]
        ruta, _ = QFileDialog.getSaveFileName(self, f"Exportar {fmt.upper()}", default_name, filtro)
        if not ruta:
            return
        try:
            self.export_to(fmt, Path(ruta))
        except SubtitulosError as exc:
            QMessageBox.critical(self, "Error al exportar", str(exc))

    def _start_render(self, kind: str, output_path: Path, video_path: Path | None = None) -> None:
        if self._render_worker is not None and self._render_worker.isRunning():
            return
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.lbl_status.setText("Renderizando...")
        self.btn_cancel.setEnabled(True)
        self._render_worker = RenderWorker(
            kind=kind,
            project=self.project,
            output_path=output_path,
            video_path=video_path,
            parent=self,
        )
        self._render_worker.progress.connect(self._on_transcription_progress)
        self._render_worker.finished_render.connect(self._on_render_finished)
        self._render_worker.failed.connect(self._on_render_failed)
        self._render_worker.cancelled.connect(self._on_render_cancelled)
        self._render_worker.start()

    def _on_render_overlay_dialog(self) -> None:
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar Overlay Alpha",
            "overlay_subtitulos.mov",
            "QuickTime ProRes 4444 (*.mov)",
        )
        if ruta:
            self._start_render("overlay", Path(ruta))

    def _on_render_burn_dialog(self) -> None:
        if not self.project.audio_path:
            QMessageBox.warning(self, "Aviso", "Carga primero un archivo de video.")
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar Video con Subtítulos Quemados",
            "video_subtitulado.mp4",
            "Video MP4 (*.mp4)",
        )
        if ruta:
            self._start_render("burn_in", Path(ruta), video_path=Path(self.project.audio_path))

    def _on_render_finished(self, output_path: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.lbl_status.setText(f"Render completado: {Path(output_path).name}")
        self.btn_cancel.setEnabled(False)

    def _on_render_failed(self, message: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.lbl_status.setText("Error en renderizado")
        self.btn_cancel.setEnabled(False)
        QMessageBox.critical(self, "Error de renderizado", message)

    def _on_render_cancelled(self) -> None:
        self.progress_bar.setRange(0, 100)
        self.lbl_status.setText("Renderizado cancelado")
        self.btn_cancel.setEnabled(False)

    def _on_transcription_progress(self, value: float) -> None:
        if value > 0.0 and self.progress_bar.maximum() == 0:
            self.progress_bar.setRange(0, 100)
        if self.progress_bar.maximum() > 0:
            self.progress_bar.setValue(int(round(value * 100)))

    def _on_transcription_finished(
        self,
        segments: list[Segment],
        raw_segments: list[Segment],
        detected_lang: str | None,
    ) -> None:
        self._raw_segments = [seg.model_copy(deep=True) for seg in raw_segments]
        if self.style_panel.apply_to_all_effects():
            eff_in, eff_out = self.style_panel.current_effects()
            for seg in segments:
                seg.effect_in = eff_in.model_copy(deep=True)
                seg.effect_out = eff_out.model_copy(deep=True)
        self.project.segments = segments
        self._segment_starts = [seg.start_ms for seg in segments]
        if detected_lang:
            self.project.language = detected_lang
        self.subtitle_list.set_segments(segments)
        self.preview_widget.set_project(self.project)
        if segments:
            self.subtitle_list.selectRow(0)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.lbl_status.setText(f"Transcripción completada ({len(segments)} subtítulos)")
        self.btn_transcribe.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def _on_mode_preset_changed(self, mode: str) -> None:
        """Aplica valores sugeridos de largo al elegir Clásico o TikTok."""
        if self._syncing_segmentation_ui:
            return
        self._syncing_segmentation_ui = True
        try:
            if mode == "tiktok":
                self.spin_max_chars.setValue(18)
                self.spin_max_lines.setValue(1)
                self.spin_max_words.setValue(3)
            elif mode == "clasico":
                self.spin_max_chars.setValue(42)
                self.spin_max_lines.setValue(2)
                self.spin_max_words.setValue(0)
        finally:
            self._syncing_segmentation_ui = False
        if self._raw_segments or self.project.segments:
            self.apply_segmentation()

    def _on_segmentation_control_changed(self, *_args) -> None:
        if self._syncing_segmentation_ui:
            return
        self._syncing_segmentation_ui = True
        try:
            self.combo_mode.setCurrentText("personalizado")
        finally:
            self._syncing_segmentation_ui = False
        if self._raw_segments or self.project.segments:
            self._resegment_timer.start()

    def apply_segmentation(self) -> None:
        """Re-segmenta los subtítulos con el máximo de letras, líneas y palabras elegido."""
        source = self._raw_segments if self._raw_segments else self.project.segments
        if not source:
            return
        max_words_val = self.spin_max_words.value()
        segmented = segment_by_max_chars(
            source,
            max_chars=self.spin_max_chars.value(),
            max_lines=self.spin_max_lines.value(),
            max_words=max_words_val if max_words_val > 0 else None,
        )
        if self.style_panel.apply_to_all_effects():
            eff_in, eff_out = self.style_panel.current_effects()
            for seg in segmented:
                seg.effect_in = eff_in.model_copy(deep=True)
                seg.effect_out = eff_out.model_copy(deep=True)
        self.project.segments = segmented
        self._segment_starts = [seg.start_ms for seg in segmented]
        self.subtitle_list.set_segments(segmented)
        self.preview_widget.set_project(self.project)
        if segmented:
            self.subtitle_list.selectRow(0)
        self.lbl_status.setText(
            f"Subtítulos ajustados a máx. {self.spin_max_chars.value()} letras ({len(segmented)} bloques)"
        )

    def _on_transcription_failed(self, message: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.lbl_status.setText("Error en transcripción")
        self.btn_transcribe.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        QMessageBox.critical(self, "Error", message)

    def _on_transcription_cancelled(self) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.lbl_status.setText("Transcripción cancelada")
        self.btn_transcribe.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def _on_segments_changed(self, segments: list[Segment]) -> None:
        self.project.segments = segments
        self._segment_starts = [seg.start_ms for seg in segments]
        row = self.subtitle_list.currentRow()
        if 0 <= row < len(self.project.segments):
            self._syncing_editor = True
            self.live_text_edit.setPlainText(self.project.segments[row].text)
            self._syncing_editor = False
        self.preview_widget.refresh_overlay()

    def _on_segment_selected(self, row: int) -> None:
        if not (0 <= row < len(self.project.segments)):
            return
        seg = self.project.segments[row]
        if seg.effect_in.name != "none" or seg.effect_out.name != "none":
            self.style_panel.set_effects(seg.effect_in, seg.effect_out)

        self._syncing_editor = True
        self.live_text_edit.setPlainText(seg.text)
        self._syncing_editor = False

        if not self._syncing_playback:
            self.preview_widget.seek_to_ms(seg.start_ms)

    def _on_live_text_edited(self) -> None:
        if self._syncing_editor:
            return
        row = self.subtitle_list.currentRow()
        if not (0 <= row < len(self.project.segments)):
            return
        nuevo_texto = self.live_text_edit.toPlainText()
        self.project.segments[row].text = nuevo_texto
        self.subtitle_list.update_row_text(row, nuevo_texto)
        self.preview_widget.refresh_overlay()

    def _on_playback_position_changed(self, position_ms: int) -> None:
        if not self.project.segments:
            return
        if len(self._segment_starts) != len(self.project.segments):
            self._segment_starts = [seg.start_ms for seg in self.project.segments]
        idx = bisect_right(self._segment_starts, position_ms) - 1
        if idx >= 0:
            seg = self.project.segments[idx]
            if seg.start_ms <= position_ms <= seg.end_ms and self.subtitle_list.currentRow() != idx:
                self._syncing_playback = True
                self.subtitle_list.selectRow(idx)
                self._syncing_playback = False

    def _on_video_resolution_detected(self, width: int, height: int) -> None:
        """Actualiza automáticamente el ancho y alto del proyecto con la resolución real del video."""
        if width > 0 and height > 0:
            self.project.width = width
            self.project.height = height

    def _on_subtitle_position_changed(self, alignment: int, margin_v: int) -> None:
        """Sincroniza la posición arrastrada del subtítulo con StylePanel y el proyecto."""
        style = self.project.styles.get("default", Style(id="default"))
        style.alignment = alignment
        style.margin_v = margin_v
        self.project.styles["default"] = style
        self.style_panel.set_style(style)
        self.preview_widget.refresh_overlay()

    def _on_add_segment(self) -> None:
        start_ms = self.preview_widget._current_ms
        if self.project.segments and start_ms == 0:
            start_ms = self.project.segments[-1].end_ms + 100
        nuevo = Segment(
            id=len(self.project.segments) + 1,
            start_ms=start_ms,
            end_ms=start_ms + 2000,
            text="Nuevo subtítulo",
        )
        self.project.segments.append(nuevo)
        self._segment_starts = [seg.start_ms for seg in self.project.segments]
        self.subtitle_list.set_segments(self.project.segments)
        self.subtitle_list.selectRow(len(self.project.segments) - 1)
        self.preview_widget.set_project(self.project)

    def _on_delete_segment(self) -> None:
        row = self.subtitle_list.currentRow()
        if not (0 <= row < len(self.project.segments)):
            return
        self.project.segments.pop(row)
        for idx, seg in enumerate(self.project.segments, start=1):
            seg.id = idx
        self._segment_starts = [seg.start_ms for seg in self.project.segments]
        self.subtitle_list.set_segments(self.project.segments)
        self.preview_widget.set_project(self.project)
        if self.project.segments:
            self.subtitle_list.selectRow(min(row, len(self.project.segments) - 1))
        else:
            self._syncing_editor = True
            self.live_text_edit.clear()
            self._syncing_editor = False

    def _on_style_changed(self, style: Style) -> None:
        self.project.styles[style.id] = style
        self.preview_widget.refresh_overlay()

    def _on_effects_changed(self, effect_in: EffectRef, effect_out: EffectRef) -> None:
        if self.style_panel.apply_to_all_effects():
            for seg in self.project.segments:
                seg.effect_in = effect_in.model_copy(deep=True)
                seg.effect_out = effect_out.model_copy(deep=True)
            self.lbl_status.setText(
                f"Efectos aplicados a {len(self.project.segments)} subtítulos "
                f"({effect_in.name} {effect_in.duration_ms} ms / {effect_out.name} {effect_out.duration_ms} ms)"
            )
        else:
            row = self.subtitle_list.currentRow()
            if 0 <= row < len(self.project.segments):
                self.project.segments[row].effect_in = effect_in
                self.project.segments[row].effect_out = effect_out
                self.lbl_status.setText(
                    f"Efecto aplicado al subtítulo #{row + 1} "
                    f"({effect_in.name} {effect_in.duration_ms} ms / {effect_out.name} {effect_out.duration_ms} ms)"
                )
        self.preview_widget.refresh_overlay()

    def _on_load_media_dialog(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar audio o video",
            "",
            "Multimedia (*.mp4 *.mov *.mkv *.avi *.wav *.mp3 *.m4a);;Todos (*.*)",
        )
        if ruta:
            self.set_media_path(Path(ruta))

    def _on_open_project_dialog(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir proyecto",
            "",
            "Proyecto JSON (*.json)",
        )
        if ruta:
            try:
                self.load_project_from_path(Path(ruta))
            except SubtitulosError as exc:
                QMessageBox.critical(self, "Error al abrir", str(exc))

    def _on_save_project_dialog(self) -> None:
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar proyecto",
            "proyecto.json",
            "Proyecto JSON (*.json)",
        )
        if ruta:
            self.save_project_to_path(Path(ruta))

    def closeEvent(self, event) -> None:
        """Asegura el cierre limpio de los hilos y del reproductor."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(5000)
        if self._render_worker is not None and self._render_worker.isRunning():
            self._render_worker.cancel()
            self._render_worker.wait(5000)
        self.preview_widget.close()
        super().closeEvent(event)
