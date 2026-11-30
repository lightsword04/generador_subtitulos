"""Pruebas unitarias para core.timing."""

from core.models import Project, Segment, Word
from core.timing import (
    apply_offset_and_snap,
    prepare_segments_for_export,
    prevent_overlaps,
    segment_by_max_chars,
    segment_classic,
    segment_tiktok,
    snap_to_frame,
)


def test_snap_to_frame_varios_fps() -> None:
    """Verifica el redondeo al frame más cercano en 30 fps y 24 fps."""
    assert snap_to_frame(1000, 30.0) == 1000
    assert snap_to_frame(33, 30.0) == 33
    assert snap_to_frame(500, 24.0) == 500
    assert snap_to_frame(16, 30.0) == 0
    assert snap_to_frame(18, 30.0) == 33


def test_apply_offset_y_clamp_negativo() -> None:
    """Offset negativo no debe producir tiempos menores a 0."""
    start, end = apply_offset_and_snap(100, 500, offset_ms=-300, fps=30.0)
    assert start == 0
    assert end == 200


def test_prevent_overlaps_elimina_solapamientos() -> None:
    """El fin de cada segmento debe ser menor o igual al inicio del siguiente."""
    segs = [
        Segment(id=1, start_ms=0, end_ms=1500, text="Primero"),
        Segment(id=2, start_ms=1200, end_ms=2500, text="Segundo"),
        Segment(id=3, start_ms=2300, end_ms=3000, text="Tercero"),
    ]
    res = prevent_overlaps(segs)
    assert res[0].end_ms <= res[1].start_ms
    assert res[1].end_ms <= res[2].start_ms
    # No debe mutar la entrada
    assert segs[0].end_ms == 1500


def test_segment_classic_casos_limite() -> None:
    """Respeta 2 líneas x 42 chars, silencio largo, duración mínima y máxima."""
    words = [
        Word(text="Hola", start_ms=0, end_ms=200),
        Word(text="mundo", start_ms=250, end_ms=450),
        # Silencio largo (> 800 ms) debe dividir
        Word(text="Esta", start_ms=2000, end_ms=2200),
        Word(text="es", start_ms=2210, end_ms=2350),
        Word(text="una", start_ms=2360, end_ms=2500),
        Word(text="frase", start_ms=2510, end_ms=2800),
        Word(text="muy", start_ms=2810, end_ms=3000),
        Word(text="larga", start_ms=3010, end_ms=3300),
        Word(text="que", start_ms=3310, end_ms=3500),
        Word(text="supera", start_ms=3510, end_ms=3800),
        Word(text="los", start_ms=3810, end_ms=4000),
        Word(text="limites", start_ms=4010, end_ms=4400),
        Word(text="normales", start_ms=4410, end_ms=4800),
        Word(text="de", start_ms=4810, end_ms=4950),
        Word(text="caracteres", start_ms=4960, end_ms=5400),
        Word(text="por", start_ms=5410, end_ms=5600),
        Word(text="pantalla", start_ms=5610, end_ms=12000),
    ]
    seg = Segment(id=1, start_ms=0, end_ms=12000, text="...", words=words)

    clasico = segment_classic([seg])
    assert len(clasico) >= 3
    assert clasico[0].text == "Hola mundo"
    assert clasico[0].end_ms - clasico[0].start_ms >= 1000
    for item in clasico:
        lineas = item.text.splitlines()
        assert len(lineas) <= 2
        assert all(len(l) <= 42 for l in lineas)
        assert item.end_ms - item.start_ms <= 6000


def test_segment_tiktok_palabras_por_pantalla() -> None:
    """Modo TikTok agrupa 1 a 3 palabras por segmento."""
    words = [
        Word(text=f"p{i}", start_ms=i * 300, end_ms=(i + 1) * 300)
        for i in range(7)
    ]
    seg = Segment(id=1, start_ms=0, end_ms=2100, text="p0 p1 p2 p3 p4 p5 p6", words=words)

    tiktok = segment_tiktok([seg], words_per_screen=3)
    assert [s.text for s in tiktok] == ["p0 p1 p2", "p3 p4 p5", "p6"]
    assert tiktok[0].end_ms <= tiktok[1].start_ms


def test_prepare_segments_for_export_no_muta_proyecto() -> None:
    """Aplicar offset y snap al exportar no altera los ms originales del Project."""
    proj = Project(
        audio_path="a.wav",
        fps=30.0,
        offset_ms=500,
        segments=[
            Segment(
                id=1,
                start_ms=100,
                end_ms=1100,
                text="Hola",
                words=[Word(text="Hola", start_ms=100, end_ms=1100)],
            )
        ],
    )
    exportados = prepare_segments_for_export(proj)
    assert exportados[0].start_ms == 600
    assert exportados[0].end_ms == 1600
    assert proj.segments[0].start_ms == 100
    assert proj.segments[0].words[0].start_ms == 100


def test_segment_by_max_chars_personalizado() -> None:
    """Respeta el máximo exacto de letras, líneas y palabras sin solapamientos."""
    words = [
        Word(text="Hola", start_ms=0, end_ms=300),
        Word(text="amigos", start_ms=320, end_ms=700),
        Word(text="esto", start_ms=720, end_ms=1000),
        Word(text="es", start_ms=1020, end_ms=1200),
        Word(text="una", start_ms=1220, end_ms=1450),
        Word(text="prueba", start_ms=1470, end_ms=1900),
    ]
    seg = Segment(id=1, start_ms=0, end_ms=1900, text="Hola amigos esto es una prueba", words=words)

    cortos = segment_by_max_chars([seg], max_chars=12, max_lines=1)
    assert len(cortos) >= 3
    for item in cortos:
        assert "\n" not in item.text
        assert len(item.text) <= 12

    dos_palabras = segment_by_max_chars([seg], max_chars=40, max_lines=1, max_words=2)
    assert [s.text for s in dos_palabras] == ["Hola amigos", "esto es", "una prueba"]
    assert dos_palabras[0].end_ms <= dos_palabras[1].start_ms
