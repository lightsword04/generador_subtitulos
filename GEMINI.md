# REGLAS DEL PROYECTO (obligatorias)

## Contexto
App de escritorio Windows en Python que transcribe audio con faster-whisper
y exporta SRT, ASS, FCPXML y overlay con alpha para DaVinci Resolve Free.

## Reglas de arquitectura
1. No cambies la estructura de carpetas ni docs/CONTRATOS.md sin aprobación
   explícita del usuario. Si crees que hace falta, propón el cambio en
   docs/DECISIONES.md y detente.
2. La carpeta ui/ NUNCA importa faster_whisper ni llama a ffmpeg. Solo usa core/.
3. core/ no importa nada de ui/.
4. Cada exportador implementa la interfaz Exporter de exporters/base.py.
5. Cada efecto implementa la interfaz Effect de effects/base.py y se registra
   en effects/registry.py. Agregar un efecto = agregar un archivo.
6. Cada agente modifica solo la carpeta que su tarea indica.

## Reglas de código
7. Tiempos internos: milisegundos enteros. Conversión a frames solo al exportar.
8. Type hints en todas las funciones. Docstrings en español.
9. Sin rutas absolutas; usa pathlib.Path.
10. Sin variables globales mutables.
11. Errores esperados (archivo faltante, FFmpeg ausente, modelo no descargado)
    lanzan excepciones propias definidas en core/errors.py con mensaje claro.
12. Las tareas largas (transcripción, render) reciben un callback de progreso
    (float 0.0 a 1.0) y soportan cancelación.
13. Las llamadas a FFmpeg usan lista de argumentos, nunca shell=True.

## Reglas de calidad
14. Todo módulo nuevo lleva tests en tests/. Una tarea no está terminada
    hasta que pytest pasa completo.
15. No uses mocks para validar tiempos: usa los audios de tests/fixtures/.
16. No agregues dependencias sin registrarlas en pyproject.toml y DECISIONES.md.
17. Un commit por tarea terminada, con el mensaje: 'T03: exportador SRT'.

## Reglas de proceso
18. Si una tarea falla 3 veces, detente y reporta al usuario con el error exacto.
19. No inventes APIs. Si dudas de una función de faster-whisper, pysubs2 o
    FFmpeg, consulta la documentación antes de escribir código.
20. No implementes nada fuera de la tarea asignada, aunque parezca útil.
21. Al terminar, reporta: qué hiciste, qué tests pasan, qué falta, qué debe
    probar el usuario manualmente.
