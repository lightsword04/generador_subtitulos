"""Renderizador de video con subtítulos ASS quemados conservando el audio original."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

from core.errors import ArchivoNoEncontradoError
from core.models import Project
from core.transcriber import find_ffmpeg
from renderers.overlay_alpha import escape_ffmpeg_filter_path, run_ffmpeg_with_progress


def render_burn_in(
    project: Project,
    video_path: Path,
    ass_path: Path,
    output_video: Path,
    duration_ms: int | None = None,
    progress_callback: Callable[[float], None] | None = None,
    cancel_event: threading.Event | None = None,
    ffmpeg_path: Path | None = None,
) -> Path:
    """Quema los subtítulos ASS sobre el video original copiando el audio sin recodificar."""
    if not video_path.exists() or not video_path.is_file():
        raise ArchivoNoEncontradoError(f"No se encontró el video de origen: {video_path}")
    if not ass_path.exists() or not ass_path.is_file():
        raise ArchivoNoEncontradoError(f"No se encontró el archivo ASS: {ass_path}")

    ffmpeg_bin = find_ffmpeg(custom_path=ffmpeg_path)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    ass_escaped = escape_ffmpeg_filter_path(ass_path)

    max_seg_ms = max((s.end_ms + project.offset_ms for s in project.segments), default=1000)
    total_ms = max(100, duration_ms if duration_ms is not None else max_seg_ms)

    vf = (
        f"scale={project.width}:{project.height},"
        f"fps={project.fps},"
        f"ass=filename='{ass_escaped}'"
    )

    cmd = [
        str(ffmpeg_bin),
        "-y",
        "-i",
        str(video_path),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-progress",
        "pipe:1",
        "-nostats",
        str(output_video),
    ]

    run_ffmpeg_with_progress(
        cmd=cmd,
        total_duration_ms=total_ms,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
    )
    return output_video
