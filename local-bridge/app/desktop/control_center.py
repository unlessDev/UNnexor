"""Centro de Control de UNnexor: el único lugar de configuración.

La ventana principal queda para usar UNnexor (respuestas del navegador,
capturas y el copiloto en tiempo real). Todo lo que se configura está aquí,
ordenado en secciones:

* **General** — Inicio: estado real (Ollama, modelo activo y lo que ese modelo
  puede y no puede hacer, descargas) y accesos rápidos.
* **Modelos e IA** — Recomendar configuración, Modelos de IA, Instrucciones
  del asistente y Proveedores de API.
* **Copiloto en tiempo real** — Escucha y traducción, Perfiles y documentos,
  Motores de voz y modelos, Privacidad.
* **Aplicación** — Ajustes y Extensión y soporte.

Las páginas se construyen la primera vez que se abren (el copiloto carga sus
componentes de audio solo si se usa). Los diálogos que siguen existiendo por
su cuenta (por ejemplo, desde el asistente de inicio) se integran aquí como
páginas: no se abren ventanas aparte.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Optional, cast

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..ollama_pull import PullSnapshot
from . import icons
from .brand import AUTHOR, LogoLabel
from .brand_hero import BrandHero
from .downloads import DownloadManager
from .styles import ACCENT, AMBER, BORDER, GREEN, MUTED, PANEL, RED, TEXT
from .ui_kit import (
    DIALOG_QSS,
    DownloadProgress,
    card,
    fit_to_screen,
    scrollable,
    section,
    wrap_label,
)

log = logging.getLogger("unnexor.control_center")

REPO_URL = "https://github.com/unlessDev/UNnexor"
PORTFOLIO_URL = "https://unlessdev.com.ar"

# (clave, título, icono, descripción). Las entradas sin icono son secciones.
NAV: list[tuple[str, str, str, str]] = [
    ("", "General", "", ""),
    ("home", "Inicio", "home", "Estado de UNnexor y accesos rápidos."),
    ("", "Modelos e IA", "", ""),
    (
        "recommend",
        "Recomendar configuración",
        "sparkles",
        "Analiza tu equipo y deja cada función con el modelo adecuado.",
    ),
    (
        "models",
        "Modelos de IA",
        "models",
        "Elige el modelo activo y descarga modelos de Ollama.",
    ),
    (
        "prompt",
        "Instrucciones del asistente",
        "instructions",
        "Cómo quieres que responda: rol, tono, formato e idioma.",
    ),
    (
        "providers",
        "Proveedores de API",
        "providers",
        "Modelos en la nube opcionales (tus claves quedan en Windows).",
    ),
    ("", "Copiloto en tiempo real", "", ""),
    (
        "copilot",
        "Escucha y traducción",
        "headphones",
        "Audio, modo de escucha, idiomas y atajos del copiloto.",
    ),
    (
        "profiles",
        "Perfiles y documentos",
        "user",
        "Tu información y documentos como contexto de las sugerencias.",
    ),
    (
        "engines",
        "Motores de voz y modelos",
        "wave",
        "Reconocimiento de voz, modelos por tarea y servicios externos.",
    ),
    ("privacy", "Privacidad", "shield", "Qué se guarda y cómo borrarlo."),
    ("", "Aplicación", "", ""),
    (
        "settings",
        "Ajustes",
        "settings",
        "Modelo, ventana, Ollama y opciones avanzadas.",
    ),
    (
        "support",
        "Extensión y soporte",
        "link",
        "Emparejar el navegador, asistente de inicio, diagnóstico y registros.",
    ),
]
PAGE_KEYS = [key for key, _t, icon, _d in NAV if key and icon]
REBUILT_ON_SHOW = ("settings",)
COPILOT_PAGES = ("copilot", "profiles", "engines", "privacy")

CONTROL_QSS = DIALOG_QSS + f"""
QMainWindow {{ background: #0c0e13; }}
#sidebar {{ background: #0f1116; border-right: 1px solid {BORDER}; }}
#sidebarBrand {{ border-bottom: 1px solid {BORDER}; }}
#sidebarName {{ color: #f2f4fa; font-size: 15px; font-weight: 800; letter-spacing: .5px; }}
#sidebarBy {{ color: {MUTED}; font-size: 11px; }}
#sidebarFoot {{ color: #5b6374; font-size: 11px; }}
QListWidget#nav {{ border: none; padding-top: 4px; outline: 0; }}
QListWidget#nav::item {{ padding: 6px 12px; }}
QListWidget#nav::item:disabled {{ color: #6b7385; font-size: 10px; font-weight: 700;
    padding: 12px 12px 2px 14px; background: transparent; border: none; }}
#pageHeader {{ background: transparent; border-bottom: 1px solid {BORDER}; }}
#pageHeaderTitle {{ color: #f2f3f8; font-size: 19px; font-weight: 700; }}
#pageHeaderText {{ color: {MUTED}; font-size: 12px; }}
QLabel#pageTitle {{ font-size: 17px; font-weight: 700; color: #e8eaf2; }}
QLabel#hint {{ color: {MUTED}; font-size: 12px; }}
QLabel#statusLine {{ color: {MUTED}; font-size: 12px; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 10px; margin-top: 16px;
    padding: 12px 12px 10px; background: {PANEL}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 5px;
    color: {ACCENT}; font-weight: 700; }}
QPushButton#primary {{ background: #3b2fd6; border-color: #5a4cff; color: white;
    font-weight: 600; }}
QPushButton#primary:hover {{ background: #4a3df0; }}
QPushButton#danger {{ border-color: #7a3340; color: #ffb3b3; }}
QListWidget, QTableWidget {{ background: #0e1016; color: {TEXT};
    border: 1px solid {BORDER}; border-radius: 6px; }}
QCheckBox {{ spacing: 7px; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 8px; }}
QTabBar::tab {{ background: #171a21; color: {MUTED}; padding: 7px 16px; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
#tile {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 12px; }}
#tile:hover {{ border-color: {ACCENT}; background: #1a1d27; }}
#tileTitle {{ color: #eef0f6; font-size: 13px; font-weight: 700; }}
#tileText {{ color: {MUTED}; font-size: 11px; }}
#statCard {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 12px; }}
#statTitle {{ color: {MUTED}; font-size: 10px; font-weight: 700; letter-spacing: 1px; }}
QStatusBar {{ background: #0f1116; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QStatusBar QLabel {{ color: {MUTED}; }}
"""


# ---------------------------------------------------------------------- #
# Diálogos integrados como páginas
# ---------------------------------------------------------------------- #
_EMBEDDED: dict[type, type] = {}


def embedded_class(cls: Any) -> Any:
    """Subclase de un ``QDialog`` que vive dentro de una página.

    «Aceptar» o «Cancelar» ya no cierran (no hay ventana que cerrar): se
    emite ``finishedInPage`` y la página sigue visible. ``release`` ejecuta
    el cierre original (libera hilos y señales) al cerrar el Centro de Control.
    """
    if cls not in _EMBEDDED:

        def done(self: QDialog, result: int) -> None:
            self.finishedInPage.emit(int(result))  # type: ignore[attr-defined]

        def keyPressEvent(self: QDialog, event: Any) -> None:
            if event.key() == Qt.Key.Key_Escape:
                event.ignore()  # Esc no «cierra» una página
                return
            cls.keyPressEvent(self, event)

        def release(self: QDialog) -> None:
            try:
                cls.done(self, int(QDialog.DialogCode.Rejected))
            except RuntimeError:
                pass

        _EMBEDDED[cls] = type(
            f"Embedded{cls.__name__}",
            (cls,),
            {
                "finishedInPage": Signal(int),
                "done": done,
                "keyPressEvent": keyPressEvent,
                "release": release,
            },
        )
    return _EMBEDDED[cls]


def embed_dialog(dialog: QDialog) -> QDialog:
    """Prepara un diálogo ya creado para mostrarse como página."""
    dialog.setWindowFlags(Qt.WindowType.Widget)
    dialog.setMinimumSize(0, 0)
    dialog.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    # Sin botones de cerrar/cancelar ni título repetido (lo pone la página).
    for box in dialog.findChildren(QDialogButtonBox):
        for standard in (
            QDialogButtonBox.StandardButton.Cancel,
            QDialogButtonBox.StandardButton.Close,
        ):
            button = box.button(standard)
            if button is not None:
                button.setVisible(False)
    for button in dialog.findChildren(QPushButton):
        if button.text() in ("Cerrar", "Cancelar"):
            button.setVisible(False)
    for label in dialog.findChildren(QLabel):
        if label.property("role") == "title" or isinstance(label, LogoLabel):
            label.setVisible(False)
    return dialog


# ---------------------------------------------------------------------- #
# Piezas visuales
# ---------------------------------------------------------------------- #
class PageHeader(QFrame):
    def __init__(self, icon_name: str, title: str, text: str) -> None:
        super().__init__()
        self.setObjectName("pageHeader")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 14)
        layout.setSpacing(12)
        badge = QLabel()
        badge.setPixmap(icons.pixmap(icon_name, ACCENT, 26))
        badge.setFixedSize(26, 26)
        layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        heading = QLabel(title)
        heading.setObjectName("pageHeaderTitle")
        texts.addWidget(heading)
        if text:
            body = QLabel(text)
            body.setObjectName("pageHeaderText")
            body.setWordWrap(True)
            texts.addWidget(body)
        layout.addLayout(texts, 1)


class Tile(QPushButton):
    """Acceso rápido: icono + título + descripción, como una tarjeta."""

    def __init__(self, icon_name: str, title: str, text: str) -> None:
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(74)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAccessibleName(title)
        self.setToolTip(text)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(12)
        badge = QLabel()
        badge.setPixmap(icons.pixmap(icon_name, "#9d91ff", 24))
        badge.setFixedSize(24, 24)
        badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(badge)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        heading = QLabel(title)
        heading.setObjectName("tileTitle")
        body = QLabel(text)
        body.setObjectName("tileText")
        body.setWordWrap(True)
        for label in (heading, body):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            texts.addWidget(label)
        layout.addLayout(texts, 1)

    def sizeHint(self) -> QSize:
        layout = self.layout()
        hint = layout.sizeHint() if layout is not None else super().sizeHint()
        return QSize(max(220, hint.width()), max(74, hint.height()))


def stat_card(title: str) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("statCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(6)
    heading = QLabel(title.upper())
    heading.setObjectName("statTitle")
    layout.addWidget(heading)
    return frame, layout


# Lo que el usuario puede o no puede hacer según las capacidades que Ollama
# informa para el modelo activo (``/api/show`` → ``capabilities``).
def describe_capabilities(
    caps: list[str], ocr_available: bool
) -> list[tuple[str, str]]:
    """[(estado, texto)] con estado ``ok`` | ``warn`` | ``no``."""
    caps = [c.lower() for c in caps]
    if caps and "completion" not in caps and "embedding" in caps:
        return [
            (
                "no",
                "Este modelo solo genera <i>embeddings</i>: no puede responder "
                "preguntas. Elige otro en «Modelos de IA».",
            )
        ]
    rows: list[tuple[str, str]] = [
        ("ok", "Responder al texto que envías desde el navegador."),
        ("ok", "Sugerencias del copiloto y traducción en vivo."),
    ]
    if "vision" in caps:
        rows.append(
            ("ok", "Ver imágenes: analiza tus capturas de pantalla directamente.")
        )
    elif ocr_available:
        rows.append(
            (
                "warn",
                "No ve imágenes: las capturas se leen con OCR local (solo el texto). "
                "Para gráficos o diagramas usa un modelo con visión.",
            )
        )
    else:
        rows.append(
            (
                "no",
                "No ve imágenes y no hay OCR instalado: las capturas no se pueden "
                "analizar. Elige un modelo con visión.",
            )
        )
    if "thinking" in caps:
        rows.append(("ok", "Razonar paso a paso antes de responder (más lento)."))
    if "tools" in caps:
        rows.append(("ok", "Compatible con herramientas (tools)."))
    return rows


CAP_ICONS = {"ok": ("✓", GREEN), "warn": ("!", AMBER), "no": ("✕", RED)}


# ---------------------------------------------------------------------- #
# Inicio
# ---------------------------------------------------------------------- #
class HomePage(QWidget):
    def __init__(self, center: ControlCenter) -> None:
        super().__init__()
        self._center = center
        window = center.bridge
        content = QWidget()
        content.setObjectName("pageRoot")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        self.hero = BrandHero(
            "Tu IA local: tus modelos en tu equipo y las respuestas en la ventana "
            "principal."
        )
        layout.addWidget(self.hero)

        stats = QGridLayout()
        stats.setSpacing(12)
        conn_card, conn_layout = stat_card("Ollama")
        self.connection = wrap_label("Comprobando la conexión con Ollama…")
        conn_layout.addWidget(self.connection)
        conn_layout.addStretch(1)
        model_card, model_layout = stat_card("Modelo activo")
        self.model = wrap_label("")
        change = QPushButton("Cambiar de modelo")
        change.clicked.connect(lambda: center.open_page("models"))
        model_layout.addWidget(self.model)
        model_layout.addStretch(1)
        model_layout.addWidget(change, 0, Qt.AlignmentFlag.AlignLeft)
        dl_card, dl_layout = stat_card("Descargas")
        self.downloads = wrap_label("Sin descargas en curso.", "muted")
        self.download_view = DownloadProgress()
        self.download_view.setVisible(False)
        dl_layout.addWidget(self.downloads)
        dl_layout.addWidget(self.download_view)
        dl_layout.addStretch(1)
        for column, frame in enumerate((conn_card, model_card, dl_card)):
            stats.addWidget(frame, 0, column)
            stats.setColumnStretch(column, 1)
        layout.addLayout(stats)

        layout.addWidget(section("Qué puede hacer tu modelo"))
        caps_card = card()
        caps_layout = QVBoxLayout(caps_card)
        caps_layout.setContentsMargins(16, 12, 16, 12)
        caps_layout.setSpacing(6)
        self.caps_box = QVBoxLayout()
        self.caps_box.setSpacing(6)
        caps_layout.addLayout(self.caps_box)
        self.caps_note = wrap_label("", "muted")
        caps_layout.addWidget(self.caps_note)
        layout.addWidget(caps_card)
        self._caps_model = ""
        self.set_capabilities(None, "Consultando las capacidades del modelo…")

        layout.addWidget(section("Accesos rápidos"))
        grid = QGridLayout()
        grid.setSpacing(10)
        tiles: list[tuple[str, str, str, Callable[[], Any]]] = [
            (
                "sparkles",
                "Recomendar configuración",
                "Analiza tu equipo y lo deja listo",
                lambda: center.open_page("recommend"),
            ),
            (
                "models",
                "Elegir o descargar modelo",
                "Catálogo completo de Ollama",
                lambda: center.open_page("models"),
            ),
            (
                "headphones",
                "Configurar el copiloto",
                "Audio, escucha, idiomas y atajos",
                lambda: center.open_page("copilot"),
            ),
            (
                "link",
                "Emparejar la extensión",
                "Vincula Chrome, Brave o Edge",
                window.open_pairing,
            ),
            (
                "instructions",
                "Instrucciones del asistente",
                "Rol, tono y formato de las respuestas",
                lambda: center.open_page("prompt"),
            ),
            (
                "settings",
                "Ajustes",
                "Comportamiento, ventana y Ollama",
                lambda: center.open_page("settings"),
            ),
        ]
        for index, (icon_name, label, hint_text, slot) in enumerate(tiles):
            tile = Tile(icon_name, label, hint_text)
            tile.clicked.connect(lambda _c=False, s=slot: s())
            grid.addWidget(tile, index // 3, index % 3)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)

        layout.addWidget(section("Cómo se usa"))
        guide = card()
        guide_layout = QVBoxLayout(guide)
        guide_layout.setContentsMargins(16, 12, 16, 12)
        guide_layout.addWidget(
            wrap_label(
                "<b>1. Navegador.</b> Selecciona texto y pulsa la <b>X</b> de UNnexor: "
                "<b>Enviar directamente</b> o <b>Consultar…</b> con tu pregunta. La "
                "respuesta aparece en la ventana principal."
                "<br><b>2. Captura.</b> El botón ✂ de la ventana principal analiza una "
                "zona de la pantalla (ejercicios, gráficos, fórmulas) con visión u OCR."
                "<br><b>3. Copiloto.</b> El botón 🎧 escucha una conversación y te "
                "sugiere qué decir, o traduce en vivo; todo en la misma ventana."
                "<br><b>4. Configuración.</b> Todo lo demás está aquí, en el Centro "
                "de Control."
            )
        )
        layout.addWidget(guide)
        layout.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(content))

    # ------------------------------------------------------------------
    def set_connection(self, reachable: Optional[bool], detail: str) -> None:
        if reachable is None:
            text = "⚪ Comprobando la conexión…"
        elif reachable:
            version = f" · versión {detail}" if detail else ""
            text = f"🟢 <b>Conectado</b>{version}"
        else:
            text = (
                f"🔴 <b>No responde</b> ({detail}). Ábrelo o instálalo desde "
                "ollama.com; UNnexor lo detecta solo."
            )
        self.connection.setText(text)

    def set_model(self, label: str) -> None:
        self.model.setText(f"<b>{label or 'ninguno'}</b>")

    def set_capabilities(
        self, rows: Optional[list[tuple[str, str]]], note: str
    ) -> None:
        while self.caps_box.count():
            item = self.caps_box.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        for state, text in rows or []:
            glyph, color = CAP_ICONS[state]
            row = QLabel(
                f"<span style='color:{color}; font-weight:800;'>{glyph}</span>"
                f"&nbsp;&nbsp;{text}"
            )
            row.setWordWrap(True)
            row.setProperty("capability", state)
            self.caps_box.addWidget(row)
        self.caps_note.setText(note)
        self.caps_note.setVisible(bool(note))

    def capability_states(self) -> list[str]:
        states = []
        for index in range(self.caps_box.count()):
            item = self.caps_box.itemAt(index)
            widget = item.widget() if item is not None else None
            if widget is not None:
                states.append(str(widget.property("capability")))
        return states

    def apply_snapshot(self, snapshot: Optional[PullSnapshot], pending: int) -> None:
        if snapshot is None:
            self.download_view.setVisible(False)
            self.downloads.setText("Sin descargas en curso.")
            return
        name = snapshot.model.partition(":")[2]
        extra = f" · {pending} más en cola" if pending else ""
        self.downloads.setText(f"<b>Descargando {name}</b>{extra}")
        self.download_view.setVisible(True)
        self.download_view.apply(snapshot)


# ---------------------------------------------------------------------- #
# Extensión y soporte
# ---------------------------------------------------------------------- #
class SupportPage(QWidget):
    def __init__(self, center: ControlCenter) -> None:
        super().__init__()
        window = center.bridge
        content = QWidget()
        content.setObjectName("pageRoot")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(12)

        def action_card(title: str, text: str, button_text: str, slot) -> QPushButton:
            frame = card()
            row = QHBoxLayout(frame)
            row.setContentsMargins(16, 12, 16, 12)
            texts = QVBoxLayout()
            heading = QLabel(f"<b>{title}</b>")
            texts.addWidget(heading)
            texts.addWidget(wrap_label(text, "muted"))
            row.addLayout(texts, 1)
            button = QPushButton(button_text)
            button.clicked.connect(lambda _c=False: slot())
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            layout.addWidget(frame)
            return button

        layout.addWidget(section("Navegador"))
        pair = action_card(
            "Emparejar la extensión",
            "Genera un código de 6 dígitos y escríbelo en las opciones de la "
            "extensión (Chrome, Brave o Edge). Es de un solo uso.",
            "Generar código…",
            window.open_pairing,
        )
        pair.setProperty("kind", "primary")
        layout.addWidget(section("Ayuda"))
        action_card(
            "Asistente de inicio",
            "Vuelve a recorrer la configuración inicial paso a paso.",
            "Abrir asistente…",
            window.open_onboarding,
        )
        action_card(
            "Exportar diagnóstico",
            "ZIP para soporte, sin token ni claves (revísalo antes de compartirlo).",
            "Exportar…",
            window.export_diagnostics,
        )
        self.console = action_card(
            "Consola del puente",
            "Registros en vivo del servidor local, útiles para detectar problemas.",
            "Mostrar u ocultar",
            window.toggle_log_console,
        )
        self.console.setEnabled(window.has_log_console())

        layout.addWidget(section("Acerca de"))
        about = card()
        about_layout = QHBoxLayout(about)
        about_layout.setContentsMargins(16, 14, 16, 14)
        about_layout.setSpacing(14)
        about_layout.addWidget(LogoLabel(34), 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.addWidget(
            wrap_label(
                f"<b>UNnexor AI Bridge</b> · versión {__version__}<br>"
                f"Desarrollado por <b>{AUTHOR}</b> · licencia Apache-2.0"
            )
        )
        links = QHBoxLayout()
        for text, url in (
            ("Repositorio en GitHub", REPO_URL),
            (f"Portfolio de {AUTHOR}", PORTFOLIO_URL),
        ):
            link = QPushButton(text)
            link.clicked.connect(
                lambda _c=False, u=url: QDesktopServices.openUrl(QUrl(u))
            )
            links.addWidget(link)
        links.addStretch(1)
        texts.addLayout(links)
        about_layout.addLayout(texts, 1)
        layout.addWidget(about)
        layout.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(content))


class UnavailablePage(QWidget):
    def __init__(self, message: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(wrap_label(message, "muted"))
        layout.addStretch(1)


# ---------------------------------------------------------------------- #
# Ventana
# ---------------------------------------------------------------------- #
class ControlCenter(QMainWindow):
    """Ventana de configuración con navegación lateral por secciones."""

    def __init__(self, bridge: Any, downloads: Optional[DownloadManager]) -> None:
        super().__init__()
        self.bridge = bridge
        self._downloads = downloads
        self.setWindowTitle("UNnexor — Centro de Control")
        self.setStyleSheet(CONTROL_QSS)
        fit_to_screen(self, QSize(1180, 820), QSize(820, 560))

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self._pages: dict[str, QWidget] = {}
        self._embedded: list[QDialog] = []
        self.home: Optional[HomePage] = None
        self.models: Any = None
        self.copilot_page: Any = None
        self.profiles_page: Any = None
        self.engines_page: Any = None
        self.nav.currentRowChanged.connect(self._on_row)
        self.statusBar().showMessage(
            "Los cambios se aplican al momento · las descargas continúan aunque "
            "cierres esta ventana."
        )
        if downloads is not None:
            downloads.jobProgress.connect(self._on_download)
            downloads.jobFinished.connect(self._on_download_finished)
        self.open_page("home", bring=False)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(250)
        column = QVBoxLayout(sidebar)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        brand = QFrame()
        brand.setObjectName("sidebarBrand")
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(16, 14, 16, 14)
        brand_layout.setSpacing(10)
        brand_layout.addWidget(LogoLabel(26))
        names = QVBoxLayout()
        names.setSpacing(0)
        name = QLabel("Centro de Control")
        name.setObjectName("sidebarName")
        by = QLabel(f"UNnexor · by <b style='color:#e8eaf2'>{AUTHOR}</b>")
        by.setObjectName("sidebarBy")
        names.addWidget(name)
        names.addWidget(by)
        brand_layout.addLayout(names, 1)
        column.addWidget(brand)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._row_keys: list[str] = []
        for key, label, icon_name, _desc in NAV:
            if not icon_name:
                item = QListWidgetItem(label.upper())
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                font = self.nav.font()
                font.setPixelSize(10)
                font.setBold(True)
                font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
                item.setFont(font)
                item.setForeground(QColor("#6b7385"))
                item.setSizeHint(QSize(0, 34))
            else:
                item = QListWidgetItem(icons.icon(icon_name, "#c9cde0"), label)
                item.setToolTip(_desc)
            self.nav.addItem(item)
            self._row_keys.append(key)
        column.addWidget(self.nav, 1)
        foot = QLabel(f"v{__version__} · procesamiento local por defecto")
        foot.setObjectName("sidebarFoot")
        foot.setContentsMargins(16, 8, 16, 12)
        foot.setWordWrap(True)
        column.addWidget(foot)
        return sidebar

    # ------------------------------------------------------------ navegación
    def open_page(self, key: str, *, bring: bool = True) -> None:
        if key not in PAGE_KEYS:
            key = "home"
        row = self._row_keys.index(key)
        if self.nav.currentRow() == row:
            self._show(key)
        else:
            self.nav.setCurrentRow(row)
        if bring:
            self.bring_to_front()

    def current_page(self) -> str:
        row = self.nav.currentRow()
        return self._row_keys[row] if 0 <= row < len(self._row_keys) else ""

    def page(self, key: str) -> QWidget:
        """La página ``key`` (se construye si aún no existe)."""
        if key not in self._pages:
            self._pages[key] = self._build_page(key)
            self.stack.addWidget(self._pages[key])
        return self._pages[key]

    def _on_row(self, row: int) -> None:
        if 0 <= row < len(self._row_keys) and self._row_keys[row]:
            self._show(self._row_keys[row])

    def _show(self, key: str) -> None:
        if key in REBUILT_ON_SHOW and key in self._pages:
            current = self.stack.currentWidget()
            if current is not self._pages[key]:
                self._discard_page(key)
        self.stack.setCurrentWidget(self.page(key))
        if key == "home":
            self.refresh()
        elif key == "engines" and self.engines_page is not None:
            self.engines_page.reload()
        elif key == "prompt":
            self._sync_prompt()

    def _discard_page(self, key: str) -> None:
        """Ajustes se vuelve a crear al entrar: siempre muestra los valores
        vigentes (otras páginas, como Recomendar, también los cambian)."""
        page = self._pages.pop(key)
        for dialog in page.findChildren(QDialog):
            if dialog in self._embedded:
                self._embedded.remove(dialog)
                release = getattr(dialog, "release", None)
                if callable(release):
                    release()
        self.stack.removeWidget(page)
        page.deleteLater()

    def _sync_prompt(self) -> None:
        dialog = self._pages.get("prompt")
        editor: Any = dialog.findChild(QDialog) if dialog is not None else None
        if editor is None:
            return
        current = self.bridge.system_prompt()
        # Solo si el usuario no está editando (no se pisa un texto sin guardar).
        if editor.text() == editor._original.strip() and current != editor._original:
            editor._original = current
            editor.editor.setPlainText(current)

    def bring_to_front(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    # -------------------------------------------------------------- páginas
    def _framed(self, key: str, body: QWidget) -> QWidget:
        _key, title, icon_name, text = next(n for n in NAV if n[0] == key)
        page = QWidget()
        page.setObjectName("pageRoot")
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(PageHeader(icon_name, title, text))
        # Las páginas del copiloto traen su propio título: se oculta el
        # repetido y se les da el mismo margen que al resto.
        inner = body.findChild(QWidget, "pageBody")
        inner_layout = inner.layout() if inner is not None else None
        if inner_layout is not None:
            inner_layout.setContentsMargins(24, 16, 24, 20)
        for label in body.findChildren(QLabel, "pageTitle"):
            label.setVisible(False)
        column.addWidget(body, 1)
        return page

    def _build_page(self, key: str) -> QWidget:
        bridge = self.bridge
        if key == "home":
            self.home = HomePage(self)
            return self.home
        if key == "models":
            from .dialogs import ModelsPanel

            self.models = ModelsPanel(
                bridge._ollama,
                bridge._cfg.ollama_model,
                self,
                downloads=self._downloads,
            )
            self.models.modelSelected.connect(self._on_model_selected)
            return self.models
        if key == "support":
            return self._framed(key, SupportPage(self))
        if key == "recommend":
            return self._framed(key, self._embed(self._recommendation_dialog()))
        if key == "prompt":
            from .prompt_dialog import PromptDialog

            dialog = self._embed(
                embedded_class(PromptDialog)(
                    bridge.system_prompt(), bridge.apply_settings
                )
            )
            dialog.finishedInPage.connect(
                lambda result: self._prompt_saved(dialog, result)
            )
            return self._framed(key, dialog)
        if key == "providers":
            from .providers_dialog import ProvidersDialog

            dialog = self._embed(embedded_class(ProvidersDialog)())
            dialog.providerChosen.connect(bridge.use_remote_provider)
            dialog.providerChosen.connect(lambda *_a: self.refresh())
            return self._framed(key, dialog)
        if key == "settings":
            from .dialogs import SettingsDialog

            dialog = self._embed(
                embedded_class(SettingsDialog)(bridge._cfg, manage_model=False)
            )
            dialog.settingsChanged.connect(bridge.apply_settings)
            dialog.finishedInPage.connect(self._settings_saved)
            return self._framed(key, dialog)
        if key in COPILOT_PAGES:
            return self._framed(key, self._build_copilot_page(key))
        return UnavailablePage("Sección no disponible.")

    def _recommendation_dialog(self) -> QDialog:
        from ..copilot.settings import CopilotSettings, SettingsRepository
        from .recommend_dialog import RecommendationDialog

        bridge = self.bridge

        # El copiloto puede crearse después de abrir esta página: sus ajustes
        # en memoria mandan si existe (si no, los sobrescribiría al guardar).
        def current() -> CopilotSettings:
            session = bridge.copilot_session(create=False)
            return (
                session.controller.settings if session else SettingsRepository().load()
            )

        def save(settings: CopilotSettings) -> None:
            session = bridge.copilot_session(create=False)
            if session is not None:
                session.controller.save_settings(settings)
            else:
                SettingsRepository().save(settings)
            self._reload_copilot_pages()

        return embedded_class(RecommendationDialog)(
            bridge._cfg,
            bridge._ollama,
            apply_main=bridge.apply_settings,
            copilot_settings=current,
            save_copilot=save,
            downloads=self._downloads,
        )

    def _embed(self, dialog: QDialog) -> Any:
        embed_dialog(dialog)
        self._embedded.append(dialog)
        return dialog

    def _build_copilot_page(self, key: str) -> QWidget:
        session = self.bridge.copilot_session()
        if session is None:
            return UnavailablePage(
                "Esta instalación no incluye los componentes del copiloto en "
                "tiempo real. Reinstala la versión completa de UNnexor."
            )
        controller = session.controller
        if key == "copilot":
            from .copilot.pages_settings import CopilotSettingsPage

            self.copilot_page = CopilotSettingsPage(controller)
            self.copilot_page.hotkeysChanged.connect(self._reregister_hotkeys)
            return self.copilot_page
        if key == "profiles":
            from .copilot.pages_config import ProfilesPage

            self.profiles_page = ProfilesPage(controller)
            self.profiles_page.profilesChanged.connect(self._reload_copilot_pages)
            return self.profiles_page
        if key == "engines":
            from .copilot.pages_config import EnginesPage

            self.engines_page = EnginesPage(controller)
            return self.engines_page
        from .copilot.pages_config import PrivacyPage

        privacy = PrivacyPage(controller)
        privacy.dataCleared.connect(self._after_clear)
        return privacy

    def _reregister_hotkeys(self) -> None:
        session = self.bridge.copilot_session()
        if session is None:
            return
        problems = session.register_hotkeys()
        if problems and self.copilot_page is not None:
            self.copilot_page.keys_status.setText("⚠ " + "; ".join(problems))

    def _reload_copilot_pages(self) -> None:
        if self.copilot_page is not None:
            self.copilot_page.reload()

    def _after_clear(self) -> None:
        self._reload_copilot_pages()
        if self.profiles_page is not None:
            self.profiles_page.reload()
        if self.engines_page is not None:
            self.engines_page.reload()

    def _settings_saved(self, result: int) -> None:
        if result:
            self.statusBar().showMessage("Ajustes guardados.", 5000)

    def _prompt_saved(self, dialog: Any, result: int) -> None:
        if result:
            dialog._original = dialog.text()
            self.statusBar().showMessage("Instrucciones guardadas y aplicadas.", 5000)

    # --------------------------------------------------------------- estado
    def refresh(self) -> None:
        if self.home is None:
            return
        self.home.set_connection(
            self.bridge.connection_state(), self.bridge.connection_detail()
        )
        self.home.set_model(self.bridge.active_model_label())
        self._refresh_capabilities()

    def _refresh_capabilities(self) -> None:
        home = self.home
        if home is None:
            return
        provider_id, remote_model = self.bridge._state.provider()
        if provider_id != "ollama" and remote_model:
            home._caps_model = f"{provider_id}:{remote_model}"
            home.set_capabilities(
                [("ok", "Responder al texto del navegador y al copiloto.")],
                "Proveedor remoto activo: las capacidades (visión, razonamiento) "
                "dependen del modelo elegido en el proveedor.",
            )
            return
        model = self.bridge._cfg.ollama_model
        if model == home._caps_model:
            return
        home._caps_model = model
        if not self.bridge.connection_state():
            home._caps_model = ""  # se vuelve a consultar al conectar
            home.set_capabilities(None, "Se mostrará cuando Ollama esté conectado.")
            return
        from .. import ocr_manager
        from .copilot.tasks import run_async

        ollama = self.bridge._ollama

        def work() -> tuple[list[str], bool]:
            caps = list(ollama.show(model).get("capabilities") or [])
            return caps, bool(ocr_manager.available_engines())

        def done(result: object) -> None:
            if self.home is None or self.home._caps_model != model:
                return
            caps, ocr_ok = cast(tuple[list[str], bool], result)
            self.home.set_capabilities(
                describe_capabilities(caps, ocr_ok),
                f"Según Ollama, «{model}» declara: {', '.join(caps) or 'sin datos'}.",
            )

        def failed(message: str) -> None:
            if self.home is not None and self.home._caps_model == model:
                self.home._caps_model = ""
                self.home.set_capabilities(
                    None, f"No se pudieron consultar las capacidades: {message}"
                )

        run_async(work, on_done=done, on_error=failed)

    def _on_model_selected(self, name: str) -> None:
        self.bridge.apply_model(name)
        if self.models is not None:
            self.models.set_current_model(name)
        self.refresh()
        self.statusBar().showMessage(f"Modelo activo: {name}", 5000)

    def _on_download(self, snapshot: PullSnapshot) -> None:
        if self.home is not None:
            pending = len(self._downloads.pending()) if self._downloads else 0
            self.home.apply_snapshot(snapshot, pending)

    def _on_download_finished(self, snapshot: PullSnapshot) -> None:
        self.statusBar().showMessage(
            f"{snapshot.model.partition(':')[2]}: {snapshot.describe()}", 8000
        )
        if (
            self.home is not None
            and self._downloads is not None
            and self._downloads.active_job() is None
        ):
            self.home.apply_snapshot(None, 0)

    def shutdown(self) -> None:
        if self.models is not None:
            self.models.shutdown()
        for dialog in self._embedded:
            release = getattr(dialog, "release", None)
            if callable(release):
                release()
            dialog.close()
        self._embedded.clear()
        if self._downloads is not None:
            for signal, slot in (
                (self._downloads.jobProgress, self._on_download),
                (self._downloads.jobFinished, self._on_download_finished),
            ):
                try:
                    signal.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        self.close()
        self.deleteLater()


__all__ = [
    "ControlCenter",
    "HomePage",
    "NAV",
    "PAGE_KEYS",
    "describe_capabilities",
    "embed_dialog",
    "embedded_class",
]
