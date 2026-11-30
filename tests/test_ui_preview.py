"""Pruebas headless (offscreen) para ui.preview y edición en vivo sobre el video."""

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
    assert widget.active_subtitle_text() == "VISTA PREVIA"
    widget.close()


def test_preview_sincroniza_subtitulos_y_edicion_en_vivo() -> None:
    """Al seleccionar un subtítulo o editarlo en vivo, el overlay sobre el video cambia al instante."""
    _get_app()
    win = MainWindow()
    win.project.styles["default"] = Style(id="default", uppercase=False)
    win.project.segments = [
        Segment(id=1, start_ms=0, end_ms=1500, text="Primero"),
        Segment(id=2, start_ms=2000, end_ms=3500, text="Segundo"),
    ]
    win.subtitle_list.set_segments(win.project.segments)
    win.preview_widget.set_project(win.project)

    # Navegar al segundo segmento debe mostrar su texto sobre el video
    win.preview_widget.seek_to_ms(2500)
    assert win.preview_widget.active_subtitle_text() == "Segundo"

    # Seleccionar fila 0 y editar texto en vivo actualiza modelo, tabla y overlay
    win.subtitle_list.selectRow(0)
    win.live_text_edit.setPlainText("Texto editado en vivo")
    assert win.project.segments[0].text == "Texto editado en vivo"
    assert win.subtitle_list.item(0, 3).text() == "Texto editado en vivo"
    assert win.preview_widget.active_subtitle_text() == "Texto editado en vivo"

    win.close()


def test_main_window_tiene_preview_integrado() -> None:
    """MainWindow debe incluir PreviewWidget en su layout."""
    _get_app()
    win = MainWindow()
    assert hasattr(win, "preview_widget")
    assert isinstance(win.preview_widget, PreviewWidget)
    win.close()
