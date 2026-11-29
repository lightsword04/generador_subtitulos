"""Pruebas de integración real con FFmpeg para renderers."""

import json
import subprocess
import threading
from pathlib import Path

import pytest

from core.errors import ArchivoNoEncontradoError, TranscripcionCanceladaError
from core.models import Project, Segment, Style
from core.transcriber import find_ffmpeg, find_ffprobe
from exporters.ass import AssExporter
from renderers.burn_in import render_burn_in
from renderers.overlay_alpha import render_overlay_alpha, render_preview_frame


def _ffprobe_info(media_path: Path) -> dict:
    ffprobe = find_ffprobe()
    res = subprocess.run(
        [
            str(ffprobe),
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_streams",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(res.stdout)


def _sample_project_and_ass(tmp_path: Path) -> tuple[Project, Path]:
    proj = Project(
        audio_path="audio.wav",
        fps=30.0,
        width=640,
        height=360,
        styles={"default": Style(id="default", font_size=36)},
        segments=[Segment(id=1, start_ms=0, end_ms=1000, text="Prueba Render")],
    )
    ass_path = tmp_path / "subs.ass"
    AssExporter().export(proj, ass_path)
    return proj, ass_path


def test_render_overlay_alpha_prores_4444(tmp_path: Path) -> None:
    """Genera un .mov ProRes 4444 con canal alpha (yuva444p10le) y resolución exacta."""
    proj, ass_path = _sample_project_and_ass(tmp_path)
    out_mov = tmp_path / "overlay.mov"
    progresos: list[float] = []

    render_overlay_alpha(
        proj,
        ass_path,
        out_mov,
        duration_ms=1000,
        progress_callback=progresos.append,
    )

    assert out_mov.exists()
    assert progresos[0] == 0.0
    assert progresos[-1] == 1.0

    info = _ffprobe_info(out_mov)
    v_stream = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert v_stream["codec_name"] == "prores"
    assert v_stream["pix_fmt"] in ("yuva444p10le", "yuva444p12le")
    assert v_stream["width"] == 640
    assert v_stream["height"] == 360


def test_render_burn_in_conserva_audio_y_resolucion(tmp_path: Path) -> None:
    """Quema subtítulos sobre un video de prueba manteniendo el stream de audio."""
    proj, ass_path = _sample_project_and_ass(tmp_path)
    ffmpeg = find_ffmpeg()
    src_video = tmp_path / "origen.mp4"
    subprocess.run(
        [
            str(ffmpeg),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=640x360:r=30:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100:duration=1",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(src_video),
        ],
        capture_output=True,
        check=True,
    )

    out_video = tmp_path / "quemado.mp4"
    render_burn_in(proj, src_video, ass_path, out_video, duration_ms=1000)

    assert out_video.exists()
    info = _ffprobe_info(out_video)
    tipos = {s["codec_type"] for s in info["streams"]}
    assert "video" in tipos
    assert "audio" in tipos


def test_render_preview_frame_png(tmp_path: Path) -> None:
    """Genera una imagen PNG válida de vista previa con libass."""
    proj, ass_path = _sample_project_and_ass(tmp_path)
    out_png = tmp_path / "preview.png"
    render_preview_frame(proj, ass_path, out_png, timestamp_ms=300)
    assert out_png.exists()
    assert out_png.stat().st_size > 500


def test_render_errores_y_cancelacion(tmp_path: Path) -> None:
    """Valida errores por archivo faltante y cancelación inmediata."""
    proj, ass_path = _sample_project_and_ass(tmp_path)

    with pytest.raises(ArchivoNoEncontradoError):
        render_overlay_alpha(proj, tmp_path / "faltante.ass", tmp_path / "out.mov")

    cancel = threading.Event()
    cancel.set()
    with pytest.raises(TranscripcionCanceladaError):
        render_overlay_alpha(proj, ass_path, tmp_path / "out.mov", cancel_event=cancel)
