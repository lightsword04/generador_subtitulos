"""Widget de vista previa de subtítulos renderizados con libass."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from core.errors import SubtitulosError
from core.models import Project
from exporters.ass import AssExporter
from renderers.overlay_alpha import render_preview_frame


class _PreviewWorker(QThread):
    """Renderiza el frame de vista previa en segundo plano."""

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
    """Muestra un frame renderizado del proyecto con los estilos aplicados."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="sub_preview_")
        self._worker: _PreviewWorker | None = None
        self._current_pixmap: QPixmap | None = None

        layout = QVBoxLayout(self)
        self.lbl_image = QLabel("Vista previa de subtítulos")
        self.lbl_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_image.setMinimumSize(320, 180)
        self.lbl_image.setStyleSheet("background-color: #141418; color: #AAAAAA; border: 1px solid #333333;")
        layout.addWidget(self.lbl_image, stretch=1)

    def render_sync(self, project: Project, timestamp_ms: int = 0) -> Path:
        """Renderiza inmediatamente el frame y actualiza la imagen (útil en pruebas)."""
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
        """Solicita la actualización asíncrona de la vista previa."""
        if self._worker is not None and self._worker.isRunning():
            return
        png_path = Path(self._tmp_dir.name) / "preview.png"
        self._worker = _PreviewWorker(project, timestamp_ms, png_path, parent=self)
        self._worker.ready.connect(self._apply_pixmap)
        self._worker.failed.connect(self.lbl_image.setText)
        self._worker.start()

    def _apply_pixmap(self, png_path: str) -> None:
        pixmap = QPixmap(png_path)
        if not pixmap.isNull():
            self._current_pixmap = pixmap
            scaled = pixmap.scaled(
                self.lbl_image.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.lbl_image.setPixmap(scaled)

    def closeEvent(self, event) -> None:
        """Espera al worker activo y limpia el directorio temporal al cerrar."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(5000)
        self._tmp_dir.cleanup()
        super().closeEvent(event)
