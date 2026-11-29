"""Exportador de subtítulos a formato FCPXML para DaVinci Resolve Free."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from core.models import Project
from core.timing import prepare_segments_for_export
from exporters.base import Exporter


def _frame_duration_str(fps: float) -> str:
    """Devuelve la duración racional de un frame en formato FCPXML."""
    if abs(fps - 29.97) < 0.005:
        return "1001/30000s"
    if abs(fps - 23.976) < 0.005:
        return "1001/24000s"
    fps_int = max(1, int(round(fps)))
    return f"1/{fps_int}s"


def _ms_to_fcpxml_time(ms: int, fps: float) -> str:
    """Convierte milisegundos enteros a tiempo racional alineado a frames FCPXML."""
    frames = max(0, int(round(ms * fps / 1000.0)))
    if abs(fps - 29.97) < 0.005:
        return f"{frames * 1001}/30000s"
    if abs(fps - 23.976) < 0.005:
        return f"{frames * 1001}/24000s"
    fps_int = max(1, int(round(fps)))
    return f"{frames}/{fps_int}s"


class FcpxmlExporter(Exporter):
    """Exporta segmentos como clips <title> en un timeline FCPXML 1.9."""

    extension: str = ".fcpxml"

    def __init__(self, max_segments: int | None = 3) -> None:
        self.max_segments = max_segments

    def export(self, project: Project, output: Path) -> Path:
        """Genera el archivo FCPXML con un título por subtítulo."""
        output.parent.mkdir(parents=True, exist_ok=True)
        segmentos = prepare_segments_for_export(project)
        if self.max_segments is not None:
            segmentos = segmentos[: self.max_segments]

        fcpxml = ET.Element("fcpxml", version="1.9")
        resources = ET.SubElement(fcpxml, "resources")
        ET.SubElement(
            resources,
            "format",
            id="r1",
            name=f"FFVideoFormat{project.height}p{int(round(project.fps))}",
            frameDuration=_frame_duration_str(project.fps),
            width=str(project.width),
            height=str(project.height),
        )
        ET.SubElement(
            resources,
            "effect",
            id="r2",
            name="Basic Title",
            uid=".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti",
        )

        total_end_ms = max((s.end_ms for s in segmentos), default=1000)
        library = ET.SubElement(fcpxml, "library")
        event = ET.SubElement(library, "event", name="Subtitulos")
        proj_el = ET.SubElement(event, "project", name="GeneradorSubtitulos")
        sequence = ET.SubElement(
            proj_el,
            "sequence",
            format="r1",
            duration=_ms_to_fcpxml_time(total_end_ms, project.fps),
            tcStart="0s",
            tcFormat="NDF",
        )
        spine = ET.SubElement(sequence, "spine")
        gap = ET.SubElement(
            spine,
            "gap",
            name="Gap",
            offset="0s",
            start="0s",
            duration=_ms_to_fcpxml_time(total_end_ms, project.fps),
        )

        for idx, seg in enumerate(segmentos, start=1):
            dur_ms = max(1, seg.end_ms - seg.start_ms)
            title = ET.SubElement(
                gap,
                "title",
                ref="r2",
                lane="1",
                offset=_ms_to_fcpxml_time(seg.start_ms, project.fps),
                name=f"Subtitulo {idx}",
                start="0s",
                duration=_ms_to_fcpxml_time(dur_ms, project.fps),
            )
            text_el = ET.SubElement(title, "text")
            style_ref = f"ts{idx}"
            ts = ET.SubElement(text_el, "text-style", ref=style_ref)
            ts.text = seg.text
            ts_def = ET.SubElement(title, "text-style-def", id=style_ref)
            ET.SubElement(ts_def, "text-style", font="Arial", fontSize="60", fontColor="1 1 1 1")

        ET.indent(fcpxml, space="  ")
        xml_bytes = ET.tostring(fcpxml, encoding="utf-8", xml_declaration=True)
        output.write_bytes(xml_bytes)
        return output
