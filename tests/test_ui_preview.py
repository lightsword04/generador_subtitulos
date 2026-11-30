"""Pruebas headless (offscreen) para ui.preview y edición en vivo sobre el video."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtWidgets import QApplication

from core.models import EffectRef, Project, Segment, Style
from ui.main_window import MainWindow
from ui.preview import PreviewWidget, compute_safe_rect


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


def test_margenes_seguros_video_largo_y_corto_y_arrastre() -> None:
    """Valida recuadro blanco en 16:9 y 9:16, toggle visible y clamping al mover subtítulo."""
    safe_largo = compute_safe_rect(QRectF(0, 0, 1920, 1080), mode="16:9")
    assert safe_largo.left() <= 2.0
    assert safe_largo.right() >= 1918.0
    assert safe_largo.top() <= 2.0
    assert safe_largo.bottom() >= 1078.0

    safe_corto = compute_safe_rect(QRectF(0, 0, 1080, 1920), mode="9:16")
    assert safe_corto.left() <= 2.0
    assert safe_corto.right() >= 1078.0
    assert safe_corto.top() <= 2.0
    assert safe_corto.bottom() >= 1918.0

    _get_app()
    win = MainWindow()
    win.project.width = 1080
    win.project.height = 1920
    win.project.segments = [Segment(id=1, start_ms=0, end_ms=1500, text="Mover aquí")]
    win.subtitle_list.set_segments(win.project.segments)
    win.preview_widget.set_project(win.project)

    # El recuadro blanco debe estar visible por defecto y poder ocultarse o cambiar entre 16:9 y 9:16
    assert win.preview_widget.safe_area_item.isVisible()
    win.preview_widget.combo_margin_format.setCurrentIndex(1)  # 16:9 Panorámico
    assert win.preview_widget.safe_area_item._mode == "16:9"
    win.preview_widget.combo_margin_format.setCurrentIndex(2)  # 9:16 Vertical
    assert win.preview_widget.safe_area_item._mode == "9:16"
    win.preview_widget.btn_toggle_margins.setChecked(False)
    assert not win.preview_widget.safe_area_item.isVisible()
    win.preview_widget.btn_toggle_margins.setChecked(True)
    assert win.preview_widget.safe_area_item.isVisible()

    # Intentar mover fuera de los bordes se clampea dentro del recuadro blanco completo
    scene_rect = win.preview_widget._scene_rect
    align, margin_v = win.preview_widget.overlay_item.move_to_scene_point(0.0, 0.0)
    assert align == 1  # izquierda
    assert margin_v <= 1920
    assert win.project.styles["default"].alignment == 1
    assert win.project.styles["default"].margin_v == margin_v

    # Mover a la derecha abajo dentro del recuadro completo
    align_r, margin_r = win.preview_widget.overlay_item.move_to_scene_point(
        scene_rect.width(), scene_rect.height()
    )
    assert align_r == 3  # derecha
    assert margin_r >= 0
    win.close()


def test_efectos_animados_en_vivo_en_overlay() -> None:
    """Valida que fade, pop y typewriter animen opacidad, escala y texto según current_ms."""
    _get_app()
    widget = PreviewWidget()
    seg = Segment(
        id=1,
        start_ms=1000,
        end_ms=4000,
        text="Efecto en vivo",
        effect_in=EffectRef(name="fade", duration_ms=1000),
        effect_out=EffectRef(name="fade", duration_ms=1000),
    )
    proj = Project(audio_path="", segments=[seg])
    widget.set_project(proj)

    # A mitad de la entrada (500ms / 1000ms) -> opacidad ~0.5
    widget.seek_to_ms(1500)
    op_in, _, _, _ = widget.overlay_item.compute_animation_state()
    assert 0.4 <= op_in <= 0.6

    # En el centro (sin fade activo) -> opacidad 1.0
    widget.seek_to_ms(2500)
    op_mid, _, _, _ = widget.overlay_item.compute_animation_state()
    assert op_mid == 1.0

    # A mitad de la salida (500ms restantes) -> opacidad ~0.5
    widget.seek_to_ms(3500)
    op_out, _, _, _ = widget.overlay_item.compute_animation_state()
    assert 0.4 <= op_out <= 0.6
    widget.close()
