"""Pruebas headless (offscreen) para ui.preview."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.models import Project, Segment, Style
from ui.main_window import MainWindow
from ui.preview import PreviewWidget


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_preview_widget_renderiza_frame_con_estilo() -> None:
    """PreviewWidget debe renderizar un frame PNG válido y cargarlo como QPixmap."""
    _get_app()
    widget = PreviewWidget()
    project = Project(
        audio_path="",
        width=640,
        height=360,
        styles={"default": Style(id="default", font_size=40)},
        segments=[Segment(id=1, start_ms=0, end_ms=1500, text="Vista Previa")],
    )
    png_path = widget.render_sync(project, timestamp_ms=300)
    assert png_path.exists()
    assert widget.lbl_image.pixmap() is not None
    assert not widget.lbl_image.pixmap().isNull()
    widget.close()


def test_main_window_tiene_preview_integrado() -> None:
    """MainWindow debe incluir PreviewWidget en su layout."""
    _get_app()
    win = MainWindow()
    assert hasattr(win, "preview_widget")
    assert isinstance(win.preview_widget, PreviewWidget)
    win.close()
