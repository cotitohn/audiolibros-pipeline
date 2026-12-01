"""Configuración YAML y variables de entorno.

El adaptador de voz por defecto es ``http``: el modelo corre como servicio
local. Sin puerto ni base_url la llamada falla con un mensaje claro, porque
la API todavía no está documentada. Las pruebas usan ``fake``.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from audiolibros.ffmpeg import ejecutable_ffmpeg

__all__ = [
    "Configuracion",
    "ValidationError",
    "cargar_configuracion",
]


class _Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TTSHttpConfig(_Modelo):
    """Origen del servicio local. No incluye el endpoint de síntesis."""

    base_url: str | None = None
    puerto: int | None = None
    timeout_s: int = 120

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, valor: str | None) -> str | None:
        if valor is None or valor.strip() == "":
            return None
        # Import perezoso: config no debe cargar el paquete tts al importarse.
        from audiolibros.tts.http_adapter import validar_base_url

        return validar_base_url(valor)

    @field_validator("puerto")
    @classmethod
    def _puerto(cls, valor: int | None) -> int | None:
        if valor is None:
            return None
        if not 1 <= valor <= 65535:
            raise ValueError("El puerto del servicio de voz tiene que estar entre 1 y 65535.")
        return valor

    @field_validator("timeout_s")
    @classmethod
    def _timeout(cls, valor: int) -> int:
        if valor <= 0:
            raise ValueError("timeout_s tiene que ser mayor que cero.")
        return valor


class TTSCliConfig(_Modelo):
    comando: str = ""


class TTSConfig(_Modelo):
    adaptador: str = "http"
    http: TTSHttpConfig = Field(default_factory=TTSHttpConfig)
    cli: TTSCliConfig = Field(default_factory=TTSCliConfig)
    voz: str = "narrador_1"
    sample_rate: int = 24000
    max_caracteres_fragmento: int = 300
    reintentos: int = 3
    descargar_modelo_al_terminar: bool = True

    @field_validator("adaptador")
    @classmethod
    def _adaptador(cls, valor: str) -> str:
        permitidos = {"http", "cli", "fake"}
        if valor not in permitidos:
            raise ValueError("adaptador tiene que ser 'http', 'cli' o 'fake'.")
        return valor

    @field_validator("sample_rate", "max_caracteres_fragmento")
    @classmethod
    def _positivo(cls, valor: int) -> int:
        if valor <= 0:
            raise ValueError("El valor tiene que ser mayor que cero.")
        return valor

    @field_validator("reintentos")
    @classmethod
    def _reintentos(cls, valor: int) -> int:
        if valor < 0:
            raise ValueError("reintentos no puede ser negativo.")
        return valor


class PausasMs(_Modelo):
    entre_frases: int = 300
    entre_parrafos: int = 700
    entre_capitulos: int = 2000


class AudioConfig(_Modelo):
    loudness_lufs: float = -14
    true_peak_db: float = -1.5
    lra: float = 11
    formato_final: str = "m4a"


class WhisperConfig(_Modelo):
    modelo: str = "medium"
    compute_type: str = "int8_float16"
    dispositivo: str = "cuda"


class VideoConfig(_Modelo):
    resolucion_largo: tuple[int, int] = (1920, 1080)
    resolucion_short: tuple[int, int] = (1080, 1920)
    fps: int = 25
    codec: str = "h264_nvenc"
    duracion_loop_s: int = 30


class YoutubeConfig(_Modelo):
    privacidad_por_defecto: str = "private"
    categoria_id: str = "27"
    idioma_por_defecto: str = "es"
    contiene_medios_sinteticos: bool = True
    notificar_suscriptores: bool = False


class Configuracion(BaseSettings):
    """Valores del YAML de trabajo y de las rutas secretas del entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_nested_delimiter="__",
    )

    work_dir: Path = Path("work")
    ffmpeg_path: str = "ffmpeg"
    idioma: str = "es"
    tts: TTSConfig = Field(default_factory=TTSConfig)
    pausas_ms: PausasMs = Field(default_factory=PausasMs)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    whisper: WhisperConfig = Field(default_factory=WhisperConfig)
    video: VideoConfig = Field(default_factory=VideoConfig)
    youtube: YoutubeConfig = Field(default_factory=YoutubeConfig)
    youtube_client_secrets_path: Path = Path("secrets") / "client_secret.json"
    youtube_token_path: Path = Path("secrets") / "youtube_token.json"
    comfyui_url: str = "http://127.0.0.1:8188"

    @field_validator("ffmpeg_path")
    @classmethod
    def _ffmpeg_path(cls, valor: str) -> str:
        return ejecutable_ffmpeg(valor)


def cargar_configuracion(ruta: Path | None = None) -> Configuracion:
    """Carga ``ruta``, o el archivo config.yaml de la carpeta config, si existe.

    Las variables de entorno completan las rutas que no vengan en el YAML.
    Un valor escrito en el YAML gana sobre la variable de entorno del mismo campo.
    """
    if ruta is None:
        candidato = Path("config") / "config.yaml"
        if not candidato.is_file():
            return Configuracion()
        ruta = candidato
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el archivo de configuración: {ruta}")
    cargado = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    if cargado is None:
        datos: dict[str, object] = {}
    elif isinstance(cargado, dict):
        datos = cargado
    else:
        raise ValueError("La configuración YAML tiene que ser un mapeo.")
    desconocidas = sorted(set(datos) - set(Configuracion.model_fields))
    if desconocidas:
        nombres = ", ".join(desconocidas)
        raise ValueError(f"Claves desconocidas en la configuración: {nombres}.")
    return Configuracion(**datos)
