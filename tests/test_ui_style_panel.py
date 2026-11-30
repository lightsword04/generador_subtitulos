"""Pruebas headless (offscreen) para ui.style_panel."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.models import EffectRef, Segment, Style
from ui.main_window import MainWindow
from ui.style_panel import StylePanel


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_style_panel_actualiza_estilo_y_efectos() -> None:
    """Cambiar controles en StylePanel actualiza Style y EffectRef independientes."""
    _get_app()
    panel = StylePanel()
    assert panel.spin_dur_in.value() == 1000
    assert panel.spin_dur_out.value() == 1000
    assert panel.apply_to_all_effects() is True
    recibidos_style: list[Style] = []
    recibidos_fx: list[tuple[EffectRef, EffectRef]] = []
    panel.style_changed.connect(recibidos_style.append)
    panel.effects_changed.connect(lambda ein, eout: recibidos_fx.append((ein, eout)))

    panel.spin_font_size.setValue(88)
    panel.slider_outline.setValue(10)
    panel.slider_shadow.setValue(5)
    assert recibidos_style[-1].font_size == 88
    assert recibidos_style[-1].outline_width == 10.0
    assert recibidos_style[-1].shadow_offset == 5.0

    panel.combo_effect_in.setCurrentText("pop")
    panel.spin_dur_in.setValue(180)
    panel.combo_effect_out.setCurrentText("fade")
    panel.spin_dur_out.setValue(300)

    eff_in, eff_out = panel.current_effects()
    assert eff_in.name == "pop"
    assert eff_in.duration_ms == 180
    assert eff_out.name == "fade"
    assert eff_out.duration_ms == 300


def test_main_window_sincroniza_style_panel() -> None:
    """MainWindow integra StylePanel y aplica efectos a todos o solo al seleccionado."""
    _get_app()
    win = MainWindow()
    win.project.segments = [
        Segment(id=1, start_ms=0, end_ms=1500, text="Test 1"),
        Segment(id=2, start_ms=1500, end_ms=3000, text="Test 2"),
    ]
    win.subtitle_list.set_segments(win.project.segments)
    win.subtitle_list.selectRow(0)

    win.style_panel.spin_font_size.setValue(64)
    assert win.project.styles["default"].font_size == 64

    # Con aplicar a todos activado (default), ambos segmentos reciben el efecto
    win.style_panel.combo_effect_in.setCurrentText("slide")
    win.style_panel.combo_effect_out.setCurrentText("fade")
    assert win.project.segments[0].effect_in.name == "slide"
    assert win.project.segments[1].effect_in.name == "slide"
    assert win.project.segments[1].effect_out.name == "fade"

    # Si se desmarca aplicar a todos, solo cambia el seleccionado
    win.style_panel.chk_apply_all_effects.setChecked(False)
    win.subtitle_list.selectRow(1)
    win.style_panel.combo_effect_in.setCurrentText("pop")
    assert win.project.segments[1].effect_in.name == "pop"
    assert win.project.segments[0].effect_in.name == "slide"

    win.close()


def test_style_panel_guarda_y_aplica_preset_con_efectos(tmp_path) -> None:
    """Guardar un preset desde StylePanel conserva estilo y efectos al volver a aplicarlo."""
    _get_app()
    panel = StylePanel()
    panel.spin_font_size.setValue(90)
    panel.chk_uppercase.setChecked(False)
    panel.combo_effect_in.setCurrentText("typewriter")
    panel.spin_dur_in.setValue(1200)
    panel.combo_effect_out.setCurrentText("fade")
    panel.spin_dur_out.setValue(800)

    saved = panel.save_current_preset("Mi Preset Test", presets_dir=tmp_path)
    assert saved.exists()

    # Cambiar valores y luego restaurar desde el preset guardado
    panel.spin_font_size.setValue(40)
    panel.combo_effect_in.setCurrentText("none")
    panel.combo_effect_out.setCurrentText("none")

    panel.apply_preset_by_name("mi_preset_test", presets_dir=tmp_path)
    assert panel.current_style().font_size == 90
    assert panel.current_style().uppercase is False
    eff_in, eff_out = panel.current_effects()
    assert eff_in.name == "typewriter"
    assert eff_in.duration_ms == 1200
    assert eff_out.name == "fade"
    assert eff_out.duration_ms == 800
