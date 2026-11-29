"""Pruebas unitarias para exporters.fcpxml."""

import xml.etree.ElementTree as ET
from pathlib import Path

from core.models import Project, Segment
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
    assert titles[2].find(".//text-style").text == "Tercero"
