"""Genera y prueba los instaladores de UNnexor para Linux y macOS.

Uso (en el sistema de destino; la CI lo hace en GitHub Actions):
    python deployment/unix/build.py
    python deployment/unix/build.py --skip-smoke

Linux (x86_64), en ``release/linux/``:
  * ``unnexor_<versión>_amd64.deb`` y la copia ``UNnexor-Linux-x64.deb``
    (Debian, Ubuntu, Mint, Pop!_OS…; se instala en /opt/unnexor).
  * ``UNnexor-<versión>-linux-x86_64.tar.gz`` y la copia
    ``UNnexor-Linux-x64.tar.gz`` con ``install.sh`` (cualquier distribución,
    por usuario y sin sudo, en ~/.local).

macOS (Apple Silicon), en ``release/macos/``:
  * ``UNnexor-<versión>-macos-arm64.dmg`` y la copia ``UNnexor-macOS-arm64.dmg``
    con ``UNnexor.app`` y el acceso a Aplicaciones. Sin firma de Apple.

En ambos casos: ``SHA256SUMS.txt``, ``build-report.json`` y ``build.log``.
Las pruebas reutilizan las de Windows: ``--check`` con datos aislados, GUI
offscreen y, además, una instalación real del paquete en una carpeta temporal.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from importlib.metadata import version as package_version
from pathlib import Path
from types import ModuleType
from typing import Dict, cast

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_BRIDGE = PROJECT_ROOT / "local-bridge"
SPEC_FILE = PROJECT_ROOT / "deployment" / "unix" / "UNnexor.spec"
ICON_PNG = LOCAL_BRIDGE / "assets" / "unnexor.png"
IS_MAC = sys.platform == "darwin"
PLATFORM = "macos" if IS_MAC else "linux"
DIST_ROOT = PROJECT_ROOT / "release" / PLATFORM
WORK_ROOT = PROJECT_ROOT / "build" / PLATFORM
MAINTAINER = "unlessDev <unlessDev@users.noreply.github.com>"
HOMEPAGE = "https://github.com/unlessDev/UNnexor"
DESCRIPTION = "Asistente de IA local con Ollama"

# Bibliotecas del sistema que necesita el plugin xcb de Qt 6 (el resto
# viaja dentro del paquete) y PulseAudio/PipeWire para el copiloto.
DEB_DEPENDS = ", ".join(
    [
        "libc6 (>= 2.35)",
        "libegl1",
        "libgl1",
        "libfontconfig1",
        "libdbus-1-3",
        "libglib2.0-0",
        "libxkbcommon-x11-0",
        "libxcb-cursor0",
        "libxcb-icccm4",
        "libxcb-image0",
        "libxcb-keysyms1",
        "libxcb-randr0",
        "libxcb-render-util0",
        "libxcb-shape0",
        "libxcb-xinerama0",
        "libxcb-xkb1",
        "libpulse0",
    ]
)


def _windows_helpers() -> ModuleType:
    """Pruebas de humo compartidas con ``deployment/windows/build.py``."""
    path = PROJECT_ROOT / "deployment" / "windows" / "build.py"
    spec = importlib.util.spec_from_file_location("unnexor_windows_build", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"No se pudo cargar {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HELPERS = _windows_helpers()
app_version = HELPERS.app_version


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _folder_size(folder: Path) -> int:
    return sum(
        path.stat().st_size
        for path in folder.rglob("*")
        if path.is_file() and not path.is_symlink()
    )


def _run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,  # type: ignore[call-overload]
    )
    if result.returncode != 0:
        tail = "\n".join((result.stderr or result.stdout or "").splitlines()[-30:])
        raise RuntimeError(f"{command[0]} falló (exit={result.returncode}):\n{tail}")
    return result


def run_pyinstaller(version: str) -> str:
    env = os.environ.copy()
    env["UNNEXOR_VERSION"] = version
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(DIST_ROOT),
        "--workpath",
        str(WORK_ROOT / "pyinstaller"),
        str(SPEC_FILE),
    ]
    result = subprocess.run(
        command,
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=1800,
    )
    log = (result.stdout or "") + "\n" + (result.stderr or "")
    (DIST_ROOT / "build.log").write_text(log, encoding="utf-8")
    if result.returncode != 0:
        tail = "\n".join((result.stderr or result.stdout or "").splitlines()[-40:])
        raise RuntimeError(f"PyInstaller falló (exit={result.returncode}):\n{tail}")
    return log


# --------------------------------------------------------------------------
# Linux
# --------------------------------------------------------------------------


def desktop_entry(exec_path: str, icon: str = "unnexor") -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=UNnexor\n"
        "GenericName=Asistente de IA local\n"
        f"Comment={DESCRIPTION} · by unlessDev\n"
        f'Exec="{exec_path}"\n'
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=Utility;Office;\n"
        "Keywords=IA;AI;Ollama;asistente;copiloto;\n"
        "StartupWMClass=UNnexor\n"
    )


INSTALL_SH = """#!/bin/sh
# Instala UNnexor para el usuario actual (sin sudo).
#   Programa:  ~/.local/share/unnexor-app
#   Comando:   ~/.local/bin/unnexor
#   Menú:      ~/.local/share/applications/unnexor.desktop
# Tus datos (configuración, perfiles, registros) quedan en
# ~/.local/share/UNnexor y no se tocan al reinstalar.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_DIR="$DATA/unnexor-app"
BIN_DIR="$HOME/.local/bin"
ICON_DIR="$DATA/icons/hicolor/256x256/apps"

if [ ! -x "$HERE/UNnexor/UNnexor" ]; then
    echo "No se encontró UNnexor/UNnexor junto a este script." >&2
    exit 1
fi
mkdir -p "$BIN_DIR" "$DATA/applications" "$ICON_DIR"
rm -rf "$APP_DIR.new"
cp -R "$HERE/UNnexor" "$APP_DIR.new"
rm -rf "$APP_DIR"
mv "$APP_DIR.new" "$APP_DIR"
ln -sf "$APP_DIR/UNnexor" "$BIN_DIR/unnexor"
cp "$HERE/unnexor.png" "$ICON_DIR/unnexor.png"
sed "s|@EXEC@|$APP_DIR/UNnexor|" "$HERE/unnexor.desktop.in" \\
    > "$DATA/applications/unnexor.desktop"
chmod 0644 "$DATA/applications/unnexor.desktop"
command -v update-desktop-database >/dev/null 2>&1 \\
    && update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 \\
    && gtk-update-icon-cache -q "$DATA/icons/hicolor" >/dev/null 2>&1 || true

echo "UNnexor quedó instalado. Ábrelo desde el menú de aplicaciones o con: unnexor"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) echo "Nota: agrega $BIN_DIR a tu PATH para usar el comando 'unnexor'." ;;
esac
"""

UNINSTALL_SH = """#!/bin/sh
# Desinstala UNnexor del usuario actual. Con --purge borra también tus datos
# (~/.local/share/UNnexor: configuración, perfiles y registros).
set -eu
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/unnexor-app"
rm -f "$HOME/.local/bin/unnexor" "$DATA/applications/unnexor.desktop" \\
    "$DATA/icons/hicolor/256x256/apps/unnexor.png"
if [ "${1:-}" = "--purge" ]; then
    rm -rf "$DATA/UNnexor"
    echo "UNnexor y sus datos fueron eliminados."
else
    echo "UNnexor fue desinstalado. Tus datos siguen en $DATA/UNnexor"
    echo "(usa --purge para borrarlos)."
fi
"""

LINUX_README = """UNnexor {version} para Linux (x86_64) · by unlessDev
=====================================================

Instalación por usuario (sin sudo):
    ./install.sh
Desinstalar:
    ./uninstall.sh            (conserva tus datos)
    ./uninstall.sh --purge    (borra también tus datos)

En Debian, Ubuntu y derivadas también puedes usar el paquete .deb:
    sudo apt install ./UNnexor-Linux-x64.deb

Requisitos: Ollama (https://ollama.com/download/linux), escritorio X11 o
Wayland con XWayland y PulseAudio o PipeWire para el copiloto.

Limitaciones en Linux:
  * Los atajos de teclado globales del copiloto no están disponibles
    (usa el botón de auriculares de la ventana principal).
  * En Wayland puro la captura de pantalla puede salir en negro; inicia
    la sesión con X11 o ejecuta con QT_QPA_PLATFORM=xcb.

Más información: {homepage}
"""


def _tar_filter(info: tarfile.TarInfo) -> tarfile.TarInfo:
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    name = info.name.rsplit("/", 1)[-1]
    if info.isfile() and name in {"install.sh", "uninstall.sh"}:
        info.mode = 0o755
    return info


def build_tarball(app_dir: Path, version: str) -> Path:
    stem = f"UNnexor-{version}-linux-x86_64"
    staging = WORK_ROOT / "tarball" / stem
    if staging.parent.exists():
        shutil.rmtree(staging.parent)
    staging.mkdir(parents=True)
    shutil.copytree(app_dir, staging / "UNnexor", symlinks=True)
    (staging / "install.sh").write_text(INSTALL_SH, encoding="utf-8")
    (staging / "uninstall.sh").write_text(UNINSTALL_SH, encoding="utf-8")
    (staging / "unnexor.desktop.in").write_text(
        desktop_entry("@EXEC@"), encoding="utf-8"
    )
    shutil.copy2(ICON_PNG, staging / "unnexor.png")
    (staging / "LEEME.txt").write_text(
        LINUX_README.format(version=version, homepage=HOMEPAGE), encoding="utf-8"
    )
    for script in ("install.sh", "uninstall.sh"):
        path = staging / script
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    target = DIST_ROOT / f"{stem}.tar.gz"
    with tarfile.open(target, "w:gz") as archive:
        archive.add(staging, arcname=stem, filter=_tar_filter)
    return target


def build_deb(app_dir: Path, version: str) -> Path:
    if shutil.which("dpkg-deb") is None:
        raise RuntimeError("Falta dpkg-deb (paquete dpkg) para generar el .deb")
    root = WORK_ROOT / "deb" / "root"
    if root.parent.exists():
        shutil.rmtree(root.parent)
    (root / "DEBIAN").mkdir(parents=True)
    shutil.copytree(app_dir, root / "opt" / "unnexor", symlinks=True)
    (root / "usr" / "bin").mkdir(parents=True)
    os.symlink("/opt/unnexor/UNnexor", root / "usr" / "bin" / "unnexor")
    applications = root / "usr" / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / "unnexor.desktop").write_text(
        desktop_entry("/opt/unnexor/UNnexor"), encoding="utf-8"
    )
    icons = root / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    icons.mkdir(parents=True)
    shutil.copy2(ICON_PNG, icons / "unnexor.png")
    docs = root / "usr" / "share" / "doc" / "unnexor"
    docs.mkdir(parents=True)
    shutil.copy2(PROJECT_ROOT / "LICENSE", docs / "copyright")

    installed_kb = max(1, _folder_size(root) // 1024)
    control = (
        "Package: unnexor\n"
        f"Version: {version}\n"
        "Section: utils\n"
        "Priority: optional\n"
        "Architecture: amd64\n"
        f"Maintainer: {MAINTAINER}\n"
        f"Installed-Size: {installed_kb}\n"
        f"Depends: {DEB_DEPENDS}\n"
        "Recommends: pulseaudio-utils | pipewire-pulse\n"
        f"Homepage: {HOMEPAGE}\n"
        f"Description: {DESCRIPTION}\n"
        " UNnexor conecta tu navegador con modelos de IA que corren en tu equipo\n"
        " (Ollama): respuestas sobre el texto seleccionado, capturas de pantalla\n"
        " y un copiloto de conversación y traducción en tiempo real.\n"
    )
    (root / "DEBIAN" / "control").write_text(control, encoding="utf-8")
    postinst = (
        "#!/bin/sh\nset -e\n"
        "command -v update-desktop-database >/dev/null 2>&1 && "
        "update-desktop-database -q /usr/share/applications || true\n"
        "command -v gtk-update-icon-cache >/dev/null 2>&1 && "
        "gtk-update-icon-cache -q /usr/share/icons/hicolor || true\n"
    )
    for script in ("postinst", "postrm"):
        path = root / "DEBIAN" / script
        path.write_text(postinst, encoding="utf-8")
        path.chmod(0o755)
    for path in root.rglob("*"):
        if path.is_dir() and not path.is_symlink():
            path.chmod(0o755)
    target = DIST_ROOT / f"unnexor_{version}_amd64.deb"
    _run(
        [
            "dpkg-deb",
            "--root-owner-group",
            "-Zxz",
            "--build",
            str(root),
            str(target),
        ]
    )
    return target


def check_deb(deb: Path) -> Dict[str, object]:
    info = _run(["dpkg-deb", "--info", str(deb)]).stdout
    contents = _run(["dpkg-deb", "--contents", str(deb)]).stdout
    required = (
        "./opt/unnexor/UNnexor",
        "./usr/bin/unnexor",
        "./usr/share/applications/unnexor.desktop",
        "./usr/share/icons/hicolor/256x256/apps/unnexor.png",
    )
    missing = [name for name in required if name not in contents]
    if missing or "Package: unnexor" not in info:
        raise RuntimeError(f"El .deb está incompleto: faltan {missing}")
    return {"ok": True, "entries": contents.count("\n")}


def test_tarball_install(tarball: Path) -> Dict[str, object]:
    """Instala el .tar.gz con install.sh en un HOME temporal y lo prueba."""
    with tempfile.TemporaryDirectory(prefix="unnexor-tar-") as tmp:
        home = Path(tmp) / "home"
        home.mkdir()
        with tarfile.open(tarball) as archive:
            archive.extractall(tmp, filter="tar")
        folder = next(p for p in Path(tmp).iterdir() if p.name.startswith("UNnexor-"))
        env = {
            "HOME": str(home),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        }
        _run(["sh", str(folder / "install.sh")], env=env, timeout=300)
        data = home / ".local" / "share"
        exe = data / "unnexor-app" / "UNnexor"
        link = home / ".local" / "bin" / "unnexor"
        desktop = data / "applications" / "unnexor.desktop"
        for path in (exe, link, desktop):
            if not path.exists():
                raise RuntimeError(f"install.sh no creó {path}")
        if str(exe) not in desktop.read_text(encoding="utf-8"):
            raise RuntimeError("El acceso del menú no apunta al programa instalado")
        check = HELPERS.smoke_test(link)
        _run(["sh", str(folder / "uninstall.sh")], env=env, timeout=120)
        if exe.exists() or link.exists() or desktop.exists():
            raise RuntimeError("uninstall.sh dejó archivos del programa")
        return {"ok": True, "installed_check": check}


def build_linux(version: str, skip_smoke: bool) -> Dict[str, object]:
    app_dir = DIST_ROOT / "UNnexor"
    exe = app_dir / "UNnexor"
    if not exe.is_file():
        raise RuntimeError(f"PyInstaller no generó {exe}")
    report: Dict[str, object] = {}
    if not skip_smoke:
        report["smoke"] = HELPERS.smoke_test(exe)
        report["gui_smoke"] = HELPERS.gui_smoke(exe)
    tarball = build_tarball(app_dir, version)
    deb = build_deb(app_dir, version)
    report["deb_check"] = check_deb(deb)
    if not skip_smoke:
        report["tarball_install"] = test_tarball_install(tarball)
    fixed = {
        tarball: DIST_ROOT / "UNnexor-Linux-x64.tar.gz",
        deb: DIST_ROOT / "UNnexor-Linux-x64.deb",
    }
    for source, alias in fixed.items():
        shutil.copy2(source, alias)
    report["packages"] = [p.name for p in (*fixed.keys(), *fixed.values())]
    return report


# --------------------------------------------------------------------------
# macOS
# --------------------------------------------------------------------------

MAC_README = """UNnexor {version} para macOS (Apple Silicon) · by unlessDev

1. Arrastra UNnexor a la carpeta Aplicaciones.
2. La primera vez, abre Aplicaciones, haz clic derecho (o Control+clic)
   sobre UNnexor y elige «Abrir»; confirma con «Abrir». UNnexor no está
   firmado por Apple (es software libre), por eso macOS lo pregunta.
   Si macOS dice que «está dañado», ejecuta en Terminal:
       xattr -dr com.apple.quarantine /Applications/UNnexor.app
3. Instala Ollama desde https://ollama.com/download/mac

Permisos que puede pedir macOS:
  * Micrófono: para el copiloto en tiempo real.
  * Grabación de pantalla: para la captura de ejercicios (Ajustes del
    Sistema → Privacidad y seguridad → Grabación de pantalla).

Limitaciones en macOS:
  * macOS no permite grabar el audio del sistema sin un controlador
    adicional (por ejemplo, BlackHole); el copiloto usa el micrófono.
  * Los atajos de teclado globales del copiloto no están disponibles.

Tus datos quedan en ~/Library/Application Support/UNnexor.
Más información: {homepage}
"""


def build_dmg(app_bundle: Path, version: str) -> Path:
    arch = platform.machine() or "arm64"
    staging = WORK_ROOT / "dmg" / "UNnexor"
    if staging.parent.exists():
        shutil.rmtree(staging.parent)
    staging.mkdir(parents=True)
    _run(["ditto", str(app_bundle), str(staging / "UNnexor.app")])
    os.symlink("/Applications", staging / "Aplicaciones")
    (staging / "LEEME.txt").write_text(
        MAC_README.format(version=version, homepage=HOMEPAGE), encoding="utf-8"
    )
    target = DIST_ROOT / f"UNnexor-{version}-macos-{arch}.dmg"
    _run(
        [
            "hdiutil",
            "create",
            "-volname",
            f"UNnexor {version}",
            "-srcfolder",
            str(staging),
            "-fs",
            "HFS+",
            "-format",
            "UDZO",
            "-ov",
            str(target),
        ],
        timeout=900,
    )
    return target


def test_dmg(dmg: Path) -> Dict[str, object]:
    """Monta el DMG, copia la app a una carpeta temporal y la prueba."""
    with tempfile.TemporaryDirectory(prefix="unnexor-dmg-") as tmp:
        mount = Path(tmp) / "mnt"
        mount.mkdir()
        _run(
            [
                "hdiutil",
                "attach",
                str(dmg),
                "-nobrowse",
                "-readonly",
                "-mountpoint",
                str(mount),
            ],
            timeout=300,
        )
        try:
            bundle = mount / "UNnexor.app"
            if not (mount / "Aplicaciones").is_symlink():
                raise RuntimeError("El DMG no incluye el acceso a Aplicaciones")
            installed = Path(tmp) / "Applications" / "UNnexor.app"
            installed.parent.mkdir()
            _run(["ditto", str(bundle), str(installed)])
        finally:
            subprocess.run(
                ["hdiutil", "detach", str(mount), "-force"],
                capture_output=True,
                check=False,
            )
        verify = subprocess.run(
            ["codesign", "--verify", "--deep", "--strict", str(installed)],
            capture_output=True,
            text=True,
            check=False,
        )
        check = HELPERS.smoke_test(installed / "Contents" / "MacOS" / "UNnexor")
        return {
            "ok": True,
            "installed_check": check,
            "codesign_adhoc_valid": verify.returncode == 0,
        }


def build_macos(version: str, skip_smoke: bool) -> Dict[str, object]:
    bundle = DIST_ROOT / "UNnexor.app"
    exe = bundle / "Contents" / "MacOS" / "UNnexor"
    if not exe.is_file():
        raise RuntimeError(f"PyInstaller no generó {exe}")
    report: Dict[str, object] = {}
    if not skip_smoke:
        report["smoke"] = HELPERS.smoke_test(exe)
        report["gui_smoke"] = HELPERS.gui_smoke(exe)
    dmg = build_dmg(bundle, version)
    if not skip_smoke:
        report["dmg_install"] = test_dmg(dmg)
    alias = DIST_ROOT / f"UNnexor-macOS-{platform.machine() or 'arm64'}.dmg"
    shutil.copy2(dmg, alias)
    report["packages"] = [dmg.name, alias.name]
    return report


# --------------------------------------------------------------------------


def write_checksums(names: list[str]) -> Path:
    lines = [f"{_sha256(DIST_ROOT / name)}  {name}" for name in sorted(names)]
    target = DIST_ROOT / "SHA256SUMS.txt"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def build(*, skip_smoke: bool = False) -> Dict[str, object]:
    if sys.platform not in ("darwin", "linux"):
        raise SystemExit("Este script genera los paquetes de Linux y macOS.")
    version = app_version()
    if DIST_ROOT.exists():
        shutil.rmtree(DIST_ROOT)
    DIST_ROOT.mkdir(parents=True)
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    run_pyinstaller(version)
    seconds = round(time.monotonic() - started, 1)
    if IS_MAC:
        details = build_macos(version, skip_smoke)
    else:
        details = build_linux(version, skip_smoke)
    raw_packages = cast("list[object]", details.pop("packages", []))
    packages = [str(name) for name in raw_packages]
    write_checksums(packages)
    report: Dict[str, object] = {
        "ok": True,
        "platform": PLATFORM,
        "arch": platform.machine(),
        "version": version,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "pyinstaller": package_version("pyinstaller"),
        "pyinstaller_seconds": seconds,
        "packages": {
            name: {
                "bytes": (DIST_ROOT / name).stat().st_size,
                "sha256": _sha256(DIST_ROOT / name),
            }
            for name in packages
        },
        "smoke_skipped": skip_smoke,
        **details,
    }
    (DIST_ROOT / "build-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--skip-smoke", action="store_true", help="No ejecutar las pruebas."
    )
    args = parser.parse_args()
    try:
        report = build(skip_smoke=args.skip_smoke)
    except Exception as exc:
        DIST_ROOT.mkdir(parents=True, exist_ok=True)
        (DIST_ROOT / "build-report.json").write_text(
            json.dumps({"ok": False, "error": str(exc)}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report["packages"], indent=2))
    print(f"Paquetes en {DIST_ROOT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
