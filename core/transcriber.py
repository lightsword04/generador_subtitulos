"""Extracción de audio con FFmpeg y transcripción con faster-whisper."""

from __future__ import annotations

import ctypes
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from collections.abc import Callable
from pathlib import Path

import ctranslate2
import numpy as np
from faster_whisper import WhisperModel

from core.errors import (
    ArchivoNoEncontradoError,
    FFmpegNoDisponibleError,
    ModeloNoDisponibleError,
    TranscripcionCanceladaError,
)
from core.models import Segment, Word

MODELOS_SOPORTADOS: tuple[str, ...] = ("tiny", "base", "small", "medium", "large-v3")


def _project_root() -> Path:
    """Devuelve la raíz del repositorio o sys._MEIPASS cuando corre empaquetado."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _find_binary(name: str, custom_path: Path | None = None) -> Path:
    """Busca un ejecutable en ruta personalizada, bin/ffmpeg/ o PATH del sistema."""
    if custom_path is not None:
        if custom_path.exists() and custom_path.is_file():
            return custom_path
        raise FFmpegNoDisponibleError(
            f"No se encontró el ejecutable {name} en la ruta indicada: {custom_path}"
        )

    root = _project_root()
    exe_name = f"{name}.exe"
    candidatos = (
        root / "bin" / "ffmpeg" / exe_name,
        root / "bin" / "ffmpeg" / "bin" / exe_name,
        root / "bin" / "ffmpeg" / name,
        root / "bin" / "ffmpeg" / "bin" / name,
    )
    for candidato in candidatos:
        if candidato.exists() and candidato.is_file():
            return candidato

    en_path = shutil.which(name)
    if en_path is not None:
        return Path(en_path)

    raise FFmpegNoDisponibleError(
        f"No se encontró {name}. Coloca los binarios en bin/ffmpeg/ o agrégalos al PATH."
    )


def find_ffmpeg(custom_path: Path | None = None) -> Path:
    """Localiza el ejecutable de ffmpeg."""
    return _find_binary("ffmpeg", custom_path=custom_path)


def find_ffprobe(custom_path: Path | None = None) -> Path:
    """Localiza el ejecutable de ffprobe."""
    return _find_binary("ffprobe", custom_path=custom_path)


def extract_audio_wav(
    input_path: Path,
    output_wav: Path,
    ffmpeg_path: Path | None = None,
) -> Path:
    """Extrae audio a WAV mono 16 kHz PCM usando FFmpeg sin shell=True."""
    if not input_path.exists() or not input_path.is_file():
        raise ArchivoNoEncontradoError(f"No se encontró el archivo multimedia: {input_path}")

    ffmpeg_bin = find_ffmpeg(custom_path=ffmpeg_path)
    output_wav.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(ffmpeg_bin),
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]

    run_kwargs: dict[str, object] = {}
    if sys.platform == "win32":
        run_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        resultado = subprocess.run(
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
        raise FFmpegNoDisponibleError(f"Error al ejecutar FFmpeg: {exc}") from exc

    if resultado.returncode != 0 or not output_wav.exists():
        detalle = resultado.stderr.strip().splitlines()[-1] if resultado.stderr.strip() else "error desconocido"
        raise FFmpegNoDisponibleError(f"FFmpeg no pudo extraer el audio ({detalle}).")

    return output_wav


def _cuda_runtime_available() -> bool:
    """Verifica si CUDA y cuBLAS 12 están disponibles en el sistema."""
    try:
        if ctranslate2.get_cuda_device_count() <= 0:
            return False
    except Exception:
        return False

    if sys.platform == "win32":
        try:
            ctypes.WinDLL("cublas64_12.dll")
        except OSError:
            return False
    return True


def _select_device_and_compute(device: str) -> tuple[str, str]:
    """Determina dispositivo y tipo de cómputo (int8 en CPU, float16 en GPU NVIDIA)."""
    if device == "cuda":
        return "cuda", "float16"
    if device == "cpu":
        return "cpu", "int8"

    if _cuda_runtime_available():
        return "cuda", "float16"
    return "cpu", "int8"


def _to_ms(seconds: float) -> int:
    """Convierte segundos flotantes a milisegundos enteros."""
    return max(0, int(round(seconds * 1000)))


def _load_wav_float32(wav_path: Path) -> np.ndarray:
    """Lee un archivo WAV PCM 16-bit mono y lo convierte a float32 normalizado [-1, 1]."""
    with wave.open(str(wav_path), "rb") as wf:
        raw_frames = wf.readframes(wf.getnframes())
    return np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0


def _run_whisper_pass(
    audio_array: np.ndarray,
    model_size: str,
    resolved_device: str,
    compute_type: str,
    language: str | None,
    progress_callback: Callable[[float], None] | None,
    cancel_event: threading.Event | None,
    status_callback: Callable[[str], None] | None = None,
) -> tuple[list[Segment], str | None]:
    """Carga el modelo Whisper y ejecuta la transcripción sobre el array PCM."""
    if status_callback is not None:
        status_callback(
            f"Cargando/descargando modelo '{model_size}' ({resolved_device}/{compute_type})..."
        )
    try:
        model = WhisperModel(model_size, device=resolved_device, compute_type=compute_type)
    except Exception as exc:
        raise ModeloNoDisponibleError(
            f"No se pudo cargar el modelo '{model_size}' ({resolved_device}/{compute_type}): {exc}"
        ) from exc

    if progress_callback is not None:
        progress_callback(0.0)
    if status_callback is not None:
        status_callback("Transcribiendo audio...")

    segments_iter, info = model.transcribe(
        audio_array,
        language=language,
        word_timestamps=True,
        vad_filter=True,
    )

    duration = getattr(info, "duration", 0.0) or 0.0
    detected_language = getattr(info, "language", language)
    segments: list[Segment] = []

    for idx, raw_seg in enumerate(segments_iter, start=1):
        if cancel_event is not None and cancel_event.is_set():
            raise TranscripcionCanceladaError("La transcripción fue cancelada por el usuario.")

        words: list[Word] = []
        for raw_word in raw_seg.words or []:
            texto_palabra = raw_word.word.strip()
            if not texto_palabra:
                continue
            w_start = _to_ms(raw_word.start)
            w_end = max(w_start, _to_ms(raw_word.end))
            prob = getattr(raw_word, "probability", None)
            words.append(
                Word(
                    text=texto_palabra,
                    start_ms=w_start,
                    end_ms=w_end,
                    confidence=float(prob) if prob is not None else None,
                )
            )

        seg_start = _to_ms(raw_seg.start)
        seg_end = max(seg_start, _to_ms(raw_seg.end))
        texto_seg = raw_seg.text.strip()
        if texto_seg:
            segments.append(
                Segment(
                    id=idx,
                    start_ms=seg_start,
                    end_ms=seg_end,
                    text=texto_seg,
                    words=words,
                )
            )

        if progress_callback is not None and duration > 0.0:
            progreso = min(0.99, max(0.0, float(raw_seg.end) / float(duration)))
            progress_callback(progreso)

    if progress_callback is not None:
        progress_callback(1.0)

    return segments, detected_language


def transcribe_audio(
    audio_path: Path,
    model_size: str = "small",
    language: str | None = None,
    device: str = "auto",
    progress_callback: Callable[[float], None] | None = None,
    cancel_event: threading.Event | None = None,
    ffmpeg_path: Path | None = None,
    status_callback: Callable[[str], None] | None = None,
) -> tuple[list[Segment], str | None]:
    """Transcribe un archivo de audio o video a segmentos con timestamps por palabra."""
    if not audio_path.exists() or not audio_path.is_file():
        raise ArchivoNoEncontradoError(f"No se encontró el archivo de entrada: {audio_path}")

    if model_size not in MODELOS_SOPORTADOS:
        raise ModeloNoDisponibleError(
            f"Modelo '{model_size}' no soportado. Opciones: {', '.join(MODELOS_SOPORTADOS)}."
        )

    if cancel_event is not None and cancel_event.is_set():
        raise TranscripcionCanceladaError("La transcripción fue cancelada antes de iniciar.")

    resolved_device, compute_type = _select_device_and_compute(device)

    with tempfile.TemporaryDirectory(prefix="sub_wav_") as tmp_dir:
        wav_path = Path(tmp_dir) / "audio_16k.wav"
        if status_callback is not None:
            status_callback("Extrayendo audio con FFmpeg...")
        extract_audio_wav(audio_path, wav_path, ffmpeg_path=ffmpeg_path)

        if cancel_event is not None and cancel_event.is_set():
            raise TranscripcionCanceladaError("La transcripción fue cancelada tras extraer el audio.")

        audio_array = _load_wav_float32(wav_path)
        try:
            return _run_whisper_pass(
                audio_array=audio_array,
                model_size=model_size,
                resolved_device=resolved_device,
                compute_type=compute_type,
                language=language,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
                status_callback=status_callback,
            )
        except RuntimeError as exc:
            if device == "auto" and resolved_device == "cuda":
                return _run_whisper_pass(
                    audio_array=audio_array,
                    model_size=model_size,
                    resolved_device="cpu",
                    compute_type="int8",
                    language=language,
                    progress_callback=progress_callback,
                    cancel_event=cancel_event,
                    status_callback=status_callback,
                )
            raise ModeloNoDisponibleError(f"Error durante la transcripción: {exc}") from exc
