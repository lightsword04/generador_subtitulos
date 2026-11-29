"""Pruebas unitarias para el sistema extensible de efectos ASS."""

from pathlib import Path

import pysubs2

from core.models import EffectRef, Project, Segment, Style, Word
from effects.base import Effect, NoneEffect
from effects.fade import FadeEffect
from effects.karaoke import KaraokeEffect
from effects.pop import PopEffect
from effects.registry import combine_effect_tags, get_effect_registry
from effects.slide import SlideEffect
from effects.typewriter import TypewriterEffect
from exporters.ass import AssExporter


def _sample_segment() -> Segment:
    return Segment(
        id=1,
        start_ms=1000,
        end_ms=3000,
        text="Hola mundo",
        words=[
            Word(text="Hola", start_ms=1000, end_ms=1800),
            Word(text="mundo", start_ms=1900, end_ms=3000),
        ],
    )


def test_todos_los_efectos_registrados() -> None:
    """El registro debe incluir none, fade, pop, slide, typewriter y karaoke."""
    reg = get_effect_registry()
    for nombre in ("none", "fade", "pop", "slide", "typewriter", "karaoke"):
        assert nombre in reg.names()
        assert isinstance(reg.get(nombre), Effect)


def test_efectos_individuales_etiquetas_ass() -> None:
    """Cada efecto debe generar su etiqueta ASS esperada para in y out."""
    seg = _sample_segment()

    assert NoneEffect().ass_tags(EffectRef(name="none"), seg, "in") == ""
    assert FadeEffect().ass_tags(EffectRef(name="fade", duration_ms=250), seg, "in") == r"{\fad(250,0)}"
    assert FadeEffect().ass_tags(EffectRef(name="fade", duration_ms=150), seg, "out") == r"{\fad(0,150)}"

    pop_in = PopEffect().ass_tags(EffectRef(name="pop", duration_ms=200), seg, "in")
    assert r"\fscx80\fscy80" in pop_in and r"\fscx110\fscy110" in pop_in

    slide_in = SlideEffect().ass_tags(EffectRef(name="slide", duration_ms=200), seg, "in")
    assert r"\move(" in slide_in

    tw_in = TypewriterEffect().ass_tags(EffectRef(name="typewriter", duration_ms=300), seg, "in")
    assert r"\alpha&HFF&" in tw_in and r"\alpha&H00&" in tw_in

    karaoke = KaraokeEffect()
    assert karaoke.ass_tags(EffectRef(name="karaoke", duration_ms=200), seg, "in") == r"{\kf20}"
    k_text = karaoke.format_words(seg, uppercase=True)
    assert r"{\kf80}HOLA {\kf110}MUNDO" == k_text


def test_combinar_entrada_y_salida_distintas() -> None:
    """effect_in y effect_out distintos deben combinarse sin anularse."""
    seg = _sample_segment()
    seg.effect_in = EffectRef(name="pop", duration_ms=200)
    seg.effect_out = EffectRef(name="fade", duration_ms=300)

    combinado = combine_effect_tags(seg)
    assert combinado.startswith("{") and combinado.endswith("}")
    assert r"\fscx110\fscy110" in combinado
    assert r"\fad(0,300)" in combinado

    # Dos fades se fusionan en un único \fad(in, out)
    seg.effect_in = EffectRef(name="fade", duration_ms=150)
    seg.effect_out = EffectRef(name="fade", duration_ms=250)
    assert combine_effect_tags(seg) == r"{\fad(150,250)}"


def test_ass_exporter_integra_efectos(tmp_path: Path) -> None:
    """AssExporter debe escribir las etiquetas de entrada/salida y karaoke en el .ass."""
    proj = Project(
        audio_path="audio.wav",
        styles={"default": Style(id="default", uppercase=False)},
        segments=[
            Segment(
                id=1,
                start_ms=0,
                end_ms=2000,
                text="Prueba efecto",
                effect_in=EffectRef(name="pop", duration_ms=200),
                effect_out=EffectRef(name="fade", duration_ms=250),
            ),
            Segment(
                id=2,
                start_ms=2100,
                end_ms=4000,
                text="Canta ya",
                words=[
                    Word(text="Canta", start_ms=2100, end_ms=3000),
                    Word(text="ya", start_ms=3000, end_ms=4000),
                ],
                effect_in=EffectRef(name="karaoke"),
                effect_out=EffectRef(name="fade", duration_ms=100),
            ),
        ],
    )
    out = tmp_path / "efectos.ass"
    AssExporter().export(proj, out)

    cargado = pysubs2.load(str(out), encoding="utf-8")
    assert r"\fscx110\fscy110" in cargado.events[0].text
    assert r"\fad(0,250)" in cargado.events[0].text
    assert r"{\kf90}Canta {\kf100}ya" in cargado.events[1].text
    assert r"\fad(0,100)" in cargado.events[1].text
