"""Adaptador HTTP: configuración, reintentos, tiempo de espera y API pendiente."""

import inspect
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from audiolibros.tts import (
    ApiVozNoDocumentadaError,
    ErrorDeSintesis,
    HttpTTSAdapter,
    ServicioVozNoConfiguradoError,
)
from audiolibros.tts.http_adapter import (
    MENSAJE_SIN_DOCUMENTAR,
    resolver_base_url,
    validar_base_url,
)


class _AdaptadorDePrueba(HttpTTSAdapter):
    """Sustituye solo el método pendiente. La ruta existe únicamente en el test."""

    def __init__(
        self,
        ruta: str,
        *,
        base_url: str | None = None,
        puerto: int | None = None,
        timeout_s: float = 120,
        reintentos: int = 3,
        sample_rate: int = 24000,
    ) -> None:
        super().__init__(
            base_url=base_url,
            puerto=puerto,
            timeout_s=timeout_s,
            reintentos=reintentos,
            sample_rate=sample_rate,
        )
        self._ruta_de_prueba = ruta
        self.llamadas = 0

    def _llamar_servicio(self, texto: str, voz: str) -> bytes:
        self.llamadas += 1
        assert self._cliente is not None
        respuesta = self._cliente.post(self._ruta_de_prueba, content=texto.encode("utf-8"))
        respuesta.raise_for_status()
        return respuesta.content


@contextmanager
def _servidor(handler: type[BaseHTTPRequestHandler]) -> Iterator[int]:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    try:
        yield int(httpd.server_address[1])
    finally:
        httpd.shutdown()
        httpd.server_close()
        hilo.join(timeout=5)


def _handler(
    *,
    fallos: int = 0,
    cuerpo: bytes = b"RIFF-prueba",
    codigo_fijo: int | None = None,
    bloquear: threading.Event | None = None,
) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        intentos = 0

        def do_POST(self) -> None:
            type(self).intentos += 1
            largo = int(self.headers.get("Content-Length", "0"))
            if largo:
                self.rfile.read(largo)
            if bloquear is not None:
                bloquear.wait(timeout=30)
            if codigo_fijo is not None:
                self.send_response(codigo_fijo)
                self.end_headers()
                return
            if type(self).intentos <= fallos:
                self.send_response(500)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, formato: str, *args: object) -> None:
            return

    return Handler


def test_sin_configurar_el_mensaje_es_claro() -> None:
    adaptador = HttpTTSAdapter()
    with pytest.raises(ServicioVozNoConfiguradoError, match="no está configurado"):
        adaptador.preparar()
    with pytest.raises(ServicioVozNoConfiguradoError, match="127.0.0.1:PUERTO"):
        adaptador.sintetizar("hola", Path("salida.wav"), "voz")


def test_puerto_arma_la_base_local() -> None:
    assert resolver_base_url(None, 8123) == "http://127.0.0.1:8123"
    assert resolver_base_url("http://localhost:9000", 8123) == "http://localhost:9000"
    assert validar_base_url("http://[::1]:1234") == "http://[::1]:1234"
    assert validar_base_url("http://127.0.0.1:1234/") == "http://127.0.0.1:1234"


def test_rechaza_endpoint_y_host_remoto() -> None:
    with pytest.raises(ValueError, match="endpoint"):
        validar_base_url("http://127.0.0.1:7860/tts")
    with pytest.raises(ValueError, match="127.0.0.1"):
        validar_base_url("http://example.com:80")
    with pytest.raises(ValueError, match="puerto"):
        validar_base_url("http://127.0.0.1")


def test_sin_documentacion_no_llama_al_servicio(tmp_path: Path) -> None:
    fuente = inspect.getsource(HttpTTSAdapter._llamar_servicio)
    assert "post(" not in fuente
    assert "/tts" not in fuente
    adaptador = HttpTTSAdapter(puerto=9, timeout_s=2, reintentos=3)
    adaptador.preparar()
    try:
        with pytest.raises(ApiVozNoDocumentadaError, match="documentación oficial"):
            adaptador.sintetizar("hola", tmp_path / "a.wav", "voz")
        assert str(ApiVozNoDocumentadaError(MENSAJE_SIN_DOCUMENTAR)) == MENSAJE_SIN_DOCUMENTAR
        assert not (tmp_path / "a.wav").exists()
    finally:
        adaptador.liberar()


def test_reintenta_y_luego_guarda_el_audio(tmp_path: Path) -> None:
    handler = _handler(fallos=2, cuerpo=b"RIFF-prueba")
    with _servidor(handler) as puerto:
        adaptador = _AdaptadorDePrueba(
            "/solo-en-el-test",
            base_url=f"http://127.0.0.1:{puerto}",
            timeout_s=2,
            reintentos=3,
        )
        adaptador.preparar()
        try:
            salida = tmp_path / "voz.wav"
            adaptador.sintetizar("En un lugar", salida, "narrador_1")
            assert adaptador.llamadas == 3
            assert salida.read_bytes() == b"RIFF-prueba"
            assert not (tmp_path / "voz.wav.tmp").exists()
        finally:
            adaptador.liberar()


def test_el_tiempo_de_espera_agota_los_reintentos(tmp_path: Path) -> None:
    seguir = threading.Event()
    handler = _handler(bloquear=seguir)
    with _servidor(handler) as puerto:
        adaptador = _AdaptadorDePrueba(
            "/solo-en-el-test",
            base_url=f"http://127.0.0.1:{puerto}",
            timeout_s=0.4,
            reintentos=2,
        )
        adaptador.preparar()
        try:
            with pytest.raises(ErrorDeSintesis, match="2 intentos"):
                adaptador.sintetizar("hola", tmp_path / "tarde.wav", "voz")
            assert adaptador.llamadas == 2
            assert not (tmp_path / "tarde.wav").exists()
        finally:
            seguir.set()
            adaptador.liberar()


def test_un_rechazo_del_cliente_no_se_reintenta(tmp_path: Path) -> None:
    handler = _handler(codigo_fijo=400)
    with _servidor(handler) as puerto:
        adaptador = _AdaptadorDePrueba(
            "/solo-en-el-test",
            base_url=f"http://127.0.0.1:{puerto}",
            timeout_s=2,
            reintentos=4,
        )
        adaptador.preparar()
        try:
            with pytest.raises(ErrorDeSintesis, match="HTTP 400"):
                adaptador.sintetizar("hola", tmp_path / "no.wav", "voz")
            assert adaptador.llamadas == 1
        finally:
            adaptador.liberar()
