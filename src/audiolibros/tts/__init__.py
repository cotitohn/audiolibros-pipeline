"""Adaptadores de texto a voz.

El principal es el HTTP, contra el servicio local de Mauricio. La forma de
esa API todavía no está documentada. ``fake`` se usa en las pruebas. ``cli``
sigue pendiente.
"""

from audiolibros.config import Configuracion
from audiolibros.tts.base import TTSAdapter
from audiolibros.tts.fake_adapter import FakeTTSAdapter
from audiolibros.tts.http_adapter import (
    ApiVozNoDocumentadaError,
    ErrorDeSintesis,
    HttpTTSAdapter,
    ServicioVozNoConfiguradoError,
)

__all__ = [
    "AdaptadorPendienteError",
    "ApiVozNoDocumentadaError",
    "ErrorDeSintesis",
    "FakeTTSAdapter",
    "HttpTTSAdapter",
    "ServicioVozNoConfiguradoError",
    "TTSAdapter",
    "adaptador_desde_configuracion",
    "crear_adaptador",
]


class AdaptadorPendienteError(NotImplementedError):
    """El adaptador pedido existe en el plan, pero esta fase no lo implementa."""

    def __init__(self, nombre: str) -> None:
        self.nombre = nombre
        super().__init__(
            f"El adaptador {nombre!r} está pendiente (fase 1). "
            "El modelo de voz se usa por HTTP; este otro adaptador todavía no."
        )


def crear_adaptador(
    nombre: str,
    *,
    sample_rate: int = 24000,
    modo: str = "tono",
    segundos_por_caracter: float = 0.08,
    base_url: str | None = None,
    puerto: int | None = None,
    timeout_s: float = 120,
    reintentos: int = 3,
) -> TTSAdapter:
    """Devuelve el adaptador pedido.

    ``http`` es el del servicio local. Sin base ni puerto, falla al usarlo
    con un mensaje claro. ``fake`` no llama a ningún servicio.
    """
    if nombre == "fake":
        return FakeTTSAdapter(
            sample_rate=sample_rate,
            modo=modo,
            segundos_por_caracter=segundos_por_caracter,
        )
    if nombre == "http":
        return HttpTTSAdapter(
            base_url=base_url,
            puerto=puerto,
            timeout_s=timeout_s,
            reintentos=reintentos,
            sample_rate=sample_rate,
        )
    if nombre == "cli":
        raise AdaptadorPendienteError(nombre)
    raise ValueError(
        f"Adaptador desconocido: {nombre!r}. Los valores previstos son 'http', 'cli' y 'fake'."
    )


def adaptador_desde_configuracion(configuracion: Configuracion) -> TTSAdapter:
    """Construye el adaptador con los valores ya cargados."""
    tts = configuracion.tts
    return crear_adaptador(
        tts.adaptador,
        sample_rate=tts.sample_rate,
        base_url=tts.http.base_url,
        puerto=tts.http.puerto,
        timeout_s=tts.http.timeout_s,
        reintentos=tts.reintentos,
    )
