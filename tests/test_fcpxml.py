"""Pruebas unitarias para exporters.fcpxml."""

import xml.etree.ElementTree as ET
from pathlib import Path

from core.models import Project, Segment, Style
from exporters.base import Exporter
from exporters.fcpxml import FcpxmlExporter


def test_fcpxml_prueba_minima_tres_subtitulos(tmp_path: Path) -> None:
    """La prueba mínima debe generar XML válido con exactamente 3 títulos y tiempos exactos."""
    exporter = FcpxmlExporter(max_segments=3)
    assert isinstance(exporter, Exporter)
    assert exporter.extension == ".fcpxml"

    project = Project(
        audio_path="audio.wav",
        fps=30.0,
        width=1920,
        height=1080,
        segments=[
            Segment(id=1, start_ms=0, end_ms=1000, text="Primero"),
            Segment(id=2, start_ms=1000, end_ms=2500, text="Segundo"),
            Segment(id=3, start_ms=2500, end_ms=4000, text="Tercero"),
            Segment(id=4, start_ms=4000, end_ms=5000, text="Cuarto ignorado en mínima"),
        ],
    )

    out = tmp_path / "prueba_minima.fcpxml"
    exporter.export(project, out)
    assert out.exists()

    root = ET.fromstring(out.read_text(encoding="utf-8"))
    assert root.tag == "fcpxml"
    titles = root.findall(".//title")
    assert len(titles) == 3
    assert titles[0].attrib["offset"] == "0/30s"
    assert titles[0].attrib["duration"] == "30/30s"
    assert titles[1].attrib["offset"] == "30/30s"
    assert titles[1].attrib["duration"] == "45/30s"
    assert titles[2].find(".//text-style").text == "TERCERO"


def test_fcpxml_completo_caracteres_especiales_fps_y_estilos(tmp_path: Path) -> None:
    """Exporta proyecto completo con todos los segmentos, 29.97 fps, offset y caracteres XML."""
    estilo = Style(
        id="custom",
        font_name="Montserrat ExtraBold",
        font_size=72,
        primary_color="#FFE000",
        bold=True,
        uppercase=False,
        alignment=1,
    )
    project = Project(
        audio_path="audio.wav",
        fps=29.97,
        width=1080,
        height=1920,
        offset_ms=500,
        styles={"custom": estilo},
        segments=[
            Segment(id=1, start_ms=0, end_ms=1000, text="Uno & Dos <Tres>", style_id="custom"),
            Segment(id=2, start_ms=1000, end_ms=2000, text='Cuatro "Cinco"', style_id="custom"),
            Segment(id=3, start_ms=2000, end_ms=3000, text="Seis ñandú", style_id="custom"),
            Segment(id=4, start_ms=3000, end_ms=4000, text="Siete final", style_id="custom"),
        ],
    )

    out = tmp_path / "completo.fcpxml"
    FcpxmlExporter().export(project, out)

    root = ET.fromstring(out.read_text(encoding="utf-8"))
    fmt = root.find(".//format")
    assert fmt is not None
    assert fmt.attrib["frameDuration"] == "1001/30000s"

    titles = root.findall(".//title")
    assert len(titles) == 4
    assert titles[0].find(".//text-style").text == "Uno & Dos <Tres>"

    ts_def = titles[0].find(".//text-style-def/text-style")
    assert ts_def is not None
    assert ts_def.attrib["font"] == "Montserrat ExtraBold"
    assert ts_def.attrib["fontSize"] == "72"
    assert ts_def.attrib["alignment"] == "left"
    assert ts_def.attrib["bold"] == "1"
