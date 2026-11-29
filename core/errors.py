"""Excepciones propias del núcleo del generador de subtítulos."""


class SubtitulosError(Exception):
    """Excepción base para todos los errores esperados de la aplicación."""


class ArchivoNoEncontradoError(SubtitulosError):
    """Se lanza cuando no existe el archivo de audio, video o proyecto indicado."""


class ProyectoInvalidoError(SubtitulosError):
    """Se lanza cuando un archivo de proyecto JSON está corrupto o no cumple el contrato."""


class FFmpegNoDisponibleError(SubtitulosError):
    """Se lanza cuando FFmpeg no se encuentra disponible o falla al ejecutarse."""


class ModeloNoDisponibleError(SubtitulosError):
    """Se lanza cuando el modelo de faster-whisper no está descargado o es inválido."""


class TranscripcionCanceladaError(SubtitulosError):
    """Se lanza cuando una tarea de transcripción es cancelada por el usuario."""


class RenderError(SubtitulosError):
    """Se lanza cuando ocurre un fallo durante el renderizado de video u overlay."""
