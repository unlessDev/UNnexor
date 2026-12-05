"""Textos estándar de Qt en español.

Sin esto, los botones que pone Qt («Close», «Save», «Cancel», «Yes», «No»)
y los menús contextuales de los campos de texto («Copy», «Paste»…) salen en
inglés aunque toda la interfaz de UNnexor esté en español.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication

log = logging.getLogger(__name__)

LANGUAGE = "es"


def _candidate_dirs() -> list[Path]:
    dirs = [Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))]
    # Ejecutable empaquetado (PyInstaller): las traducciones viajan junto a
    # PySide6 dentro de la carpeta de la aplicación.
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        dirs.append(Path(bundle) / "PySide6" / "translations")
    return dirs


def install_qt_translations(app: QApplication) -> bool:
    """Carga ``qtbase_es.qm`` si existe. Devuelve si se pudo cargar."""
    translator = QTranslator(app)
    for folder in _candidate_dirs():
        if translator.load(QLocale(LANGUAGE), "qtbase", "_", str(folder)):
            app.installTranslator(translator)
            log.info("Traducciones de Qt al español cargadas desde %s", folder)
            return True
    log.info("Traducciones de Qt al español no disponibles; se usa el inglés.")
    return False


__all__ = ["install_qt_translations"]
