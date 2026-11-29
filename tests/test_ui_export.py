"""Pruebas headless (offscreen) para la exportación desde la UI (T13)."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.models import Segment
from ui.main_window import MainWindow


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_ui_exportacion_srt_ass_fcpxml_y_controles_timeline(tmp_path: Path) -> None:
    """Los controles de fps/offset actualizan Project y export_to genera SRT, ASS y FCPXML."""
    _get_app()
    win = MainWindow()
    win.project.segments = [
        Segment(id=1, start_ms=0, end_ms=1200, text="Hola Resolve"),
        Segment(id=2, start_ms=1200, end_ms=2500, text="Listo para exportar"),
    ]
    win.subtitle_list.set_segments(win.project.segments)

    win.spin_fps.setValue(24.0)
    win.spin_offset.setValue(500)
    assert win.project.fps == 24.0
    assert win.project.offset_ms == 500

    srt_path = win.export_to("srt", tmp_path / "salida.srt")
    ass_path = win.export_to("ass", tmp_path / "salida.ass")
    fcpxml_path = win.export_to("fcpxml", tmp_path / "salida.fcpxml")

    assert srt_path.exists()
    assert ass_path.exists()
    assert fcpxml_path.exists()
    assert "00:00:00,500" in srt_path.read_text(encoding="utf-8")
    assert "HOLA RESOLVE" in ass_path.read_text(encoding="utf-8")
    assert "fcpxml" in fcpxml_path.read_text(encoding="utf-8")

    # Verificar que los botones de render existen y están habilitados
    assert win.btn_render_overlay.isEnabled()
    assert win.btn_render_burn.isEnabled()
    win.close()
