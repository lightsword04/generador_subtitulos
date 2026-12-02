"""Renderizador de overlay transparente (ProRes 4444) y frames de vista previa."""

from __future__ import annotations

import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from core.errors import (
    ArchivoNoEncontradoError,
    RenderError,
    TranscripcionCanceladaError,
)
from core.models import Project
from core.transcriber import find_ffmpeg


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escapa una ruta para usarla dentro del filtro ass='...' de FFmpeg en Windows."""
    posix = path.resolve().as_posix()
    return posix.replace(":", r"\:").replace("'", r"\'")


def run_ffmpeg_with_progress(
    cmd: list[str],
    total_duration_ms: int,
    progress_callback: Callable[[float], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> None:
    """Ejecuta un comando FFmpeg con -progress pipe:1 soportando progreso y cancelación."""
    if cancel_event is not None and cancel_event.is_set():
        raise TranscripcionCanceladaError("El renderizado fue cancelado antes de iniciar.")

    if progress_callback is not None:
        progress_callback(0.0)

    popen_kwargs: dict[str, object] = {}
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            **popen_kwargs,
        )
    except OSError as exc:
        raise RenderError(f"No se pudo iniciar FFmpeg: {exc}") from exc

    assert proc.stdout is not None
    assert proc.stderr is not None

    stderr_chunks: list[str] = []

    def _drain_stderr() -> None:
        assert proc.stderr is not None
        for err_line in proc.stderr:
            stderr_chunks.append(err_line)

    stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
    stderr_thread.start()

    try:
        for line in proc.stdout:
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                proc.wait(timeout=5)
                raise TranscripcionCanceladaError("El renderizado fue cancelado por el usuario.")

            line_str = line.strip()
            if line_str.startswith("out_time_us=") and total_duration_ms > 0:
                val = line_str.split("=", 1)[1]
                if val.isdigit():
                    elapsed_ms = int(val) / 1000.0
                    prog = min(0.99, max(0.0, elapsed_ms / float(total_duration_ms)))
                    if progress_callback is not None:
                        progress_callback(prog)

        proc.wait()
        stderr_thread.join(timeout=2.0)
        stderr_out = "".join(stderr_chunks)
    finally:
        if proc.stdout:
            proc.stdout.close()
        if proc.stderr:
            proc.stderr.close()

    if cancel_event is not None and cancel_event.is_set():
        raise TranscripcionCanceladaError("El renderizado fue cancelado por el usuario.")

    if proc.returncode != 0:
        detalle = stderr_out.strip().splitlines()[-1] if stderr_out.strip() else "error desconocido"
        raise RenderError(f"FFmpeg falló al renderizar ({detalle}).")

    if progress_callback is not None:
        progress_callback(1.0)


def render_overlay_alpha(
    project: Project,
    ass_path: Path,
    output_mov: Path,
    duration_ms: int | None = None,
    progress_callback: Callable[[float], None] | None = None,
    cancel_event: threading.Event | None = None,
    ffmpeg_path: Path | None = None,
) -> Path:
    """Renderiza subtítulos ASS sobre fondo transparente en .mov ProRes 4444 con alpha."""
    if not ass_path.exists() or not ass_path.is_file():
        raise ArchivoNoEncontradoError(f"No se encontró el archivo ASS: {ass_path}")

    ffmpeg_bin = find_ffmpeg(custom_path=ffmpeg_path)
    output_mov.parent.mkdir(parents=True, exist_ok=True)

    max_seg_ms = max((s.end_ms + project.offset_ms for s in project.segments), default=1000)
    total_ms = max(100, duration_ms if duration_ms is not None else max_seg_ms)
    dur_sec = f"{total_ms / 1000.0:.3f}"
    ass_escaped = escape_ffmpeg_filter_path(ass_path)

    vf = (
        f"format=yuva444p10le,"
        f"ass=filename='{ass_escaped}':alpha=1"
    )

    cmd = [
        str(ffmpeg_bin),
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=black@0.0:s={project.width}x{project.height}:r={project.fps}:d={dur_sec}",
        "-vf",
        vf,
        "-c:v",
        "prores_ks",
        "-profile:v",
        "4444",
        "-pix_fmt",
        "yuva444p10le",
        "-progress",
        "pipe:1",
        "-nostats",
        str(output_mov),
    ]

    run_ffmpeg_with_progress(
        cmd=cmd,
        total_duration_ms=total_ms,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
    )
    return output_mov


def render_preview_frame(
    project: Project,
    ass_path: Path,
    output_png: Path,
    timestamp_ms: int = 0,
    video_path: Path | None = None,
    ffmpeg_path: Path | None = None,
) -> Path:
    """Renderiza un único frame PNG con los subtítulos ASS aplicados para vista previa."""
    if not ass_path.exists() or not ass_path.is_file():
        raise ArchivoNoEncontradoError(f"No se encontró el archivo ASS: {ass_path}")

    ffmpeg_bin = find_ffmpeg(custom_path=ffmpeg_path)
    output_png.parent.mkdir(parents=True, exist_ok=True)
    ass_escaped = escape_ffmpeg_filter_path(ass_path)
    ts_sec = f"{max(0, timestamp_ms) / 1000.0:.3f}"

    if video_path is not None and video_path.exists() and video_path.is_file():
        cmd = [
            str(ffmpeg_bin),
            "-y",
            "-ss",
            ts_sec,
            "-i",
            str(video_path),
            "-vf",
            f"ass=filename='{ass_escaped}'",
            "-frames:v",
            "1",
            str(output_png),
        ]
    else:
        cmd = [
            str(ffmpeg_bin),
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=#1E1E24:s={project.width}x{project.height}:r={project.fps}:d=1",
            "-vf",
            f"ass=filename='{ass_escaped}'",
            "-ss",
            ts_sec,
            "-frames:v",
            "1",
            str(output_png),
        ]

    run_kwargs: dict[str, object] = {}
    if sys.platform == "win32":
        run_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        res = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            **run_kwargs,
        )
    except OSError as exc:
        raise RenderError(f"Error al ejecutar FFmpeg para vista previa: {exc}") from exc

    if res.returncode != 0 or not output_png.exists():
        detalle = res.stderr.strip().splitlines()[-1] if res.stderr.strip() else "error desconocido"
        raise RenderError(f"No se pudo renderizar el frame de vista previa ({detalle}).")

    return output_png
