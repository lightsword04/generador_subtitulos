"""Ventana principal de la aplicación en PySide6."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.errors import SubtitulosError, TranscripcionCanceladaError
from core.models import EffectRef, Project, Segment, Style
from core.project_io import load_project, save_project
from core.timing import segment_classic, segment_tiktok
from core.transcriber import transcribe_audio
from ui.preview import PreviewWidget
from ui.style_panel import StylePanel
from ui.subtitle_list import SubtitleListWidget


class TranscriptionWorker(QThread):
    """Hilo en segundo plano para transcribir audio sin bloquear la interfaz."""

    progress = Signal(float)
    finished_segments = Signal(list, object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        audio_path: Path,
        model_size: str,
        mode: str,
        language: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.audio_path = audio_path
        self.model_size = model_size
        self.mode = mode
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
            )
            if self.mode == "tiktok":
                segmented = segment_tiktok(raw_segments)
            else:
                segmented = segment_classic(raw_segments)
            self.finished_segments.emit(segmented, detected_lang)
        except TranscripcionCanceladaError:
            self.cancelled.emit()
        except SubtitulosError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Error inesperado durante la transcripción: {exc}")


class MainWindow(QMainWindow):
    """Ventana principal del Generador de Subtítulos."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Generador de Subtítulos - DaVinci Resolve")
        self.resize(1100, 720)

        self.project = Project(
            audio_path="",
            styles={"default": Style(id="default")},
        )
        self._worker: TranscriptionWorker | None = None

        self._setup_ui()

    def _setup_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        self.root_layout = QVBoxLayout(central)

        # Barra superior de archivo, modelo y controles de transcripción
        top_bar = QHBoxLayout()
        self.btn_load_media = QPushButton("Cargar Audio/Video")
        self.btn_open_project = QPushButton("Abrir Proyecto")
        self.btn_save_project = QPushButton("Guardar Proyecto")
        self.lbl_media = QLabel("Sin archivo cargado")

        self.combo_model = QComboBox()
        self.combo_model.addItems(["small", "medium", "large-v3", "tiny"])

        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["clasico", "tiktok"])

        self.btn_transcribe = QPushButton("Transcribir")
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setEnabled(False)

        top_bar.addWidget(self.btn_load_media)
        top_bar.addWidget(self.btn_open_project)
        top_bar.addWidget(self.btn_save_project)
        top_bar.addWidget(self.lbl_media, stretch=1)
        top_bar.addWidget(QLabel("Modelo:"))
        top_bar.addWidget(self.combo_model)
        top_bar.addWidget(QLabel("Modo:"))
        top_bar.addWidget(self.combo_mode)
        top_bar.addWidget(self.btn_transcribe)
        top_bar.addWidget(self.btn_cancel)
        self.root_layout.addLayout(top_bar)

        # Área principal (lista de subtítulos, vista previa y panel de estilos/efectos)
        self.main_content_layout = QHBoxLayout()
        self.subtitle_list = SubtitleListWidget(self)
        self.preview_widget = PreviewWidget(self)
        self.style_panel = StylePanel(self)

        right_col = QVBoxLayout()
        right_col.addWidget(self.preview_widget, stretch=1)
        right_col.addWidget(self.style_panel, stretch=1)

        self.main_content_layout.addWidget(self.subtitle_list, stretch=2)
        self.main_content_layout.addLayout(right_col, stretch=1)
        self.root_layout.addLayout(self.main_content_layout, stretch=1)

        # Barra de progreso y estado
        status_bar = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.lbl_status = QLabel("Listo")
        status_bar.addWidget(self.progress_bar, stretch=1)
        status_bar.addWidget(self.lbl_status)
        self.root_layout.addLayout(status_bar)

        # Conexiones
        self.btn_load_media.clicked.connect(self._on_load_media_dialog)
        self.btn_open_project.clicked.connect(self._on_open_project_dialog)
        self.btn_save_project.clicked.connect(self._on_save_project_dialog)
        self.btn_transcribe.clicked.connect(self.start_transcription)
        self.btn_cancel.clicked.connect(self.cancel_transcription)
        self.subtitle_list.segments_changed.connect(self._on_segments_changed)
        self.subtitle_list.segment_selected.connect(self._on_segment_selected)
        self.style_panel.style_changed.connect(self._on_style_changed)
        self.style_panel.effects_changed.connect(self._on_effects_changed)

    def set_media_path(self, path: Path) -> None:
        """Establece la ruta del audio/video activo en el proyecto."""
        self.project.audio_path = str(path)
        self.lbl_media.setText(path.name)

    def load_project_from_path(self, path: Path) -> None:
        """Carga un proyecto .json y actualiza la interfaz."""
        self.project = load_project(path)
        media_name = Path(self.project.audio_path).name if self.project.audio_path else "Sin archivo"
        self.lbl_media.setText(media_name)
        self.subtitle_list.set_segments(self.project.segments)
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

        self.progress_bar.setValue(0)
        self.lbl_status.setText("Transcribiendo...")
        self.btn_transcribe.setEnabled(False)
        self.btn_cancel.setEnabled(True)

        self._worker = TranscriptionWorker(
            audio_path=Path(self.project.audio_path),
            model_size=self.combo_model.currentText(),
            mode=self.combo_mode.currentText(),
            language=self.project.language,
            parent=self,
        )
        self._worker.progress.connect(self._on_transcription_progress)
        self._worker.finished_segments.connect(self._on_transcription_finished)
        self._worker.failed.connect(self._on_transcription_failed)
        self._worker.cancelled.connect(self._on_transcription_cancelled)
        self._worker.start()

    def cancel_transcription(self) -> None:
        """Cancela la transcripción en curso si está activa."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.lbl_status.setText("Cancelando...")

    def _on_transcription_progress(self, value: float) -> None:
        self.progress_bar.setValue(int(round(value * 100)))

    def _on_transcription_finished(self, segments: list[Segment], detected_lang: str | None) -> None:
        self.project.segments = segments
        if detected_lang:
            self.project.language = detected_lang
        self.subtitle_list.set_segments(segments)
        self.progress_bar.setValue(100)
        self.lbl_status.setText(f"Transcripción completada ({len(segments)} subtítulos)")
        self.btn_transcribe.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def _on_transcription_failed(self, message: str) -> None:
        self.lbl_status.setText("Error en transcripción")
        self.btn_transcribe.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        QMessageBox.critical(self, "Error", message)

    def _on_transcription_cancelled(self) -> None:
        self.lbl_status.setText("Transcripción cancelada")
        self.btn_transcribe.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def _on_segments_changed(self, segments: list[Segment]) -> None:
        self.project.segments = segments

    def _on_segment_selected(self, row: int) -> None:
        if 0 <= row < len(self.project.segments):
            seg = self.project.segments[row]
            self.style_panel.set_effects(seg.effect_in, seg.effect_out)
            self.preview_widget.update_preview(self.project, timestamp_ms=seg.start_ms + 100)

    def _on_style_changed(self, style: Style) -> None:
        self.project.styles[style.id] = style
        self.preview_widget.update_preview(self.project, timestamp_ms=self._current_preview_ms())

    def _on_effects_changed(self, effect_in: EffectRef, effect_out: EffectRef) -> None:
        row = self.subtitle_list.currentRow()
        if 0 <= row < len(self.project.segments):
            self.project.segments[row].effect_in = effect_in
            self.project.segments[row].effect_out = effect_out
            self.subtitle_list.set_segments(self.project.segments)
            self.subtitle_list.selectRow(row)
            self.preview_widget.update_preview(self.project, timestamp_ms=self._current_preview_ms())

    def _current_preview_ms(self) -> int:
        row = self.subtitle_list.currentRow()
        if 0 <= row < len(self.project.segments):
            return self.project.segments[row].start_ms + 100
        if self.project.segments:
            return self.project.segments[0].start_ms + 100
        return 0

    def _on_load_media_dialog(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar audio o video",
            "",
            "Multimedia (*.wav *.mp3 *.m4a *.mp4 *.mov *.mkv);;Todos (*.*)",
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
        """Asegura el cierre limpio de los hilos en segundo plano."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(5000)
        self.preview_widget.close()
        super().closeEvent(event)
