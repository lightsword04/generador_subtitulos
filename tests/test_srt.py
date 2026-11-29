"""Pruebas unitarias para exporters.srt."""

from pathlib import Path

from core.models import Project, Segment
from exporters.base import Exporter
from exporters.srt import SrtExporter, format_srt_timestamp


def test_format_srt_timestamp() -> None:
    """Formatea correctamente horas, minutos, segundos y milisegundos."""
    assert format_srt_timestamp(0) == "00:00:00,000"
    assert format_srt_timestamp(3_661_045) == "01:01:01,045"


def test_srt_exporter_formato_valido_y_sin_etiquetas(tmp_path: Path) -> None:
    """Exporta SRT numerado desde 1, UTF-8, con offset y sin etiquetas de estilo."""
    exporter = SrtExporter()
    assert isinstance(exporter, Exporter)
    assert exporter.extension == ".srt"

    project = Project(
        audio_path="audio.wav",
        fps=30.0,
        offset_ms=1000,
        segments=[
            Segment(id=1, start_ms=0, end_ms=1500, text="<b>¡Hola</b> mundo!"),
            Segment(id=2, start_ms=1600, end_ms=3200, text="{\\fad(200,0)}Segunda línea\ncon ñ"),
        ],
    )

    out_path = tmp_path / "salida.srt"
    resultado = exporter.export(project, out_path)
    assert resultado == out_path
    assert out_path.exists()

    texto = out_path.read_text(encoding="utf-8")
    bloques = texto.strip().split("\n\n")
    assert len(bloques) == 2
    assert bloques[0].startswith("1\n00:00:01,000 --> 00:00:02,500\n¡Hola mundo!")
    assert bloques[1].startswith("2\n00:00:02,600 --> 00:00:04,200\nSegunda línea\ncon ñ")
    assert "<b>" not in texto
    assert "\\fad" not in texto
