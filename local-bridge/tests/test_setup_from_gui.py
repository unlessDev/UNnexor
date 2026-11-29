"""Configuración sin editar archivos: emparejamiento que autoriza la
extensión automáticamente, plantilla ``.env`` sin datos personales y
editor de instrucciones del asistente."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.config import Config, load_config
from app.ollama_client import OllamaClient
from app.pairing import PairingManager
from app.queue_manager import Bus, RuntimeState
from app.server import create_app
from app.settings_store import SettingsStore, is_extension_origin
from tests.conftest import make_config

TOKEN = "test-token-123"
REAL_ID = "bblbacgaicpfpnkfeknlnecgndgdkcll"
ROOT = Path(__file__).resolve().parents[2]


def _stack(tmp_path, allowed: list[str]):
    cfg = make_config(allowed_origins=allowed)
    ollama = OllamaClient(
        cfg,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"version": "0.40"})
        ),
    )
    store = SettingsStore(tmp_path / "user_settings.json")
    pairing = PairingManager(TOKEN)
    app = create_app(
        cfg,
        Bus(),
        RuntimeState(model="m"),
        ollama,
        settings_store=store,
        pairing=pairing,
    )
    return cfg, store, pairing, TestClient(app)


def test_pairing_registers_extension_origin_without_editing_env(tmp_path):
    # .env con un ID equivocado (p. ej. el de ejemplo): antes daba 403.
    cfg, store, pairing, client = _stack(
        tmp_path, ["chrome-extension://abcdefghijklmnop"]
    )
    origin = {"Origin": f"chrome-extension://{REAL_ID}"}
    auth = {"Authorization": f"Bearer {TOKEN}", **origin}
    with client:
        before = client.post("/api/selection", json={"text": "hola"}, headers=auth)
        assert before.status_code == 403
        paired = client.post(
            "/api/pair/confirm", json={"code": pairing.current_code()}, headers=origin
        )
        assert paired.status_code == 200
        body = paired.json()
        assert body["token"] == TOKEN and body["origin_registered"] is True
        after = client.post("/api/selection", json={"text": "hola"}, headers=auth)
        assert after.status_code == 202  # autorizado al instante, sin reiniciar
    assert store.get("paired_origins") == [f"chrome-extension://{REAL_ID}"]
    assert cfg.paired_origins == [f"chrome-extension://{REAL_ID}"]

    # Tras reiniciar, los ajustes guardados autorizan la extensión.
    cfg2 = make_config(allowed_origins=["chrome-extension://abcdefghijklmnop"])
    store2 = SettingsStore(tmp_path / "user_settings.json")
    store2.load()
    store2.apply_to(cfg2)
    app2 = create_app(cfg2, Bus(), RuntimeState(model="m"), OllamaClient(cfg2))
    with TestClient(app2) as client2:
        again = client2.post("/api/selection", json={"text": "x"}, headers=auth)
    assert again.status_code == 202


def test_pairing_without_extension_origin_registers_nothing(tmp_path):
    _cfg, store, pairing, client = _stack(tmp_path, ["chrome-extension://*"])
    with client:
        response = client.post(
            "/api/pair/confirm", json={"code": pairing.current_code()}
        )
    assert response.status_code == 200
    assert response.json()["origin_registered"] is False
    assert store.get("paired_origins") is None


def test_extension_origin_validation():
    assert is_extension_origin(f"chrome-extension://{REAL_ID}")
    assert not is_extension_origin("chrome-extension://*")
    assert not is_extension_origin("https://evil.example")
    assert not is_extension_origin("chrome-extension://abc/../x")


def test_env_template_has_no_personal_data_and_needs_no_edits():
    text = (ROOT / "local-bridge" / ".env.example").read_text(encoding="utf-8")
    assert "FADENA" not in text and "Ciberdefensa" not in text
    assert "\nOLLAMA_SYSTEM_PROMPT=" not in text  # se usa el predeterminado
    cfg = load_config(ROOT / "local-bridge" / ".env.example")
    assert cfg.allowed_origins == ["chrome-extension://*"]
    assert cfg.ollama_system_prompt == Config.ollama_system_prompt
    assert "abcdefghijklmnop" not in text.split("ALLOWED_ORIGINS=")[1].splitlines()[0]


def test_prompt_dialog_saves_through_settings(qapp):
    from app.desktop.prompt_dialog import TEMPLATES, PromptDialog

    saved: list[dict] = []
    dialog = PromptDialog("Instrucciones viejas", saved.append)
    dialog.editor.setPlainText("  Responde siempre en tres viñetas.  ")
    dialog._save()
    assert saved == [{"ollama_system_prompt": "Responde siempre en tres viñetas."}]
    # Sin cambios no se guarda nada; vacío no se permite.
    unchanged: list[dict] = []
    same = PromptDialog("Igual", unchanged.append)
    same._save()
    assert unchanged == []
    same.editor.setPlainText("   ")
    assert not same.save.isEnabled()
    assert TEMPLATES["General (predeterminado)"] == Config.ollama_system_prompt
    assert all("FADENA" not in t for t in TEMPLATES.values())
