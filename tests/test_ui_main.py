"""Pruebas headless (offscreen) y estáticas para ui/main_window.py y ui/subtitle_list.py."""

import ast
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.models import Project, Segment
from ui.main_window import MainWindow


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_main_window_abre_y_guarda_carga_proyecto(tmp_path: Path) -> None:
    """MainWindow debe abrir sin errores y permitir editar, guardar y cargar JSON."""
    _get_app()
    win = MainWindow()
    win.set_media_path(Path("tests/fixtures/audio_limpio.wav"))
    win.project.segments = [
        Segment(id=1, start_ms=0, end_ms=1000, text="Hola"),
        Segment(id=2, start_ms=1000, end_ms=2000, text="Mundo"),
    ]
    win.subtitle_list.set_segments(win.project.segments)
    assert win.subtitle_list.rowCount() == 2

    # Edición en tabla actualiza el modelo del proyecto
    win.subtitle_list.item(0, 3).setText("Hola editado")
    assert win.project.segments[0].text == "Hola editado"

    proj_path = tmp_path / "ui_proyecto.json"
    win.save_project_to_path(proj_path)
    assert proj_path.exists()

    win2 = MainWindow()
    win2.load_project_from_path(proj_path)
    assert isinstance(win2.project, Project)
    assert win2.subtitle_list.rowCount() == 2
    assert win2.project.segments[0].text == "Hola editado"

    win.close()
    win2.close()


def test_main_window_resegmenta_por_largo_de_letras() -> None:
    """Cambiar el máximo de letras y líneas re-segmenta al instante y actualiza métricas."""
    _get_app()
    win = MainWindow()
    assert not hasattr(win, "combo_mode")
    win._raw_segments = [
        Segment(
            id=1,
            start_ms=0,
            end_ms=2000,
            text="Esta frase es bastante larga para una sola linea",
        )
    ]
    win.project.segments = [s.model_copy(deep=True) for s in win._raw_segments]

    win.spin_max_lines.setValue(1)
    win.spin_max_chars.setValue(15)
    win.apply_segmentation()
    assert len(win.project.segments) >= 3
    for seg in win.project.segments:
        assert "\n" not in seg.text
        assert len(seg.text) <= 15

    assert "Bloques:" in win.lbl_sub_metrics.text()
    assert "Letras:" in win.lbl_sub_metrics.text()
    assert "Palabras:" in win.lbl_sub_metrics.text()
    assert "Líneas:" in win.lbl_sub_metrics.text()

    win.close()


def test_main_window_edicion_fluida_video_largo() -> None:
    """Cargar y editar 2500 segmentos (video largo ~30 min) debe ser rápido sin bloqueos."""
    _get_app()
    win = MainWindow()
    segmentos = [
        Segment(id=i + 1, start_ms=i * 700, end_ms=i * 700 + 650, text=f"Bloque {i + 1}")
        for i in range(2500)
    ]
    win.project.segments = segmentos
    win._segment_starts = [s.start_ms for s in segmentos]
    win.subtitle_list.set_segments(segmentos)
    win.preview_widget.set_project(win.project)

    win.subtitle_list.selectRow(1500)
    win.live_text_edit.setPlainText("Editado en video largo")
    assert win.project.segments[1500].text == "Editado en video largo"
    assert win.subtitle_list.item(1500, 3).text() == "Editado en video largo"
    win.close()


def test_ui_no_importa_faster_whisper_ni_subprocess() -> None:
    """Regla 2 de GEMINI.md: ui/ NUNCA importa faster_whisper ni subprocess/ffmpeg."""
    for py_file in Path("ui").glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in ("faster_whisper", "subprocess"), (
                        f"{py_file} importa {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("faster_whisper"), (
                    f"{py_file} importa {node.module}"
                )
                assert not node.module.startswith("subprocess"), (
                    f"{py_file} importa {node.module}"
                )
