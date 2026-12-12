# Estado del copiloto en tiempo real

Registro de avance del programa por etapas (prompt maestro del
2026-11-24). Solo refleja lo comprobado: cada fila indica cómo se validó.
Diseño: [ADR-0005](adr/0005-realtime-copilot-architecture.md).

Leyenda: ✅ implementado y probado · 🧪 implementado, pendiente de
validación real · 🟡 parcial · ⏳ pendiente · ⛔ no viable (motivo).

## Etapas

| Etapa | Estado | Evidencia |
|---|---|---|
| 1–2 Auditoría y documentación inicial | ✅ | `docs/AUDIT_2026-11-19.md`, PR #1 |
| 3 Diseño de arquitectura del copiloto | ✅ | ADR-0005 |
| 4 Estabilización + calidad (Black/Ruff/Mypy en CI) | ✅ | PR #9: 3 bugs reales corregidos con regresión |
| 5 Captura y segmentación de audio | ✅ | ver abajo |
| 6 Reconocimiento de voz | ✅ | ver abajo y `docs/SPEECH.md` |
| 7 Catálogo de proveedores | ✅ | ver abajo |
| 8 Compatibilidad de modelos y hardware | ✅ | ver abajo |
| 9 Model Router | ✅ | ver abajo |
| 10 Perfiles y base de conocimiento (RAG) | ✅ | ver abajo |
| 11 Asistencia en conversaciones | ✅ | Núcleo + interfaz probados en vivo |
| 12 Traducción en tiempo real | ✅ | Núcleo real + interfaz (pruebas offscreen) |
| 13 Desafíos en pantalla | 🟡 | Núcleo real; captura en la interfaz sin prueba manual de selección de región |
| 14 Interfaz y experiencia | ✅ | ver abajo |
| 17 Distribución (EXE + instalador con el copiloto) | ✅ | Build + smoke + GUI offscreen + instalador con ciclo completo (2026-11-25) |
| 15, 16, 18–20 Seguridad, pruebas integrales, extensión, CI, auditoría final | ⏳ | |

## Etapa 5 — Captura y segmentación de audio

| Capacidad | Estado | Cómo se validó |
|---|---|---|
| Audio del sistema (WASAPI loopback) | ✅ | `scripts/audio_e2e.py --loopback`: locución TTS reproducida por los altavoces y capturada; 3 intervenciones, 0 bloques perdidos (2026-11-24, M-Audio M-Track) |
| Micrófono independiente | ✅ | Sonda en hilo de trabajo con Logitech StreamCam / M-Track; pruebas con backend simulado |
| Sistema + micrófono simultáneos | 🟡 | Pipeline probado con dos fuentes simuladas; falta prueba con ambas fuentes reales a la vez |
| Selección y validación de dispositivos | 🟡 | `SoundCardBackend.list_devices()` verificado (4 dispositivos); falta la interfaz |
| Remuestreo a 16 kHz y mezcla a mono | ✅ | Pruebas de frecuencia, longitud, continuidad entre bloques y anti-aliasing |
| VAD Silero v6 (sin descargas) + respaldo por energía | ✅ | Locución real segmentada igual con ambos VAD |
| Segmentos provisionales/finales, corte de monólogos, descarte de ruidos | ✅ | `tests/test_audio.py` |
| Reconexión y liberación de dispositivos | ✅ | Backend simulado: reconexión, reintentos agotados, pausa, cierre |
| Empaquetado de SoundCard en el EXE | ⏳ | Validar en la etapa 17 (archivos `.h` de cffi) |

Limitaciones conocidas: SoundCard emite "data discontinuity" al abrir el
loopback sin reproducción (se filtra ese aviso); en Windows 8 SoundCard usa
STA (no probado).

## Etapa 6 — Reconocimiento de voz

| Capacidad | Estado | Cómo se validó |
|---|---|---|
| Whisper local (faster-whisper base/small, CPU int8) | ✅ | Benchmark con locución TTS: WER 6,8 % (solo "15%"), 1,03 / 3,48 s por intervención |
| Whisper local en GPU NVIDIA (CUDA float16) | 🧪 | Implementado con retorno automático a CPU; sin GPU NVIDIA para probar |
| Modelos medium / large-v3-turbo / large-v3 | 🧪 | Catálogo y descarga implementados; no descargados (no autorizado) |
| Groq whisper-large-v3-turbo | ✅ | 4 peticiones reales: 0,47 s de media, confianza 0,82–0,97 |
| Groq whisper-large-v3 | 🧪 | Mismo adaptador; no probado con petición real |
| OpenAI gpt-transcribe / whisper-1 | 🧪 | Adaptador probado con respuestas simuladas; sin clave de OpenAI |
| Deepgram nova-3 (pregrabado por fragmentos) | 🧪 | Adaptador probado con respuestas simuladas; sin clave de Deepgram |
| Streaming nativo (Deepgram WS, OpenAI Realtime) | ⏳ | No integrado; documentado |
| Texto provisional + confirmado en vivo | ✅ | Loopback + base: 7 provisionales, 3 finales correctos, 1,3–2,0 s de retraso |
| Recomendación por hardware | ✅ | Pruebas + ejecución sobre el hardware real detectado |
| Filtro de alucinaciones y bucles | ✅ | Pruebas unitarias y silencio real con Whisper base |
| Variantes regionales del español | 🟡 | Solo voz TTS es-MX; falta voz humana de distintas regiones |

## Etapas 7 y 9 — Catálogo de proveedores y Model Router

| Capacidad | Estado | Cómo se validó |
|---|---|---|
| Niveles de acceso estructurados y estados honestos | ✅ | Pruebas; diálogo agrupado por nivel |
| Groq (chat) a través del router y el ejecutor | ✅ | 1 petición real: `openai/gpt-oss-20b`, 27 fragmentos, 0,43 s |
| Anthropic (adaptador nativo) | 🧪 | Respuestas simuladas (SSE, errores, paginación); sin clave real |
| Deepgram: validación de clave sin coste | 🧪 | Simulado; sin clave real |
| Consentimientos remote_data / costs / documents | ✅ | Pruebas de persistencia y del router |
| Historial de uso y límites informados | ✅ | Pruebas + registro real tras la petición a Groq |
| Router: solo local por defecto, estrategias, fijación, explicación | ✅ | `tests/test_routing.py` |
| Alternativas sin cambios silenciosos; sin cambio tras emitir texto | ✅ | `tests/test_routing.py` |
| Candidatos de Ollama con capacidades reales | 🧪 | Ollama simulado; validar con Ollama en marcha en la etapa 11 |
| Interfaz del catálogo/consentimientos en el copiloto | ⏳ | Etapa 14 |

## Etapa 10 — Perfiles y base de conocimiento

| Capacidad | Estado | Cómo se validó |
|---|---|---|
| Perfiles (rol, experiencia, objetivo, tono, detalle, glosario) | ✅ | Pruebas de persistencia y validación |
| TXT / Markdown / DOCX / PDF | ✅ | Pruebas con archivos reales generados (PDF estándar, DOCX con estilos) |
| Rechazo de PDF cifrado, binarios, bombas ZIP, formatos no admitidos | ✅ | Pruebas |
| BM25 sin modelos | ✅ | Pruebas |
| Embeddings con Ollama (`nomic-embed-text`) + búsqueda híbrida | ✅ | Prueba real: 4 notas, recupera por significado sin palabras en común |
| Fuentes citables en el contexto | ✅ | Pruebas |
| Gestión desde la interfaz (añadir, eliminar, reindexar) | ⏳ | Etapa 14 |
| PDF escaneados | ⏳ | Requiere OCR; hoy se informa "no se encontró texto" |

## Etapa 11 — Asistencia en conversaciones (núcleo)

| Capacidad | Estado | Cómo se validó |
|---|---|---|
| Detección automática de preguntas (sin "¿?") y descarte de saludos | ✅ | Pruebas + en vivo: "Buenos días, gracias por venir." ignorado, la pregunta detectada |
| No responder por fragmento (turnos por pausa) ni repetir | ✅ | Pruebas |
| Respuesta contextual con perfil y documentos citados | ✅ | Pruebas + en vivo con qwen3:8b |
| Honestidad: sin inventar experiencias, `[completar: …]` | ✅ | En vivo: la respuesta marcó el resultado a completar |
| Pregunta manual, otra respuesta, ampliar, útil, cancelar | ✅ | Pruebas |
| Datos personales solo en local salvo permiso del perfil | ✅ | Pruebas |
| Latencia | ✅ | Pregunta detectada 2,3 s tras el audio; primer token 0,26 s (modelo cargado) / 2,8 s (tras precarga en frío de 16 s) |
| Ventana flotante, historial visible, controles | ⏳ | Etapa 14 |

## Etapas 12 y 13 — Traducción y desafíos (núcleo)

| Capacidad | Estado | Cómo se validó |
|---|---|---|
| Provisional ≠ definitivo; orden temporal; confianza baja | ✅ | Pruebas |
| Traducción con modelo local | ✅ | Real: 2 frases es→en correctas en 2,0 s |
| Exportar TXT/Markdown; resumen | ✅ | Pruebas |
| Exportar PDF | ⏳ | Interfaz (Qt) en la etapa 14 |
| Desafío por visión | ✅ | Real: qwen2.5vl:7b, ecuaciones resueltas (x=3,y=4 / x=4,y=3), 10 secciones; 20 s al primer token por intercambio de modelos en VRAM |
| Desafío por OCR + texto | ✅ | Pruebas (OCR simulado) |
| Análisis periódico sin repetir pantallas iguales | ✅ | Pruebas de dHash con ruido y con cambio real |
| Captura de regiones/pantalla/varias regiones desde la interfaz | ⏳ | Etapa 14 (reutiliza `desktop/screenshot.py`) |

Hallazgo de carga combinada: con qwen3:8b y qwen2.5vl:7b cargados en
Ollama (1,9 GB de RAM libre de 16 GB), cargar además Pix2Text (torch) cerró
el proceso de pruebas. La etapa 8 debe evaluar el conjunto STT + LLM +
visión + OCR, no cada modelo por separado.

Hallazgo de hardware: Ollama 0.40.17 usa **Vulkan** en la RX 590 (8 GB);
la compatibilidad de la etapa 8 debe reconocer Vulkan además de CUDA/ROCm.

## Etapa 14 — Interfaz y experiencia

| Capacidad | Estado | Cómo se validó |
|---|---|---|
| Ventana única: el copiloto vive en la ventana principal y toda la configuración en el Centro de Control | ✅ | Pruebas offscreen + capturas en Windows (`scripts/ui_snapshots.py`) |
| Sesión de conversación desde la interfaz con audio real | 🟡 | Validado antes de unificar (pregunta TTS → sugerencia en 16,6 s con `scripts/copilot_ui_e2e.py`); el script ya usa la ventana principal pero no se volvió a correr con audio real |
| Franja de sesión: estado, transcripción, pausar/finalizar, otra respuesta/ampliar; respuestas en el chat principal | ✅ | Pruebas offscreen + captura revisada |
| Atajos globales con detección de conflictos | ✅ | Registrados sin conflictos en el equipo de referencia; parser probado |
| Configuración guiada (recomendación automática) | 🟡 | Implementada; probada en código, no con clics manuales |
| Traducción en la interfaz (vista provisional/confirmada, exportar, resumir) | 🟡 | Pruebas offscreen; sin sesión real desde la interfaz |
| Desafíos en pantalla | ✅ | Se resuelven con la captura (✂) de la ventana principal; el atajo global abre esa captura. Se quitaron las variantes de varias regiones, pantalla completa y análisis periódico |
| Permisos por servicio, estrategia y modelos por tarea | ✅ | Pruebas offscreen (permiso concedido y revocado) |
| Descarga consentida de modelos de voz con progreso | 🟡 | Implementada (progreso por señal); probada la descarga por script, no desde el botón |

## Etapa 8 — Compatibilidad de modelos y hardware

| Capacidad | Estado | Cómo se validó |
|---|---|---|
| Cinco clases con explicación, incl. "No evaluado" | ✅ | Pruebas |
| Backends: CUDA, Vulkan, HIP/ROCm, AVX/AVX2/AVX-512 | ✅ | Equipo real: Vulkan sí, HIP presente (Polaris no soportado por ROCm), CUDA no, AVX2 sí |
| GPU sin backend utilizable → evaluación en CPU | ✅ | Pruebas |
| Carga combinada (voz + LLM + visión + OCR) | ✅ | Pruebas + equipo real (coincide con lo observado: alternancia de modelos y el cierre con Pix2Text) |
| Medición STT (latencia, RTF, RSS) con voz real | ✅ | base 1,42 s / 217 MB, small 4,94 s / 582 MB |
| Medición LLM (carga, primer token, tokens/s, VRAM) | 🧪 | Prueba con Ollama simulado; la ejecución real falló porque otras aplicaciones ocupaban la VRAM (`ErrorOutOfDeviceMemory`, Vulkan) |
| VRAM libre real en tiempo de carga | ⏳ | El evaluador usa la VRAM total; la libre varía con otras aplicaciones (limitación documentada) |
| Catálogo visual por modelo (semáforo) | ✅ | Diálogo de modelos existente con las nuevas etiquetas |

## Bloqueantes registrados para la distribución

- ~~El ejecutable excluía NumPy y ONNX Runtime~~ → **resuelto**: el EXE y el
  instalador incluyen el copiloto y el auto-chequeo del build lo verifica
  (Silero en ONNX Runtime, CTranslate2 int8, transcripción real con
  Whisper base dentro del EXE). Tamaños: carpeta 302 MB, ZIP 121 MB,
  instalador 84,5 MB.
- Revisar la configuración LGPL de las DLL de FFmpeg de PyAV antes de
  redistribuir públicamente (pendiente de la auditoría de licencias).
- Firma Authenticode: pendiente de decisión del propietario.
