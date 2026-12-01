"""Configuración de ejemplo, valores por defecto y archivos de la fase 0."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from audiolibros.config import Configuracion, cargar_configuracion
from audiolibros.tts import ServicioVozNoConfiguradoError, adaptador_desde_configuracion

RAIZ = Path(__file__).resolve().parents[1]


def test_ejemplo_del_plan_carga() -> None:
    configuracion = cargar_configuracion(RAIZ / "config" / "config.example.yaml")
    assert configuracion.idioma == "es"
    assert configuracion.work_dir == Path("D:/audiolibros-work")
    assert configuracion.tts.adaptador == "http"
    assert configuracion.tts.http.base_url is None
    assert configuracion.tts.http.puerto is None
    assert configuracion.tts.http.timeout_s == 120
    assert configuracion.ffmpeg_path == "ffmpeg"
    assert configuracion.tts.sample_rate == 24000
    assert configuracion.tts.max_caracteres_fragmento == 300
    assert configuracion.tts.voz == "narrador_1"
    assert "{txt}" in configuracion.tts.cli.comando
    assert "{wav}" in configuracion.tts.cli.comando
    assert configuracion.pausas_ms.entre_frases == 300
    assert configuracion.pausas_ms.entre_parrafos == 700
    assert configuracion.pausas_ms.entre_capitulos == 2000
    assert configuracion.audio.loudness_lufs == -14
    assert configuracion.audio.true_peak_db == -1.5
    assert configuracion.audio.formato_final == "m4a"
    assert configuracion.video.resolucion_largo == (1920, 1080)
    assert configuracion.video.resolucion_short == (1080, 1920)
    assert configuracion.video.codec == "h264_nvenc"
    assert configuracion.youtube.privacidad_por_defecto == "private"
    assert configuracion.youtube.contiene_medios_sinteticos is True
    assert configuracion.youtube.notificar_suscriptores is False
    adaptador = adaptador_desde_configuracion(configuracion)
    assert adaptador.info()["nombre"] == "http"
    assert adaptador.info()["api_documentada"] is False
    with pytest.raises(ServicioVozNoConfiguradoError, match="no está configurado"):
        adaptador.preparar()


def test_sin_archivo_el_adaptador_es_http(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    configuracion = cargar_configuracion()
    assert configuracion.tts.adaptador == "http"
    assert configuracion.work_dir == Path("work")
    assert configuracion.ffmpeg_path == "ffmpeg"
    adaptador = adaptador_desde_configuracion(configuracion)
    assert adaptador.info()["nombre"] == "http"
    assert adaptador.info()["modelo_real"] is None
    with pytest.raises(ServicioVozNoConfiguradoError, match="no está configurado"):
        adaptador.preparar()


def test_variables_de_entorno_y_prioridad_del_yaml(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("YOUTUBE_TOKEN_PATH", "secrets/otro_token.json")
    monkeypatch.setenv("COMFYUI_URL", "http://127.0.0.1:9999")
    monkeypatch.setenv("WORK_DIR", "desde-el-entorno")
    monkeypatch.setenv("FFMPEG_PATH", r"C:\ffmpeg\bin\ffmpeg.exe")
    por_defecto = Configuracion()
    assert por_defecto.youtube_token_path == Path("secrets") / "otro_token.json"
    assert por_defecto.comfyui_url == "http://127.0.0.1:9999"
    assert por_defecto.work_dir == Path("desde-el-entorno")
    assert por_defecto.ffmpeg_path == r"C:\ffmpeg\bin\ffmpeg.exe"

    ruta = tmp_path / "config.yaml"
    ruta.write_text('work_dir: "desde-el-yaml"\nffmpeg_path: "ffmpeg"\n', encoding="utf-8")
    cargada = cargar_configuracion(ruta)
    assert cargada.work_dir == Path("desde-el-yaml")
    assert cargada.youtube_token_path == Path("secrets") / "otro_token.json"
    assert cargada.ffmpeg_path == "ffmpeg"


def test_claves_desconocidas(tmp_path: Path) -> None:
    ruta = tmp_path / "config.yaml"
    ruta.write_text("inventado: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inventado"):
        cargar_configuracion(ruta)
    ruta.write_text("tts:\n  modelo_concreto: xtts\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        cargar_configuracion(ruta)


def test_archivos_de_la_fase_0_son_yaml_valido() -> None:
    for relativo in (
        "config/config.example.yaml",
        "config/estilos/largo_16x9.yaml",
        "config/estilos/short_9x16.yaml",
        "lexicon/es_general.yaml",
    ):
        datos = yaml.safe_load((RAIZ / relativo).read_text(encoding="utf-8"))
        assert isinstance(datos, dict)

    largo = yaml.safe_load((RAIZ / "config/estilos/largo_16x9.yaml").read_text(encoding="utf-8"))
    assert largo["tamano_px"] == 72
    assert largo["alineacion_ass"] == 5
    corto = yaml.safe_load((RAIZ / "config/estilos/short_9x16.yaml").read_text(encoding="utf-8"))
    assert corto["tamano_px_min"] == 96
    assert corto["tamano_px_max"] == 110

    lexicon = yaml.safe_load((RAIZ / "lexicon/es_general.yaml").read_text(encoding="utf-8"))
    assert lexicon["abreviaturas"] == {"Sr.": "señor", "Ud.": "usted", "D.": "don"}


def test_env_example_no_trae_secretos() -> None:
    texto = (RAIZ / ".env.example").read_text(encoding="utf-8")
    assert "YOUTUBE_CLIENT_SECRETS_PATH=secrets/client_secret.json" in texto
    assert "YOUTUBE_TOKEN_PATH=secrets/youtube_token.json" in texto
    assert "COMFYUI_URL=http://127.0.0.1:8188" in texto
    assert "FFMPEG_PATH=ffmpeg" in texto
    assert "BEGIN PRIVATE KEY" not in texto
    assert "ya29." not in texto


def test_gitignore_cubre_secretos_y_trabajo() -> None:
    texto = (RAIZ / ".gitignore").read_text(encoding="utf-8")
    for patron in (
        ".env",
        "secrets/",
        "config.yaml",
        "client_secret*.json",
        "*token*.json",
        "work/",
        "*.wav",
        "*.mp4",
    ):
        assert patron in texto.splitlines()
