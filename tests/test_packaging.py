"""Pruebas de soporte para ejecución empaquetada (PyInstaller / sys._MEIPASS)."""

import sys
from pathlib import Path

from core.models import Style
from core.transcriber import find_ffmpeg, find_ffprobe
from styles.style_engine import list_presets, load_preset_bundle, save_preset


def test_rutas_empaquetadas_meipass(monkeypatch, tmp_path: Path) -> None:
    """Verifica que find_ffmpeg y style_engine resuelven rutas desde sys._MEIPASS."""
    meipass = tmp_path / "_meipass"
    ffmpeg_dir = meipass / "bin" / "ffmpeg" / "bin"
    ffmpeg_dir.mkdir(parents=True)
    fake_ffmpeg = ffmpeg_dir / "ffmpeg.exe"
    fake_ffprobe = ffmpeg_dir / "ffprobe.exe"
    fake_ffmpeg.write_bytes(b"")
    fake_ffprobe.write_bytes(b"")

    presets_dir = meipass / "styles" / "presets"
    presets_dir.mkdir(parents=True)
    save_preset("incluido", Style(id="incluido"), presets_dir=presets_dir)

    fake_home = tmp_path / "home"
    fake_home.mkdir()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    assert find_ffmpeg() == fake_ffmpeg
    assert find_ffprobe() == fake_ffprobe
    assert "incluido" in list_presets()

    # Al guardar un nuevo preset en modo frozen, debe guardarse en la carpeta del usuario
    saved_user = save_preset("usuario_custom", Style(id="usuario_custom"))
    assert fake_home in saved_user.parents
    assert "usuario_custom" in list_presets()
    loaded_style, _, _ = load_preset_bundle("usuario_custom")
    assert loaded_style.id == "usuario_custom"
