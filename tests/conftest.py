"""Configuración global de pytest para pruebas headless de QtMultimedia en Windows."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_MEDIA_BACKEND", "windows")
