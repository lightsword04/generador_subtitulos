"""Pruebas de integración y unidad para core.transcriber."""

import ast
import threading
from pathlib import Path

import pytest

from core.errors import (
    ArchivoNoEncontradoError,
    FFmpegNoDisponibleError,
    ModeloNoDisponibleError,
    TranscripcionCanceladaError,
)
from core.transcriber import (
    extract_audio_wav,
    find_ffmpeg,
    find_ffprobe,
    transcribe_audio,
)

FIXTURE_LIMPIO = Path("tests/fixtures/audio_limpio.wav")


def test_find_ffmpeg_y_ffprobe() -> None:
    """Debe localizar ffmpeg.exe y ffprobe.exe en bin/ffmpeg o PATH."""
    ffmpeg_path = find_ffmpeg()
    ffprobe_path = find_ffprobe()
    assert ffmpeg_path.exists()
    assert ffprobe_path.exists()


def test_find_ffmpeg_ruta_inexistente_lanza_error(tmp_path: Path) -> None:
    """Debe lanzar FFmpegNoDisponibleError si la ruta personalizada no existe."""
    with pytest.raises(FFmpegNoDisponibleError):
        find_ffmpeg(custom_path=tmp_path / "no_existe.exe")


def test_extract_audio_wav_desde_fixture(tmp_path: Path) -> None:
    """Debe extraer WAV mono 16 kHz válido a partir del fixture real."""
    destino = tmp_path / "salida.wav"
    resultado = extract_audio_wav(FIXTURE_LIMPIO, destino)
    assert resultado == destino
    assert destino.exists()
    assert destino.stat().st_size > 1000


def test_transcribe_archivo_inexistente_lanza_error(tmp_path: Path) -> None:
    """Debe lanzar ArchivoNoEncontradoError si el audio no existe."""
    with pytest.raises(ArchivoNoEncontradoError):
        transcribe_audio(tmp_path / "faltante.wav", model_size="tiny")


def test_transcribe_modelo_invalido_lanza_error() -> None:
    """Debe lanzar ModeloNoDisponibleError si el modelo no es válido."""
    with pytest.raises(ModeloNoDisponibleError):
        transcribe_audio(FIXTURE_LIMPIO, model_size="modelo-inventado")


def test_transcribe_cancelacion_inmediata() -> None:
    """Debe lanzar TranscripcionCanceladaError si el evento ya está activado."""
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(TranscripcionCanceladaError):
        transcribe_audio(FIXTURE_LIMPIO, model_size="tiny", cancel_event=cancel)


def test_transcribe_audio_real_con_progreso() -> None:
    """Transcribe tests/fixtures/audio_limpio.wav y valida tiempos en ms enteros."""
    progresos: list[float] = []
    estados: list[str] = []
    segments, idioma = transcribe_audio(
        FIXTURE_LIMPIO,
        model_size="tiny",
        language="es",
        progress_callback=progresos.append,
        status_callback=estados.append,
    )

    assert len(segments) >= 1
    assert idioma == "es"
    assert progresos[0] == 0.0
    assert progresos[-1] == 1.0
    assert all(0.0 <= p <= 1.0 for p in progresos)
    assert len(estados) >= 3

    for seg in segments:
        assert isinstance(seg.start_ms, int)
        assert isinstance(seg.end_ms, int)
        assert seg.end_ms >= seg.start_ms
        assert seg.text.strip() != ""
        assert len(seg.words) >= 1
        for word in seg.words:
            assert isinstance(word.start_ms, int)
            assert isinstance(word.end_ms, int)
            assert word.end_ms >= word.start_ms


def test_core_no_importa_ui() -> None:
    """Verifica estáticamente que ningún módulo de core/ importa ui/."""
    for py_file in Path("core").glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("ui"), f"{py_file} importa {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("ui"), f"{py_file} importa {node.module}"
