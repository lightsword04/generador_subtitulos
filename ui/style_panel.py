"""Panel de configuración de estilos tipográficos y efectos independientes."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFontComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.models import EffectRef, Style
from effects.registry import get_effect_registry
from styles.style_engine import (
    delete_preset,
    list_presets,
    load_preset_bundle,
    save_preset,
)


class StylePanel(QWidget):
    """Panel lateral para editar Style y EffectRef de entrada/salida."""

    style_changed = Signal(Style)
    effects_changed = Signal(EffectRef, EffectRef)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._style = Style(id="default")
        self._effect_in = EffectRef(name="none", duration_ms=1000)
        self._effect_out = EffectRef(name="none", duration_ms=1000)
        self._updating = False

        self._setup_ui()
        self.set_style(self._style)
        self.set_effects(self._effect_in, self._effect_out)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Grupo de estilo
        style_group = QGroupBox("Estilo de Subtítulos")
        form = QFormLayout(style_group)

        self.combo_preset = QComboBox()
        self.btn_apply_preset = QPushButton("Aplicar")
        self.btn_apply_preset.setToolTip("Aplica el estilo y los efectos guardados en este preset")
        self.btn_save_preset = QPushButton("💾 Guardar")
        self.btn_save_preset.setToolTip("Guarda el estilo actual junto con sus efectos como un nuevo preset")
        self.btn_delete_preset = QPushButton("🗑")
        self.btn_delete_preset.setFixedWidth(34)
        self.btn_delete_preset.setToolTip("Elimina el preset seleccionado")
        preset_row = QHBoxLayout()
        preset_row.addWidget(self.combo_preset, stretch=1)
        preset_row.addWidget(self.btn_apply_preset)
        preset_row.addWidget(self.btn_save_preset)
        preset_row.addWidget(self.btn_delete_preset)
        form.addRow("Preset:", preset_row)
        self.refresh_presets()

        self.font_combo = QFontComboBox()
        form.addRow("Fuente:", self.font_combo)

        self.spin_font_size = QSpinBox()
        self.spin_font_size.setRange(16, 200)
        form.addRow("Tamaño:", self.spin_font_size)

        self.chk_bold = QCheckBox("Negrita")
        self.chk_uppercase = QCheckBox("Mayúsculas")
        flags_row = QHBoxLayout()
        flags_row.addWidget(self.chk_bold)
        flags_row.addWidget(self.chk_uppercase)
        form.addRow("Texto:", flags_row)

        self.btn_primary_color = QPushButton(self._style.primary_color)
        self.btn_outline_color = QPushButton(self._style.outline_color)
        self.btn_shadow_color = QPushButton(self._style.shadow_color)
        form.addRow("Color relleno:", self.btn_primary_color)
        form.addRow("Color contorno:", self.btn_outline_color)
        form.addRow("Color sombra:", self.btn_shadow_color)

        self.slider_outline = QSlider(Qt.Orientation.Horizontal)
        self.slider_outline.setRange(0, 20)
        self.lbl_outline_val = QLabel("6")
        outline_row = QHBoxLayout()
        outline_row.addWidget(self.slider_outline, stretch=1)
        outline_row.addWidget(self.lbl_outline_val)
        form.addRow("Contorno:", outline_row)

        self.slider_shadow = QSlider(Qt.Orientation.Horizontal)
        self.slider_shadow.setRange(0, 20)
        self.lbl_shadow_val = QLabel("3")
        shadow_row = QHBoxLayout()
        shadow_row.addWidget(self.slider_shadow, stretch=1)
        shadow_row.addWidget(self.lbl_shadow_val)
        form.addRow("Sombra:", shadow_row)

        self.combo_alignment = QComboBox()
        self.combo_alignment.addItem("Izquierda", 1)
        self.combo_alignment.addItem("Centro", 2)
        self.combo_alignment.addItem("Derecha", 3)
        form.addRow("Alineación:", self.combo_alignment)

        self.slider_margin_v = QSlider(Qt.Orientation.Horizontal)
        self.slider_margin_v.setRange(0, 1800)
        self.lbl_margin_v_val = QLabel("120")
        margin_v_row = QHBoxLayout()
        margin_v_row.addWidget(self.slider_margin_v, stretch=1)
        margin_v_row.addWidget(self.lbl_margin_v_val)
        form.addRow("Posición vertical:", margin_v_row)

        layout.addWidget(style_group)

        # Grupo de efectos independientes
        fx_group = QGroupBox("Efectos (Entrada / Salida)")
        fx_form = QFormLayout(fx_group)
        effect_names = get_effect_registry().names()

        self.combo_effect_in = QComboBox()
        self.combo_effect_in.addItems(effect_names)
        self.spin_dur_in = QSpinBox()
        self.spin_dur_in.setRange(0, 5000)
        self.spin_dur_in.setSingleStep(50)
        self.spin_dur_in.setSuffix(" ms")
        in_row = QHBoxLayout()
        in_row.addWidget(self.combo_effect_in, stretch=1)
        in_row.addWidget(self.spin_dur_in)
        fx_form.addRow("Entrada:", in_row)

        self.combo_effect_out = QComboBox()
        self.combo_effect_out.addItems(effect_names)
        self.spin_dur_out = QSpinBox()
        self.spin_dur_out.setRange(0, 5000)
        self.spin_dur_out.setSingleStep(50)
        self.spin_dur_out.setSuffix(" ms")
        out_row = QHBoxLayout()
        out_row.addWidget(self.combo_effect_out, stretch=1)
        out_row.addWidget(self.spin_dur_out)
        fx_form.addRow("Salida:", out_row)

        self.chk_apply_all_effects = QCheckBox("Aplicar a todos los subtítulos")
        self.chk_apply_all_effects.setChecked(True)
        fx_form.addRow("", self.chk_apply_all_effects)

        layout.addWidget(fx_group)
        layout.addStretch(1)

        # Conexiones
        self.btn_apply_preset.clicked.connect(self._on_apply_preset)
        self.btn_save_preset.clicked.connect(self._on_save_preset_dialog)
        self.btn_delete_preset.clicked.connect(self._on_delete_preset)
        self.font_combo.currentFontChanged.connect(self._on_style_control_changed)
        self.spin_font_size.valueChanged.connect(self._on_style_control_changed)
        self.chk_bold.toggled.connect(self._on_style_control_changed)
        self.chk_uppercase.toggled.connect(self._on_style_control_changed)
        self.slider_outline.valueChanged.connect(self._on_style_control_changed)
        self.slider_shadow.valueChanged.connect(self._on_style_control_changed)
        self.combo_alignment.currentIndexChanged.connect(self._on_style_control_changed)
        self.slider_margin_v.valueChanged.connect(self._on_style_control_changed)

        self.btn_primary_color.clicked.connect(lambda: self._pick_color("primary_color", self.btn_primary_color))
        self.btn_outline_color.clicked.connect(lambda: self._pick_color("outline_color", self.btn_outline_color))
        self.btn_shadow_color.clicked.connect(lambda: self._pick_color("shadow_color", self.btn_shadow_color))

        self.combo_effect_in.currentTextChanged.connect(self._on_effect_control_changed)
        self.spin_dur_in.valueChanged.connect(self._on_effect_control_changed)
        self.combo_effect_out.currentTextChanged.connect(self._on_effect_control_changed)
        self.spin_dur_out.valueChanged.connect(self._on_effect_control_changed)

    def current_style(self) -> Style:
        """Devuelve una copia del estilo actual."""
        return self._style.model_copy(deep=True)

    def current_effects(self) -> tuple[EffectRef, EffectRef]:
        """Devuelve una copia de los efectos de entrada y salida."""
        return self._effect_in.model_copy(deep=True), self._effect_out.model_copy(deep=True)

    def apply_to_all_effects(self) -> bool:
        """Indica si los efectos seleccionados deben aplicarse a todos los subtítulos."""
        return self.chk_apply_all_effects.isChecked()

    def set_style(self, style: Style) -> None:
        """Actualiza los controles visuales con los valores de Style."""
        self._updating = True
        try:
            self._style = style.model_copy(deep=True)
            self.font_combo.setCurrentFont(QFont(self._style.font_name, 10))
            self.spin_font_size.setValue(int(self._style.font_size))
            self.chk_bold.setChecked(self._style.bold)
            self.chk_uppercase.setChecked(self._style.uppercase)
            self.slider_outline.setValue(int(round(self._style.outline_width)))
            self.lbl_outline_val.setText(str(int(round(self._style.outline_width))))
            self.slider_shadow.setValue(int(round(self._style.shadow_offset)))
            self.lbl_shadow_val.setText(str(int(round(self._style.shadow_offset))))
            align_col = 1 if self._style.alignment in (1, 4, 7) else (3 if self._style.alignment in (3, 6, 9) else 2)
            idx_align = self.combo_alignment.findData(align_col)
            if idx_align >= 0:
                self.combo_alignment.setCurrentIndex(idx_align)
            self.slider_margin_v.setValue(int(self._style.margin_v))
            self.lbl_margin_v_val.setText(str(int(self._style.margin_v)))
            self._set_color_button(self.btn_primary_color, self._style.primary_color)
            self._set_color_button(self.btn_outline_color, self._style.outline_color)
            self._set_color_button(self.btn_shadow_color, self._style.shadow_color)
        finally:
            self._updating = False

    def set_effects(self, effect_in: EffectRef, effect_out: EffectRef) -> None:
        """Actualiza los controles de efecto de entrada y salida."""
        self._updating = True
        try:
            self._effect_in = effect_in.model_copy(deep=True)
            self._effect_out = effect_out.model_copy(deep=True)
            self.combo_effect_in.setCurrentText(self._effect_in.name)
            self.spin_dur_in.setValue(self._effect_in.duration_ms)
            self.combo_effect_out.setCurrentText(self._effect_out.name)
            self.spin_dur_out.setValue(self._effect_out.duration_ms)
        finally:
            self._updating = False

    def _set_color_button(self, button: QPushButton, hex_color: str) -> None:
        button.setText(hex_color.upper())
        button.setStyleSheet(f"background-color: {hex_color}; color: #888888; font-weight: bold;")

    def _pick_color(self, field_name: str, button: QPushButton) -> None:
        initial = QColor(getattr(self._style, field_name))
        chosen = QColorDialog.getColor(initial, self, "Seleccionar color")
        if chosen.isValid():
            hex_val = chosen.name().upper()
            setattr(self._style, field_name, hex_val)
            self._set_color_button(button, hex_val)
            self.style_changed.emit(self.current_style())

    def refresh_presets(self, select_name: str | None = None, presets_dir: Path | None = None) -> None:
        """Recarga la lista de presets disponibles desde disco."""
        presets = list_presets(presets_dir=presets_dir)
        self.combo_preset.clear()
        self.combo_preset.addItems(presets or ["tiktok", "clasico"])
        if select_name and select_name in presets:
            self.combo_preset.setCurrentText(select_name)

    def save_current_preset(self, name: str, presets_dir: Path | None = None) -> Path:
        """Guarda el estilo y los efectos actuales como preset JSON y actualiza la lista."""
        eff_in, eff_out = self.current_effects()
        saved = save_preset(
            name=name,
            style=self.current_style(),
            effect_in=eff_in,
            effect_out=eff_out,
            presets_dir=presets_dir,
        )
        self.refresh_presets(select_name=saved.stem, presets_dir=presets_dir)
        return saved

    def apply_preset_by_name(self, preset_name: str, presets_dir: Path | None = None) -> None:
        """Carga y aplica un preset completo (estilo + efectos de entrada/salida)."""
        loaded_style, loaded_in, loaded_out = load_preset_bundle(preset_name, presets_dir=presets_dir)
        loaded_style.id = self._style.id
        self.set_style(loaded_style)
        self.set_effects(loaded_in, loaded_out)
        self.style_changed.emit(self.current_style())
        eff_in, eff_out = self.current_effects()
        self.effects_changed.emit(eff_in, eff_out)

    def _on_apply_preset(self) -> None:
        preset_name = self.combo_preset.currentText()
        if preset_name:
            self.apply_preset_by_name(preset_name)

    def _on_save_preset_dialog(self) -> None:
        name, ok = QInputDialog.getText(
            self,
            "Guardar Preset",
            "Nombre del preset (guarda fuente, colores, posición y efectos):",
        )
        if not ok or not name.strip():
            return
        try:
            saved = self.save_current_preset(name)
            QMessageBox.information(
                self,
                "Preset guardado",
                f"Se guardó el preset '{saved.stem}' con su estilo y efectos.",
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Nombre inválido", str(exc))

    def _on_delete_preset(self) -> None:
        preset_name = self.combo_preset.currentText()
        if not preset_name:
            return
        try:
            delete_preset(preset_name)
            self.refresh_presets()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))

    def _on_style_control_changed(self, *_args) -> None:
        if self._updating:
            return
        self._style.font_name = self.font_combo.currentFont().family()
        self._style.font_size = self.spin_font_size.value()
        self._style.bold = self.chk_bold.isChecked()
        self._style.uppercase = self.chk_uppercase.isChecked()
        self._style.outline_width = float(self.slider_outline.value())
        self._style.shadow_offset = float(self.slider_shadow.value())
        self._style.alignment = int(self.combo_alignment.currentData() or 2)
        self._style.margin_v = int(self.slider_margin_v.value())
        self.lbl_outline_val.setText(str(self.slider_outline.value()))
        self.lbl_shadow_val.setText(str(self.slider_shadow.value()))
        self.lbl_margin_v_val.setText(str(self.slider_margin_v.value()))
        self.style_changed.emit(self.current_style())

    def _on_effect_control_changed(self, *_args) -> None:
        if self._updating:
            return
        self._effect_in = EffectRef(
            name=self.combo_effect_in.currentText(),
            duration_ms=self.spin_dur_in.value(),
        )
        self._effect_out = EffectRef(
            name=self.combo_effect_out.currentText(),
            duration_ms=self.spin_dur_out.value(),
        )
        self.effects_changed.emit(self._effect_in.model_copy(deep=True), self._effect_out.model_copy(deep=True))
