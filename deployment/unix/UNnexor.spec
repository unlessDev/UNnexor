# -*- mode: python ; coding: utf-8 -*-
"""Especificación PyInstaller one-folder de UNnexor para Linux y macOS.

Uso normal (genera los paquetes, los prueba y escribe el informe):
    python deployment/unix/build.py

En Linux produce la carpeta ``UNnexor/`` con el ejecutable ``UNnexor``; en
macOS además la envuelve en ``UNnexor.app``. La versión se recibe por la
variable UNNEXOR_VERSION para no duplicarla en el repositorio.
"""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

PROJECT_ROOT = Path(SPECPATH).resolve().parents[1]
LOCAL_BRIDGE = PROJECT_ROOT / "local-bridge"
PNG_ICON = LOCAL_BRIDGE / "assets" / "unnexor.png"
IS_MAC = sys.platform == "darwin"
VERSION = os.environ.get("UNNEXOR_VERSION", "0.0.0")

datas = [
    (str(LOCAL_BRIDGE / ".env.example"), "."),
    (str(LOCAL_BRIDGE / "assets" / "unnexor.ico"), "assets"),
    (str(PNG_ICON), "assets"),
    (str(LOCAL_BRIDGE / "assets" / "unnexor-x.svg"), "assets"),
]
datas += collect_data_files("certifi")
# Copiloto: modelo Silero VAD de faster-whisper y cabeceras cffi de SoundCard.
datas += collect_data_files("faster_whisper")
datas += collect_data_files("soundcard")
# Respuestas: fórmulas (ziamath) y resaltado de código (Pygments).
datas += collect_data_files("ziamath")
datas += collect_data_files("ziafont")
datas += collect_data_files("latex2mathml")
binaries = collect_dynamic_libs("ctranslate2")

hiddenimports = (
    collect_submodules("app")
    + collect_submodules("pygments.lexers")
    + collect_submodules("pygments.styles")
    + collect_submodules("pygments.formatters")
    + collect_submodules("ziamath")
    + collect_submodules("ziafont")
    + collect_submodules("latex2mathml")
) + [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "anyio._backends._asyncio",
    "keyring.backends.macOS" if IS_MAC else "keyring.backends.SecretService",
    "soundcard",
    "faster_whisper",
    "faster_whisper.utils",
    "ctranslate2",
    "av",
    "pypdf",
    "tokenizers",
]

# Igual que en Windows: sin OCR pesado, sin motor web y solo Qt Widgets.
excludes = [
    "tkinter",
    "pytest",
    "black",
    "pix2text",
    "rapidocr",
    "torch",
    "torchvision",
    "cv2",
    "matplotlib",
    "IPython",
    "notebook",
    "jupyter",
    "PIL",
    "scipy",
    "pandas",
    "sympy",
    "sklearn",
    "transformers",
    "optimum",
    "onnx",
    "polars",
    "pyarrow",
    "seaborn",
    "ultralytics",
    "wandb",
    "tensorflow",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtNetwork",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
]

a = Analysis(
    [str(LOCAL_BRIDGE / "run.py")],
    pathex=[str(LOCAL_BRIDGE)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="UNnexor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(PNG_ICON) if IS_MAC else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="UNnexor",
)

if IS_MAC:
    app = BUNDLE(
        coll,
        name="UNnexor.app",
        icon=str(PNG_ICON),
        bundle_identifier="ar.com.unlessdev.unnexor",
        version=VERSION,
        info_plist={
            "CFBundleName": "UNnexor",
            "CFBundleDisplayName": "UNnexor",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHumanReadableCopyright": "© unlessDev · Apache-2.0",
            "LSMinimumSystemVersion": "12.0",
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription": (
                "UNnexor escucha el micrófono solo durante una sesión del "
                "copiloto en tiempo real que inicies tú."
            ),
        },
    )
