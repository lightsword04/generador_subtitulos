"""Pruebas unitarias para core.models, core.errors y core.project_io."""

from pathlib import Path

import pytest

from core.errors import (
    ArchivoNoEncontradoError,
    FFmpegNoDisponibleError,
    ModeloNoDisponibleError,
    ProyectoInvalidoError,
    RenderError,
    SubtitulosError,
    TranscripcionCanceladaError,
)
from core.models import EffectRef, Project, Segment, Style, Word
from core.project_io import load_project, save_project


def test_modelos_valores_por_defecto() -> None:
    """Verifica valores por defecto y tipos de tiempos en ms enteros."""
    project = Project(audio_path="audio.wav")

    assert project.version == 1
    assert project.fps == 30.0
    assert project.width == 1920
    assert project.height == 1080
    assert project.offset_ms == 0
    assert project.segments == []
    assert project.styles == {}

    style = Style(id="default")
    assert style.font_name == "Montserrat ExtraBold"
    assert style.primary_color == "#FFFFFF"
    assert style.alignment == 2

    seg = Segment(id=1, start_ms=0, end_ms=1500, text="Hola mundo")
    assert isinstance(seg.start_ms, int)
    assert isinstance(seg.end_ms, int)
    assert seg.effect_in.name == "none"
    assert seg.effect_out.name == "none"


def test_segment_no_comparte_instancias_mutables() -> None:
    """Dos segmentos distintos no deben compartir instancias de EffectRef o words."""
    seg1 = Segment(id=1, start_ms=0, end_ms=1000, text="Uno")
    seg2 = Segment(id=2, start_ms=1000, end_ms=2000, text="Dos")

    seg1.effect_in.params["scale"] = 1.2
    seg1.words.append(Word(text="Uno", start_ms=0, end_ms=500, confidence=0.95))

    assert seg2.effect_in.params == {}
    assert seg2.words == []


def test_ida_y_vuelta_proyecto_json(tmp_path: Path) -> None:
    """Guardar y cargar un proyecto complejo debe devolver exactamente el mismo Project."""
    original = Project(
        version=1,
        audio_path="tests/fixtures/audio_limpio.wav",
        language="es",
        fps=30.0,
        width=1080,
        height=1920,
        offset_ms=500,
        styles={
            "tiktok": Style(
                id="tiktok",
                font_name="Montserrat ExtraBold",
                font_size=80,
                primary_color="#FFFFFF",
                outline_color="#000000",
                outline_width=8.0,
                highlight_color="#FFE000",
            )
        },
        segments=[
            Segment(
                id=1,
                start_ms=120,
                end_ms=1840,
                text="¡Hola, ñandú y acción!",
                words=[
                    Word(text="¡Hola,", start_ms=120, end_ms=650, confidence=0.98),
                    Word(text="ñandú", start_ms=680, end_ms=1200, confidence=0.92),
                    Word(text="y", start_ms=1210, end_ms=1350, confidence=0.99),
                    Word(text="acción!", start_ms=1360, end_ms=1840, confidence=0.97),
                ],
                style_id="tiktok",
                effect_in=EffectRef(name="pop", duration_ms=150, params={"scale": 1.15}),
                effect_out=EffectRef(name="fade", duration_ms=200),
            )
        ],
    )

    ruta = tmp_path / "subcarpeta" / "proyecto.json"
    resultado_ruta = save_project(original, ruta)

    assert resultado_ruta == ruta
    assert ruta.exists()

    cargado = load_project(ruta)
    assert cargado == original


def test_cargar_proyecto_inexistente_lanza_error(tmp_path: Path) -> None:
    """Debe lanzar ArchivoNoEncontradoError si el JSON no existe."""
    with pytest.raises(ArchivoNoEncontradoError):
        load_project(tmp_path / "no_existe.json")


def test_cargar_proyecto_corrupto_lanza_error(tmp_path: Path) -> None:
    """Debe lanzar ProyectoInvalidoError si el JSON es inválido o incompleto."""
    ruta_corrupta = tmp_path / "corrupto.json"
    ruta_corrupta.write_text("{esto no es json", encoding="utf-8")

    with pytest.raises(ProyectoInvalidoError):
        load_project(ruta_corrupta)

    ruta_incompleta = tmp_path / "incompleto.json"
    ruta_incompleta.write_text('{"version": 1}', encoding="utf-8")

    with pytest.raises(ProyectoInvalidoError):
        load_project(ruta_incompleta)


def test_jerarquia_excepciones() -> None:
    """Todas las excepciones propias deben heredar de SubtitulosError."""
    for exc_cls in (
        ArchivoNoEncontradoError,
        ProyectoInvalidoError,
        FFmpegNoDisponibleError,
        ModeloNoDisponibleError,
        TranscripcionCanceladaError,
        RenderError,
    ):
        assert issubclass(exc_cls, SubtitulosError)
