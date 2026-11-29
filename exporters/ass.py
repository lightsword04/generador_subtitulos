"""Exportador de subtítulos a formato ASS usando pysubs2 y styles.style_engine."""

from __future__ import annotations

from pathlib import Path

import pysubs2

from core.models import Project, Style
from core.timing import prepare_segments_for_export
from effects.karaoke import KaraokeEffect
from effects.registry import combine_effect_tags, get_effect_registry
from exporters.base import Exporter
from styles.style_engine import style_to_ssa_style


class AssExporter(Exporter):
    """Exporta un Project a archivo .ass con estilos configurados."""

    extension: str = ".ass"

    def export(self, project: Project, output: Path) -> Path:
        """Genera el archivo ASS con PlayRes, estilos, efectos y eventos alineados."""
        output.parent.mkdir(parents=True, exist_ok=True)
        subs = pysubs2.SSAFile()
        subs.info["PlayResX"] = str(project.width)
        subs.info["PlayResY"] = str(project.height)
        subs.info["WrapStyle"] = "0"
        subs.info["ScaledBorderAndShadow"] = "yes"

        estilos_registrados: dict[str, Style] = dict(project.styles)
        if "default" not in estilos_registrados:
            estilos_registrados["default"] = Style(id="default")

        subs.styles.clear()
        for style_id, style_obj in estilos_registrados.items():
            subs.styles[style_id] = style_to_ssa_style(style_obj)

        registry = get_effect_registry()
        karaoke = KaraokeEffect()
        segmentos = prepare_segments_for_export(project)

        for seg in segmentos:
            style_id = seg.style_id if seg.style_id in estilos_registrados else "default"
            style_obj = estilos_registrados[style_id]

            if seg.effect_in.name == "karaoke":
                texto_ass = karaoke.format_words(seg, uppercase=style_obj.uppercase)
                if seg.effect_out.name != "none":
                    out_only = seg.model_copy(update={"effect_in": seg.effect_in.model_copy(update={"name": "none"})})
                    tags_out = combine_effect_tags(out_only, registry=registry)
                    texto_ass = f"{tags_out}{texto_ass}"
            else:
                texto = seg.text.upper() if style_obj.uppercase else seg.text
                texto_ass = texto.replace("\n", r"\N")
                tags = combine_effect_tags(seg, registry=registry)
                if tags:
                    texto_ass = f"{tags}{texto_ass}"

            if not texto_ass.strip():
                continue
            evento = pysubs2.SSAEvent(
                start=seg.start_ms,
                end=seg.end_ms,
                text=texto_ass,
                style=style_id,
            )
            subs.events.append(evento)

        subs.save(str(output), encoding="utf-8")
        return output
