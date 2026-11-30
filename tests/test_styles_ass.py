"""Pruebas unitarias para styles.style_engine y exporters.ass."""

from pathlib import Path

import pysubs2
import pytest

from core.errors import ArchivoNoEncontradoError
from core.models import EffectRef, Project, Segment, Style
from exporters.ass import AssExporter
from styles.style_engine import (
    delete_preset,
    hex_to_ass_color,
    list_presets,
    load_preset,
    load_preset_bundle,
    save_preset,
    style_to_ssa_style,
)


def test_hex_to_ass_color_orden_bgr() -> None:
    """Verifica la conversión de #RRGGBB a &HAABBGGRR (orden BGR)."""
    assert hex_to_ass_color("#FF0000") == "&H000000FF"  # Rojo -> BGR
    assert hex_to_ass_color("#00FF00") == "&H0000FF00"  # Verde
    assert hex_to_ass_color("#0000FF") == "&H00FF0000"  # Azul -> BGR
    assert hex_to_ass_color("#FFE000", alpha=128) == "&H8000E0FF"


def test_preset_default() -> None:
    """El preset default debe cargarse correctamente con estilo y efectos de 1000 ms."""
    disponibles = list_presets()
    assert "default" in disponibles

    default_style, eff_in, eff_out = load_preset_bundle("default")
    assert default_style.id == "default"
    assert eff_in.name == "none"
    assert eff_in.duration_ms == 1000
    assert eff_out.name == "none"
    assert eff_out.duration_ms == 1000

    with pytest.raises(ArchivoNoEncontradoError):
        load_preset("inexistente")


def test_ass_exporter_estilos_y_eventos(tmp_path: Path) -> None:
    """El .ass generado debe conservar PlayRes, estilos, mayúsculas y saltos \\N."""
    estilo = Style(
        id="tiktok",
        font_name="Montserrat ExtraBold",
        font_size=72,
        primary_color="#FF0000",
        outline_color="#000000",
        outline_width=6.0,
        shadow_color="#000000",
        shadow_offset=3.0,
        bold=True,
        uppercase=True,
        alignment=2,
        margin_v=120,
    )
    ssa_style = style_to_ssa_style(estilo)
    assert ssa_style.fontname == "Montserrat ExtraBold"
    assert ssa_style.outline == 6.0

    project = Project(
        audio_path="audio.wav",
        width=1080,
        height=1920,
        fps=30.0,
        styles={"tiktok": estilo},
        segments=[
            Segment(
                id=1,
                start_ms=0,
                end_ms=1500,
                text="Hola\nmundo",
                style_id="tiktok",
            )
        ],
    )

    out_path = tmp_path / "subtitulos.ass"
    AssExporter().export(project, out_path)
    assert out_path.exists()

    cargado = pysubs2.load(str(out_path), encoding="utf-8")
    assert cargado.info["PlayResX"] == "1080"
    assert cargado.info["PlayResY"] == "1920"
    assert "tiktok" in cargado.styles
    assert cargado.styles["tiktok"].primarycolor == pysubs2.Color(255, 0, 0, 0)
    assert len(cargado.events) == 1
    assert cargado.events[0].text == r"HOLA\NMUNDO"


def test_guardar_cargar_y_eliminar_preset_completo(tmp_path: Path) -> None:
    """save_preset debe guardar todas las propiedades de Style más effect_in y effect_out."""
    estilo = Style(
        id="temp",
        font_name="Impact",
        font_size=84,
        primary_color="#FFE000",
        outline_color="#112233",
        outline_width=8.0,
        shadow_offset=4.0,
        bold=True,
        uppercase=True,
        alignment=1,
        margin_v=200,
    )
    eff_in = EffectRef(name="pop", duration_ms=1000)
    eff_out = EffectRef(name="fade", duration_ms=750)

    saved = save_preset("Mi Estilo Pro", estilo, eff_in, eff_out, presets_dir=tmp_path)
    assert saved.exists()
    assert "mi_estilo_pro" in list_presets(presets_dir=tmp_path)

    loaded_style, loaded_in, loaded_out = load_preset_bundle("mi_estilo_pro", presets_dir=tmp_path)
    assert loaded_style.font_name == "Impact"
    assert loaded_style.primary_color == "#FFE000"
    assert loaded_style.margin_v == 200
    assert loaded_in == eff_in
    assert loaded_out == eff_out

    delete_preset("mi_estilo_pro", presets_dir=tmp_path)
    assert "mi_estilo_pro" not in list_presets(presets_dir=tmp_path)
