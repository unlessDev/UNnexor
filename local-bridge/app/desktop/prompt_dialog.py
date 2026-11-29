"""Ventana «Instrucciones del asistente» (prompt de sistema).

El usuario escribe, en lenguaje natural, cómo quiere que responda el
asistente (rol, tono, formato, idioma…), parte de una plantilla si quiere,
y lo guarda: se aplica en caliente a la siguiente consulta y se conserva en
``user_settings.json`` (tiene prioridad sobre el ``.env``). Nunca hace falta
editar archivos.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Optional

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import Config
from .ui_kit import DIALOG_QSS, fit_to_screen, wrap_label

MAX_PROMPT_CHARS = 20_000

TEMPLATES: dict[str, str] = {
    "General (predeterminado)": Config.ollama_system_prompt,
    "Tutor de estudio": (
        "Actúa como un tutor universitario paciente y riguroso. Explica con "
        "una definición clara, los fundamentos, un ejemplo concreto y una "
        "conclusión breve. Si hay cálculos, muestra el desarrollo paso a paso "
        "y escribe las fórmulas en LaTeX entre $…$ o $$…$$. Responde en el "
        "idioma del usuario, salvo que pida otro."
    ),
    "Programación": (
        "Eres un desarrollador senior. Responde de forma directa: primero la "
        "solución, después una explicación breve. Incluye el código completo "
        "en bloques con el lenguaje indicado (```python, ```sql…), señala "
        "riesgos o casos límite y no inventes APIs. Responde en el idioma del "
        "usuario."
    ),
    "Redacción y traducción": (
        "Eres un editor profesional. Corrige, mejora o traduce el texto que "
        "recibas manteniendo el sentido y el tono. Devuelve primero el texto "
        "final y, si ayuda, una lista breve de los cambios importantes."
    ),
    "Respuestas breves": (
        "Responde de la forma más breve y precisa posible: una o dos frases, "
        "o una lista corta si hace falta. Sin introducciones. Responde en el "
        "idioma del usuario."
    ),
}


class PromptDialog(QDialog):
    """Editor de las instrucciones del asistente."""

    def __init__(
        self,
        current: str,
        apply: Callable[[dict], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Instrucciones del asistente — UNnexor")
        self.setStyleSheet(DIALOG_QSS)
        fit_to_screen(self, QSize(860, 680), QSize(560, 420), anchor=parent)
        self._apply = apply
        self._original = current or ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(10)
        title = QLabel("Instrucciones del asistente")
        title.setProperty("role", "title")
        layout.addWidget(title)
        layout.addWidget(
            wrap_label(
                "Describe con tus palabras cómo quieres que responda UNnexor: su "
                "rol, el tono, el formato o el idioma. Se envía al modelo al "
                "comienzo de cada conversación del panel. Puedes partir de una "
                "plantilla y cambiarla cuando quieras; no hace falta editar "
                "ningún archivo.",
                "muted",
            )
        )

        row = QHBoxLayout()
        row.addWidget(QLabel("Plantilla:"))
        self.templates = QComboBox()
        self.templates.addItem("— Elegir una plantilla —")
        for name in TEMPLATES:
            self.templates.addItem(name)
        self.templates.activated.connect(self._use_template)
        row.addWidget(self.templates, 1)
        layout.addLayout(row)

        self.editor = QPlainTextEdit()
        self.editor.setPlainText(self._original)
        self.editor.setPlaceholderText(
            "Ejemplo: «Eres un asistente para mis estudios de Derecho. Explica con "
            "lenguaje claro, cita los artículos cuando corresponda y termina "
            "con un resumen en tres puntos.»"
        )
        self.editor.setStyleSheet("font-size: 14px;")
        self.editor.textChanged.connect(self._update_counter)
        layout.addWidget(self.editor, 1)

        self.counter = wrap_label("", "muted")
        layout.addWidget(self.counter)

        buttons = QHBoxLayout()
        restore = QPushButton("Restaurar las generales")
        restore.setToolTip("Vuelve a las instrucciones generales de UNnexor.")
        restore.clicked.connect(
            lambda: self.editor.setPlainText(TEMPLATES["General (predeterminado)"])
        )
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        self.save = QPushButton("Guardar y aplicar")
        self.save.setProperty("kind", "primary")
        self.save.clicked.connect(self._save)
        buttons.addWidget(restore)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save)
        layout.addLayout(buttons)
        self._update_counter()

    # ------------------------------------------------------------------
    def text(self) -> str:
        return self.editor.toPlainText().strip()

    def _update_counter(self) -> None:
        count = len(self.editor.toPlainText())
        over = count > MAX_PROMPT_CHARS
        self.counter.setText(
            f"{count:,} caracteres".replace(",", ".")
            + (f" — máximo {MAX_PROMPT_CHARS:,}".replace(",", ".") if over else "")
            + " · Las instrucciones largas consumen contexto del modelo."
        )
        self.save.setEnabled(not over and bool(self.text()))

    def _use_template(self, index: int) -> None:
        if index <= 0:
            return
        name = self.templates.itemText(index)
        if self.text() and self.text() != self._original.strip():
            answer = QMessageBox.question(
                self,
                "Usar plantilla",
                "Se reemplazará el texto que estás editando. ¿Continuar?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.templates.setCurrentIndex(0)
                return
        self.editor.setPlainText(TEMPLATES[name])
        self.templates.setCurrentIndex(0)

    def _save(self) -> None:
        value = self.text()
        if not value:
            return
        if value != self._original.strip():
            self._apply({"ollama_system_prompt": value})
        self.accept()
