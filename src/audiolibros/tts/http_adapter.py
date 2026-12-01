"""Adaptador HTTP del servicio local de voz.

Mauricio ejecuta el modelo como un servicio en la laptop. La documentación de
esa API todavía no llegó: el transporte (base, tiempo de espera, reintentos)
está aquí, y el endpoint, el cuerpo y el formato de la respuesta viven en un
solo método marcado como pendiente. Ese método no inventa la llamada.
"""

from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx

from audiolibros import __version__
from audiolibros.jobs.atomic import escribir_atomico

_HOSTS_LOCALES = frozenset({"127.0.0.1", "localhost", "::1"})

MENSAJE_SIN_CONFIGURAR = (
    "El servicio de voz no está configurado. "
    "Indica tts.http.base_url o tts.http.puerto. "
    "La base es http://127.0.0.1:PUERTO, sin endpoint."
)

MENSAJE_SIN_DOCUMENTAR = (
    "La llamada al servicio de voz está pendiente. "
    "Falta la documentación oficial del endpoint, del cuerpo de la petición "
    "y del formato de la respuesta. No se inventa esa llamada."
)


class ServicioVozNoConfiguradoError(RuntimeError):
    """No hay base ni puerto del servicio local."""


class ApiVozNoDocumentadaError(RuntimeError):
    """El transporte existe, pero la API concreta todavía no."""


class ErrorDeSintesis(RuntimeError):
    """El servicio respondió mal o no respondió tras los reintentos."""


def validar_base_url(url: str) -> str:
    """Normaliza un origen local. Rechaza rutas, parámetros y hosts que no son la laptop."""
    partes = urlsplit(url.strip())
    host = partes.hostname
    if partes.scheme not in {"http", "https"} or host is None:
        raise ValueError(
            "base_url tiene que ser un origen como http://127.0.0.1:PUERTO, sin ruta."
        )
    if host not in _HOSTS_LOCALES:
        raise ValueError(
            "El servicio de voz solo puede estar en 127.0.0.1, localhost o ::1."
        )
    if partes.path not in {"", "/"} or partes.query or partes.fragment:
        raise ValueError(
            "base_url no lleva endpoint ni parámetros. "
            "La ruta de la API se definirá cuando llegue la documentación."
        )
    if partes.port is None:
        raise ValueError("base_url tiene que incluir el puerto del servicio local.")
    neto = f"[{host}]:{partes.port}" if ":" in host else f"{host}:{partes.port}"
    return urlunsplit((partes.scheme, neto, "", "", ""))


def resolver_base_url(base_url: str | None, puerto: int | None) -> str:
    """Usa base_url si está puesta; si no, arma http://127.0.0.1:puerto."""
    if base_url is not None and base_url.strip() != "":
        return validar_base_url(base_url)
    if puerto is None:
        raise ServicioVozNoConfiguradoError(MENSAJE_SIN_CONFIGURAR)
    if isinstance(puerto, bool) or not isinstance(puerto, int) or not 1 <= puerto <= 65535:
        raise ValueError("El puerto del servicio de voz tiene que estar entre 1 y 65535.")
    return validar_base_url(f"http://127.0.0.1:{puerto}")


class HttpTTSAdapter:
    """Cliente del servicio local. No conoce todavía la forma de la API."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        puerto: int | None = None,
        timeout_s: float = 120,
        reintentos: int = 3,
        sample_rate: int = 24000,
    ) -> None:
        if timeout_s <= 0:
            raise ValueError("timeout_s tiene que ser mayor que cero.")
        if isinstance(reintentos, bool) or not isinstance(reintentos, int) or reintentos < 1:
            raise ValueError("reintentos tiene que ser un entero mayor o igual que 1.")
        if sample_rate <= 0:
            raise ValueError("sample_rate tiene que ser mayor que cero.")
        self._base_url_config = None if base_url is None else base_url
        self._puerto = puerto
        self.timeout_s = float(timeout_s)
        self.reintentos = reintentos
        self.sample_rate = sample_rate
        self.base_url: str | None = None
        self._cliente: httpx.Client | None = None
        self._preparado = False

    def preparar(self) -> None:
        self.base_url = resolver_base_url(self._base_url_config, self._puerto)
        self.liberar()
        self._cliente = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(self.timeout_s),
            follow_redirects=False,
            trust_env=False,
        )
        self._preparado = True

    def sintetizar(self, texto: str, salida_wav: Path, voz: str) -> None:
        # Resolver primero para que "sin configurar" no se confunda con "falta preparar".
        self.base_url = resolver_base_url(self._base_url_config, self._puerto)
        if not self._preparado or self._cliente is None:
            raise RuntimeError("Hay que llamar a preparar() antes de sintetizar.")
        if not isinstance(texto, str):
            raise TypeError("El texto tiene que ser str.")
        if not isinstance(voz, str):
            raise TypeError("La voz tiene que ser str.")
        ultimo: Exception | None = None
        for _ in range(self.reintentos):
            try:
                audio = self._llamar_servicio(texto, voz)
            except (ApiVozNoDocumentadaError, ServicioVozNoConfiguradoError):
                raise
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code < 500:
                    raise ErrorDeSintesis(
                        "El servicio de voz rechazó la petición "
                        f"(HTTP {exc.response.status_code}). No se reintenta."
                    ) from exc
                ultimo = exc
                continue
            except httpx.TransportError as exc:
                ultimo = exc
                continue
            if not isinstance(audio, (bytes, bytearray)) or len(audio) == 0:
                raise ErrorDeSintesis("El servicio de voz no devolvió audio.")
            escribir_atomico(Path(salida_wav), bytes(audio))
            return
        raise ErrorDeSintesis(
            f"No se pudo llamar al servicio de voz en {self.base_url} "
            f"tras {self.reintentos} intentos."
        ) from ultimo

    def _llamar_servicio(self, texto: str, voz: str) -> bytes:
        """Único sitio del endpoint, el cuerpo y el formato de la respuesta.

        PENDIENTE hasta recibir la documentación oficial del servicio.
        No añadas aquí una ruta ni nombres de campos.
        """
        del texto, voz
        raise ApiVozNoDocumentadaError(MENSAJE_SIN_DOCUMENTAR)

    def liberar(self) -> None:
        cliente = self._cliente
        self._cliente = None
        self._preparado = False
        if cliente is not None:
            cliente.close()

    def info(self) -> dict[str, object]:
        base = self.base_url
        if base is None:
            try:
                base = resolver_base_url(self._base_url_config, self._puerto)
            except (ServicioVozNoConfiguradoError, ValueError):
                base = None
        return {
            "nombre": "http",
            "version": __version__,
            "sample_rate": self.sample_rate,
            "base_url": base,
            "timeout_s": self.timeout_s,
            "reintentos": self.reintentos,
            "modelo_real": None,
            "api_documentada": False,
        }
