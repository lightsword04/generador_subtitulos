"""Lectura y escritura de proyectos de subtítulos en formato JSON."""

import json
from pathlib import Path

from pydantic import ValidationError

from core.errors import ArchivoNoEncontradoError, ProyectoInvalidoError
from core.models import Project


def save_project(project: Project, path: Path) -> Path:
    """Guarda un proyecto en disco en formato JSON UTF-8 y devuelve su ruta."""
    path.parent.mkdir(parents=True, exist_ok=True)
    contenido = json.dumps(project.model_dump(mode="json"), ensure_ascii=False, indent=2)
    path.write_text(contenido, encoding="utf-8")
    return path


def load_project(path: Path) -> Project:
    """Carga y valida un proyecto desde un archivo JSON en disco."""
    if not path.exists() or not path.is_file():
        raise ArchivoNoEncontradoError(f"No se encontró el archivo de proyecto: {path}")

    try:
        contenido = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ProyectoInvalidoError(
            f"No se pudo leer el archivo de proyecto como UTF-8 ({path}): {exc}"
        ) from exc

    try:
        return Project.model_validate_json(contenido)
    except (ValidationError, ValueError) as exc:
        raise ProyectoInvalidoError(
            f"El archivo de proyecto no es un JSON válido o incumple el contrato ({path}): {exc}"
        ) from exc
