"""Biblioteca completa de Ollama en «Modelos de IA» y aviso de versión nueva."""

from __future__ import annotations

import httpx
import pytest

from app import model_catalog
from app import ollama_library as ol
from tests.test_catalog_and_advisor import BASE, page

HW = {
    "ram_total_mb": 16384,
    "ram_available_mb": 9000,
    "gpus": [{"name": "GPU", "vendor": "AMD", "vram_total_mb": 8192}],
    "backends": {"vulkan": True},
    "disk_free_gb": 200.0,
}


def _catalog_with(tmp_path, models, latest="0.40.21"):
    def get(url, **_kw):
        request = httpx.Request("GET", url)
        if "github" in url:
            return httpx.Response(200, json={"tag_name": f"v{latest}"}, request=request)
        return httpx.Response(200, text=page(*models), request=request)

    catalog = ol.LibraryCatalog(tmp_path / "lib.json", http_get=get)
    catalog.refresh()
    return catalog


def test_version_is_checked_even_if_library_page_fails(tmp_path):
    calls = {"library_ok": True}

    def get(url, **_kw):
        request = httpx.Request("GET", url)
        if "github" in url:
            tag = "v0.40.19" if calls["library_ok"] else "v0.40.21"
            return httpx.Response(200, json={"tag_name": tag}, request=request)
        if not calls["library_ok"]:
            return httpx.Response(503, text="caído", request=request)
        return httpx.Response(200, text=page(*BASE), request=request)

    catalog = ol.LibraryCatalog(tmp_path / "lib.json", http_get=get)
    assert catalog.refresh().latest_ollama == "0.40.19"
    calls["library_ok"] = False
    snapshot = catalog.refresh()
    assert snapshot.status == "cache" and snapshot.latest_ollama == "0.40.21"
    assert catalog.load_cached().latest_ollama == "0.40.21"  # queda guardada


def test_models_window_gets_the_whole_library(tmp_path, monkeypatch):
    many = [(f"fam{i}", ["tools"], ["4b"]) for i in range(80)]
    monkeypatch.setattr(ol, "_default", _catalog_with(tmp_path, many))
    curated = len(model_catalog.recommended_catalog(include_online=False))
    featured = model_catalog.recommended_catalog()
    full = model_catalog.recommended_catalog(limit=None)
    assert len(featured) == curated + model_catalog.MAX_ONLINE_ENTRIES
    assert len(full) == curated + 80
    online = [e for e in full if e.get("estimated")]
    assert sum(e["featured"] for e in online) == model_catalog.MAX_ONLINE_ENTRIES


@pytest.fixture()
def panel(qapp, monkeypatch):
    from app.desktop import dialogs
    from app.model_evaluator import assess_model

    monkeypatch.setattr(dialogs.HardwareWorker, "start", lambda self: None)
    entries = []
    for index, name in enumerate(["qwen3:4b", "bonsai-2:9b", "bonsai-2:2b"]):
        params = float(name.rsplit(":", 1)[1].rstrip("b"))
        size_gb = ol.estimate_size_gb(params)
        entries.append(
            {
                "name": name,
                "size_gb": size_gb,
                "size_bytes": int(size_gb * 1024**3),
                "params_b": params,
                "family": name.split(":")[0],
                "description": "",
                "estimated": True,
                "featured": index == 0,  # bonsai-2 fuera de los destacados
                "assessment": assess_model(
                    model_name=name,
                    size_bytes=int(size_gb * 1024**3),
                    parameter_size=f"{params}B",
                    hw=HW,
                    installed=False,
                    disk_free_gb=200.0,
                ).to_dict(),
            }
        )
    widget = dialogs.ModelsPanel(None, "qwen3:8b")
    state, message = ol.version_status("0.40.19", "0.40.21")
    widget._populate(
        {
            "hardware": HW,
            "installed": [],
            "catalog": entries,
            "library": {
                "status": "cache",
                "fetched_at": "2026-12-05T16:13:12+00:00",
                "models": 278,
                "version_state": state,
                "version_message": message,
            },
        }
    )
    yield widget
    widget.shutdown()
    widget.deleteLater()


def _visible(panel) -> list[str]:
    return [name for name, row in panel._rows.items() if not row.isHidden()]


def test_search_finds_models_outside_the_featured_list(panel):
    assert "bonsai-2:9b" not in panel._rows  # no se construye de entrada
    panel._search.setText("bonsai-2")
    assert sorted(_visible(panel)) == ["bonsai-2:2b", "bonsai-2:9b"]
    panel._search.setText("")
    assert "qwen3:4b" in _visible(panel)


def test_exact_name_can_be_downloaded_even_if_not_listed(panel):
    panel._search.setText("frob/ternary-bonsai-2.5")
    assert _visible(panel) == ["frob/ternary-bonsai-2.5"]
    row = panel._rows["frob/ternary-bonsai-2.5"]
    assert row.isEnabled()
    panel._search.setText("no es un nombre válido!")
    assert "frob/ternary-bonsai-2.5" not in panel._rows


def test_update_notice_is_visible(panel):
    assert panel._update_box.isVisibleTo(panel)
    assert "0.40.21" in panel._update_label.text()
    assert "Biblioteca de ollama.com: 278 modelos" in panel._library.text()
    assert "sin conexión" not in panel._library.text().lower()


def test_tray_notifies_each_new_ollama_version_once(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QWidget

    from app.desktop import tray as tray_module
    from app.main import app_icon

    ini = str(tmp_path / "bridge.ini")
    monkeypatch.setattr(
        tray_module,
        "QSettings",
        lambda *_a: QSettings(ini, QSettings.Format.IniFormat),
    )
    shown: list[str] = []
    window = QWidget()
    tray = tray_module.AppTray(window, app_icon())
    monkeypatch.setattr(tray, "supportsMessages", lambda: True)
    monkeypatch.setattr(tray, "showMessage", lambda title, text, *a: shown.append(text))
    assert tray.notify_ollama_update("0.40.19", "0.40.21")
    assert not tray.notify_ollama_update("0.40.19", "0.40.21")  # ya avisado
    assert tray.notify_ollama_update("0.40.21", "0.40.22")
    assert len(shown) == 2 and "0.40.21" in shown[0]
    tray.deleteLater()
    window.deleteLater()
