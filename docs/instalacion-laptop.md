# Instalación en la laptop

La máquina de este proyecto es un Windows 11 con 16 GB de RAM, una RTX 4050 Laptop de 6 GB de VRAM y un Core i7 de 12.ª generación. El audio y el video se generan ahí. Las pruebas automáticas no usan la GPU ni el modelo de voz.

Hay que comprobar en esa laptop que FFmpeg muestra el filtro `ass` y el codificador `h264_nvenc`. Este repositorio no puede ver esa máquina.

## Python 3.11 o superior

1. Instálalo desde https://www.python.org/downloads/ .
2. En el instalador, marca **Add python.exe to PATH**.
3. Abre una PowerShell nueva:

```powershell
py -3 --version
```

Tiene que decir 3.11 o más.

## Entorno virtual

En la carpeta del repositorio:

```powershell
py -3 -m venv .venv
```

Windows 11 suele traer la política de ejecución de PowerShell en `Restricted` para el usuario actual. Con eso no se puede activar `.venv\Scripts\Activate.ps1` ni `scripts\run.ps1`. Para permitir los scripts locales que escribes tú, sin abrir la puerta a cualquier script descargado:

```powershell
Get-ExecutionPolicy -Scope CurrentUser
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

`RemoteSigned` vale solo para tu usuario. Los scripts de esta carpeta corren; uno descargado de internet sigue necesitando firma. No hace falta `Unrestricted` ni `Bypass`.

Después:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
.\scripts\run.ps1 --help
```

En cmd, sin cambiar la política de PowerShell:

```bat
scripts\run.bat --help
```

`run.ps1` y `run.bat` entran en la carpeta del repositorio, activan `.venv` y ejecutan `audiolibros` con los argumentos que les pases. Si el entorno no existe, lo dicen y salen con código 1.

## FFmpeg con libass y NVENC

Hace falta el programa `ffmpeg` con:

- el filtro `ass` (libass), para quemar subtítulos;
- el codificador `h264_nvenc`, que usa el codificador de la RTX 4050. Si no aparece, más adelante el render puede usar `libx264`.

FFmpeg no se copia dentro del repositorio. La página oficial solo publica el código y enlaza compilaciones: https://ffmpeg.org/download.html . En Windows esas compilaciones son las de **gyan.dev** y las de **BtbN**.

1. Baja una compilación **full** (a veces llamada gpl). Una compilación "essentials" a menudo no trae libass.
2. Descomprime el archivo.
3. Agrega su carpeta `bin` al PATH del usuario, o anota la ruta completa de `ffmpeg.exe`.
4. Abre una PowerShell **nueva** y comprueba:

```powershell
ffmpeg -filters | findstr ass
ffmpeg -encoders | findstr nvenc
```

Qué tienes que ver:

- En los filtros, una línea cuyo nombre es `ass`.
- En los codificadores, una línea `h264_nvenc`. También puede salir `hevc_nvenc`. Este proyecto usa H.264.

`h264_nvenc` necesita el controlador NVIDIA. Puedes ver la GPU con:

```powershell
nvidia-smi
```

Tiene que reconocer la RTX 4050. No hace falta instalar el CUDA Toolkit solo para que FFmpeg liste NVENC: con el controlador y una compilación full basta. Si `ass` no aparece, esa compilación no trae libass.

Si `ffmpeg` no está en el PATH, pruébalo con la ruta y déjala configurada:

```powershell
& "C:\ruta\a\ffmpeg.exe" -filters | findstr ass
& "C:\ruta\a\ffmpeg.exe" -encoders | findstr nvenc
```

En `.env`:

```text
FFMPEG_PATH=C:\ruta\a\ffmpeg.exe
```

O en `config.yaml`, con barras que YAML no se coma:

```yaml
ffmpeg_path: "C:/ruta/a/ffmpeg.exe"
```

El programa no pasa esa ruta por un shell: va como un argumento de proceso, así que un espacio en `C:\Program Files\...` no se parte. Dentro del filtro `ass` de FFmpeg la ruta se escapa aparte (`escapar_ruta_filtro`), porque FFmpeg corta las opciones con `:` y trata la barra invertida como escape. Una ruta `C:\subs\cap.ass` no puede entrar tal cual en el filtro.

## Configuración local

Estos archivos no se suben a git:

```powershell
Copy-Item config\config.example.yaml config\config.yaml
Copy-Item .env.example .env
```

`config.example.yaml` deja el adaptador en `http`. El servicio de voz corre en la laptop, pero su API todavía no está documentada: `base_url` y `puerto` van vacíos. Cuando se conozca el puerto:

```yaml
tts:
  adaptador: "http"
  http:
    puerto: 1234
```

Con eso la base queda en `http://127.0.0.1:1234`, sin endpoint. Hasta que llegue la documentación, sintetizar responde en español que la llamada está pendiente. No se inventa la ruta ni los campos.

`work_dir` de ejemplo es `D:/audiolibros-work`. En YAML conviene esa forma, o `D:\\audiolibros-work` entre comillas. Una sola barra invertida se la come el YAML.

Las pruebas usan el adaptador `fake` y no llaman al servicio.

## Comprobar esta fase

Con el entorno activo, en la carpeta del repositorio:

```powershell
python -m ruff check
python -m pytest -v
.\scripts\run.ps1 --help
.\scripts\run.ps1 status
```

`ingest`, `run` y `qa` responden `pendiente (fase 1)` y terminan con un código distinto de cero.

Anota el texto de `ffmpeg -version` y si aparecen `ass` y `h264_nvenc`. Esa comprobación es parte de la fase 0 y se hace en la laptop.
