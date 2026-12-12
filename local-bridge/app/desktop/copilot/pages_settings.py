"""Configuración del copiloto en tiempo real (página del Centro de Control).

Reúne lo que antes estaba repartido en las secciones «Conversación» y
«Traducción» de la antigua ventana del copiloto: fuentes de audio, modo de escucha,
perfil, idiomas y atajos globales. Las sesiones se inician desde el botón 🎧
de la ventana principal; aquí solo se configura.

Cada cambio se guarda al momento (no hay botón «Guardar»), salvo los atajos,
que se validan juntos con «Aplicar atajos».
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...audio.types import AudioDevice, SourceKind
from ...copilot.listening import (
    MAX_SECONDS,
    MIN_SECONDS,
    PRESET_SECONDS,
    format_seconds,
)
from .common import hint, language_combo, scroll_body, select_data, title
from .controller import CopilotController
from .tasks import run_async

HOTKEYS = (
    ("hotkey_listen", "Escuchar / terminar y responder", "Ctrl+Alt+Shift+L"),
    ("hotkey_listen_cancel", "Descartar la escucha", "Ctrl+Alt+Shift+X"),
    ("hotkey_toggle_capture", "Pausar / reanudar el audio", "Ctrl+Alt+Shift+C"),
    ("hotkey_ask_manual", "Preguntar por escrito", "Ctrl+Alt+Shift+A"),
    (
        "hotkey_screen_challenge",
        "Capturar una región de la pantalla",
        "Ctrl+Alt+Shift+S",
    ),
)
# Etiquetas que usa ``CopilotSession.register_hotkeys`` (mismos conflictos).
CONFLICT_LABELS = {
    "hotkey_toggle_capture": "pausar/reanudar",
    "hotkey_ask_manual": "preguntar",
    "hotkey_screen_challenge": "captura de pantalla",
    "hotkey_listen": "escuchar",
    "hotkey_listen_cancel": "cancelar escucha",
}


def list_audio_devices() -> list[AudioDevice]:
    from ...audio.capture import SoundCardBackend

    return SoundCardBackend().list_devices()


class CopilotSettingsPage(QWidget):
    hotkeysChanged = Signal()  # el usuario aplicó atajos nuevos

    def __init__(self, controller: CopilotController) -> None:
        super().__init__()
        self._c = controller
        self._loading = False
        layout = QVBoxLayout(scroll_body(self))
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(title("Copiloto en tiempo real"))
        layout.addWidget(
            hint(
                "Inicia y detén las sesiones con el botón 🎧 de la ventana principal: "
                "las sugerencias y las traducciones aparecen allí mismo, junto a "
                "las respuestas del navegador. Aquí eliges cómo escucha y responde. "
                "Obtén el consentimiento de los participantes si la ley o la "
                "plataforma lo exigen."
            )
        )

        # --- Audio --------------------------------------------------------
        audio = QGroupBox("Audio que escucha el copiloto")
        audio_form = QFormLayout(audio)
        audio_form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )
        self.system = QCheckBox("Audio del sistema (lo que suena en el equipo)")
        self.system_device = QComboBox()
        self.mic = QCheckBox("Micrófono (tu voz)")
        self.mic_device = QComboBox()
        for combo in (self.system_device, self.mic_device):
            combo.addItem("Predeterminado", "")
            combo.setMinimumWidth(200)
        audio_form.addRow(self.system)
        audio_form.addRow("Dispositivo:", self.system_device)
        audio_form.addRow(self.mic)
        audio_form.addRow("Dispositivo:", self.mic_device)
        self.devices_status = hint("")
        audio_form.addRow(self.devices_status)
        layout.addWidget(audio)

        # --- Conversación -------------------------------------------------
        conversation = QGroupBox("Asistencia en conversación")
        conv_form = QFormLayout(conversation)
        conv_form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )
        self.profile = QComboBox()
        self.profile.setToolTip("Tu perfil y documentos dan contexto a las sugerencias")
        conv_form.addRow("Perfil:", self.profile)
        self.listen_mode = QComboBox()
        for key, label in (
            ("continuous", "Escucha continua (detección automática)"),
            ("timed", "Escucha temporizada (pulsas «Escuchar»)"),
            ("manual", "Escucha manual (el atajo empieza y termina)"),
        ):
            self.listen_mode.addItem(label, key)
        conv_form.addRow("Modo de escucha:", self.listen_mode)
        duration = QHBoxLayout()
        self.listen_seconds = QSpinBox()
        self.listen_seconds.setRange(MIN_SECONDS, MAX_SECONDS)
        self.listen_seconds.setSuffix(" s")
        self.listen_presets = QComboBox()
        self.listen_presets.addItem("Elegir…", 0)
        for seconds in PRESET_SECONDS:
            self.listen_presets.addItem(format_seconds(seconds), seconds)
        duration.addWidget(self.listen_seconds)
        duration.addWidget(self.listen_presets)
        duration.addStretch(1)
        conv_form.addRow("Duración temporizada:", self._wrap(duration))
        self.auto = QCheckBox("Responder automáticamente a las preguntas detectadas")
        conv_form.addRow(self.auto)
        self.sensitivity = QComboBox()
        for key, label in (
            ("low", "Baja (solo preguntas claras)"),
            ("medium", "Media"),
            ("high", "Alta (cualquier pregunta posible)"),
        ):
            self.sensitivity.addItem(label, key)
        conv_form.addRow("Sensibilidad:", self.sensitivity)
        conv_form.addRow(
            hint(
                "Las sugerencias no inventan experiencias: lo que falte aparece "
                "como [completar: …]. Carga tu información en «Perfiles y documentos»."
            )
        )
        layout.addWidget(conversation)

        # --- Traducción ---------------------------------------------------
        translation = QGroupBox("Traducción en vivo")
        trans_form = QFormLayout(translation)
        self.source = language_combo(include_auto=True)
        self.target = language_combo(include_auto=False)
        trans_form.addRow("Idioma de origen:", self.source)
        trans_form.addRow("Traducir a:", self.target)
        trans_form.addRow(
            hint(
                "Solo se traducen los segmentos confirmados. Desde el botón 🎧 puedes "
                "exportar o resumir la última traducción."
            )
        )
        layout.addWidget(translation)

        # --- Atajos -------------------------------------------------------
        keys = QGroupBox("Atajos de teclado globales")
        keys_form = QFormLayout(keys)
        self.hotkey_fields: dict[str, QLineEdit] = {}
        for key, label, placeholder in HOTKEYS:
            field = QLineEdit()
            field.setPlaceholderText(placeholder)
            field.setMinimumWidth(
                field.fontMetrics().horizontalAdvance("Ctrl+Alt+Shift+WW") + 24
            )
            self.hotkey_fields[key] = field
            keys_form.addRow(f"{label}:", field)
        apply_row = QHBoxLayout()
        self.apply_keys = QPushButton("Aplicar atajos")
        self.apply_keys.setProperty("kind", "primary")
        self.apply_keys.clicked.connect(self.apply_hotkeys)
        self.keys_status = QLabel("")
        self.keys_status.setWordWrap(True)
        apply_row.addWidget(self.apply_keys)
        apply_row.addWidget(self.keys_status, 1)
        keys_form.addRow(self._wrap(apply_row))
        keys_form.addRow(
            hint("Funcionan en cualquier aplicación mientras UNnexor está abierto.")
        )
        layout.addWidget(keys)
        layout.addStretch(1)

        for checkbox in (self.system, self.mic, self.auto):
            checkbox.toggled.connect(self._save)
        for combo in (
            self.system_device,
            self.mic_device,
            self.profile,
            self.listen_mode,
            self.sensitivity,
            self.source,
            self.target,
        ):
            combo.currentIndexChanged.connect(self._save)
        self.listen_seconds.valueChanged.connect(self._save)
        for combo in (
            self.system_device,
            self.mic_device,
            self.profile,
            self.listen_mode,
            self.sensitivity,
            self.source,
            self.target,
        ):
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.listen_presets.activated.connect(self._apply_preset)
        controller.sessionChanged.connect(self._on_session)
        self.reload()
        self._on_session(controller.mode)

    @staticmethod
    def _wrap(layout: QHBoxLayout) -> QWidget:
        layout.setContentsMargins(0, 0, 0, 0)
        widget = QWidget()
        widget.setLayout(layout)
        return widget

    # ------------------------------------------------------------ cargar
    def reload(self) -> None:
        s = self._c.settings
        self._loading = True
        try:
            self.system.setChecked(s.capture_system)
            self.mic.setChecked(s.capture_microphone)
            self.profile.clear()
            self.profile.addItem("Sin perfil", "")
            for profile in self._c.profiles.list():
                self.profile.addItem(profile.name, profile.id)
            select_data(self.profile, s.active_profile)
            select_data(self.listen_mode, s.listen_mode)
            self.listen_seconds.setValue(int(s.listen_seconds))
            self.auto.setChecked(s.auto_answer)
            select_data(self.sensitivity, s.sensitivity)
            select_data(self.source, s.translation_source)
            select_data(self.target, s.translation_target)
            for key, field in self.hotkey_fields.items():
                field.setText(str(getattr(s, key, "")))
        finally:
            self._loading = False
        self._update_enabled()

    def refresh_devices(self) -> None:
        self.devices_status.setText("Buscando dispositivos de audio…")

        def fill(devices: object) -> None:
            assert isinstance(devices, list)
            self._loading = True
            try:
                for combo, kind, current in (
                    (
                        self.system_device,
                        SourceKind.SYSTEM,
                        self._c.settings.system_device,
                    ),
                    (
                        self.mic_device,
                        SourceKind.MICROPHONE,
                        self._c.settings.microphone_device,
                    ),
                ):
                    combo.clear()
                    combo.addItem("Predeterminado", "")
                    for device in devices:
                        if device.kind is kind:
                            mark = " (predeterminado)" if device.is_default else ""
                            combo.addItem(device.name + mark, device.id)
                    select_data(combo, current)
            finally:
                self._loading = False
            self.devices_status.setText("")

        run_async(
            list_audio_devices,
            on_done=fill,
            on_error=lambda m: self.devices_status.setText(
                f"No se pudieron listar los dispositivos: {m}"
            ),
        )

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_devices()

    # ------------------------------------------------------------ guardar
    def _save(self) -> None:
        if self._loading:
            return
        s = self._c.settings
        s.capture_system = self.system.isChecked()
        s.capture_microphone = self.mic.isChecked()
        s.system_device = str(self.system_device.currentData() or "")
        s.microphone_device = str(self.mic_device.currentData() or "")
        s.active_profile = str(self.profile.currentData() or "")
        new_mode = str(self.listen_mode.currentData() or "continuous")
        mode_changed = new_mode != s.listen_mode
        s.listen_mode = new_mode
        s.listen_seconds = int(self.listen_seconds.value())
        s.auto_answer = self.auto.isChecked()
        s.sensitivity = str(self.sensitivity.currentData() or "medium")
        s.translation_source = str(self.source.currentData() or "")
        s.translation_target = str(self.target.currentData() or "en")
        self._c.save_settings(s)
        self._update_enabled()
        if mode_changed and self._c.mode == "conversation":
            QMessageBox.information(
                self,
                "Modo de escucha",
                "El nuevo modo se aplica al iniciar la próxima sesión.",
            )

    def _apply_preset(self, index: int) -> None:
        seconds = int(self.listen_presets.itemData(index) or 0)
        if seconds:
            self.listen_seconds.setValue(seconds)
        self.listen_presets.setCurrentIndex(0)

    def _update_enabled(self) -> None:
        mode = str(self.listen_mode.currentData() or "continuous")
        self.listen_seconds.setEnabled(mode == "timed")
        self.listen_presets.setEnabled(mode == "timed")
        continuous = mode == "continuous"
        self.auto.setEnabled(continuous)
        self.sensitivity.setEnabled(continuous)

    def _on_session(self, mode: str) -> None:
        idle = mode == "idle"
        # Las fuentes no se cambian con el audio abierto.
        for widget in (self.system, self.mic, self.system_device, self.mic_device):
            widget.setEnabled(idle)
        self.devices_status.setText(
            "" if idle else "Finaliza la sesión para cambiar las fuentes de audio."
        )

    def apply_hotkeys(self) -> bool:
        from .hotkeys import HotkeyError, find_conflicts, parse_hotkey

        values = {
            key: field.text().strip() for key, field in self.hotkey_fields.items()
        }
        try:
            for combo in values.values():
                if combo:
                    parse_hotkey(combo)
        except HotkeyError as exc:
            QMessageBox.warning(self, "Atajo no válido", str(exc))
            return False
        problems = find_conflicts(
            {CONFLICT_LABELS[key]: combo for key, combo in values.items()}
        )
        if problems:
            QMessageBox.warning(self, "Conflicto de atajos", "\n".join(problems))
            return False
        s = self._c.settings
        for key, combo in values.items():
            setattr(s, key, combo)
        self._c.save_settings(s)
        self.keys_status.setText("Atajos guardados.")
        self.hotkeysChanged.emit()
        return True


__all__ = ["CopilotSettingsPage"]
