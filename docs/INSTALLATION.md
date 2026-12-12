# Instalación de UNnexor

> 🎬 **¿Prefieres verlo?** El [video de presentación (3:54)](https://github.com/unlessDev/UNnexor/releases/download/v2.1.1/UNnexor-Presentation.mp4)
> muestra la instalación, el emparejamiento de la extensión y el uso de cada función.

## Requisitos

| Componente | Versión mínima | Comprobación |
|---|---|---|
| Sistema | Windows 10/11 x64 · Linux x86_64 (glibc 2.35+: Ubuntu 22.04+, Debian 12+) · macOS 12+ en Apple Silicon | — |
| Python | 3.10+ (solo desarrollo) | `python --version` |
| Ollama | cualquier versión con API HTTP (0.1.x+) | `ollama --version` |
| Un modelo en Ollama | p. ej. `llama3` | `ollama list` |
| Navegador | Chrome, Brave o Edge (Chromium ≥ 110) | — |

Puedes ejecutar `scripts\check_environment.ps1` para un diagnóstico completo.

## Descarga directa (Windows)

> **[⬇ Descargar UNnexor para Windows — instalador `.exe`](https://github.com/unlessDev/UNnexor/releases/latest/download/UNnexor-Setup-Windows-x64.exe)**
>
> Windows 10/11 de 64 bits · no requiere administrador · ~85 MB.
> Otras descargas (ZIP portable, SHA-256, SBOM):
> [última versión](https://github.com/unlessDev/UNnexor/releases/latest).
> ¿Linux o macOS? Ver [Linux](#linux) y [macOS](#macos) más abajo.

1. Descarga y ejecuta el instalador. Como todavía no está firmado
   digitalmente, Windows SmartScreen puede avisar: pulsa **Más información →
   Ejecutar de todas formas**. Puedes comprobar el archivo con
   `Get-FileHash UNnexor-Setup-Windows-x64.exe` y el `SHA256SUMS.txt` de la
   release.
2. Instala [Ollama](https://ollama.com/download) si aún no lo tienes
   (UNnexor lo iniciará cuando lo necesite).
3. Abre **UNnexor** desde el menú Inicio; usa **☰ → Centro de Control → Recomendar
   configuración** → **Aplicar**: propone modelos adecuados a tu equipo y,
   si lo autorizas, los descarga e instala con progreso real.
4. Carga la extensión (sección 4) y emparéjala con el código de 6 dígitos.

## Linux

> **[⬇ Paquete `.deb`](https://github.com/unlessDev/UNnexor/releases/latest/download/UNnexor-Linux-x64.deb)**
> (Debian, Ubuntu, Mint, Pop!_OS…) ·
> **[⬇ `.tar.gz` para cualquier distribución](https://github.com/unlessDev/UNnexor/releases/latest/download/UNnexor-Linux-x64.tar.gz)**

**Con el `.deb`** (se instala en `/opt/unnexor` y en el menú de aplicaciones):

```bash
sudo apt install ./UNnexor-Linux-x64.deb
unnexor            # o ábrelo desde el menú
sudo apt remove unnexor   # para desinstalar
```

**Con el `.tar.gz`** (por usuario, sin sudo, en `~/.local`):

```bash
tar xzf UNnexor-Linux-x64.tar.gz
cd UNnexor-*-linux-x86_64
./install.sh       # ./uninstall.sh para quitarlo (--purge borra tus datos)
```

Instala Ollama con `curl -fsSL https://ollama.com/install.sh | sh`. Tus datos
quedan en `~/.local/share/UNnexor`.

Limitaciones en Linux:

* Los atajos de teclado globales del copiloto no están disponibles; usa el
  botón 🎧 de la ventana principal.
* En sesiones Wayland puras la captura de pantalla puede salir en negro:
  inicia la sesión con X11 o abre UNnexor con `QT_QPA_PLATFORM=xcb unnexor`.
* El audio del sistema se escucha a través de PulseAudio o PipeWire
  (fuente «monitor»).

## macOS

> **[⬇ UNnexor para macOS — `.dmg` (Apple Silicon)](https://github.com/unlessDev/UNnexor/releases/latest/download/UNnexor-macOS-arm64.dmg)**
>
> macOS 12 o posterior en Mac con chip M1 o más nuevo.

1. Abre el `.dmg` y arrastra **UNnexor** a **Aplicaciones**.
2. La primera vez, en Aplicaciones haz **clic derecho → Abrir** y confirma.
   UNnexor aún no está firmado por Apple, por eso macOS lo pregunta. Si dice
   que la app «está dañada», ejecuta
   `xattr -dr com.apple.quarantine /Applications/UNnexor.app`.
3. Instala [Ollama para Mac](https://ollama.com/download/mac).
4. Acepta los permisos cuando los pida: **Micrófono** (copiloto) y
   **Grabación de pantalla** (captura de ejercicios, en Ajustes del Sistema →
   Privacidad y seguridad).

Tus datos quedan en `~/Library/Application Support/UNnexor`.

Limitaciones en macOS:

* macOS no permite grabar el audio del sistema sin un controlador adicional
  (por ejemplo, BlackHole): el copiloto escucha el micrófono.
* Los atajos de teclado globales del copiloto no están disponibles.

Los paquetes de Linux y macOS se generan y prueban en GitHub Actions con
`deployment/unix/build.py` (workflow «Instaladores Linux y macOS»).

## Generar el instalador desde el código

El instalador permite usar UNnexor sin Python ni el entorno de desarrollo.

```powershell
cd <carpeta del repositorio>\local-bridge
.venv\Scripts\python.exe ..\deployment\installer\build.py
```

Requiere Inno Setup 6 instalado (o la variable `ISCC` apuntando a
`ISCC.exe`). El comando compila, prueba el ciclo completo en directorios
temporales y deja el resultado en `release\installer\`:

* `UNnexor-<versión>-win64-setup.exe`
* `SHA256SUMS.txt`
* `build-report.json` y `build.log`

Pasos:

1. Ejecuta el instalador. Es **por usuario**, no pide administrador y
   instala en `%LOCALAPPDATA%\Programs\UNnexor`.
2. Si SmartScreen advierte que no hay firma, comprueba el SHA-256 con
   `SHA256SUMS.txt` antes de continuar. El instalador no está firmado con
   Authenticode.
3. Los datos (ajustes, logs, `.env`, estado de proveedores) se guardan en
   `%LOCALAPPDATA%\UNnexor` (desde 2.1.0; los datos de `%LOCALAPPDATA%\Extdator` se copian en el primer arranque y la carpeta antigua se conserva). Las claves conectadas desde el panel viven en
   el Administrador de credenciales de Windows; las que pongas manualmente
   en `.env` pueden retirarse con `--purge-secrets`.
4. Continúa con el **paso 2** (Ollama) y el **paso 4** (cargar la extensión)
   de esta guía. El paso 1 es solo para desarrollo.

### Desinstalar y limpiar datos

* Desinstala desde **Configuración > Aplicaciones** o desde el menú Inicio.
* Por defecto, tus datos y credenciales se conservan para una futura
  reinstalación.
* Si eliges la **limpieza completa**, el desinstalador ejecuta
  `UNnexor.exe --purge-secrets` y borra `%LOCALAPPDATA%\UNnexor` y, si existe, `%LOCALAPPDATA%\Extdator`.

Para borrar solo credenciales y el token sin desinstalar:

```powershell
& "$env:LOCALAPPDATA\Programs\UNnexor\UNnexor.exe" --purge-secrets
```

El token se regenera en el siguiente arranque y la extensión deberá volver
a emparejarse. Los ajustes no sensibles se conservan.

## 1. Instalar el puente (solo desarrollo)

Abre PowerShell **en la carpeta del proyecto** y ejecuta:

```powershell
cd G:\Proyectos\UNnexor
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

El script:

1. Detecta Python 3.10+ (`py -3` o `python`).
2. Crea el entorno virtual `local-bridge\.venv`.
3. Instala las dependencias (`requirements.txt`).
4. Crea `local-bridge\.env` desde `.env.example`.
5. **Genera el token compartido** y lo guarda en `BRIDGE_TOKEN`.
6. Comprueba si Ollama está instalado, en ejecución y si el modelo
   configurado existe; te indica los comandos exactos si falta algo
   (`ollama pull llama3`).

Si tu política de ejecución lo bloquea: `powershell -ExecutionPolicy Bypass -File ...`
(o ajusta `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`).

## 2. Instalar Ollama (si no lo tienes)

1. Descarga el instalador: <https://ollama.com/download/windows>
2. Tras instalarlo, abre una terminal:
   ```powershell
   ollama pull llama3
   ```
3. Verifica: `curl http://127.0.0.1:11434/api/version`

## 3. Arrancar todo

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Esto:

* valida la configuración,
* comprueba Ollama (solo aviso si no responde),
* arranca el servidor HTTP y el **panel flotante** (esquina inferior
  derecha, siempre visible),
* espera el health check y guarda el PID en `local-bridge\logs\bridge.pid`.

Para detenerlo: `scripts\stop.ps1` (solo mata procesos de *este* proyecto).

## 4. Cargar la extensión

### Chrome

1. Abre `chrome://extensions`.
2. Activa **Modo de desarrollador** (esquina superior derecha).
3. Pulsa **Cargar descomprimida** (*Load unpacked*).
4. Selecciona la carpeta `G:\Proyectos\UNnexor\browser-extension`.
5. Copia el **ID** de la extensión de la tarjeta (p. ej. `abcdefghijklmnop`).

### Brave

Idéntico a Chrome con `brave://extensions`.

### Edge

1. Abre `edge://extensions`.
2. Activa **Modo de desarrollador** (menú lateral izquierdo).
3. Pulsa **Cargar descomprimida**.
4. Selecciona `G:\Proyectos\UNnexor\browser-extension`.
   (Si Edge pregunta "Permitir extensiones de otros orígenes", acepta.)
5. Copia el ID de la tarjeta de la extensión.

### Conectar la extensión con el puente

1. En UNnexor: menú ☰ → **Centro de Control → Extensión y soporte →
   Generar código…**. Aparece un código de 6 dígitos.
2. Clic derecho en el icono de UNnexor del navegador → **Opciones** e
   introduce ese código. La extensión recibe el token y UNnexor registra y
   autoriza automáticamente el ID de la extensión.
3. **Probar conexión** debe mostrar `Conectado (200)`.

No hay que copiar el token ni el ID de la extensión ni editar el `.env`. (La
conexión manual pegando el token sigue disponible en Opciones → «Conexión
manual avanzada».)

## 5. Uso

1. Selecciona texto en cualquier página web.
2. Pulsa el botón ✦ que aparece sobre el inicio de la selección.
3. El toast confirma el envío y la respuesta aparece progresivamente en el
   ventana principal de UNnexor (sin perder el foco del navegador).
4. Rueda del ratón sobre la ventana → desplazamiento sin clic.
5. Botones de la ventana: 📌 siempre visible · ⧉ copiar · ⟲ nueva
   conversación · ✂ capturar una región · 🎧 copiloto en tiempo real ·
   ☰ menú (Centro de Control, opacidad…) · — minimizar · ✕ cerrar.
6. Toda la configuración (modelos, instrucciones, proveedores, copiloto,
   ajustes, extensión) está en **☰ → Centro de Control**.
7. En el primer arranque se abre el **asistente de inicio**: privacidad,
   comprobación de Ollama/modelo y código de emparejamiento. Se puede
   reabrir desde `Centro de Control → Extensión y soporte`.
8. Si algo falla, `Centro de Control → Extensión y soporte → Exportar
   diagnóstico…` guarda un ZIP saneado para
   soporte (sin token, claves, `.env`, historial ni capturas). Revisa su
   contenido antes de compartirlo.

## Modo solo servidor (sin GUI)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -ServerOnly
```

## Auto-verificación headless

```powershell
.\local-bridge\.venv\Scripts\python.exe local-bridge\run.py --check
```

Arranca el servidor, prueba `/health`, `POST /api/selection` y
`POST /api/clear`, imprime el resultado y termina.

En la versión instalada (sin consola):

```powershell
& "$env:LOCALAPPDATA\Programs\UNnexor\UNnexor.exe" --check
```

El resultado se escribe en
`%LOCALAPPDATA%\UNnexor\self-check.json`; el código de salida es 0 si
todo funciona.

## Pruebas

```powershell
.\local-bridge\.venv\Scripts\python.exe -m pytest local-bridge\tests -v
```

La prueba de integración `test_hover_scroll_and_no_activate_integration`
abre brevemente el panel real y verifica con `SendInput` el hover scroll y
la no-activación.
