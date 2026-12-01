"""Adaptador falso y contrato común de TTSAdapter."""

import struct
import wave
from pathlib import Path

import pytest

from audiolibros.tts import AdaptadorPendienteError, FakeTTSAdapter, TTSAdapter, crear_adaptador
from audiolibros.tts.base import TTSAdapter as Protocolo


def _wav(ruta: Path) -> wave.Wave_read:
    return wave.open(str(ruta))


def _muestras(ruta: Path) -> tuple[int, ...]:
    with _wav(ruta) as audio:
        crudo = audio.readframes(audio.getnframes())
    if not crudo:
        return ()
    return struct.unpack("<" + "h" * (len(crudo) // 2), crudo)


def verificar_contrato_tts(adaptador: TTSAdapter, directorio: Path) -> None:
    """Lo que cualquier adaptador tiene que cumplir, sin asumir un modelo."""
    assert isinstance(adaptador, Protocolo)
    datos = adaptador.info()
    assert isinstance(datos["sample_rate"], int)
    assert datos["sample_rate"] > 0
    assert datos.get("modelo_real") is None

    adaptador.preparar()
    salida = directorio / "voz.wav"
    texto = "Hola, esto es una prueba."
    adaptador.sintetizar(texto, salida, voz="narrador_1")
    assert salida.is_file()
    assert not (directorio / "voz.wav.tmp").exists()
    with _wav(salida) as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == datos["sample_rate"]
        assert audio.getnframes() > 0

    adaptador.liberar()
    with pytest.raises(RuntimeError, match="preparar"):
        adaptador.sintetizar("otra", directorio / "otra.wav", voz="narrador_1")

    adaptador.preparar()
    adaptador.sintetizar("de nuevo", directorio / "otra.wav", voz="narrador_1")
    adaptador.liberar()


def test_contrato_del_adaptador_falso(tmp_path: Path) -> None:
    verificar_contrato_tts(FakeTTSAdapter(sample_rate=16000), tmp_path)


def test_duracion_proporcional_al_texto(tmp_path: Path) -> None:
    adaptador = FakeTTSAdapter(sample_rate=8000, segundos_por_caracter=0.05, modo="silencio")
    adaptador.preparar()
    corto = tmp_path / "corto.wav"
    largo = tmp_path / "largo.wav"
    adaptador.sintetizar("0123456789", corto, voz="narrador_1")
    adaptador.sintetizar("01234567890123456789", largo, voz="narrador_1")
    with _wav(corto) as audio:
        frames_corto = audio.getnframes()
        assert audio.getframerate() == 8000
    with _wav(largo) as audio:
        frames_largo = audio.getnframes()
    assert frames_corto == round(10 * 0.05 * 8000)
    assert frames_largo == frames_corto * 2


def test_la_voz_no_cambia_la_duracion(tmp_path: Path) -> None:
    adaptador = FakeTTSAdapter(sample_rate=8000, segundos_por_caracter=0.05, modo="tono")
    adaptador.preparar()
    una = tmp_path / "una.wav"
    otra = tmp_path / "otra.wav"
    adaptador.sintetizar("mismo texto", una, voz="narrador_1")
    adaptador.sintetizar("mismo texto", otra, voz="otra_voz_cualquiera")
    with _wav(una) as audio:
        frames_una = audio.getnframes()
    with _wav(otra) as audio:
        frames_otra = audio.getnframes()
    assert frames_una == frames_otra


def test_silencio_y_tono(tmp_path: Path) -> None:
    silencio = FakeTTSAdapter(sample_rate=8000, segundos_por_caracter=0.02, modo="silencio")
    tono = FakeTTSAdapter(
        sample_rate=8000,
        segundos_por_caracter=0.02,
        modo="tono",
        frecuencia_hz=440,
    )
    silencio.preparar()
    tono.preparar()
    ruta_silencio = tmp_path / "silencio.wav"
    ruta_tono = tmp_path / "tono.wav"
    texto = "abcdefghijklmnopqrst"
    silencio.sintetizar(texto, ruta_silencio, voz="x")
    tono.sintetizar(texto, ruta_tono, voz="x")
    muestras_silencio = _muestras(ruta_silencio)
    muestras_tono = _muestras(ruta_tono)
    assert muestras_silencio
    assert all(muestra == 0 for muestra in muestras_silencio)
    assert any(muestra != 0 for muestra in muestras_tono)
    assert max(abs(muestra) for muestra in muestras_tono) < 32767


def test_texto_vacio_escribe_cabecera(tmp_path: Path) -> None:
    adaptador = FakeTTSAdapter(sample_rate=8000, modo="silencio")
    adaptador.preparar()
    salida = tmp_path / "vacio.wav"
    adaptador.sintetizar("", salida, voz="x")
    with _wav(salida) as audio:
        assert audio.getnframes() == 0
        assert audio.getframerate() == 8000


def test_crea_el_directorio_de_salida(tmp_path: Path) -> None:
    adaptador = FakeTTSAdapter(sample_rate=8000, segundos_por_caracter=0.01)
    adaptador.preparar()
    salida = tmp_path / "anidado" / "audio.wav"
    adaptador.sintetizar("hola", salida, voz="x")
    assert salida.is_file()


def test_sin_preparar_no_sintetiza(tmp_path: Path) -> None:
    adaptador = FakeTTSAdapter()
    with pytest.raises(RuntimeError, match="preparar"):
        adaptador.sintetizar("hola", tmp_path / "a.wav", voz="x")


def test_info_no_nombra_un_modelo_real() -> None:
    datos = FakeTTSAdapter(sample_rate=24000, modo="tono").info()
    assert datos["nombre"] == "fake"
    assert datos["sample_rate"] == 24000
    assert datos["modo"] == "tono"
    assert datos["modelo_real"] is None
    assert "version" in datos


def test_parametros_invalidos() -> None:
    with pytest.raises(ValueError):
        FakeTTSAdapter(sample_rate=0)
    with pytest.raises(ValueError):
        FakeTTSAdapter(segundos_por_caracter=0)
    with pytest.raises(ValueError):
        FakeTTSAdapter(modo="modelo-x")
    with pytest.raises(ValueError):
        FakeTTSAdapter(modo="tono", frecuencia_hz=0)


def test_fabrica_fake_http_y_cli_pendiente() -> None:
    adaptador = crear_adaptador("fake", sample_rate=22050, modo="silencio")
    assert isinstance(adaptador, FakeTTSAdapter)
    assert adaptador.info()["sample_rate"] == 22050
    http = crear_adaptador("http", puerto=9, sample_rate=16000)
    assert http.info()["nombre"] == "http"
    assert http.info()["sample_rate"] == 16000
    assert http.info()["modelo_real"] is None
    with pytest.raises(AdaptadorPendienteError, match="pendiente \\(fase 1\\)"):
        crear_adaptador("cli")
    with pytest.raises(ValueError, match="desconocido"):
        crear_adaptador("xtts")
