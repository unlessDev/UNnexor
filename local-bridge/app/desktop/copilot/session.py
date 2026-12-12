"""Copiloto en tiempo real dentro de la ventana principal de UNnexor.

Antes el copiloto tenía su propia ventana (con secciones) y además un panel
flotante para las sesiones. Ahora todo ocurre en la ventana principal:

* el botón 🎧 inicia la asistencia en conversación o la traducción en vivo;
* mientras la sesión está activa, una franja bajo la barra de título muestra
  el estado, los controles (🎙 escuchar · ⏸ pausar · ■ finalizar) y lo que
  se está diciendo;
* las sugerencias y traducciones llegan al mismo historial que las
  respuestas del navegador;
* la configuración (audio, escucha, atajos, idiomas, perfiles, motores y
  privacidad) vive en el Centro de Control.

La franja es visible y no se oculta de capturas ni de la compartición de
pantalla (ADR-0005).
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...config import Config
from ...copilot.assistant import QAItem
from ...copilot.transcription import TranscriptEvent
from ...copilot.translation import SegmentStatus, TranslationSegment
from ..styles import ACCENT, AMBER, BORDER, GREEN, MUTED, PANEL, RED, TEXT
from ..widgets import AssistantMessage, SystemNote, UserMessage
from .common import export_pdf, transcript_line_html
from .controller import CopilotController
from .hotkeys import HotkeyManager, find_conflicts
from .tasks import run_async

log = logging.getLogger("unnexor.copilot.session")

STRIP_QSS = f"""
#sessionStrip {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; }}
#sessionStatus {{ color: {TEXT}; font-size: 11px; }}
#sessionMode {{ color: {ACCENT}; font-size: 10px; font-weight: 700;
               letter-spacing: 1px; }}
#sessionHeard {{ background: #161a24; border: 1px solid {BORDER};
                border-radius: 6px; }}
#sessionHeardTitle {{ color: {AMBER}; font-size: 10px; font-weight: 700;
                     letter-spacing: 1px; }}
#sessionStrip QPushButton {{ background: #1d212b; color: {TEXT};
    border: 1px solid {BORDER}; border-radius: 5px; padding: 3px 8px;
    font-size: 11px; }}
#sessionStrip QPushButton:hover {{ border-color: {ACCENT}; }}
#sessionStrip QPushButton:disabled {{ color: #555c6b; }}
#sessionStrip QPushButton#sessionStop:hover {{ border-color: {RED}; color: {RED}; }}
"""

MODE_LABELS = {
    "conversation": "ASISTENCIA EN CONVERSACIÓN",
    "translation": "TRADUCCIÓN EN VIVO",
}
STATUS_COLORS = {
    "capture": GREEN,
    "busy": AMBER,
    "error": RED,
    "listening": RED,
    "paused": MUTED,
}


class SessionStrip(QFrame):
    """Franja de la sesión activa del copiloto (oculta si no hay sesión)."""

    listenClicked = Signal()
    pauseClicked = Signal()
    stopClicked = Signal()
    alternativeClicked = Signal()
    expandClicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("sessionStrip")
        self.setStyleSheet(STRIP_QSS)
        self._recent: list[str] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 8, 8)
        layout.setSpacing(5)

        bar = QHBoxLayout()
        bar.setSpacing(5)
        self._dot = QLabel("●")
        self._dot.setStyleSheet(f"color: {MUTED};")
        info = QVBoxLayout()
        info.setSpacing(0)
        self._mode = QLabel("")
        self._mode.setObjectName("sessionMode")
        self._status = QLabel("Preparado")
        self._status.setObjectName("sessionStatus")
        self._status.setWordWrap(True)
        info.addWidget(self._mode)
        info.addWidget(self._status)
        bar.addWidget(self._dot, 0, Qt.AlignmentFlag.AlignTop)
        bar.addLayout(info, 1)
        self.listen = QPushButton("🎙 Escuchar")
        self.listen.setToolTip("Escuchar ahora / terminar la escucha y responder")
        self.listen.clicked.connect(self.listenClicked)
        self.pause = QPushButton("Pausar")
        self.pause.setToolTip("Pausar / reanudar la captura de audio")
        self.pause.clicked.connect(self.pauseClicked)
        self.stop = QPushButton("■ Finalizar")
        self.stop.setObjectName("sessionStop")
        self.stop.setToolTip("Finalizar la sesión y liberar el audio")
        self.stop.clicked.connect(self.stopClicked)
        for button in (self.listen, self.pause, self.stop):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            bar.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(bar)

        self._heard = QFrame()
        self._heard.setObjectName("sessionHeard")
        heard_layout = QVBoxLayout(self._heard)
        heard_layout.setContentsMargins(8, 4, 8, 6)
        heard_layout.setSpacing(2)
        self._heard_title = QLabel("🗣 LO QUE SE ESTÁ DICIENDO")
        self._heard_title.setObjectName("sessionHeardTitle")
        heard_layout.addWidget(self._heard_title)
        self._transcript = QLabel("")
        self._transcript.setWordWrap(True)
        self._transcript.setTextFormat(Qt.TextFormat.RichText)
        self._transcript.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._heard_scroll = QScrollArea()
        self._heard_scroll.setWidgetResizable(True)
        self._heard_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._heard_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._heard_scroll.setStyleSheet("background: transparent;")
        self._heard_scroll.setWidget(self._transcript)
        heard_layout.addWidget(self._heard_scroll)
        self._heard.setVisible(False)
        layout.addWidget(self._heard)

        followups = QHBoxLayout()
        followups.setSpacing(5)
        self.alternative = QPushButton("↻ Otra respuesta")
        self.alternative.setToolTip("Pedir otra sugerencia para la última pregunta")
        self.alternative.clicked.connect(self.alternativeClicked)
        self.expand = QPushButton("＋ Ampliar")
        self.expand.setToolTip("Ampliar la última sugerencia")
        self.expand.clicked.connect(self.expandClicked)
        for button in (self.alternative, self.expand):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setEnabled(False)
            followups.addWidget(button)
        followups.addStretch(1)
        self._followups = QWidget()
        self._followups.setLayout(followups)
        followups.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._followups)
        self.set_mode("idle")

    # -------------------------------------------------------------- estado
    def set_mode(self, mode: str, *, listen_windows: bool = False) -> None:
        self._mode.setText(MODE_LABELS.get(mode, ""))
        conversation = mode == "conversation"
        self.listen.setVisible(listen_windows)
        self.pause.setVisible(not listen_windows)
        self._followups.setVisible(conversation)
        self._heard_title.setText(
            "🗣 LO QUE SE ESTÁ DICIENDO" if conversation else "🌐 ORIGINAL"
        )
        if mode == "idle":
            self.clear_transcript()

    def set_status(self, text: str, kind: str = "info") -> None:
        self._dot.setStyleSheet(f"color: {STATUS_COLORS.get(kind, ACCENT)};")
        self._status.setText(text)

    def status_text(self) -> str:
        return self._status.text()

    def set_listening(self, state: str, text: str) -> None:
        self.listen.setText(
            "■ Terminar y responder" if state == "listening" else "🎙 Escuchar"
        )
        self.listen.setEnabled(state != "processing")
        if text:
            kind = {"listening": "listening", "processing": "busy"}.get(state, "paused")
            self.set_status(text, kind)

    def set_paused(self, paused: bool) -> None:
        self.pause.setText("Reanudar" if paused else "Pausar")
        if paused:
            self.set_status("Pausado", "paused")

    def set_followups_enabled(self, enabled: bool) -> None:
        self.alternative.setEnabled(enabled)
        self.expand.setEnabled(enabled)

    # ------------------------------------------------------- transcripción
    def show_transcript(self, speaker: str, text: str, final: bool) -> None:
        """Últimas frases: las definitivas en claro y la parcial en cursiva."""
        if not text:
            return
        line = transcript_line_html(speaker, text, font_px=13)
        if final:
            self._recent = (self._recent + [line])[-3:]
            shown = list(self._recent)
        else:
            partial = transcript_line_html(speaker, text, partial=True, font_px=13)
            shown = self._recent[-2:] + [partial]
        self._show_lines(shown)

    def show_original(self, text: str) -> None:
        self._show_lines(
            [transcript_line_html("Original", text, partial=True, font_px=13)]
        )

    def _show_lines(self, lines: list[str]) -> None:
        self._heard.setVisible(True)
        self._transcript.setText("".join(lines))
        self._fit_heard()

    def clear_transcript(self) -> None:
        self._recent = []
        self._transcript.setText("")
        self._heard.setVisible(False)

    def transcript_html(self) -> str:
        return self._transcript.text()

    def _fit_heard(self) -> None:
        """La transcripción ocupa poco alto; siempre se ve lo último."""
        window = self.window()
        limit = max(70, int((window.height() if window else 400) * 0.25))
        wanted = self._transcript.heightForWidth(self._heard_scroll.viewport().width())
        self._heard_scroll.setFixedHeight(max(34, min(limit, wanted + 4)))
        bar = self._heard_scroll.verticalScrollBar()
        if bar is not None:
            bar.setValue(bar.maximum())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._heard.isVisible():
            self._fit_heard()


class CopilotSession(QObject):
    """Conecta el controlador del copiloto con la ventana principal.

    ``host`` es la ventana principal (``BridgeWindow``); se usan solo sus
    métodos públicos: ``add_chat_widget``, ``chat_follow``, ``notify``,
    ``remember_answer``, ``start_capture``, ``show_session_strip`` y
    ``open_control_center``.
    """

    def __init__(
        self,
        cfg: Config,
        host: Any,
        controller: CopilotController | None = None,
        *,
        register_hotkeys: bool = True,
    ) -> None:
        super().__init__(host)
        self.host = host
        self.controller = controller or CopilotController(cfg)
        self.strip = SessionStrip()
        self.hotkeys = HotkeyManager()
        self.hotkey_problems: list[str] = []
        self._current_item: int | None = None
        self._answer: AssistantMessage | None = None
        self._summary: AssistantMessage | None = None
        c = self.controller

        self.strip.listenClicked.connect(c.toggle_listening)
        self.strip.pauseClicked.connect(c.toggle_pause)
        self.strip.stopClicked.connect(self.stop)
        self.strip.alternativeClicked.connect(self._alternative)
        self.strip.expandClicked.connect(self._expand)
        c.listeningChanged.connect(self.strip.set_listening)
        c.sessionChanged.connect(self._on_session)
        c.pausedChanged.connect(self.strip.set_paused)
        c.status.connect(self._on_status)
        c.transcript.connect(self._on_transcript)
        c.answerStarted.connect(self._on_answer_started)
        c.answerChunk.connect(self._on_answer_chunk)
        c.answerDone.connect(self._on_answer_done)
        c.translationUpdated.connect(self._on_translation)
        c.notice.connect(self._on_notice)
        c.error.connect(self._on_error)
        if register_hotkeys:
            QTimer.singleShot(0, self.register_hotkeys)

    # ------------------------------------------------------------ acciones
    @property
    def mode(self) -> str:
        return self.controller.mode

    @property
    def active(self) -> bool:
        return self.controller.mode != "idle"

    def start(self, mode: str) -> bool:
        """Inicia ``conversation`` o ``translation``. Devuelve si arrancó."""
        try:
            self.controller.start_session(mode)
        except ValueError as exc:
            answer = QMessageBox.warning(
                self.host,
                "No se puede iniciar el copiloto",
                f"{exc}\n\n¿Abrir la configuración del copiloto en el Centro de "
                "Control?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.host.open_control_center("copilot")
            return False
        return True

    def stop(self) -> None:
        self.controller.stop_session()

    def ask(self) -> None:
        """Pregunta escrita al copiloto (la ventana principal no toma el foco
        del teclado, así que se pide en un cuadro aparte)."""
        text, ok = QInputDialog.getText(
            self.host,
            "Preguntar al copiloto",
            "Escribe la pregunta; la sugerencia aparecerá en la ventana principal:",
        )
        if not ok or not text.strip():
            return
        try:
            self.controller.assistant.ask(text.strip())
        except ValueError as exc:
            QMessageBox.information(self.host, "Preguntar al copiloto", str(exc))

    def has_translation(self) -> bool:
        return any(seg.original for seg in self.controller.translator.segments())

    def export_translation(self) -> None:
        path, selected = QFileDialog.getSaveFileName(
            self.host,
            "Exportar la traducción",
            "transcripcion.md",
            "Markdown (*.md);;Texto (*.txt);;PDF (*.pdf)",
        )
        if not path:
            return
        translator = self.controller.translator
        try:
            if path.lower().endswith(".pdf") or "PDF" in selected:
                export_pdf(translator.export("md"), path)
            else:
                kind = "txt" if path.lower().endswith(".txt") else "md"
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(translator.export(kind))
        except OSError as exc:
            QMessageBox.warning(self.host, "Exportar", f"No se pudo guardar: {exc}")
            return
        self.host.notify(f"Traducción exportada: {path}")

    def summarize_translation(self) -> None:
        summary = AssistantMessage("copiloto", role="RESUMEN DE LA TRADUCCIÓN")
        summary.append_streaming("Generando resumen…")
        self.host.add_chat_widget(summary)
        self._summary = summary

        def done(text: object) -> None:
            if self._summary is summary:
                summary.replace_text(str(text))
                self.host.remember_answer(str(text))
                self.host.chat_follow()

        def failed(message: str) -> None:
            if self._summary is summary:
                summary.replace_text(f"No se pudo resumir: {message}")
                summary.mark_error()

        run_async(self.controller.translator.summarize, on_done=done, on_error=failed)

    def clear_translation(self) -> None:
        self.controller.translator.clear()

    # --------------------------------------------------------------- atajos
    def register_hotkeys(self) -> list[str]:
        s = self.controller.settings
        self.hotkeys.unregister_all()
        bindings = (
            (s.hotkey_toggle_capture, self.controller.toggle_pause, "pausar/reanudar"),
            (s.hotkey_ask_manual, self.ask, "preguntar"),
            (s.hotkey_screen_challenge, self.host.start_capture, "captura de pantalla"),
            (s.hotkey_listen, self.controller.toggle_listening, "escuchar"),
            (
                s.hotkey_listen_cancel,
                self.controller.cancel_listening,
                "cancelar escucha",
            ),
        )
        problems = find_conflicts({label: combo for combo, _a, label in bindings})
        duplicated = {p.split("»")[0].lstrip("«") for p in problems}
        for combo, action, label in bindings:
            if label in duplicated:
                continue  # no registrar una combinación en conflicto
            problem = self.hotkeys.register(combo, action)
            if problem:
                problems.append(f"Atajo '{label}': {problem}")
        self.hotkey_problems = problems
        if problems:
            log.warning("Atajos no registrados: %s", "; ".join(problems))
        return problems

    # ---------------------------------------------------------------- chat
    def forget_widgets(self) -> None:
        """El usuario vació el historial: se sueltan las referencias."""
        self._answer = None
        self._summary = None
        self._current_item = None
        self.strip.set_followups_enabled(False)

    def _on_session(self, mode: str) -> None:
        self.strip.set_mode(mode, listen_windows=self.controller.uses_listen_windows)
        if mode == "idle":
            self.host.show_session_strip(False)
            self.host.add_chat_widget(SystemNote("■ sesión del copiloto finalizada"))
            self.host.notify("Copiloto finalizado: el audio quedó liberado.")
            return
        self.strip.set_status(
            "Capturando audio…" if mode == "conversation" else "Traduciendo en vivo…",
            "capture",
        )
        self.strip.set_paused(False)
        self.host.show_session_strip(True)
        label = (
            "Asistencia en conversación"
            if mode == "conversation"
            else "Traducción en vivo"
        )
        self.host.add_chat_widget(SystemNote(f"▶ {label} iniciada"))

    def _on_status(self, component: str, text: str) -> None:
        kind = "busy" if component == "llm" and text.endswith("…") else "capture"
        if "error" in text.lower():
            kind = "error"
        if self.controller.paused:
            kind = "paused"
        self.strip.set_status(text, kind)

    def _on_notice(self, message: str) -> None:
        self.strip.set_status(message, "info")
        self.host.notify(message)

    def _on_error(self, message: str) -> None:
        self.strip.set_status(message, "error")
        self.host.add_chat_widget(SystemNote("⚠ " + message, error=True))
        self.host.notify(message, error=True)

    def _on_transcript(self, event: TranscriptEvent) -> None:
        if self.controller.mode == "conversation":
            self.strip.show_transcript(
                event.source.speaker_label, event.text, event.final
            )

    def _on_answer_started(self, item: QAItem) -> None:
        self._current_item = item.id
        self.host.add_chat_widget(
            UserMessage(item.question, role="INTERLOCUTOR PREGUNTA")
        )
        self._answer = AssistantMessage(
            item.model or "", role="TU RESPUESTA · para decir en voz alta", font_px=15.0
        )
        self._answer.setProperty("spoken", True)
        self.host.add_chat_widget(self._answer)
        self.strip.set_followups_enabled(False)
        self.strip.set_status("Generando la sugerencia…", "busy")

    def _on_answer_chunk(self, item_id: int, delta: str) -> None:
        if item_id == self._current_item and self._answer is not None:
            self._answer.append_streaming(delta)
            self.host.chat_follow()

    def _on_answer_done(self, item: QAItem) -> None:
        if item.id != self._current_item or self._answer is None:
            return
        if item.answer:
            # La respuesta final ya viene saneada (sin «Podrías responder…»).
            if item.answer.strip() != self._answer.text().strip():
                text = self._answer.replace_text(item.answer)
            else:
                text = self._answer.finalize()
            self.host.remember_answer(text)
            self.strip.set_status(f"Sugerencia lista · {item.model}", "capture")
        else:
            self._answer.mark_error()
            self.strip.set_status(item.error or "Sin respuesta", "error")
        self.strip.set_followups_enabled(bool(item.answer))
        self.host.chat_follow()

    def _alternative(self) -> None:
        if self._current_item is not None:
            self.controller.assistant.regenerate(self._current_item)

    def _expand(self) -> None:
        if self._current_item is not None:
            self.controller.assistant.expand(self._current_item)

    def _on_translation(self, segment: TranslationSegment) -> None:
        if self.controller.mode != "translation":
            return
        if segment.status is SegmentStatus.PROVISIONAL:
            self.strip.show_original(segment.original)
            return
        if segment.status is SegmentStatus.DONE:
            widget = AssistantMessage(segment.source.speaker_label, role="TRADUCCIÓN")
            widget.append_streaming(f"{segment.translation}\n\n_{segment.original}_")
            self.host.remember_answer(widget.finalize())
            self.host.add_chat_widget(widget)
            self.strip.clear_transcript()

    # --------------------------------------------------------------- cierre
    def shutdown(self) -> None:
        from PySide6.QtCore import QThreadPool

        self.hotkeys.unregister_all()
        self.controller.shutdown()
        # Deja terminar las tareas en segundo plano antes de destruir vistas.
        QThreadPool.globalInstance().waitForDone(5000)


__all__ = ["CopilotSession", "SessionStrip"]
