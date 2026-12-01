"""Adaptador de prueba: WAV de silencio o de un tono, sin modelo de voz."""

import math
import struct
import wave
from pathlib import Path

from audiolibros import __version__

_AMPLITUD = 0.2
_BLOQUE = 4096


class FakeTTSAdapter:
    """Genera un WAV PCM 16 bits, mono, de duración proporcional al texto.

    No carga ningún modelo. ``voz`` se acepta porque forma parte de la
    interfaz y no cambia el audio: todavía no hay una voz real que mapear.
    """

    def __init__(
        self,
        *,
        sample_rate: int = 24000,
        segundos_por_caracter: float = 0.08,
        modo: str = "tono",
        frecuencia_hz: float = 220.0,
    ) -> None:
        if sample_rate <= 0:
            raise ValueError("sample_rate tiene que ser mayor que cero.")
        if segundos_por_caracter <= 0:
            raise ValueError("segundos_por_caracter tiene que ser mayor que cero.")
        if modo not in {"tono", "silencio"}:
            raise ValueError("modo tiene que ser 'tono' o 'silencio'.")
        if modo == "tono" and frecuencia_hz <= 0:
            raise ValueError("frecuencia_hz tiene que ser mayor que cero.")
        self.sample_rate = sample_rate
        self.segundos_por_caracter = segundos_por_caracter
        self.modo = modo
        self.frecuencia_hz = frecuencia_hz
        self._preparado = False

    def preparar(self) -> None:
        self._preparado = True

    def sintetizar(self, texto: str, salida_wav: Path, voz: str) -> None:
        if not self._preparado:
            raise RuntimeError("Hay que llamar a preparar() antes de sintetizar.")
        if not isinstance(texto, str):
            raise TypeError("El texto tiene que ser str.")
        if not isinstance(voz, str):
            raise TypeError("La voz tiene que ser str.")
        destino = Path(salida_wav)
        destino.parent.mkdir(parents=True, exist_ok=True)
        muestras = round(len(texto) * self.segundos_por_caracter * self.sample_rate)
        if muestras < 0:
            raise ValueError("La duración calculada no es válida.")
        temporal = destino.parent / f"{destino.name}.tmp"
        try:
            self._escribir_wav(temporal, muestras)
            temporal.replace(destino)
        except Exception:
            temporal.unlink(missing_ok=True)
            raise

    def liberar(self) -> None:
        self._preparado = False

    def info(self) -> dict[str, object]:
        return {
            "nombre": "fake",
            "version": __version__,
            "sample_rate": self.sample_rate,
            "modo": self.modo,
            "modelo_real": None,
        }

    def _escribir_wav(self, ruta: Path, muestras: int) -> None:
        with wave.open(str(ruta), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self.sample_rate)
            escritas = 0
            while escritas < muestras:
                tomar = min(_BLOQUE, muestras - escritas)
                marco = bytearray()
                for indice in range(escritas, escritas + tomar):
                    marco += struct.pack("<h", self._muestra(indice))
                wav.writeframes(marco)
                escritas += tomar

    def _muestra(self, indice: int) -> int:
        if self.modo == "silencio":
            return 0
        angulo = 2.0 * math.pi * self.frecuencia_hz * indice / self.sample_rate
        return int(round(_AMPLITUD * 32767 * math.sin(angulo)))
