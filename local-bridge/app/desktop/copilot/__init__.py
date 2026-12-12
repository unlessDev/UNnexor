"""Interfaz del copiloto en tiempo real (PySide6).

* ``controller`` — ViewModel: posee la sesión (audio, STT, asistente,
  traducción, desafíos) y convierte los callbacks de los hilos de trabajo
  en señales Qt. Las vistas no contienen lógica de negocio.
* ``session``    — el copiloto dentro de la ventana principal: franja de la
  sesión activa (estado, controles, lo que se escucha) y respuestas en el
  mismo historial que las del navegador.
* ``pages_settings`` / ``pages_config`` — páginas del Centro de Control
  (escucha y traducción, perfiles, motores, privacidad).
* ``hotkeys``    — atajos globales configurables (RegisterHotKey).
* ``tasks``      — ejecución de trabajo pesado fuera del hilo de la GUI.
"""
