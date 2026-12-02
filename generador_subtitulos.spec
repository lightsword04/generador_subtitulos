# -*- mode: python ; coding: utf-8 -*-
"""Especificación de PyInstaller para Generador de Subtítulos (Windows)."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "styles" / "presets"), "styles/presets"),
]
binaries = []
hiddenimports = [
    "pydantic",
    "pydantic_core",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
]

for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "pysubs2"):
    pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_bins
    hiddenimports += pkg_hidden

ffmpeg_bin_dir = ROOT / "bin" / "ffmpeg" / "bin"
for exe_name in ("ffmpeg.exe", "ffprobe.exe"):
    exe_path = ffmpeg_bin_dir / exe_name
    if exe_path.exists():
        binaries.append((str(exe_path), "bin/ffmpeg/bin"))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "PySide6.QtWebEngine", "PySide6.QtWebEngineWidgets"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GeneradorSubtitulos",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="GeneradorSubtitulos",
)
