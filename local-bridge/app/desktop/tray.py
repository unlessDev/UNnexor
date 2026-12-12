"""Icono de UNnexor en el área de notificación (centro de todas las ventanas).

Desde este icono:

* clic: muestra u oculta (minimiza) la ventana principal;
* menú: abre el Centro de Control, el copiloto, los modelos, la consola del
  puente o sale de UNnexor (cierre ordenado).

La primera vez se muestra un aviso breve explicando dónde está.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import icons

FIRST_RUN_KEY = "tray/introduced"
OLLAMA_NOTIFIED_KEY = "ollama/update_notified"


class OllamaUpdateNotice(QObject):
    """Lleva el aviso de versión nueva de Ollama al hilo de la interfaz
    (la comprobación corre en segundo plano)."""

    available = Signal(str, str)  # (instalada, última)


class AppTray(QSystemTrayIcon):
    def __init__(self, window: Any, app_icon) -> None:  # BridgeWindow
        super().__init__(app_icon, window)
        self._window = window
        self.setToolTip("UNnexor AI Bridge")
        menu = QMenu()
        self._menu = menu  # referencia viva

        def add(icon_name: str, text: str, slot) -> None:
            action = menu.addAction(icons.menu_icon(icon_name), text)
            action.triggered.connect(slot)

        add("window", "Mostrar / ocultar el panel", self.toggle_panel)
        add("settings", "Centro de Control", lambda: window.open_control_center())
        add(
            "headphones", "Copiloto en tiempo real…", lambda: window.open_copilot_menu()
        )
        add("capture", "Capturar una región…", lambda: window.start_capture())
        menu.addSeparator()
        add("models", "Modelos de IA…", lambda: window.open_control_center("models"))
        add(
            "sparkles",
            "Recomendar configuración…",
            lambda: window.open_control_center("recommend"),
        )
        add("terminal", "Consola del puente", lambda: window.toggle_log_console())
        menu.addSeparator()
        add("quit", "Salir de UNnexor", window.close)
        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_panel()

    def toggle_panel(self) -> None:
        window = self._window
        if window.isVisible() and not window.isMinimized():
            window.showMinimized()
        else:
            window.showNormal()
            window.raise_()

    def notify_ollama_update(self, installed: str, latest: str) -> bool:
        """Avisa una vez por cada versión nueva de Ollama. Devuelve si avisó."""
        settings = QSettings("UNnexor", "Bridge")
        if str(settings.value(OLLAMA_NOTIFIED_KEY, "")) == latest:
            return False
        settings.setValue(OLLAMA_NOTIFIED_KEY, latest)
        if not self.supportsMessages():
            return False
        self.showMessage(
            "Hay una versión nueva de Ollama",
            f"Tienes Ollama {installed} y ya salió la {latest}. Descárgala desde "
            "ollama.com/download (también desde el Centro de Control → Modelos de IA).",
            QSystemTrayIcon.MessageIcon.Information,
            10000,
        )
        return True

    def introduce(self) -> None:
        """Aviso único: dónde encontrar UNnexor."""
        settings = QSettings("UNnexor", "Bridge")
        if str(settings.value(FIRST_RUN_KEY, "")).lower() in ("true", "1"):
            return
        settings.setValue(FIRST_RUN_KEY, True)
        if self.supportsMessages():
            self.showMessage(
                "UNnexor está activo",
                "Desde este icono abres la ventana principal, el Centro de Control "
                "y el copiloto, o sales de UNnexor.",
                QSystemTrayIcon.MessageIcon.Information,
                6000,
            )
