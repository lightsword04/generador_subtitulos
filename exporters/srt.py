"""Exportador de subtítulos a formato SRT estándar (máxima compatibilidad)."""

from __future__ import annotations

import re
from pathlib import Path

from core.models import Project
from core.timing import prepare_segments_for_export
from exporters.base import Exporter

_TAG_PATTERN = re.compile(r"<[^>]+>|\{[^}]+\}")


def format_srt_timestamp(ms: int) -> str:
    """Formatea milisegundos enteros como HH:MM:SS,mmm."""
    total_ms = max(0, int(ms))
    horas, resto = divmod(total_ms, 3_600_000)
    minutos, resto = divmod(resto, 60_000)
    segundos, milis = divmod(resto, 1_000)
    return f"{horas:02d}:{minutos:02d}:{segundos:02d},{milis:03d}"


def _clean_srt_text(text: str) -> str:
    """Elimina etiquetas de estilo HTML o ASS para mantener compatibilidad SRT pura."""
    limpio = _TAG_PATTERN.sub("", text)
    lineas = [linea.strip() for linea in limpio.splitlines() if linea.strip()]
    return "\n".join(lineas)


class SrtExporter(Exporter):
    """Exporta un Project a archivo .srt UTF-8."""

    extension: str = ".srt"

    def export(self, project: Project, output: Path) -> Path:
        """Genera el archivo SRT con tiempos alineados al timeline del proyecto."""
        output.parent.mkdir(parents=True, exist_ok=True)
        segmentos = prepare_segments_for_export(project)

        bloques: list[str] = []
        indice = 1
        for seg in segmentos:
            texto = _clean_srt_text(seg.text)
            if not texto:
                continue
            inicio = format_srt_timestamp(seg.start_ms)
            fin = format_srt_timestamp(seg.end_ms)
            bloques.append(f"{indice}\n{inicio} --> {fin}\n{texto}")
            indice += 1

        contenido = "\n\n".join(bloques) + ("\n" if bloques else "")
        output.write_text(contenido, encoding="utf-8")
        return output
