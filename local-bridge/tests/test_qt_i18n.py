"""Los botones estándar de Qt salen en español (no «Close», «Yes», «No»)."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6", reason="PySide6 no instalada")


def test_standard_buttons_are_spanish(qapp):
    from PySide6.QtWidgets import QDialogButtonBox

    from app.desktop.qt_i18n import install_qt_translations

    assert install_qt_translations(qapp)
    Btn = QDialogButtonBox.StandardButton
    box = QDialogButtonBox(Btn.Close | Btn.Save | Btn.Cancel | Btn.Yes | Btn.No)
    texts = {button.text().replace("&", "") for button in box.buttons()}
    assert {"Cerrar", "Guardar", "Cancelar", "Sí", "No"} <= texts
