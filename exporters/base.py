"""Interfaz base para todos los exportadores de subtítulos."""

from abc import ABC, abstractmethod
from pathlib import Path

from core.models import Project


class Exporter(ABC):
    """Clase base abstracta que todo exportador debe implementar."""

    extension: str

    @abstractmethod
    def export(self, project: Project, output: Path) -> Path:
        """Exporta el proyecto a la ruta de salida indicada y devuelve dicha ruta."""
