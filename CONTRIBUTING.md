# Contribuir a UNnexor

## Requisitos

- Windows 10/11.
- Python 3.10+.
- Git y, opcionalmente, GitHub CLI.
- Ollama para pruebas de integración reales (las pruebas unitarias usan
  transportes simulados).

## Puesta en marcha

```powershell
git clone https://github.com/unlessDev/UNnexor.git
cd UNnexor
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Las pruebas:

```powershell
cd local-bridge
.venv\Scripts\python.exe -m pytest tests -q
```

Calidad (lo mismo que ejecuta la CI; configuración en
`local-bridge/pyproject.toml`):

```powershell
cd local-bridge
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m black --check . ..\deployment
.venv\Scripts\python.exe -m ruff check . ..\deployment
.venv\Scripts\python.exe -m mypy
```

- Black da formato; Ruff revisa errores, imports y simplificaciones.
- Mypy verifica `app/`; los paquetes del copiloto (`app.audio`, `app.stt`,
  `app.copilot`, `app.knowledge`, `app.routing`) exigen anotaciones
  completas. El código nuevo usa `list[str]`/`X | None`.

## Ramas y commits

- `main`: estable, solo releases y merges revisados.
- `develop`: integración.
- `feature/<tema>`, `fix/<tema>`, `docs/<tema>`, `security/<tema>`.
- Commits con Conventional Commits: `feat:`, `fix:`, `refactor:`, `docs:`,
  `test:`, `build:`, `ci:`, `chore:`, `perf:`, `security:`.

Cada PR debe indicar objetivo, cambios, pruebas ejecutadas, riesgos y
documentación actualizada. No se fusiona con fallos críticos.

## Cómo contribuir paso a paso (ramas protegidas)

`main` y `develop` están **protegidas** en GitHub: nadie puede hacer
`git push` directo a ellas, reescribir su historia (*force push*) ni
borrarlas. Todo cambio entra por una **Pull Request** que debe pasar la CI.

1. **Haz un fork** del repositorio (botón *Fork* en GitHub) si no eres
   colaborador; los colaboradores pueden crear ramas en el propio repo.
2. Clona tu fork y crea una rama desde `develop`:
   ```powershell
   git clone https://github.com/<tu-usuario>/UNnexor.git
   cd UNnexor
   git checkout develop
   git checkout -b feature/mi-mejora
   ```
3. Haz tus cambios con pruebas y pasa las puertas de calidad (sección
   anterior). Comprueba el **código de salida** de pytest, no solo el resumen.
4. Sube tu rama y abre la PR **hacia `develop`** (nunca hacia `main`):
   ```powershell
   git push -u origin feature/mi-mejora
   gh pr create --base develop --fill
   ```
5. La CI ejecuta dos comprobaciones obligatorias: **Pruebas** y
   **Empaquetar y verificar**. Si alguna falla, el botón *Merge* queda
   bloqueado; corrige y vuelve a subir a la misma rama (la PR se actualiza).
6. Responde a los comentarios de revisión: todas las conversaciones deben
   quedar **resueltas** antes de fusionar.
7. El mantenedor fusiona la PR en `develop`. Las versiones se publican con
   una PR `develop` → `main` (que además exige estar al día con `main`),
   seguida de la etiqueta `vX.Y.Z` y la release en GitHub.

Reglas configuradas (Settings → Branches):

| Regla | `main` | `develop` |
|---|---|---|
| Cambios solo mediante Pull Request | sí | sí |
| Comprobaciones obligatorias: *Pruebas* y *Empaquetar y verificar* | sí | sí |
| La rama de la PR debe estar al día con la base antes de fusionar | sí | no |
| Conversaciones de revisión resueltas | sí | sí |
| Aprobaciones requeridas | 0 (el mantenedor revisa y fusiona) | 0 |
| *Force push* y borrado | bloqueados | bloqueados |
| El administrador puede saltarse las reglas en una emergencia | sí | sí |

`.github/CODEOWNERS` asigna automáticamente al mantenedor como revisor de
cada PR.

## Reglas técnicas

- No introduzcas secretos, `.env` reales, claves, capturas personales ni
  artefactos de build en el repositorio.
- Mantén el backend en `127.0.0.1`; no añadas endpoints sin autenticación.
- Las claves API solo en el keyring.
- Añade o actualiza pruebas para cada cambio funcional.
- Actualiza `ARCHITECTURE.md` y `CHANGELOG.md` cuando corresponda.
- No cambies la licencia principal, la visibilidad ni las protecciones de
  GitHub sin autorización del propietario.
- No descargues modelos ni pesos OCR sin consentimiento.

## Reportes

Usa las plantillas de issue del repositorio. Para vulnerabilidades, sigue
`SECURITY.md`.
