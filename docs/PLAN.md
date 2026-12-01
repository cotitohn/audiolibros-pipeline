# Plan técnico: audiolibros automáticos para YouTube (MVP)

Versión 1.0, 1 de diciembre de 2026. Autor del plan: Goji, para Mauricio (cotitohn). Lo construye FACTORY con agentes de Cursor, siempre por pull request.

Repositorio sugerido: **`cotitohn/audiolibros-pipeline`** (privado).

---

## 1. Objetivo

Un programa que, en la laptop de Mauricio, toma un libro (de dominio público o con permiso del autor), lo narra con su modelo local de voz por IA, genera subtítulos sincronizados, arma un video largo con un fondo bonito y subtítulos grandes, prepara 2 o 3 Shorts y lo sube a YouTube con título, descripción, capítulos y etiquetas. Todo repetible, reanudable si algo falla, y sin edición manual en el caso normal.

### 1.1 Qué entra en el MVP

- Entrada: EPUB y TXT (PDF solo como "mejor esfuerzo", ver 1.2).
- Idioma: español.
- Limpieza del texto, separación por capítulos y división en fragmentos para la voz.
- Narración con el modelo local mediante un adaptador intercambiable.
- Posproceso de audio: unión, silencios, normalización de volumen.
- Subtítulos `.ass` con estilo, sincronizados por frase (y por palabra como mejora).
- Video largo por capítulo (16:9, 1920x1080) con fondo en movimiento lento.
- Miniatura y metadatos (título, descripción con capítulos, etiquetas, aviso de dominio público).
- Subida a YouTube por API, como privado o programado.
- 2 o 3 Shorts verticales (9:16) por libro o capítulo.
- Registro de derechos: fuente, licencia y fecha de verificación de cada libro.

### 1.2 Qué queda fuera del MVP

- Varias voces o personajes con voces distintas.
- Música de fondo (posible más adelante, solo con música de licencia libre).
- PDF escaneado (requiere OCR). PDF con texto se acepta, pero con revisión manual del resultado.
- Otras plataformas (Spotify for Authors, Google Play Books, Kobo): fase 4.
- Audible/ACX: **excluido**. ACX no acepta narración por texto a voz o IA sin autorización expresa de Audible (fuente secundaria: https://narratedindie.com/audiobook-retailer-policies/audible-acx/ ; confirmarlo en acx.com antes de cualquier decisión).
- Panel web. El MVP es una herramienta de línea de comandos.

---

## 2. Arquitectura

```mermaid
flowchart TD
    A[Libro: EPUB / TXT / PDF] --> R{Chequeo de derechos<br/>fuente + licencia}
    R -- no aprobado --> X[Se detiene]
    R -- aprobado --> B[Ingesta y extracción de texto]
    B --> C[Limpieza y normalización<br/>números, abreviaturas, léxico]
    C --> D[Separación por capítulos]
    D --> E[Fragmentos para TTS<br/>por frase, máx. N caracteres]
    E --> F[TTS local en la RTX 4050<br/>adaptador CLI o HTTP]
    F --> Q1[QA del fragmento<br/>duración, silencio, transcripción]
    Q1 -- falla --> F
    Q1 -- ok --> G[Posproceso de audio<br/>unión, pausas, loudnorm]
    G --> H[Subtítulos .ass<br/>tiempos por frase + alineación por palabra]
    H --> I1[Render video largo 16:9]
    H --> I2[Render Shorts 9:16]
    BG[Fondo: ComfyUI local o imagen libre] --> I1
    BG --> I2
    BG --> T[Miniatura]
    I1 --> M[Metadatos: título, descripción,<br/>capítulos, etiquetas]
    I2 --> M
    T --> M
    M --> U[Subida YouTube Data API v3<br/>privado o programado]
    U --> S[(Registro de trabajos SQLite)]
```

Todas las etapas leen y escriben en una carpeta de trabajo por libro y registran su estado en SQLite. Cada etapa puede volver a ejecutarse sola sin repetir las anteriores.

---

## 3. Stack recomendado

**Python 3.11 o 3.12.** Razones:

- faster-whisper, ComfyUI, la mayoría de los modelos de voz locales y el cliente de la API de YouTube (`google-api-python-client`) son de Python. Un solo lenguaje evita puentes.
- Bibliotecas maduras para texto: `ebooklib` y `beautifulsoup4` (EPUB), `pypdf` o `pdfplumber` (PDF con texto), `num2words` (números a palabras en español), `rapidfuzz` (comparar texto esperado contra transcripción).
- FFmpeg se llama como proceso externo (`subprocess`), sin envoltorios mágicos, para que los comandos sean visibles y fáciles de depurar.

Librerías propuestas:

| Uso | Librería |
|---|---|
| CLI | `typer` |
| Configuración | `pydantic-settings` + YAML (`pyyaml`) |
| Registro de trabajos | `sqlite3` (incluida en Python) |
| EPUB | `ebooklib`, `beautifulsoup4` |
| PDF con texto | `pypdf` o `pdfplumber` (evitar PyMuPDF por su licencia AGPL, salvo que se acepte) |
| Normalización | `num2words`, reglas propias |
| Subtítulos y QA | `faster-whisper` |
| Comparar textos | `rapidfuzz` |
| Audio | FFmpeg (binario), `soundfile` para leer duraciones |
| YouTube | `google-api-python-client`, `google-auth-oauthlib` |
| Pruebas | `pytest` |
| Calidad de código | `ruff`, `mypy` (opcional) |

Herramientas externas (instaladas en la laptop, no en el repo): FFmpeg (con soporte `libass` y, si es posible, `h264_nvenc`), el modelo de voz de Mauricio, ComfyUI (opcional).

---

## 4. Estructura del repositorio

```
audiolibros-pipeline/
├── README.md
├── PLAN.md                      # este documento
├── pyproject.toml
├── .env.example
├── .gitignore                   # ignora .env, secrets/, work/, *.wav, *.mp4
├── config/
│   ├── config.example.yaml
│   └── estilos/
│       ├── largo_16x9.yaml      # estilo de subtítulos del video largo
│       └── short_9x16.yaml      # estilo de subtítulos de Shorts
├── assets/
│   ├── fonts/                   # Montserrat y Poppins (licencia OFL, incluir OFL.txt)
│   └── fondos/                  # fondos libres de derechos, con su archivo de licencia
├── lexicon/
│   └── es_general.yaml          # pronunciaciones: "Sr." -> "señor", nombres raros, etc.
├── src/audiolibros/
│   ├── cli.py                   # comandos typer
│   ├── config.py
│   ├── jobs/                    # registro SQLite, estados, bloqueo de GPU
│   │   ├── store.py
│   │   └── gpu_lock.py
│   ├── rights/                  # chequeo de derechos y metadatos de licencia
│   ├── ingest/                  # epub.py, txt.py, pdf.py, gutenberg.py
│   ├── text/                    # limpieza, normalización, capítulos, fragmentos
│   ├── tts/
│   │   ├── base.py              # interfaz TTSAdapter
│   │   ├── cli_adapter.py       # llama a un comando local
│   │   ├── http_adapter.py      # llama a un servidor local (localhost)
│   │   └── fake_adapter.py      # genera tonos o silencio, para pruebas y CI
│   ├── audio/                   # unión, pausas, loudnorm, QA de audio
│   ├── subs/                    # tiempos por frase, alineación, generación .ass
│   ├── video/                   # fondos, Ken Burns, render largo y Shorts, miniatura
│   ├── meta/                    # títulos, descripciones, capítulos, etiquetas
│   ├── publish/youtube.py       # OAuth y subida
│   └── qa/                      # reportes de calidad
├── tests/
│   ├── fixtures/                # un capítulo corto de dominio público, EPUB mínimo
│   └── ...
└── .github/workflows/ci.yml     # ruff + pytest con fake_adapter (sin GPU)
```

Carpeta de trabajo (fuera de git, configurable, por ejemplo `D:/audiolibros-work/`):

```
work/<slug-del-libro>/
├── fuente/            # archivo original + derechos.json
├── texto/             # texto limpio, capitulos.json
├── fragmentos/cap01/  # 0001.txt, 0001.wav, ...
├── audio/             # cap01.wav (unido), cap01.m4a (final)
├── subs/              # cap01.ass, cap01_short1.ass, palabras.json
├── video/             # cap01.mp4, short1.mp4
├── imagenes/          # fondo.png, miniatura.jpg
├── meta/              # cap01.json (título, descripción, etiquetas)
└── qa/                # reportes .json y .md
```

---

## 5. Configuración

`config/config.example.yaml` (se copia a `config.yaml`, que no se sube a git):

```yaml
work_dir: "D:/audiolibros-work"
idioma: "es"

tts:
  adaptador: "http"            # "http" | "cli" | "fake"
  http:
    url: "http://127.0.0.1:7860/tts"   # a confirmar con el modelo real
    timeout_s: 120
  cli:
    comando: "python C:/ruta/al/modelo/infer.py --text-file {txt} --out {wav}"
  voz: "narrador_1"
  sample_rate: 24000           # se ajusta al modelo real
  max_caracteres_fragmento: 300
  reintentos: 3
  descargar_modelo_al_terminar: true

pausas_ms:
  entre_frases: 300
  entre_parrafos: 700
  entre_capitulos: 2000

audio:
  loudness_lufs: -14           # ver nota en sección 9.3
  true_peak_db: -1.5
  lra: 11
  formato_final: "m4a"         # AAC 192 kbps

whisper:
  modelo: "medium"             # probar "large-v3" si cabe en VRAM junto a nada más
  compute_type: "int8_float16"
  dispositivo: "cuda"

video:
  resolucion_largo: [1920, 1080]
  resolucion_short: [1080, 1920]
  fps: 25
  codec: "h264_nvenc"          # "libx264" si no hay NVENC
  duracion_loop_s: 30

youtube:
  privacidad_por_defecto: "private"
  categoria_id: "27"           # Education; confirmar con videoCategories.list
  idioma_por_defecto: "es"
  contiene_medios_sinteticos: true   # status.containsSyntheticMedia, ver riesgos
  notificar_suscriptores: false
```

`.env.example` (solo nombres, nunca valores reales):

```
YOUTUBE_CLIENT_SECRETS_PATH=secrets/client_secret.json
YOUTUBE_TOKEN_PATH=secrets/youtube_token.json
COMFYUI_URL=http://127.0.0.1:8188
```

---

## 6. Etapas en detalle

### 6.1 Chequeo de derechos (obligatorio, antes de todo)

- Comando: `audiolibros ingest <archivo|url> --fuente gutenberg --licencia dominio-publico`.
- Se guarda `fuente/derechos.json` con: título, autor, año de muerte del autor, año de publicación, traductor (si aplica), URL de origen, tipo de licencia (`dominio_publico` o `permiso_autor`), país usado para la verificación, fecha de verificación y, si hay permiso, ruta al documento firmado.
- Regla automática simple: si el autor murió hace menos de N años (N configurable por país) o el campo de licencia está vacío, el libro queda en estado `derechos_pendientes` y ninguna etapa siguiente corre.
- Cuidado con las **traducciones**: una traducción tiene sus propios derechos. Un libro clásico puede ser de dominio público, pero su traducción moderna no.
- Project Gutenberg: los libros son de dominio público en EE. UU., no necesariamente en todos los países. Quitar su cabecera y pie de licencia y no usar la marca "Project Gutenberg" en los videos, salvo que se cumpla su licencia (revisar https://www.gutenberg.org/policy/license.html).
- El plazo de protección cambia según el país. Hay que confirmar el plazo que aplica en Honduras y en los países del público principal antes de elegir libros (pregunta abierta).
- Wikisource en español es otra fuente buena; revisar la licencia indicada en cada obra.

### 6.2 Ingesta y limpieza

- EPUB: recorrer el `spine` en orden, extraer texto de cada documento HTML, conservar títulos (`h1`, `h2`) como marcas de capítulo.
- TXT: detectar capítulos con expresiones regulares configurables (`^CAPÍTULO [IVXLC]+`, `^Capítulo \d+`, etc.).
- PDF con texto: extracción, unión de líneas cortadas, quitar encabezados y números de página repetidos. Siempre requiere revisión humana del `capitulos.json`.
- Gutenberg: cortar entre las marcas `*** START OF ...` y `*** END OF ...`.
- Normalización para la voz (en `text/normalize.py`):
  - Números a palabras con `num2words(lang="es")`, incluidos años y ordinales.
  - Números romanos en títulos: "Capítulo IV" a "Capítulo cuatro".
  - Abreviaturas desde `lexicon/*.yaml` ("Sr." a "señor", "Ud." a "usted", "D." a "don").
  - La raya de diálogo (guion largo) se convierte en pausa corta o coma, para que la voz no la lea ni la ignore mal.
  - Quitar notas al pie, números de nota y elementos que no se leen.
  - Léxico por libro: `work/<libro>/lexicon.yaml` para nombres propios o palabras antiguas mal pronunciadas.
- Salida: `texto/capitulos.json` con lista de capítulos (número, título, texto limpio, texto original).

### 6.3 Fragmentos para TTS

- Dividir por párrafo y luego por frase, sin pasar de `max_caracteres_fragmento` (los modelos locales suelen degradarse con textos largos; el valor exacto se ajusta al modelo real).
- Nunca cortar a mitad de palabra; si una frase es demasiado larga, cortar en coma o punto y coma.
- Cada fragmento guarda: id, capítulo, texto, tipo de pausa que sigue (frase, párrafo, capítulo) y un hash del texto y de la configuración de voz. El hash permite saber si hay que regenerarlo.

### 6.4 TTS (adaptador intercambiable)

No sabemos aún qué modelo usa Mauricio, así que el código depende solo de esta interfaz:

```python
class TTSAdapter(Protocol):
    def preparar(self) -> None: ...                 # cargar modelo o arrancar servidor
    def sintetizar(self, texto: str, salida_wav: Path, voz: str) -> None: ...
    def liberar(self) -> None: ...                  # descargar modelo / parar servidor, liberar VRAM
    def info(self) -> dict: ...                     # nombre del modelo, versión, sample rate
```

- `http_adapter`: hace POST a un servidor local (por ejemplo, el que ya trae el modelo) y guarda el WAV recibido.
- `cli_adapter`: ejecuta un comando con plantillas `{txt}` y `{wav}`.
- `fake_adapter`: genera un tono o silencio de duración proporcional al texto. Sirve para pruebas y CI sin GPU.
- Procesamiento estrictamente secuencial (un fragmento a la vez) para no pasarse de los 6 GB de VRAM.
- Reintentos: si el fragmento falla o no pasa el QA (6.5), se regenera hasta `reintentos` veces; si sigue fallando, queda marcado para revisión y el capítulo no avanza.
- Reanudación: si ya existe `0001.wav` y su hash coincide, se salta.

### 6.5 QA por fragmento

- Duración razonable según la cantidad de caracteres (por ejemplo, entre 0,04 y 0,12 s por carácter; se calibra con el modelo real). Detecta audios cortados o con "alucinaciones" largas.
- Silencio excesivo dentro del fragmento (`silencedetect`).
- Saturación (picos en 0 dBFS).
- Opcional en fase 1, obligatorio en fase 3: transcribir con faster-whisper y comparar con el texto esperado usando `rapidfuzz`. Si la tasa de error por carácter supera un umbral (por ejemplo 15%), se regenera. Esto detecta palabras saltadas o mal pronunciadas.

### 6.6 Posproceso de audio

1. Unir fragmentos con las pausas configuradas.
2. Normalizar volumen con `loudnorm` en dos pasadas.
3. Exportar `cap01.wav` (maestro) y `cap01.m4a` (AAC 192 kbps) para el video.
4. Guardar la duración exacta de cada fragmento: con eso se obtienen los tiempos de los subtítulos por frase **sin** necesidad de transcribir.

### 6.7 Subtítulos

Como ya tenemos el texto exacto, **alinear es mejor que transcribir**: no hay errores de ortografía y los nombres salen bien escritos.

- Nivel 1 (fase 1): tiempos por frase. Cada fragmento conoce su inicio y su fin dentro del audio final. Si el fragmento es largo, se divide en líneas de máximo 2 renglones y se reparte el tiempo en proporción a los caracteres.
- Nivel 2 (fase 3, mejora): tiempos por palabra para resaltar la palabra actual. Se usa faster-whisper con `word_timestamps=True` sobre cada fragmento y luego se emparejan las palabras transcritas con las palabras del texto original (alineación de secuencias con `rapidfuzz` o `difflib`). Se muestra siempre la palabra del texto original, con el tiempo de la transcripción. Si el emparejamiento falla, se vuelve al nivel 1. Alternativas a evaluar más adelante: alineadores forzados como WhisperX o `ctc-forced-aligner`.
- faster-whisper corre **después** de liberar el modelo de voz, nunca al mismo tiempo.

### 6.8 Fondos y miniatura

- Opción A: ComfyUI con Stable Diffusion en la laptop. Un fondo por libro (más una variante vertical para Shorts). En 6 GB de VRAM conviene un modelo SD 1.5 o SDXL con opciones de bajo consumo; se prueba en fase 0. Revisar la licencia de cada modelo usado (algunas restringen usos comerciales).
- Opción B: imágenes de dominio público (por ejemplo, ilustraciones originales del libro, museos con colecciones abiertas) o de Unsplash. La licencia de Unsplash permite uso comercial gratis y sin atribución obligatoria, pero no es dominio público y prohíbe vender las imágenes sin modificarlas (https://unsplash.com/license). Guardar siempre la URL y licencia de cada imagen en `imagenes/creditos.json`.
- Miniatura 1280x720: fondo + título grande + autor + "Audiolibro completo" + número de capítulo. Se genera con FFmpeg `drawtext` o con Pillow.
- Para evitar que el canal parezca "hecho en serie" (ver riesgos), cada libro debe tener un fondo y una paleta propios.

### 6.9 Render

- Video largo: se genera una sola vez un clip corto (por ejemplo 30 s) con movimiento lento (Ken Burns) que va y vuelve, y luego se repite en bucle durante todo el audio. Generar zoompan para horas completas sería muy lento.
- Subtítulos quemados en el video con el filtro `ass`.
- Codificación con NVENC de la RTX 4050 si FFmpeg lo soporta (mucho más rápido que CPU); si no, `libx264 -preset veryfast -tune stillimage`.
- Shorts: 30 a 60 s, vertical 1080x1920, con subtítulos más grandes y una tarjeta final "Escucha el capítulo completo en el canal".

Selección de fragmentos para Shorts: en fase 3 se proponen automáticamente 3 candidatos (frases completas, que empiecen y terminen en pausa, con duración 30 a 60 s), y Mauricio elige o aprueba. Opcional más adelante: puntuar candidatos por diálogos o frases célebres.

### 6.10 Metadatos

Plantillas Jinja en `config/plantillas/`:

- Título del video largo: `{titulo} de {autor} | Capítulo {n}: {titulo_capitulo} | Audiolibro en español` (máximo 100 caracteres; recortar con cuidado).
- Descripción:
  - Sinopsis corta (escrita o revisada por Mauricio, no plantilla genérica; ver riesgos).
  - Capítulos con marcas de tiempo. Reglas de YouTube: la primera marca debe ser `00:00`, al menos 3 marcas en orden ascendente, cada capítulo de 10 s como mínimo (https://support.google.com/youtube/answer/9884579). En un video de un solo capítulo del libro, las marcas pueden ser secciones internas o párrafos clave; si no hay 3 secciones de 10 s o más, no se ponen marcas.
  - Aviso: "Obra de dominio público. Fuente: {url}. Narración generada con voz sintética."
  - Créditos de imagen y fuentes tipográficas si aplica.
  - Enlaces a la lista de reproducción del libro.
- Etiquetas: `audiolibro`, `audiolibro en español`, `{autor}`, `{titulo}`, `literatura clásica`, género.
- Shorts: título corto + `#audiolibro #shorts` + enlace al video largo en la descripción.

### 6.11 Subida a YouTube

- OAuth 2.0 de aplicación de escritorio con el alcance mínimo `https://www.googleapis.com/auth/youtube.upload` (más `youtube` o `youtube.force-ssl` solo si se necesitan listas de reproducción o miniaturas; confirmar el alcance mínimo de `thumbnails.set` en la documentación).
- Subida reanudable (`MediaFileUpload(..., resumable=True)`), con reintentos ante errores 5xx.
- Siempre subir como `private` o con `status.publishAt` (programado), nunca público directo en el MVP.
- Marcar `status.containsSyntheticMedia` según la decisión de la sección 10.
- `notifySubscribers=false` para subidas en lote.
- Después: `thumbnails.set` (miniatura) y `playlistItems.insert` (lista del libro).

Datos verificados en la documentación de Google (consultada el 1 de diciembre de 2026):

- Cuota por defecto: 100 llamadas `videos.insert` al día y 100 `search.list` al día en sus propios grupos, más 10,000 unidades diarias para todo lo demás. Cada `videos.insert` cuesta 1 en su propio grupo. La cuota se reinicia a medianoche hora del Pacífico. Fuente: https://developers.google.com/youtube/v3/determine_quota_cost y https://developers.google.com/youtube/v3/getting-started . Esto cambió respecto a años anteriores (antes una subida costaba 1,600 unidades), así que el código no debe asumir costos fijos; deben estar en la configuración.
- Otros costos que nos afectan: `thumbnails.set` 50, `playlistItems.insert` 50, `videos.update` 50, `captions.insert` 400 (por eso los subtítulos van quemados en el video y no se suben como pista aparte en el MVP).
- Privacidad: la página de `videos.insert` dice hoy que, si no se indica privacidad, el video queda **público** por defecto, y que los videos subidos desde proyectos de API no verificados **ya no** quedan restringidos a modo privado (https://developers.google.com/youtube/v3/docs/videos/insert). Antes sí quedaban privados hasta pasar una auditoría. Por seguridad, el código siempre envía `privacyStatus` de forma explícita.
- El campo `status.containsSyntheticMedia` existe en `videos.insert` para declarar contenido sintético (misma fuente).
- Token: si la pantalla de consentimiento OAuth está en modo "Testing" con usuarios externos, el token de actualización caduca a los 7 días (https://developers.google.com/identity/protocols/oauth2#expiration). Para uso diario conviene pasar la app a "In production" (para uso personal no suele requerir verificación completa, pero hay que confirmarlo al configurarlo) o aceptar reautorizar cada semana.

---

## 7. Dónde corre cada etapa

| Etapa | Dónde | Notas |
|---|---|---|
| Desarrollo del código | GitHub + agentes de Cursor (nube), dirigidos por FACTORY | Todo por pull request |
| CI (pruebas) | GitHub Actions | Con `fake_adapter`, sin GPU |
| Derechos, ingesta, texto, fragmentos | Laptop de Mauricio (CPU) | Rápido |
| TTS | Laptop, GPU RTX 4050 6 GB | Etapa más lenta |
| QA con whisper y subtítulos por palabra | Laptop, GPU | Después de liberar el TTS |
| Fondos con ComfyUI | Laptop, GPU | Después de liberar whisper, o antes de todo |
| Audio y render | Laptop (FFmpeg, NVENC) | Usa el codificador de video, poca VRAM |
| Subida | Laptop | Solo necesita internet |

El libro en audio y video nunca sale de la laptop, salvo al subirlo a YouTube.

### 7.1 Manejo de los 6 GB de VRAM

- Cada etapa que usa GPU corre en **su propio proceso**. Al terminar el proceso, el sistema libera toda la VRAM, aunque la biblioteca no lo haga bien.
- Un archivo de bloqueo (`work/.gpu.lock`) impide que dos etapas de GPU corran a la vez.
- Antes de cada etapa de GPU, se consulta `nvidia-smi --query-gpu=memory.used,memory.total --format=csv` y se registra; si hay poca memoria libre (otra app abierta), se avisa y se espera.
- Orden recomendado por lote: 1) fondos (ComfyUI) de todos los libros, 2) TTS de todos los capítulos, 3) whisper de todos los capítulos, 4) render. Así cada modelo se carga una sola vez.
- Si el modelo de voz corre como servidor, el adaptador lo arranca en `preparar()` y lo detiene en `liberar()`.

---

## 8. Registro de trabajos y reanudación

SQLite en `work/jobs.db`. Tablas:

- `libros(id, slug, titulo, autor, estado_derechos, creado)`
- `capitulos(id, libro_id, numero, titulo, estado)`
- `fragmentos(id, capitulo_id, orden, texto_hash, config_hash, estado, intentos, duracion_s, error)`
- `etapas(id, libro_id, capitulo_id, etapa, estado, entrada_hash, salida_ruta, inicio, fin, error)`
- `subidas(id, capitulo_id, tipo, video_id, privacidad, publish_at, estado)`

Reglas:

- Estados: `pendiente`, `en_proceso`, `hecho`, `fallido`, `revision_manual`.
- **Idempotencia**: cada etapa calcula un hash de sus entradas (texto + configuración relevante). Si la salida existe y el hash coincide, la etapa se salta.
- Escritura atómica: se escribe a `archivo.tmp` y se renombra al terminar. Un corte de luz nunca deja un archivo a medias marcado como hecho.
- Al arrancar, cualquier etapa en `en_proceso` de una ejecución anterior pasa a `pendiente`.
- Nunca se sube dos veces el mismo capítulo: antes de subir se revisa `subidas`.

---

## 9. Comandos FFmpeg de referencia

### 9.1 Unir fragmentos con pausas

Se generan silencios del sample rate del modelo y se arma una lista:

```bash
ffmpeg -f lavfi -i anullsrc=r=24000:cl=mono -t 0.3 -c:a pcm_s16le pausa_300.wav
ffmpeg -f lavfi -i anullsrc=r=24000:cl=mono -t 0.7 -c:a pcm_s16le pausa_700.wav
```

`lista_cap01.txt`:

```
file 'fragmentos/cap01/0001.wav'
file 'pausa_300.wav'
file 'fragmentos/cap01/0002.wav'
file 'pausa_700.wav'
```

```bash
ffmpeg -f concat -safe 0 -i lista_cap01.txt -c:a pcm_s16le audio/cap01_crudo.wav
```

(Todos los WAV deben tener el mismo sample rate y canales; si el modelo varía, convertir antes con `-ar 24000 -ac 1`.)

### 9.2 Detección de silencios y picos (QA)

```bash
ffmpeg -i audio/cap01_crudo.wav -af silencedetect=noise=-50dB:d=2.5 -f null - 2> qa/cap01_silencios.log
ffmpeg -i audio/cap01_crudo.wav -af volumedetect -f null - 2> qa/cap01_volumen.log
```

### 9.3 Normalización de volumen en dos pasadas

Primera pasada (mide):

```bash
ffmpeg -i audio/cap01_crudo.wav -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null -
```

Segunda pasada (aplica, con los valores medidos):

```bash
ffmpeg -i audio/cap01_crudo.wav -af loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=<input_i>:measured_TP=<input_tp>:measured_LRA=<input_lra>:measured_thresh=<input_thresh>:offset=<target_offset>:linear=true -ar 48000 -c:a pcm_s16le audio/cap01.wav
ffmpeg -i audio/cap01.wav -c:a aac -b:a 192k audio/cap01.m4a
```

Nota: YouTube no publica un objetivo oficial de volumen; -14 LUFS integrado es la referencia que usa la comunidad porque YouTube baja el volumen de lo que esté más fuerte. Para voz hablada, -16 a -14 LUFS es razonable. Por eso el valor está en la configuración.

### 9.4 Clip de fondo con movimiento lento (Ken Burns) que va y vuelve

```bash
ffmpeg -loop 1 -i imagenes/fondo.png -filter_complex \
 "[0]scale=3840:-2,zoompan=z='min(zoom+0.0004,1.12)':d=750:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=25,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1,format=yuv420p" \
 -t 60 -c:v libx264 -crf 18 -an video/loop_16x9.mp4
```

(30 s hacia adelante + 30 s en reversa = 60 s sin saltos al repetirse. Se genera una sola vez por libro.)

### 9.5 Video largo final con subtítulos quemados

```bash
ffmpeg -stream_loop -1 -i video/loop_16x9.mp4 -i audio/cap01.m4a \
 -vf "ass=subs/cap01.ass:fontsdir=assets/fonts" \
 -map 0:v -map 1:a -c:v h264_nvenc -preset p5 -cq 23 -r 25 -pix_fmt yuv420p \
 -c:a copy -shortest -movflags +faststart video/cap01.mp4
```

Sin NVENC: cambiar a `-c:v libx264 -preset veryfast -crf 23 -tune stillimage`.

### 9.6 Short vertical (45 s desde el minuto 12:30)

```bash
ffmpeg -loop 1 -i imagenes/fondo_vertical.png -ss 00:12:30 -t 45 -i audio/cap01.wav -filter_complex \
 "[0]scale=-2:3840,crop=2160:3840,zoompan=z='min(zoom+0.0006,1.15)':d=1125:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=25,ass=subs/cap01_short1.ass:fontsdir=assets/fonts,format=yuv420p[v]" \
 -map "[v]" -map 1:a -t 45 -c:v h264_nvenc -preset p5 -cq 21 -c:a aac -b:a 192k -movflags +faststart video/cap01_short1.mp4
```

Los tiempos del `.ass` del Short empiezan en 0 (se recalculan restando el inicio del fragmento).

### 9.7 Miniatura

```bash
ffmpeg -i imagenes/fondo.png -vf "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,\
drawbox=y=ih*0.62:w=iw:h=ih*0.38:color=black@0.55:t=fill,\
drawtext=fontfile=assets/fonts/Montserrat-ExtraBold.ttf:textfile=meta/titulo_miniatura.txt:fontsize=78:fontcolor=white:borderw=4:bordercolor=black:x=(w-text_w)/2:y=h*0.68" \
 -frames:v 1 -q:v 2 imagenes/miniatura.jpg
```

(Usar `textfile` evita problemas con acentos y comillas. En la práctica puede ser más simple hacer la miniatura con Pillow; queda a criterio del agente.)

---

## 10. Estilo de subtítulos

Cabecera `.ass` del video largo (1920x1080):

```
[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narracion,Montserrat,72,&H00FFFFFF,&H0000D7FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,5,3,5,160,160,60,1
```

Especificación:

| Propiedad | Video largo 16:9 | Short 9:16 |
|---|---|---|
| Fuente | Montserrat Bold (alternativa Poppins Bold) | Montserrat ExtraBold |
| Tamaño | 72 px sobre 1080 de alto | 96 a 110 px sobre 1920 de alto |
| Color | Blanco `#FFFFFF` | Blanco |
| Palabra actual (nivel 2) | Amarillo cálido `#FFD700` | Amarillo |
| Borde | Negro, 5 px | Negro, 6 px |
| Sombra | 3 px, negro al 60% | 3 px |
| Posición | Centro de la pantalla (`Alignment 5`) | Centro, un poco arriba del medio |
| Márgenes laterales | 160 px | 80 px |
| Líneas máximas | 2 | 3, con 2 a 4 palabras por línea |
| Caracteres por línea | máx. 38 | máx. 18 |
| Duración mínima en pantalla | 1.2 s | 0.6 s |

- Las fuentes Montserrat y Poppins son de Google Fonts con licencia SIL Open Font License; se incluyen en `assets/fonts/` junto con su `OFL.txt`.
- El fondo debe oscurecerse un poco (capa negra al 30 o 40%) para que el texto siempre se lea.

---

## 11. Controles de calidad

| Control | Cómo | Umbral inicial (se calibra) |
|---|---|---|
| Volumen | `loudnorm` primera pasada después de normalizar | -14 LUFS +/- 1, pico real menor a -1 dBTP |
| Silencios largos | `silencedetect` | ningún silencio mayor a 2.5 s, salvo cambio de capítulo |
| Fragmentos anómalos | duración por carácter | fuera de rango = regenerar |
| Palabras saltadas o mal dichas | whisper + comparación con texto | error por carácter mayor a 15% = regenerar; si persiste, `revision_manual` |
| Sincronía de subtítulos | fin del último subtítulo vs. duración del audio; muestreo de 5 puntos al azar | desfase máximo 300 ms |
| Video | `ffprobe`: duración de video = audio, resolución, códec, fps | diferencia menor a 0.5 s |
| Metadatos | título 100 caracteres máx., descripción 5,000 máx., capítulos válidos | rechazo antes de subir |
| Revisión humana | Mauricio escucha 3 minutos al azar por capítulo (inicio, medio, final) antes de publicar | obligatorio en fases 1 a 3 |

El comando `audiolibros qa <libro>` genera `qa/reporte.md` con todo lo anterior y una lista de fragmentos dudosos con su texto, para escucharlos rápido.

---

## 12. Estrategia de pruebas

- **Unitarias (pytest, en CI)**: limpieza de texto, normalización (números, romanos, abreviaturas), detección de capítulos, división en fragmentos (nunca pasar del límite, nunca cortar palabras), cálculo de tiempos de subtítulos, generación de `.ass`, plantillas de metadatos, validación de capítulos de YouTube, registro de trabajos (reanudación, idempotencia).
- **Integración (en CI, sin GPU)**: un capítulo corto de prueba de dominio público con `fake_adapter` hasta producir un MP4 de pocos segundos. Requiere FFmpeg en el runner de GitHub Actions (instalable con apt).
- **Contrato del adaptador**: una prueba común que cualquier adaptador de TTS debe pasar (WAV válido, sample rate correcto, libera recursos).
- **Subida**: el cliente de YouTube se simula (mock) en CI. La prueba real se hace a mano en fase 2, subiendo un video privado de 10 s.
- **Prueba manual en la laptop (no CI)**: `audiolibros run <libro> --capitulo 1` con el modelo real, y checklist de escucha.
- Cobertura objetivo: 80% en `text/`, `subs/`, `meta/` y `jobs/`.

---

## 13. Seguridad

- Ningún secreto en el repo: `.env`, `secrets/`, `config.yaml`, `client_secret*.json` y `*token*.json` en `.gitignore`. Agregar un chequeo en CI (por ejemplo `gitleaks`) que falle si aparece un secreto.
- `.env.example` y `config.example.yaml` solo con nombres y valores de ejemplo.
- Token OAuth guardado en `secrets/` en la laptop, fuera de la carpeta del repo si es posible, con permisos de solo lectura para el usuario. Opcional: guardarlo en el almacén de credenciales del sistema con `keyring`.
- Alcances OAuth mínimos (ver 6.11).
- El servidor local del modelo de voz debe escuchar solo en `127.0.0.1`, nunca en `0.0.0.0`.
- No descargar libros ni imágenes de sitios no listados en la configuración (lista blanca de dominios para `ingest` por URL).
- Dependencias fijadas con versiones en `pyproject.toml` y revisadas por Dependabot.

---

## 14. Hoja de ruta

### Fase 0: preparación (1 a 2 días)

Tareas:
- Crear el repo privado `cotitohn/audiolibros-pipeline`, estructura de carpetas, `pyproject.toml`, `ruff`, `pytest`, CI.
- Interfaz `TTSAdapter` + `fake_adapter`.
- Registro SQLite y comando `audiolibros status`.
- Documento `docs/instalacion-laptop.md`: Python, FFmpeg con libass y NVENC, cómo verificarlo (`ffmpeg -encoders | findstr nvenc`, `ffmpeg -filters | findstr ass`).
- Mauricio responde las preguntas abiertas (sección 16), en especial el modelo de voz.

Criterios de aceptación:
- CI en verde con al menos una prueba.
- `audiolibros --help` muestra los comandos.
- `.gitignore` y `.env.example` presentes; gitleaks en CI.
- Mauricio confirma en su laptop que FFmpeg tiene `ass` y (si aplica) `h264_nvenc`.

### Fase 1: un capítulo completo de punta a punta, en archivo local (1 a 2 semanas)

Tareas:
- Chequeo de derechos, ingesta EPUB y TXT, limpieza, normalización, capítulos, fragmentos.
- Adaptador real del modelo de Mauricio (CLI o HTTP, según su respuesta).
- QA básico (duración, silencios, picos), unión, `loudnorm`.
- Subtítulos nivel 1 (por frase) con estilo.
- Fondo (imagen libre o generada a mano) y render del video largo.
- Comando `audiolibros run <libro> --capitulo 1 --hasta render`.

Criterios de aceptación:
- Con un libro de dominio público en español, se obtiene `cap01.mp4` 1920x1080 reproducible, con audio a -14 LUFS +/- 1 y subtítulos legibles y sincronizados (desfase máximo 300 ms en 5 puntos al azar).
- Si se corta la luz o se cancela a mitad del TTS, al volver a ejecutar continúa desde el último fragmento hecho.
- Nunca hay dos etapas de GPU al mismo tiempo.
- Mauricio escucha el capítulo y aprueba la calidad de la voz.
- Pruebas de integración con `fake_adapter` en verde en CI.

### Fase 2: subida automática (3 a 5 días)

Tareas:
- Proyecto en Google Cloud, YouTube Data API v3 activada, credenciales OAuth de escritorio (Mauricio lo hace con una guía paso a paso en `docs/youtube-oauth.md`).
- Metadatos con plantillas, capítulos válidos, miniatura.
- Subida reanudable, privada o programada, lista de reproducción por libro, `containsSyntheticMedia`.
- Comando `audiolibros upload <libro> --capitulo 1 --privacidad private` y `--publicar-en 2027-01-10T18:00`.

Criterios de aceptación:
- Un video sube como privado, con título, descripción, capítulos, etiquetas y miniatura correctos.
- Repetir el comando no lo sube dos veces.
- Si se interrumpe la subida, se reanuda o reintenta sin duplicar.
- Ningún secreto en el repo (gitleaks en verde).

### Fase 3: Shorts y procesamiento por lotes (1 a 2 semanas)

Tareas:
- Selección de candidatos para Shorts y aprobación por Mauricio (`audiolibros shorts proponer` / `aprobar`).
- Render vertical con subtítulos grandes, enlace al video largo en la descripción.
- Subtítulos nivel 2 (palabra por palabra) con alineación contra el texto.
- QA con whisper (palabras saltadas o mal pronunciadas) y regeneración automática.
- Modo lote: `audiolibros run --todos` con el orden de GPU de la sección 7.1 y programación de publicaciones (por ejemplo, 1 capítulo al día).
- Fondos con ComfyUI (opcional).

Criterios de aceptación:
- Un libro completo (al menos 10 capítulos) se procesa sin intervención salvo la revisión humana.
- 3 Shorts de 30 a 60 s por libro, 1080x1920, subidos y enlazados al video largo.
- Reporte de QA por libro con fragmentos dudosos.
- Publicaciones programadas sin pasar la cuota diaria.

### Fase 4: otras plataformas (después de validar el canal)

Estado verificado el 1 de diciembre de 2026 (volver a confirmar antes de empezar):

- **Spotify for Authors**: acepta audiolibros con narración de voz digital; al subir se marca "This audiobook uses digital voice narration" y Spotify agrega un aviso en la descripción; esos títulos no se comparten con socios de referencia (https://support.spotify.com/us/authors/article/digital-voice-narration/). Desde noviembre de 2026 su herramienta propia de creación funciona en español y en Honduras (https://authors.spotify.com/blog/audiobook-creation-tools-english-spanish), pero nosotros subiríamos audio propio.
- **Google Play Books**: permite subir audiolibros generados por IA marcando el narrador como "Synthesized voice" (https://support.google.com/books/partner/answer/9261664). Tiene además un programa de narración automática propio que exige tener los derechos del audiolibro (https://support.google.com/books/partner/answer/10013009).
- **Kobo Writing Life**: acepta audiolibros narrados por IA si el narrador se indica como "Synthesised voice" (https://kobowritinglife.zendesk.com/hc/en-us/articles/10563450280475-AI-Narration-and-Audiobooks); Kobo pide también decirlo en la descripción (https://kobocontentoperations.zendesk.com/hc/en-us/articles/25703334158619-Artificial-Intelligence).
- Pendiente de revisar: si estas tiendas aceptan obras de dominio público que también están gratis en otros sitios (algunas tiendas lo restringen).

Tareas: exportar por capítulos en MP3 o M4B según cada tienda, portada cuadrada, metadatos ONIX o formularios. La subida a tiendas probablemente sea manual al inicio.

Criterio de aceptación: un libro publicado en al menos una tienda, con la narración sintética declarada.

---

## 15. Riesgos y cómo reducirlos

| Riesgo | Detalle verificado | Mitigación |
|---|---|---|
| **Contenido "inauténtico" (repetitivo o hecho en serie)** | YouTube no monetiza contenido masivo, genérico o repetitivo; menciona en específico presentaciones de imágenes o texto con poca narrativa y contenido de IA con plantillas genéricas (https://support.google.com/youtube/answer/1311392). Su política de spam también prohíbe usar IA para inundar la plataforma con contenido repetitivo (https://support.google.com/youtube/answer/2801973). | Cada libro con fondo, paleta y miniatura propios; sinopsis e introducción escritas o revisadas por Mauricio (contexto del autor, por qué vale la pena el libro); ritmo de publicación moderado (no decenas al día); selección curada de libros; considerar una breve introducción con la voz real de Mauricio. |
| **Declaración de contenido sintético** | YouTube exige declarar contenido realista generado o alterado por IA cuando, por ejemplo, hace parecer que una persona real dijo algo que no dijo; clonar la propia voz para narrar está en la lista de lo que no hace falta declarar (https://support.google.com/youtube/answer/14328491). Una voz sintética genérica que lee un libro no está en los ejemplos que exigen declararlo. | Decisión prudente: marcar `containsSyntheticMedia` solo si la voz imita a una persona real; **en cualquier caso** decir en la descripción "Narración con voz sintética", por transparencia. Si el modelo clona la voz de alguien que no es Mauricio, se necesita su permiso por escrito y declararlo (y cuidar la política de suplantación: https://support.google.com/youtube/answer/2801947). |
| **Requisitos de monetización (YPP)** | Hoy: 1,000 suscriptores y 4,000 horas de reproducción públicas válidas en 12 meses, o 1,000 suscriptores y 10 millones de vistas válidas de Shorts en 90 días; las horas de Shorts no cuentan para las 4,000 (https://support.google.com/youtube/answer/72851). Desde el 1 de febrero de 2027, para nuevos solicitantes: 8,000 horas o 20 millones de vistas de Shorts, más 1,000 suscriptores (https://support.google.com/youtube/answer/12843009). | Plan de negocio sin depender de anuncios al inicio. Los videos largos son los que suman horas, y por eso son el formato principal. Aun cumpliendo los números, YouTube revisa el canal completo. |
| Derechos de autor | Traducciones y ediciones modernas pueden tener derechos aunque la obra original no. | Chequeo obligatorio (6.1), registro de fuente y licencia, empezar con textos originales en español de autores fallecidos hace mucho. |
| Reclamos de Content ID | Otros canales pueden tener el mismo libro narrado; las coincidencias de audio son poco probables con voz propia, pero no imposibles con música. | Sin música de terceros; guardar `derechos.json` para disputar reclamos. |
| Calidad de voz irregular | Los modelos locales a veces saltan palabras o alucinan. | QA automático + regeneración + revisión humana por muestreo. |
| VRAM de 6 GB | TTS, whisper y Stable Diffusion juntos no caben. | Etapas en procesos separados, bloqueo de GPU, orden por lotes (7.1). |
| Tiempo de procesamiento | Un libro de 10 horas puede tardar mucho en TTS y render. | Medir en fase 1 (tiempo real por minuto de audio); NVENC; procesar de noche. |
| Token OAuth caduca | En modo "Testing" caduca a los 7 días. | Pasar la app a producción o reautorizar; el comando avisa con claridad cuando el token expira. |
| Cambios de cuota o políticas | La cuota de subida cambió recientemente. | Costos y límites en configuración, no en el código; revisar políticas cada trimestre. |

---

## 16. Preguntas abiertas para Mauricio

1. **Modelo de voz**: ¿cuál es exactamente (nombre y versión)? ¿Cómo lo usas hoy: interfaz web, servidor local con API, script de línea de comandos? ¿Es una voz prediseñada, tu propia voz clonada o la voz clonada de otra persona? ¿Qué sample rate entrega y cuánto tarda en generar 1 minuto de audio?
2. **Sistema operativo** de la laptop (Windows o Linux) y si FFmpeg ya está instalado.
3. **Primeros libros**: ¿cuáles quieres empezar? Sugerencia: textos escritos originalmente en español por autores fallecidos hace mucho (por ejemplo, de Wikisource o Gutenberg), para evitar problemas de traducción.
4. **Canal de YouTube**: ¿ya tienes un canal para esto o hay que crear uno nuevo? ¿Qué nombre quieres?
5. **Google Cloud**: ¿ya tienes un proyecto en Google Cloud con la YouTube Data API activada, o lo creamos con una guía?
6. **Idioma**: ¿solo español, o también inglés más adelante?
7. **Formato del video largo**: ¿un video por capítulo, o el libro completo en un video (o ambos)?
8. **Ritmo de publicación**: ¿cuántos videos por semana?
9. **Fondos**: ¿prefieres generarlos con ComfyUI en tu laptop o usar imágenes libres?
10. **Introducción con tu voz real**: ¿estarías dispuesto a grabar una intro corta por libro? Ayuda mucho contra la política de contenido repetitivo.
11. **Derechos en Honduras**: confirmar el plazo de protección de derechos de autor que aplica (y en los países de tu público), para la regla automática del chequeo de derechos.

---

## 17. Brief para pegar al agente de Cursor (fases 0 y 1)

> Crea en el repo privado `cotitohn/audiolibros-pipeline` un proyecto Python 3.11+ (pyproject, typer, pydantic-settings, pytest, ruff, CI en GitHub Actions con gitleaks) que convierta un libro de dominio público en español (EPUB o TXT) en un video MP4 local de un capítulo, siguiendo `PLAN.md` (secciones 4 a 13). Implementa: chequeo de derechos con `derechos.json`; ingesta, limpieza y normalización para voz (num2words es, romanos, abreviaturas desde `lexicon/*.yaml`); capítulos y fragmentos de máximo N caracteres por frase; una interfaz `TTSAdapter` (preparar, sintetizar, liberar, info) con `fake_adapter` para pruebas y adaptadores `cli` y `http` configurables, sin asumir ningún modelo concreto; procesamiento secuencial con un proceso por etapa de GPU y un bloqueo de GPU; unión de audio con pausas y `loudnorm` en dos pasadas a -14 LUFS configurable; subtítulos `.ass` por frase con Montserrat Bold 72 px centrado, borde 5 px y máximo 2 líneas; render con un clip Ken Burns de ida y vuelta en bucle y subtítulos quemados (`h264_nvenc` con respaldo `libx264`); registro de trabajos en SQLite con etapas idempotentes por hash, escritura atómica y reanudación; comandos `ingest`, `status`, `run <libro> --capitulo N --hasta render` y `qa`. No incluyas secretos, solo `.env.example` y `config.example.yaml`. Entrega en pull requests pequeños (fase 0 primero, luego fase 1 por etapas), cada uno con pruebas, y deja la integración real del modelo de voz para cuando Mauricio confirme cuál es.

---

## 18. Fuentes consultadas (1 de diciembre de 2026)

- YouTube Data API, `videos.insert`: https://developers.google.com/youtube/v3/docs/videos/insert
- YouTube Data API, cuotas: https://developers.google.com/youtube/v3/determine_quota_cost
- YouTube Data API, resumen: https://developers.google.com/youtube/v3/getting-started
- OAuth, caducidad de tokens: https://developers.google.com/identity/protocols/oauth2#expiration
- Capítulos de video: https://support.google.com/youtube/answer/9884579
- Declaración de contenido con IA: https://support.google.com/youtube/answer/14328491
- Política de suplantación: https://support.google.com/youtube/answer/2801947
- Políticas de monetización (contenido inauténtico): https://support.google.com/youtube/answer/1311392
- Política de spam: https://support.google.com/youtube/answer/2801973
- Requisitos de YPP: https://support.google.com/youtube/answer/72851
- Cambios a YPP desde febrero de 2027: https://support.google.com/youtube/answer/12843009
- Spotify for Authors, voz digital: https://support.spotify.com/us/authors/article/digital-voice-narration/
- Spotify for Authors, español y Honduras: https://authors.spotify.com/blog/audiobook-creation-tools-english-spanish
- Google Play Books, narrador sintético: https://support.google.com/books/partner/answer/9261664
- Google Play Books, narración automática: https://support.google.com/books/partner/answer/10013009
- Kobo, narración con IA: https://kobowritinglife.zendesk.com/hc/en-us/articles/10563450280475-AI-Narration-and-Audiobooks
- Kobo, política de IA: https://kobocontentoperations.zendesk.com/hc/en-us/articles/25703334158619-Artificial-Intelligence
- ACX y narración con IA (fuente secundaria): https://narratedindie.com/audiobook-retailer-policies/audible-acx/
- Licencia de Unsplash: https://unsplash.com/license
