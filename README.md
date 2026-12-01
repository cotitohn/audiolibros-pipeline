# audiolibros-pipeline

Pipeline local de CotitoHN para convertir libros de dominio público en español en audiolibros y videos de YouTube. Corre en la laptop de Mauricio (Windows 11, 16 GB de RAM, RTX 4050 Laptop de 6 GB, Core i7 de 12.ª generación) y usa FFmpeg para el audio y el video. El desarrollo se hace por pull request.

El plan técnico está en [docs/PLAN.md](docs/PLAN.md).

Esta entrega es la **fase 0**: el proyecto, la línea de comandos, el registro de trabajos, el adaptador HTTP del servicio de voz y un adaptador falso para las pruebas. La documentación de la API del modelo todavía no llegó, así que el código no inventa endpoints ni nombres de campos.

## Requisitos

- Windows 11 en la laptop de trabajo. Python 3.11 o superior.
- FFmpeg con el filtro `ass` y el codificador `h264_nvenc` (compilación full de gyan.dev o BtbN).
- El modelo de voz, como servicio HTTP en `127.0.0.1`. El puerto se configura cuando se conozca.

Las pruebas de esta fase no usan GPU ni el servicio real. La instalación está en [docs/instalacion-laptop.md](docs/instalacion-laptop.md).

## Instalación

En PowerShell, desde la carpeta del repositorio:

```powershell
py -3 -m venv .venv
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item config\config.example.yaml config\config.yaml
Copy-Item .env.example .env
.\scripts\run.ps1 --help
```

`scripts\run.bat` hace lo mismo desde cmd. Los dos activan `.venv` y ejecutan `audiolibros`.

`config.yaml` y `.env` no se suben. `ffmpeg_path` (o `FFMPEG_PATH` en `.env`) indica el ejecutable; por defecto es `ffmpeg`, el del PATH. Si la clave está en el YAML, ese valor gana sobre el entorno.

## Voz

El adaptador principal es `http`. En el ejemplo, `tts.adaptador` es `http` y el puerto va vacío. Sin `tts.http.base_url` ni `tts.http.puerto`, usarlo falla con un mensaje en español. Con el puerto puesto, la base es `http://127.0.0.1:PUERTO` y la llamada concreta sigue pendiente hasta la documentación oficial: el tiempo de espera y los reintentos (`tts.http.timeout_s`, `tts.reintentos`) ya se pueden configurar.

Las pruebas usan `fake`, que escribe un WAV de silencio o de un tono, con duración proporcional al texto. No es un modelo.

## Uso

```powershell
.\scripts\run.ps1 --help
.\scripts\run.ps1 status
.\scripts\run.ps1 status --libro mi-libro --work-dir work
```

| Comando | Qué hace ahora |
|---|---|
| `ingest` | Responde `pendiente (fase 1)` y sale con código 1 |
| `status` | Muestra el registro SQLite (`jobs.db` dentro de `work_dir`) |
| `run` | Responde `pendiente (fase 1)` y sale con código 1 |
| `qa` | Responde `pendiente (fase 1)` y sale con código 1 |

Al abrir el registro, también con `status`, una etapa que se quedó en `en_proceso` vuelve a `pendiente`.

## Pruebas

```powershell
python -m ruff check
python -m pytest -v
```

Cubren el adaptador falso, el adaptador HTTP (servidor local de prueba: tiempo de espera, reintentos y el error si falta la API), el escape de rutas de Windows en el filtro `ass`, el registro SQLite y la CLI.

El CI corre ruff y pytest en `ubuntu-latest` y `windows-latest`, con Python 3.11 y 3.12, y gitleaks en Ubuntu.

## Qué hay en esta fase

- Interfaz `TTSAdapter`: `preparar`, `sintetizar`, `liberar`, `info`.
- `http_adapter` con base, tiempo de espera y reintentos. El método de la llamada real está marcado como pendiente.
- `fake_adapter` para las pruebas, sin dependencias de audio.
- `ffmpeg_path` y `escapar_ruta_filtro` para el filtro `ass` / `subtitles`.
- Tablas `libros`, `capitulos`, `fragmentos`, `etapas` y `subidas`.
- `scripts/run.ps1` y `scripts/run.bat`.

## Qué no hace todavía

No ingiere libros, no conoce el endpoint del modelo, no une audio, no genera subtítulos ni video y no sube nada a YouTube. El adaptador `cli` sigue pendiente. Eso no es la fase 0.
