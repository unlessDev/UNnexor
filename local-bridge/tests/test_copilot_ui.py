"""Ventana única + Centro de Control (offscreen).

El copiloto ya no tiene ventana propia ni panel flotante: sus sesiones se
controlan y se ven en la ventana principal, y su configuración vive en el
Centro de Control junto al resto. Sin red (Ollama simulado) ni audio real.
"""

from __future__ import annotations

import httpx
import pytest

pytest.importorskip("PySide6", reason="PySide6 no instalada")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QMessageBox

from app.audio.types import SourceKind
from app.copilot.assistant import QAItem, QAStatus
from app.copilot.settings import SettingsRepository
from app.copilot.transcription import TranscriptEvent
from app.copilot.translation import SegmentStatus, TranslationSegment
from app.knowledge.profiles import ProfileStore
from app.knowledge.service import KnowledgeBase
from app.ollama_client import OllamaClient
from app.providers.consent import ConsentStore
from app.providers.usage import UsageLedger
from app.queue_manager import Bus, RuntimeState
from tests.conftest import make_config

CAPS = {"value": ["completion", "vision"]}


def _ollama_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/show":
        return httpx.Response(200, json={"capabilities": CAPS["value"]})
    return httpx.Response(503)


class _NoHotkeys:
    """Sin atajos globales reales durante las pruebas."""

    def __init__(self) -> None:
        self.registered: list[str] = []

    def register(self, combo, _action) -> str:
        self.registered.append(combo)
        return ""

    def unregister_all(self) -> None:
        self.registered.clear()


@pytest.fixture()
def window(qapp, tmp_path, monkeypatch):
    from app.desktop import window as window_module
    from app.desktop.copilot import session as session_module
    from app.desktop.copilot.controller import CopilotController

    monkeypatch.setenv("UNNEXOR_MODELS_DIR", str(tmp_path / "models"))
    ini = str(tmp_path / "bridge.ini")
    monkeypatch.setattr(
        window_module,
        "QSettings",
        lambda *_a: QSettings(ini, QSettings.Format.IniFormat),
    )
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.No),
    )
    cfg = make_config(
        always_on_top=False,
        hover_scroll_hook=False,
        ollama_host="http://127.0.0.1:9",  # puerto cerrado: sin red
    )
    controller = CopilotController(
        cfg,
        settings_repo=SettingsRepository(tmp_path / "settings.json"),
        profiles=ProfileStore(tmp_path / "profiles"),
        knowledge=KnowledgeBase(tmp_path / "kb.sqlite3"),
        consents=ConsentStore(tmp_path / "consents.json"),
        ledger=UsageLedger(tmp_path / "usage.json"),
    )
    monkeypatch.setattr(session_module, "CopilotController", lambda _cfg: controller)
    monkeypatch.setattr(session_module, "HotkeyManager", _NoHotkeys)
    ollama = OllamaClient(cfg, transport=httpx.MockTransport(_ollama_handler))
    win = window_module.BridgeWindow(
        cfg, Bus(), RuntimeState(model="m"), ollama, show_onboarding=False
    )
    win.setGeometry(100, 100, 460, 560)
    yield win
    controller.mode = "idle"
    win.stop_workers()
    win.close()
    ollama.close()


def _messages(window, kind):
    return window._chat_container.findChildren(kind)


# ------------------------------------------------------------ ventana única
def test_copilot_has_no_separate_windows(window):
    """Lo que antes abría ventanas aparte ya no existe."""
    import importlib.util

    for module in ("window", "overlay", "pages_challenge", "pages_session"):
        assert importlib.util.find_spec(f"app.desktop.copilot.{module}") is None
    session = window.copilot_session()
    assert session is not None
    assert session.strip.parent() is not None  # vive dentro de la ventana
    assert session.strip.window() is window
    assert not session.strip.isVisibleTo(window)  # sin sesión: oculta


def test_main_window_shows_brand_and_author(window, qapp):
    from PySide6.QtWidgets import QLabel

    assert window.has_welcome()
    texts = " ".join(label.text() for label in window.findChildren(QLabel))
    assert "unlessDev" in texts
    assert "unlessDev" in window._byline.text()
    window.add_chat_widget(QLabel("hola"))
    assert not window.has_welcome()  # la bienvenida se retira con el primer mensaje


def test_conversation_flow_goes_to_the_main_window(window):
    from app.desktop.widgets import AssistantMessage, UserMessage

    session = window.copilot_session()
    c = session.controller
    c.mode = "conversation"
    c.sessionChanged.emit("conversation")
    assert session.strip.isVisibleTo(window)
    event = TranscriptEvent(1, SourceKind.SYSTEM, "¿Qué es CQRS?", True, 0, 1)
    c.transcript.emit(event)
    assert "¿Qué es CQRS?" in session.strip.transcript_html()
    item = QAItem(1, "¿Qué es CQRS?", "auto", 0.0)
    item.status = QAStatus.GENERATING
    c.answerStarted.emit(item)
    c.answerChunk.emit(1, "Separa lecturas ")
    item.answer = "Separa lecturas y escrituras."
    item.status = QAStatus.DONE
    item.model = "qwen3:8b (local)"
    c.answerDone.emit(item)
    questions = [m for m in _messages(window, UserMessage)]
    answers = [m.text() for m in _messages(window, AssistantMessage)]
    assert questions and "Separa lecturas y escrituras." in answers
    assert session.strip.alternative.isEnabled()
    assert "Sugerencia lista" in session.strip.status_text()
    assert (
        window._last_assistant_text == "Separa lecturas y escrituras."
    )  # ⧉ copia esto
    c.mode = "idle"
    c.sessionChanged.emit("idle")
    assert not session.strip.isVisibleTo(window)


def test_history_keeps_browser_and_copilot_answers(window, qapp):
    from app.desktop.widgets import AssistantMessage

    session = window.copilot_session()
    c = session.controller
    window._on_query_started("texto del navegador")
    window._on_chunk("respuesta del navegador")
    window._on_finished({})
    c.mode = "conversation"
    for number in (1, 2):
        item = QAItem(number, f"pregunta {number}", "auto", 0.0)
        c.answerStarted.emit(item)
        item.answer = f"respuesta {number}"
        item.status = QAStatus.DONE
        c.answerDone.emit(item)
    texts = [m.text() for m in _messages(window, AssistantMessage)]
    assert texts == ["respuesta del navegador", "respuesta 1", "respuesta 2"]
    window._on_cleared()  # «Nueva conversación» vacía todo y suelta referencias
    qapp.processEvents()
    assert session._answer is None
    c.answerChunk.emit(2, "tarde")  # no escribe en un widget borrado


def test_translation_goes_to_strip_and_history(window):
    from app.desktop.widgets import AssistantMessage

    session = window.copilot_session()
    c = session.controller
    c.mode = "translation"
    c.sessionChanged.emit("translation")
    provisional = TranslationSegment(
        1, SourceKind.SYSTEM, 1.0, "Hola a", SegmentStatus.PROVISIONAL, ""
    )
    c.translationUpdated.emit(provisional)
    assert "Hola a" in session.strip.transcript_html()
    done = TranslationSegment(
        2, SourceKind.SYSTEM, 2.0, "Adiós", SegmentStatus.DONE, "Bye"
    )
    c.translationUpdated.emit(done)
    assert any("Bye" in m.text() for m in _messages(window, AssistantMessage))
    assert session.strip.transcript_html() == ""
    c.mode = "idle"


def test_start_without_sources_is_rejected_and_offers_settings(window, monkeypatch):
    session = window.copilot_session()
    s = session.controller.settings
    s.capture_system = False
    s.capture_microphone = False
    opened: list[str] = []
    monkeypatch.setattr(
        window, "open_control_center", lambda page="home": opened.append(page)
    )
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )
    assert not session.start("conversation")
    assert opened == ["copilot"]
    s.capture_system = True
    with pytest.raises(ValueError, match="motor de voz no está listo"):
        session.controller.start_session("conversation")  # modelo no descargado
    assert session.controller.mode == "idle"


def test_screen_hotkey_uses_the_main_window_capture(window, monkeypatch):
    calls: list[bool] = []
    monkeypatch.setattr(window, "_start_capture", lambda: calls.append(True))
    session = window.copilot_session()
    assert session.register_hotkeys() == []
    s = session.controller.settings
    assert s.hotkey_screen_challenge in session.hotkeys.registered
    window.start_capture()
    assert calls == [True]


# ---------------------------------------------------------- Centro de Control
@pytest.fixture()
def center(window, qapp):
    window.open_control_center()
    cc = window._control_center
    cc.resize(1100, 760)
    yield cc


def test_control_center_holds_every_setting(center, qapp):
    from app.desktop.control_center import PAGE_KEYS

    assert center.windowTitle() == "UNnexor — Centro de Control"
    expected = {
        "home",
        "recommend",
        "models",
        "prompt",
        "providers",
        "copilot",
        "profiles",
        "engines",
        "privacy",
        "settings",
        "support",
    }
    assert set(PAGE_KEYS) == expected
    for key in PAGE_KEYS:
        center.open_page(key, bring=False)
        qapp.processEvents()
        assert center.current_page() == key
        assert center.stack.currentWidget() is center.page(key)


def test_embedded_dialogs_stay_as_pages(center, qapp):
    from PySide6.QtWidgets import QDialog

    for key in ("recommend", "prompt", "providers", "settings"):
        center.open_page(key, bring=False)
        dialog = center.page(key).findChild(QDialog)
        assert dialog is not None, key
        assert not dialog.isWindow(), key
        dialog.reject()  # Cancelar/Esc ya no oculta la página
        dialog.accept()
        qapp.processEvents()
        assert center.page(key).isVisibleTo(center) or not center.isVisible()
        assert not dialog.isHidden(), key


def test_settings_page_has_no_duplicates_and_is_fresh(center, window):
    from PySide6.QtWidgets import QDialog

    center.open_page("settings", bring=False)
    dialog = center.page("settings").findChild(QDialog)
    assert "ollama_model" not in dialog._widgets  # se elige en «Modelos de IA»
    assert "ollama_system_prompt" not in dialog._widgets  # tiene su página
    center.open_page("home", bring=False)
    window._cfg.ollama_temperature = 1.25
    center.open_page("settings", bring=False)
    fresh = center.page("settings").findChild(QDialog)
    assert fresh is not dialog
    assert fresh._widgets["ollama_temperature"].value() == pytest.approx(1.25)


def test_home_says_what_the_model_can_do(center, window, qapp):
    from app.desktop.copilot.controller import wait_until

    window._on_status_changed(True, "0.40.21", True)
    center.open_page("home", bring=False)
    assert wait_until(lambda: center.home.capability_states(), 10)
    assert center.home.capability_states().count("ok") >= 3  # texto + visión
    assert "unlessDev" in center.home.hero.accessibleName()


def test_capability_messages_cover_vision_and_embeddings():
    from app.desktop.control_center import describe_capabilities

    no_vision = dict(describe_capabilities(["completion"], ocr_available=True)).keys()
    assert "warn" in no_vision
    blind = describe_capabilities(["completion"], ocr_available=False)
    assert any(state == "no" and "visión" in text for state, text in blind)
    only_embeddings = describe_capabilities(["embedding"], ocr_available=True)
    assert only_embeddings[0][0] == "no"
    assert "embeddings" in only_embeddings[0][1]


def test_copilot_settings_page_saves_and_applies_hotkeys(center, window, qapp):
    center.page("copilot")
    page = center.copilot_page
    controller = window.copilot_session().controller
    page.mic.setChecked(True)
    assert controller.settings.capture_microphone
    page.listen_mode.setCurrentIndex(page.listen_mode.findData("timed"))
    assert controller.settings.listen_mode == "timed"
    assert page.listen_seconds.isEnabled()
    page.target.setCurrentIndex(page.target.findData("pt"))
    assert controller.settings.translation_target == "pt"
    page.hotkey_fields["hotkey_listen"].setText("Ctrl+Alt+Shift+J")
    assert page.apply_hotkeys()
    assert controller.settings.hotkey_listen == "Ctrl+Alt+Shift+J"
    assert "Ctrl+Alt+Shift+J" in window.copilot_session().hotkeys.registered
    page.hotkey_fields["hotkey_listen_cancel"].setText("Ctrl+Alt+Shift+J")
    assert not page.apply_hotkeys()  # conflicto: no se guarda


def test_small_control_center_scrolls_instead_of_squashing(center, qapp):
    """En la ventana mínima ningún campo queda por debajo de su altura
    natural y «Experiencia» admite varias líneas."""
    from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QWidget

    center.resize(820, 560)
    center.show()
    for key in ("profiles", "copilot", "engines"):
        center.open_page(key, bring=False)
        qapp.processEvents()
        page = center.page(key)
        body = page.findChild(QWidget, "pageBody")
        assert body is not None, key
        fields = [*body.findChildren(QLineEdit), *body.findChildren(QComboBox)]
        for field in fields:
            if field.isVisibleTo(page) and not isinstance(field.parent(), QComboBox):
                assert field.height() >= field.sizeHint().height(), (key, field)
    about = center.profiles_page.about
    assert isinstance(about, QPlainTextEdit)
    assert about.height() >= about.fontMetrics().lineSpacing() * 4
    center.hide()


def test_profile_save_activate_and_consent_toggle(center, window):
    center.page("profiles")
    page = center.profiles_page
    page.new_profile()
    page.name.setText("Entrevista")
    page.role.setText("Backend")
    page.activate_profile()
    controller = window.copilot_session().controller
    profiles = controller.profiles.list()
    assert [p.name for p in profiles] == ["Entrevista"]
    assert controller.settings.active_profile == profiles[0].id
    center.page("copilot")
    copilot_page = center.copilot_page
    assert copilot_page.profile.findData(profiles[0].id) >= 0
    center.page("engines")
    table = center.engines_page.table
    center.engines_page._fill_consents()
    row = next(
        r
        for r in range(table.rowCount())
        if table.item(r, 0).data(Qt.ItemDataRole.UserRole) == "groq"
    )
    table.item(row, 3).setCheckState(Qt.CheckState.Checked)
    assert controller.consents.has("groq", "remote_data")
    assert table.item(row, 4).text() == "no aplica"  # gratuito con límites
    privacy = center.page("privacy")
    from app.desktop.copilot.pages_config import PrivacyPage

    privacy.findChild(PrivacyPage).revoke_all()
    assert not controller.consents.has("groq", "remote_data")


def test_brand_hero_paints_and_stops_when_hidden(qapp):
    from PySide6.QtWidgets import QWidget

    from app.desktop.brand_hero import BrandHero

    host = QWidget()
    hero = BrandHero("subtítulo", host)
    hero.resize(700, hero.height())
    host.show()
    assert hero.is_animating()
    image = hero.grab().toImage()
    assert not image.isNull()
    assert image.pixelColor(350, 20) != image.pixelColor(2, 2)  # dibujó algo
    host.hide()
    assert not hero.is_animating()
    host.deleteLater()


def test_hotkey_parsing():
    from app.desktop.copilot.hotkeys import (
        MOD_ALT,
        MOD_CONTROL,
        MOD_SHIFT,
        HotkeyError,
        parse_hotkey,
    )

    assert parse_hotkey("Ctrl+Alt+Shift+C") == (
        MOD_CONTROL | MOD_ALT | MOD_SHIFT,
        ord("C"),
    )
    assert parse_hotkey("ctrl+f5")[1] == 0x74
    for bad in ("C", "Shift+C", "Ctrl+Hyper+C", "Ctrl+Ñ+"):
        with pytest.raises(HotkeyError):
            parse_hotkey(bad)
